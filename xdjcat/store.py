"""Catalogue persistant (catalog.json) : clés USB, CD et corrections manuelles."""
import copy
import json
import os
import threading
from pathlib import Path

BACKUPS = 5


def _empty():
    return {"version": 1, "usb": {}, "cds": {}, "overrides": {}}


class Catalog:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.RLock()
        if self.path.exists():
            with open(self.path, encoding="utf-8") as f:
                self.data = json.load(f)
            for k, v in _empty().items():
                self.data.setdefault(k, v)
        else:
            self.data = _empty()

    def save(self):
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.exists():
                for i in range(BACKUPS - 1, 0, -1):
                    src = self.path.with_name(f"{self.path.name}.{i}")
                    if src.exists():
                        os.replace(src, self.path.with_name(f"{self.path.name}.{i + 1}"))
                os.replace(self.path, self.path.with_name(f"{self.path.name}.1"))
            tmp = self.path.with_name(self.path.name + ".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)

    def set_usb(self, uuid, entry):
        with self.lock:
            self.data["usb"][uuid] = dict(entry, uuid=uuid)

    def upsert_cd(self, cd_id, entry):
        with self.lock:
            self.data["cds"][cd_id] = dict(entry, id=cd_id)

    def cd(self, cd_id):
        return self.data["cds"].get(cd_id)

    def next_cd_number(self):
        with self.lock:
            used = [self.effective_cd(i).get("number") or 0 for i in self.data["cds"]]
            return max(used, default=0) + 1

    def set_override(self, cd_id, patch):
        """Fusionne une correction manuelle ; `tracks` est indexé par numéro de piste (str)."""
        with self.lock:
            ov = self.data["overrides"].setdefault(cd_id, {})
            for k, v in patch.items():
                if k == "tracks":
                    tr = ov.setdefault("tracks", {})
                    for n, fields in v.items():
                        tr.setdefault(str(n), {}).update(fields)
                else:
                    ov[k] = v

    def effective_cd(self, cd_id):
        with self.lock:
            cd = copy.deepcopy(self.data["cds"][cd_id])
            ov = self.data["overrides"].get(cd_id, {})
            for k, v in ov.items():
                if k != "tracks":
                    cd[k] = v
            for t in cd.get("tracks", []):
                t.update(ov.get("tracks", {}).get(str(t.get("n")), {}))
            return cd

    def remove(self, kind, ident):
        with self.lock:
            if kind == "usb":
                self.data["usb"].pop(ident, None)
            else:
                self.data["cds"].pop(ident, None)
                self.data["overrides"].pop(ident, None)
