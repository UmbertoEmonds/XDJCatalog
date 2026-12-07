"""Moteur : surveille /Volumes, enchaîne lecture / identification / rip / analyse, publie le site."""
import logging
import os
import queue
import threading
import time
from datetime import datetime
from pathlib import Path

from . import analysis, cd_audio, cd_data, publish, rekordbox, site, usb, volumes

PUBLISH_DELAY = 30
POLL = 2
log = logging.getLogger(__name__)


def _blank_track(n, duration):
    return {"n": n, "title": "Piste %02d" % n, "artist": "", "duration": duration, "bpm": 0, "bpm_src": "",
            "key": "", "key_src": "", "key_doubt": False}


def _apply_rb(t, m):
    t.update(bpm=m["bpm"], bpm_src="rekordbox", key=m["key"], key_src="rekordbox", key_doubt=False)


class Engine:
    def __init__(self, catalog, on_event, rips_dir=None, data_dir=None, root="/Volumes"):
        self.catalog = catalog
        self.on_event = on_event
        self.rips_dir = Path(rips_dir or os.path.expanduser("~/Music/XDJ-CD"))
        self.data_dir = Path(data_dir or catalog.path.parent)
        self.root = root
        self.jobs = queue.Queue()
        self.seen = {}
        self.state = {"busy": None, "progress": None, "site_url": None, "published_at": None, "publish_error": None}
        self._publish_due = None
        self._last_publish = 0.0
        self._rb_mtime = None

    # --- infrastructure ---
    def emit(self, type_, message, **extra):
        log.info("%s: %s", type_, message)
        try:
            self.on_event(dict(extra, type=type_, message=message))
        except Exception:
            log.exception("on_event")

    def save(self):
        self.catalog.save()
        self.build_site()  # aperçu local à jour tout de suite ; la publication en ligne est regroupée
        self.publish_soon()

    def start(self):
        threading.Thread(target=self._worker, daemon=True).start()
        threading.Thread(target=self._watch, daemon=True).start()
        self.jobs.put(("sync", None))

    def _watch(self):
        while True:
            try:
                self.poll_once()
            except Exception:
                log.exception("surveillance")
            time.sleep(POLL)

    def poll_once(self):
        mounts = set(volumes.mounted(self.root))
        for gone in set(self.seen) - mounts:
            del self.seen[gone]
        for m in sorted(mounts - set(self.seen)):
            kind = volumes.classify(m)
            self.seen[m] = kind
            if kind:
                self.emit("detected", f"{os.path.basename(m)} détecté", kind=kind)
                self.jobs.put((kind, m))
        mtime = rekordbox.library_mtime()
        if self._rb_mtime is not None and mtime != self._rb_mtime:
            self.jobs.put(("sync", None))
        self._rb_mtime = mtime
        if self._publish_due is not None and time.time() >= self._publish_due:
            self._publish_due = None
            self.jobs.put(("publish", None))

    def _worker(self):
        handlers = {"usb_rekordbox": self.handle_usb, "cd_audio": self.handle_cd_audio,
                    "cd_data": self.handle_cd_data, "sync": lambda _: self.sync_rekordbox(),
                    "publish": lambda _: self.do_publish()}
        while True:
            kind, arg = self.jobs.get()
            try:
                handlers[kind](arg)
            except Exception as e:
                log.exception(kind)
                self.emit("error", f"Erreur ({kind}) : {e}")
            finally:
                self.state.update(busy=None, progress=None)
                self.emit("idle", "")

    def _busy(self, msg, progress=None):
        self.state.update(busy=msg, progress=progress)
        self.emit("busy", msg, progress=progress)

    # --- clés USB ---
    def handle_usb(self, mount):
        name = os.path.basename(os.path.normpath(mount))
        self._busy(f"Lecture de la clé {name}…")
        uuid = volumes.volume_info(mount)["uuid"] or "name:" + name
        try:
            entry = usb.read_usb(mount, uuid)
        except Exception as e:
            self.emit("error", f"Clé {name} illisible ({e}) — catalogue précédent conservé")
            return
        with self.catalog.lock:
            self.catalog.set_usb(uuid, entry)
            self.save()
        n = sum(len(p["tracks"]) for p in entry["playlists"])
        self.emit("usb_done", f"Clé {name} : {len(entry['tracks'])} morceaux, {len(entry['playlists'])} playlist(s)",
                  warn=[" › ".join(p["path"]) for p in entry["playlists"] if len(p["tracks"]) > 99], entries=n)

    # --- CD audio ---
    def handle_cd_audio(self, mount):
        self._busy("Lecture du sommaire du CD…")
        toc = cd_audio.read_toc(mount)
        cd_id = "mb:" + cd_audio.disc_id(toc)
        known = self.catalog.cd(cd_id)
        if known and known.get("status") == "done":
            self.emit("cd_known", f"CD déjà catalogué : CD-{known['number']:03d}", cd_id=cd_id)
            return
        durs = cd_audio.durations(toc)
        self._busy("Identification (MusicBrainz, CD-TEXT, rekordbox)…")
        lib = rekordbox.load_library()
        releases = cd_audio.lookup_musicbrainz(cd_id[3:])
        tracks = [_blank_track(i + 1, d) for i, d in enumerate(durs)]
        meta = {"artist": "", "album": "", "year": "", "label": "", "source": "manuel"}
        if releases:
            self._apply_release(meta, tracks, releases[0])
        else:
            text = cd_audio.read_cdtext()
            if text:
                meta.update(artist=text.get("artist", ""), album=text.get("album", ""), source="cdtext")
                for t in tracks:
                    t.update(text["tracks"].get(t["n"], {}))
        matches = rekordbox.match_by_durations(lib, durs)
        for t, m in zip(tracks, matches):
            if m:
                _apply_rb(t, m)
                if t["title"].startswith("Piste "):
                    t.update(title=m["title"], artist=m["artist"])
        if meta["source"] == "manuel" and any(matches):
            meta["source"] = "rekordbox"
        with self.catalog.lock:
            number = known["number"] if known else self.catalog.next_cd_number()
            code = "CD-%03d" % number
            entry = dict(meta, kind="audio", number=number, added_at=datetime.now().isoformat(timespec="seconds"),
                         rip_dir=None, locked=False, verified=True, releases=releases, tracks=tracks, status="ripping")
            self.catalog.upsert_cd(cd_id, entry)
            self.save()
        self.emit("cd_identified", f"{code} : {meta['artist']} – {meta['album']}".strip(" –"), cd_id=cd_id)

        if all(matches):
            entry["status"] = "done"
            with self.catalog.lock:
                self.catalog.upsert_cd(cd_id, entry)
                self.save()
            self.emit("cd_done", f"{code} : toutes les pistes connues de rekordbox, pas de rip")
            return

        dest = self.rips_dir / code
        files = cd_audio.rip(mount, dest, lambda i, n: self._busy(f"Rip {code} : piste {i}/{n}", (i, n)))
        entry["rip_dir"] = str(dest)
        eff = self.catalog.effective_cd(cd_id)
        for t, f, e in zip(tracks, files, eff["tracks"]):
            t["file"] = str(f)
            try:
                cd_audio.write_tags(f, dict(e, album=eff.get("album"), year=eff.get("year"), label=eff.get("label"), cd=code))
            except Exception as ex:
                log.warning("tags %s : %s", f, ex)
        todo = [(t, m) for t, m in zip(tracks, matches) if not m and t.get("file")]
        for i, (t, _) in enumerate(todo, 1):
            self._busy(f"Analyse {code} : piste {i}/{len(todo)}", (i, len(todo)))
            t.update(analysis.analyze(t["file"]), bpm_src="essentia", key_src="essentia")
            with self.catalog.lock:
                self.catalog.upsert_cd(cd_id, entry)
                self.catalog.save()
        entry["status"] = "done"
        with self.catalog.lock:
            self.catalog.upsert_cd(cd_id, entry)
            self.save()
        self.emit("cd_done", f"{code} rippé et analysé — glisse {dest} dans rekordbox pour confirmer BPM et tonalité")

    @staticmethod
    def _apply_release(meta, tracks, rel):
        meta.update(artist=rel["artist"], album=rel["album"], year=rel["year"], label=rel["label"], source="musicbrainz")
        for t, rt in zip(tracks, rel["tracks"]):
            t.update(title=rt["title"], artist=rt["artist"])

    def choose_release(self, cd_id, idx):
        with self.catalog.lock:
            cd = self.catalog.cd(cd_id)
            meta = {k: cd.get(k, "") for k in ("artist", "album", "year", "label", "source")}
            self._apply_release(meta, cd["tracks"], cd["releases"][idx])
            cd.update(meta)
            self.save()
        self._retag(cd_id)

    # --- CD de données ---
    def handle_cd_data(self, mount):
        self._busy("Lecture du CD de données…")
        cd_id = cd_data.fingerprint(mount)
        known = self.catalog.cd(cd_id)
        if known and known.get("status") == "done":
            self.emit("cd_known", f"CD déjà catalogué : CD-{known['number']:03d}", cd_id=cd_id)
            return
        tracks = cd_data.read_data_cd(mount)
        lib = rekordbox.load_library()
        by_name = {}
        for m in lib:
            by_name.setdefault(os.path.basename(m["path"]).lower(), []).append(m)
        with self.catalog.lock:
            number = known["number"] if known else self.catalog.next_cd_number()
        code = "CD-%03d" % number
        entry = {"kind": "data", "number": number, "artist": "", "album": os.path.basename(os.path.normpath(mount)),
                 "year": "", "label": "", "source": "fichiers", "added_at": datetime.now().isoformat(timespec="seconds"),
                 "rip_dir": None, "locked": False, "verified": False, "tracks": tracks, "status": "analysing"}
        for i, t in enumerate(tracks, 1):
            cands = [m for m in by_name.get(os.path.basename(t["file"]).lower(), [])
                     if not t["duration"] or abs(m["duration"] - t["duration"]) <= 1]
            if len(cands) == 1 and cands[0]["bpm"]:
                _apply_rb(t, cands[0])
                continue
            self._busy(f"Analyse {code} : piste {i}/{len(tracks)}", (i, len(tracks)))
            try:
                t.update(analysis.analyze(os.path.join(mount, t["file"])), bpm_src="essentia", key_src="essentia")
            except Exception as e:
                log.warning("analyse %s : %s", t["file"], e)
        entry["status"] = "done"
        with self.catalog.lock:
            self.catalog.upsert_cd(cd_id, entry)
            self.save()
        self.emit("cd_done", f"{code} (CD de données) : {len(tracks)} pistes")

    # --- rekordbox ---
    def sync_rekordbox(self):
        """Remplace les valeurs Essentia des rips par celles de rekordbox ; True si quelque chose a changé."""
        lib = rekordbox.load_library()
        if not lib:
            return False
        index = {m["path"]: m for m in lib if m["bpm"]}
        changed = False
        with self.catalog.lock:
            for cd in self.catalog.data["cds"].values():
                for t in cd.get("tracks", []):
                    m = index.get(t.get("file"))
                    if not m:
                        continue
                    if not cd.get("locked"):
                        cd["locked"] = True
                        changed = True
                    if t.get("bpm_src") != "rekordbox" or t.get("bpm") != m["bpm"] or t.get("key") != m["key"]:
                        _apply_rb(t, m)
                        changed = True
            if changed:
                self.save()
        if changed:
            self.emit("rekordbox_sync", "Valeurs rekordbox reprises dans le catalogue")
        return changed

    # --- actions de la GUI ---
    def renumber_cd(self, cd_id, number):
        number = int(number)
        with self.catalog.lock:
            cd = self.catalog.cd(cd_id)
            if cd.get("locked"):
                raise ValueError("Numéro figé : ce CD est déjà connu de rekordbox")
            if any(self.catalog.effective_cd(i).get("number") == number for i in self.catalog.data["cds"] if i != cd_id):
                raise ValueError(f"CD-{number:03d} est déjà utilisé")
            if cd.get("rip_dir") and os.path.isdir(cd["rip_dir"]):
                new_dir = self.rips_dir / ("CD-%03d" % number)
                if new_dir.exists():
                    raise ValueError(f"Le dossier {new_dir} existe déjà")
                os.rename(cd["rip_dir"], new_dir)
                for t in cd["tracks"]:
                    if t.get("file"):
                        t["file"] = str(new_dir / os.path.basename(t["file"]))
                cd["rip_dir"] = str(new_dir)
            cd["number"] = number
            self.catalog.data["overrides"].get(cd_id, {}).pop("number", None)
            self.save()
        self._retag(cd_id)

    def apply_edit(self, cd_id, patch):
        with self.catalog.lock:
            self.catalog.set_override(cd_id, patch)
            self.save()
        self._retag(cd_id)

    def remove(self, kind, ident):
        with self.catalog.lock:
            self.catalog.remove(kind, ident)
            self.save()

    def _retag(self, cd_id):
        cd = self.catalog.effective_cd(cd_id)
        for t in cd.get("tracks", []):
            if t.get("file") and os.path.exists(t["file"]):
                try:
                    cd_audio.write_tags(t["file"], dict(t, album=cd.get("album"), year=cd.get("year"),
                                                        label=cd.get("label"), cd="CD-%03d" % cd["number"]))
                except Exception as e:
                    log.warning("tags %s : %s", t["file"], e)

    # --- publication ---
    def publish_soon(self):
        if self._publish_due is None:
            self._publish_due = max(time.time(), self._last_publish + PUBLISH_DELAY) if self._last_publish else time.time() + PUBLISH_DELAY

    def build_site(self):
        return site.build(self.catalog, self.data_dir / "site")

    def do_publish(self):
        out = self.build_site()
        token = publish.get_token()
        if not token:
            self.state["publish_error"] = "Jeton Netlify manquant : renseigne-le dans l'app"
            self.emit("publish_error", self.state["publish_error"])
            return
        self._busy("Publication de la page…")
        try:
            info = publish.ensure_site(token, self.data_dir / "netlify.json")
            url = publish.deploy(token, info["id"], out) or info["url"]
        except publish.PublishError as e:
            self.state["publish_error"] = str(e)
            self._publish_due = time.time() + 120  # nouvel essai dans 2 min
            self.emit("publish_error", str(e))
            return
        self._last_publish = time.time()
        self.state.update(site_url=info["url"], published_at=datetime.now().isoformat(timespec="seconds"), publish_error=None)
        self.emit("published", f"Page publiée : {info['url']}", url=info["url"])

    def status(self):
        with self.catalog.lock:
            usbs = [{"uuid": u["uuid"], "name": u.get("name"), "read_at": u.get("read_at"),
                     "tracks": len(u.get("tracks", {})), "playlists": len(u.get("playlists", [])),
                     "over99": [" › ".join(p["path"]) for p in u.get("playlists", []) if len(p["tracks"]) > 99]}
                    for u in self.catalog.data["usb"].values()]
            cds = []
            for cd_id in self.catalog.data["cds"]:
                c = self.catalog.effective_cd(cd_id)
                cds.append({"id": cd_id, "code": "CD-%03d" % (c.get("number") or 0), "number": c.get("number"),
                            "artist": c.get("artist", ""), "album": c.get("album", ""), "year": c.get("year", ""),
                            "kind": c.get("kind"), "status": c.get("status"), "locked": c.get("locked", False),
                            "source": c.get("source"), "rip_dir": c.get("rip_dir"),
                            "releases": [f"{r['artist']} – {r['album']} ({r['year']}, {r['label']})" for r in c.get("releases") or []],
                            "tracks": [{"n": t["n"], "title": t.get("title", ""), "artist": t.get("artist", "")} for t in c.get("tracks", [])],
                            "pending": sum(1 for t in c.get("tracks", []) if t.get("bpm_src") == "essentia" and t.get("file"))})
        cds.sort(key=lambda c: -(c["number"] or 0))
        return {"usb": usbs, "cds": cds, "state": dict(self.state, has_token=bool(publish.get_token())),
                "rips_dir": str(self.rips_dir)}
