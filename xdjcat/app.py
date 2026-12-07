"""Fenêtre Mac (pywebview) : état du catalogue, édition des CD, publication."""
import functools
import http.server
import json
import logging
import socket
import subprocess
import sys
import threading
from pathlib import Path

from . import publish
from .engine import Engine
from .store import Catalog

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
LOCAL_PORT = 8000
log = logging.getLogger("xdjcat")


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 80))  # aucune donnée envoyée : sert seulement à choisir l'interface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def serve_site(folder):
    """Aperçu sur le wifi de la maison (sans cache hors ligne : HTTP simple)."""
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(folder))
    handler.log_message = lambda *a: None
    try:
        srv = http.server.ThreadingHTTPServer(("0.0.0.0", LOCAL_PORT), handler)
    except OSError as e:
        log.warning("aperçu local indisponible : %s", e)
        return None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://{lan_ip()}:{LOCAL_PORT}/"


def _dock_icon(path, size=512):
    """macOS n'arrondit pas une icône posée à l'exécution : on applique nous-mêmes
    la marge et le squircle de la grille Apple (824/1024, rayon ≈ 22 %)."""
    from AppKit import NSImage, NSBezierPath, NSGraphicsContext, NSCompositingOperationSourceOver
    from Foundation import NSMakeRect, NSZeroRect
    src = NSImage.alloc().initWithContentsOfFile_(path)
    inner = size * 824 / 1024
    rect = NSMakeRect((size - inner) / 2, (size - inner) / 2, inner, inner)
    out = NSImage.alloc().initWithSize_((size, size))
    out.lockFocus()
    NSGraphicsContext.currentContext().setImageInterpolation_(3)
    NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(rect, inner * 0.225, inner * 0.225).addClip()
    src.drawInRect_fromRect_operation_fraction_(rect, NSZeroRect, NSCompositingOperationSourceOver, 1.0)
    out.unlockFocus()
    return out


def brand_app():
    """Nom et icône propres dans le Dock et la barre de menus (sinon macOS affiche « Python »)."""
    try:
        from AppKit import NSApplication, NSImage
        from Foundation import NSBundle
        info = NSBundle.mainBundle().infoDictionary()
        info["CFBundleName"] = info["CFBundleDisplayName"] = "XDJ Catalogue"
        icon = DATA / "site" / "icon-512.png"
        if icon.exists():
            NSApplication.sharedApplication().setApplicationIconImage_(_dock_icon(str(icon)))
    except Exception as e:
        log.warning("habillage de l'app impossible : %s", e)


class Api:
    def __init__(self, engine, local_url):
        self.engine = engine
        self.local_url = local_url

    def _ok(self, fn, *a):
        try:
            fn(*a)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def status(self):
        st = self.engine.status()
        st["local_url"] = self.local_url
        return st

    def set_token(self, token):
        token = (token or "").strip()
        if not token:
            return {"ok": False, "error": "Jeton vide"}
        r = self._ok(publish.set_token, token)
        if r["ok"]:
            self.engine.jobs.put(("publish", None))
        return r

    def publish_now(self):
        self.engine.jobs.put(("publish", None))
        return {"ok": True}

    def renumber(self, cd_id, number):
        return self._ok(self.engine.renumber_cd, cd_id, number)

    def edit_cd(self, cd_id, patch):
        return self._ok(self.engine.apply_edit, cd_id, patch)

    def choose_release(self, cd_id, idx):
        return self._ok(self.engine.choose_release, cd_id, int(idx))

    def remove(self, kind, ident):
        return self._ok(self.engine.remove, kind, ident)

    def sync_rekordbox(self):
        self.engine.jobs.put(("sync", None))
        return {"ok": True}

    def open_rips(self):
        self.engine.rips_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(["open", str(self.engine.rips_dir)])
        return {"ok": True}

    def open_url(self, url):
        if url.startswith(("http://", "https://")):
            subprocess.run(["open", url])
        return {"ok": True}


def main():
    DATA.mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, filename=DATA / "app.log",
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    catalog = Catalog(DATA / "catalog.json")

    if "--headless-check" in sys.argv:
        out = Engine(catalog, lambda e: None, data_dir=DATA).build_site()
        print(f"site construit dans {out}")
        return 0

    brand_app()
    import webview
    window_ref = {}

    def on_event(ev):
        w = window_ref.get("w")
        if w:
            try:
                w.evaluate_js("window.onEvent && onEvent(%s)" % json.dumps(ev, ensure_ascii=False))
            except Exception:
                pass

    engine = Engine(catalog, on_event, data_dir=DATA)
    engine.build_site()
    local_url = serve_site(DATA / "site")
    api = Api(engine, local_url)
    window_ref["w"] = webview.create_window("XDJ Catalogue", str(ROOT / "ui" / "index.html"), js_api=api,
                                            width=900, height=760, min_size=(640, 520))
    webview.start(engine.start)
    return 0


if __name__ == "__main__":
    sys.exit(main())
