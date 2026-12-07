# XDJ Catalogue — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Application Mac (fenêtre native) qui catalogue clés USB rekordbox et CD, et publie une page mobile hors ligne.

**Architecture:** Paquet Python `xdjcat/` : un module par source (usb, cd_audio, cd_data, rekordbox, analysis), un magasin JSON (`store`), un générateur de site statique (`site`), un publieur Netlify (`publish`), un moteur qui surveille `/Volumes` et enchaîne les tâches (`engine`), une GUI pywebview (`app` + `ui/`). Le site est une PWA (`web/`).

**Tech Stack:** Python 3.10, pywebview, pyrekordbox, mutagen, essentia, numpy, pytest ; HTML/JS ES2017 sans dépendance ; API Netlify ; trousseau macOS (`security`).

**Spec:** `docs/specs/2026-12-05-xdj-catalog-app-design.md`

## Global Constraints

- Jamais d'écriture dans `master.db` (pyrekordbox en lecture seule, pas de `commit()`).
- Rips sous `~/Music/XDJ-CD/CD-NNN/NN.aiff`, jamais écrasés ni supprimés.
- Toute valeur BPM/tonalité porte son origine : `rekordbox` | `essentia`. Essentia = provisoire (« ≈ », « ? »).
- BPM Essentia : RhythmExtractor2013 multifeature (70–180) + régression sur les temps, octave validée par Percival, arrondi à l'entier si écart ≤ 0,15. Tonalité : `bgate`, doute si `edma` diffère.
- Page : Safari iOS 15+, Chrome Android 7+ ; JS ES2017 max ; `noindex`.
- Numéros CD : `CD-001`… ; repère > 99 signalé.
- Repères non vérifiés sur la platine (CD de données) marqués douteux.

## Review Focus

1. Clé débranchée pendant la lecture / `export.pdb` absent ou tronqué → l'app signale l'erreur, le catalogue précédent de la clé reste intact.
2. `master.db` verrouillée ou rekordbox ouvert → lecture réessayée, aucune exception remontée à la GUI.
3. Pas d'internet (MusicBrainz, Netlify) → CD catalogué avec CD-TEXT/rekordbox/manuel ; publication remise à plus tard.
4. Même CD réinséré → reconnu par DiscID, pas de re-rip, corrections manuelles conservées.
5. Titres avec accents/emoji/`</script>` → affichés correctement, pas d'injection dans la page.

---

### Task 1: Socle — venv, magasin `store`, migration du lecteur PDB

**Files:** Create `xdjcat/__init__.py`, `xdjcat/pdb.py` (contenu de `rb_catalog.py` : `PDB`, `load`), `xdjcat/store.py`, `tests/test_store.py`, `tests/test_pdb.py`, `install.sh`, `requirements.txt`. Modify `rb_catalog.py` → simple CLI qui importe `xdjcat.pdb`.

**Interfaces — Produces:**
- `store.Catalog(path: Path)` ; `.data: dict` ; `.save()` (sauvegarde rotative 5 versions `catalog.json.1..5`) ; `.next_cd_number() -> int` ; `.set_usb(uuid, entry)` ; `.upsert_cd(cd_id, entry)` ; `.set_override(cd_id, patch: dict)` ; `.effective_cd(cd_id) -> dict` (entrée + overrides appliqués) ; `.remove(kind, id)`.
- Schéma : `{"version":1,"usb":{uuid:{uuid,name,read_at,playlists:[{path:[str],tracks:[[pos,tid]]}],loose:[tid],tracks:{tid:Track}}},"cds":{cd_id:{id,kind,number,artist,album,year,label,source,added_at,rip_dir,locked,verified,tracks:[Track]}},"overrides":{cd_id:{...}}}`.
- `Track` : `{n?,title,artist,album,duration,bpm,bpm_src,key,key_src,key_doubt,file?}`.

- [ ] Tests : `test_next_cd_number_fills_after_max` (cds 1,2,5 → 6) ; `test_override_survives_upsert` (override titre piste 3, re-upsert → titre override) ; `test_save_rotates_backups` (6 saves → `.1`..`.5` existent) ; `test_pdb_reads_usb_fixture` (si `/Volumes/UMBERTO` présent : playlist « test », pos 10 = RIGHTEOUS GROOVE, pos 19 = Atm Jam ; sinon skip).
- [ ] Implémenter ; `install.sh` crée `.venv`, installe `requirements.txt`.
- [ ] `pytest -q` passe.

### Task 2: Source USB

