"""Publication du site sur Netlify (API HTTP) ; jeton rangé dans le trousseau macOS."""
import io
import json
import secrets
import string
import subprocess
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

API = "https://api.netlify.com/api/v1"
KEYCHAIN_SERVICE = "xdj-catalog-netlify"


class PublishError(Exception):
    pass


def get_token():
    r = subprocess.run(["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def set_token(token):
    subprocess.run(["security", "add-generic-password", "-U", "-a", "xdj", "-s", KEYCHAIN_SERVICE, "-w", token],
                   check=True, capture_output=True)


def _call(token, method, path, body, content_type):
    req = urllib.request.Request(API + path, data=body, method=method,
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": content_type})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise PublishError(f"Netlify a répondu {e.code} : {e.read()[:200].decode('utf-8', 'replace')}") from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise PublishError(f"Publication impossible : {e}") from e


def ensure_site(token, config_path):
    config_path = Path(config_path)
    if config_path.exists():
        return json.loads(config_path.read_text())
    name = "xdj-" + "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(6))
    res = _call(token, "POST", "/sites", json.dumps({"name": name}).encode(), "application/json")
    site = {"id": res["id"], "url": res.get("ssl_url") or res.get("url")}
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(site))
    return site


def deploy(token, site_id, folder):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(Path(folder).rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(folder).as_posix())
    res = _call(token, "POST", f"/sites/{site_id}/deploys", buf.getvalue(), "application/zip")
    return res.get("ssl_url") or res.get("url") or res.get("deploy_ssl_url")
