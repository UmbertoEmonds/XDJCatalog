import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from xdjcat import site
from xdjcat.store import Catalog


def catalog(tmp_path, title="Atm Jam"):
    c = Catalog(tmp_path / "catalog.json")
    c.set_usb("U1", {"name": "UMBERTO", "read_at": "2026-12-06T10:00:00",
                     "playlists": [{"path": ["test"], "tracks": [[19, "7"]]}], "loose": [],
                     "tracks": {"7": {"title": title, "bpm": 120.0, "bpm_src": "rekordbox", "key": "10A"}}})
    c.upsert_cd("mb:x", {"number": 42, "kind": "audio", "artist": "Daft Punk", "album": "Discovery",
                         "verified": True, "tracks": [{"n": 7, "title": "Digital Love", "bpm": 0}]})
    return c


def test_build_writes_files(tmp_path):
    out = site.build(catalog(tmp_path), tmp_path / "site")
    for f in ("index.html", "data.json", "sw.js", "manifest.webmanifest", "icon-192.png", "icon-512.png", "robots.txt"):
        assert (out / f).exists(), f
    data = json.loads((out / "data.json").read_text())
    assert data["usb"][0]["name"] == "UMBERTO"
    assert data["cds"][0]["code"] == "CD-042"


def test_data_not_inlined_and_script_safe(tmp_path):
    out = site.build(catalog(tmp_path, title="</script><b>x"), tmp_path / "site")
    assert "</script><b>x" not in (out / "index.html").read_text()
    assert json.loads((out / "data.json").read_text())["usb"][0]["tracks"]["7"]["title"] == "</script><b>x"


def test_sw_version_changes_with_data(tmp_path):
    v1 = re.search(r"VERSION = '([^']+)'", (site.build(catalog(tmp_path), tmp_path / "a") / "sw.js").read_text()).group(1)
    v2 = re.search(r"VERSION = '([^']+)'", (site.build(catalog(tmp_path, "Autre"), tmp_path / "b") / "sw.js").read_text()).group(1)
    assert v1 != v2


def test_cds_sorted_by_number_with_overrides(tmp_path):
    c = catalog(tmp_path)
    c.upsert_cd("mb:y", {"number": 3, "kind": "audio", "tracks": []})
    c.set_override("mb:x", {"album": "Discovery (corrigé)"})
    data = json.loads((site.build(c, tmp_path / "s") / "data.json").read_text())
    assert [d["code"] for d in data["cds"]] == ["CD-003", "CD-042"]
    assert data["cds"][1]["album"] == "Discovery (corrigé)"


def test_page_is_es2017(tmp_path):
    html = (site.build(catalog(tmp_path), tmp_path / "s") / "index.html").read_text()
    assert "?." not in html and "??" not in html


ROOT = Path(__file__).resolve().parent.parent


def test_manifest_fullscreen():
    m = json.loads((ROOT / "web" / "manifest.webmanifest").read_text())
    assert m["display_override"] == ["fullscreen"]
    assert m["display"] == "standalone"


IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
IPHONE_CHROME = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/120.0 Mobile/15E148 Safari/604.1"
MAC_SAFARI = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15"
ANDROID = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
MAC_CHROME = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"


@pytest.mark.skipif(not shutil.which("node"), reason="node absent")
@pytest.mark.parametrize("env,expected", [
    ({"ua": IPHONE, "standalone": True}, "installed"),
    ({"ua": IPHONE_CHROME}, "ios"),
    ({"ua": MAC_SAFARI, "maxTouch": 5}, "ios"),
    ({"ua": ANDROID}, "android"),
    ({"ua": ANDROID, "standalone": True}, "installed"),
    ({"ua": MAC_CHROME, "maxTouch": 0}, "desktop"),
])
def test_fs_mode(env, expected):
    html = (ROOT / "web" / "index.html").read_text()
    block = html[html.index("// --- Plein écran ---"):html.index("// --- Rendu ---")]
    js = "const fsMode = new Function(%s + ';return fsMode')(); process.stdout.write(fsMode(%s));" % (json.dumps(block), json.dumps(env))
    assert subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout == expected