**Files:** Create `xdjcat/volumes.py`, `xdjcat/usb.py`, `tests/test_usb.py`.

**Interfaces — Produces:**
- `volumes.volume_info(mount: str) -> dict` (`uuid`, `optical: bool`, via `diskutil info -plist`).
- `volumes.classify(mount) -> "usb_rekordbox" | "cd_audio" | "cd_data" | None` (`.TOC.plist` → cd_audio ; optique + fichiers audio → cd_data ; `PIONEER/rekordbox/export.pdb` → usb_rekordbox).
- `usb.read_usb(mount: str, uuid: str) -> dict` (entrée `usb` du schéma ; `loose` = pistes dans aucune playlist ; bpm_src/key_src = `rekordbox`).

- [ ] Tests : `test_loose_tracks_listed` (PDB synthétique via fixture dict → load mock) ; `test_read_usb_failure_keeps_previous` (exception à la lecture → `Catalog.set_usb` non appelé) ; `test_classify` sur dossiers temporaires.
- [ ] Implémenter, tests verts.

### Task 3: Rekordbox (master.db) + correspondance par durées

**Files:** Create `xdjcat/rekordbox.py`, `tests/test_rekordbox.py`.

**Interfaces — Produces:**
- `rekordbox.load_library() -> list[RbTrack]` ; `RbTrack = {path,title,artist,duration:int,bpm:float,key:str}` (BPM = `BPM/100`, key = `Key.ScaleName`) ; retries 3× sur erreur, renvoie `[]` sinon.
- `rekordbox.library_mtime() -> float`.
- `rekordbox.match_by_path(lib, paths) -> dict[path, RbTrack]`.
- `rekordbox.match_by_durations(lib, durations: list[int]) -> list[RbTrack|None]` : pour chaque piste, candidat unique à ±1 s sinon `None`.

- [ ] Tests : `test_match_unique_duration`, `test_match_ambiguous_returns_none`, `test_match_by_path`.
- [ ] Implémenter, tests verts.

### Task 4: Analyse Essentia

**Files:** Create `xdjcat/analysis.py`, `tests/test_analysis.py`.

**Interfaces — Produces:** `analysis.analyze(path: str) -> {"bpm": float, "key": str, "key_doubt": bool}` ; `analysis.refine_bpm(ticks, coarse, percival) -> float` ; `analysis.camelot(key, scale) -> str`.

- [ ] Tests : `test_refine_bpm_regular_ticks` (ticks à 128.0 BPM bruités ±5 ms → 128) ; `test_refine_bpm_octave_from_percival` (coarse 64, percival 128 → 128) ; `test_camelot_map` (A minor → 8A, Eb major → 5B).
- [ ] Implémenter (reprendre `analyze_compare.py` + script de test BPM), tests verts.

### Task 5: CD audio — TOC, DiscID, identification, rip

**Files:** Create `xdjcat/cd_audio.py`, `tests/test_cd_audio.py`, `tests/fixtures/toc.plist`.

**Interfaces — Produces:**
- `cd_audio.read_toc(mount) -> {"first":int,"last":int,"leadout":int,"offsets":[int]}` (LBA + 150).
- `cd_audio.disc_id(toc) -> str` (algorithme MusicBrainz : SHA-1 de `%02X%02X` + 100 × `%08X` [leadout puis offsets, zéros], base64 avec `+/=` → `._-`).
- `cd_audio.lookup_musicbrainz(disc_id) -> list[Release]` (`[]` sans réseau) ; `Release={artist,album,year,label,tracks:[title]}`.
- `cd_audio.read_cdtext() -> dict|None` (`cd-info --no-header`, `None` si outil absent).
- `cd_audio.track_files(mount) -> list[Path]` triées par numéro initial.
- `cd_audio.rip(mount, dest_dir: Path, on_progress) -> list[Path]` (copie `NN.aiff`, ne remplace jamais un fichier existant).
- `cd_audio.write_tags(path, meta)`.

- [ ] Tests : `test_disc_id_known_vector` (TOC du vecteur de test MusicBrainz → `49HHV7Eb8UKF3aQiNmu1GR8vKTY-`) ; `test_read_toc_fixture` ; `test_track_files_sorted` ; `test_rip_never_overwrites`.
- [ ] Implémenter, tests verts.

### Task 6: CD de données

**Files:** Create `xdjcat/cd_data.py`, `tests/test_cd_data.py`.

**Interfaces — Produces:** `cd_data.fingerprint(mount) -> str` (`data:` + sha1 des `relpath|size` triés) ; `cd_data.read_data_cd(mount) -> list[Track]` (MP3/WAV/AIFF, tri par chemin, `n` = rang, `verified=False`).

- [ ] Tests : `test_fingerprint_stable_order`, `test_aac_excluded`.
- [ ] Implémenter, tests verts.

### Task 7: Site statique PWA

**Files:** Create `web/index.html` (évolution de `template.html`), `web/sw.js`, `web/manifest.webmanifest`, `web/icon-192.png`, `web/icon-512.png`, `xdjcat/site.py`, `tests/test_site.py`.

**Interfaces — Produces:** `site.build(catalog: Catalog, out: Path) -> Path` (écrit `index.html`, `data.json`, `sw.js` avec version = hash du contenu, manifest, icônes, `robots.txt` Disallow).

- Page : onglets « Clés USB » / « CD » ; repère « UMBERTO › test › n°19 », « CD-042 › piste 07 », « Hors playlist » sans numéro ; « ≈ » si `bpm_src=="essentia"`, « ? » si `key_doubt` ; repère douteux (gris + « ? ») si `verified==false` ; bandeau hors ligne avec date des données ; SW : cache-first pour les fichiers statiques, network-first pour `data.json`.

- [ ] Tests : `test_build_writes_files`, `test_data_json_escapes_script` (titre `</script>` présent dans data.json, et `index.html` ne contient pas de données inline), `test_sw_version_changes_with_data`.
- [ ] Implémenter ; contrôle visuel Chrome headless 390 px.

### Task 8: Publication Netlify

**Files:** Create `xdjcat/publish.py`, `tests/test_publish.py`.

**Interfaces — Produces:** `publish.get_token() / set_token(tok)` (trousseau, service `xdj-catalog-netlify`) ; `publish.ensure_site(token) -> {"id","url"}` (crée un site `xdj-<6 aléatoires>` si `data/netlify.json` absent) ; `publish.deploy(token, site_id, folder: Path) -> str` (POST zip `/api/v1/sites/{id}/deploys`, `Content-Type: application/zip`) ; erreurs réseau → `PublishError`.

- [ ] Tests (HTTP simulé) : `test_deploy_posts_zip`, `test_network_error_raises_publisherror`.
- [ ] Implémenter, tests verts.

### Task 9: Moteur

**Files:** Create `xdjcat/engine.py`, `tests/test_engine.py`.

**Interfaces — Produces:** `Engine(catalog, on_event: Callable[[dict], None])` ; `.start()` (thread de scrutation `/Volumes` toutes les 2 s + file de travail) ; `.status() -> dict` ; `.publish_soon()` (regroupe : ≤ 1 publication / 30 s) ; `.sync_rekordbox()` (au démarrage + quand `library_mtime` change : remplace valeurs essentia des rips par rekordbox via chemin ; `locked=True` dès qu'une piste du CD est connue) ; `.renumber_cd(cd_id, n)` (refuse si `locked`, sinon renomme le dossier) ; `.apply_edit(cd_id, patch)`.
- Pipeline CD audio : TOC → DiscID → déjà connu ? (pas de rip) : identification (MusicBrainz → CD-TEXT → durées rekordbox → « Piste NN ») → si toutes les pistes trouvées dans rekordbox : valeurs rekordbox, pas de rip ; sinon rip + tags + Essentia sur les pistes non trouvées.

- [ ] Tests (modules simulés) : `test_known_cd_not_reripped`, `test_full_rekordbox_match_skips_rip`, `test_renumber_refused_when_locked`, `test_publish_debounced`, `test_usb_read_error_emits_event`.
- [ ] Implémenter, tests verts.

### Task 10: GUI + lanceur

**Files:** Create `xdjcat/app.py`, `ui/index.html`, `run.sh`; Modify `install.sh` (crée `~/Applications/XDJ Catalogue.app` qui exécute `run.sh`).

**Interfaces:** API JS exposée : `status()`, `set_token(tok)`, `publish_now()`, `renumber(cd_id,n)`, `edit_cd(cd_id,patch)`, `choose_release(cd_id, idx)`, `remove(kind,id)`, `open_rips()`. Événements poussés via `window.evaluate_js("onEvent(...)")`.

- [ ] Smoke test : `python -m xdjcat.app --headless-check` construit le site depuis le catalogue courant et sort 0.
- [ ] Lancer la vraie fenêtre, brancher la clé UMBERTO, vérifier la mise à jour du catalogue et du site local.
