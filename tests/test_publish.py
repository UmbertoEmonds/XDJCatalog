import io
import json
import urllib.error
import zipfile
from unittest import mock

import pytest

from xdjcat import publish


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_deploy_posts_zip(tmp_path):
    (tmp_path / "index.html").write_text("<h1>x</h1>")
    (tmp_path / "data.json").write_text("{}")
    sent = {}

    def fake_open(req, timeout):
        sent["url"], sent["body"], sent["headers"] = req.full_url, req.data, dict(req.header_items())
        return FakeResp(json.dumps({"id": "dep1", "ssl_url": "https://xdj-abc.netlify.app"}).encode())

    with mock.patch("urllib.request.urlopen", fake_open):
        url = publish.deploy("TOK", "site1", tmp_path)
    assert url == "https://xdj-abc.netlify.app"
    assert sent["url"].endswith("/sites/site1/deploys")
    assert sent["headers"]["Content-type"] == "application/zip"
    assert sent["headers"]["Authorization"] == "Bearer TOK"
    assert sorted(zipfile.ZipFile(io.BytesIO(sent["body"])).namelist()) == ["data.json", "index.html"]


def test_network_error_raises_publisherror(tmp_path):
    (tmp_path / "index.html").write_text("x")
    with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
        with pytest.raises(publish.PublishError):
            publish.deploy("TOK", "site1", tmp_path)


def test_ensure_site_reuses_saved(tmp_path):
    cfg = tmp_path / "netlify.json"
    cfg.write_text(json.dumps({"id": "s1", "url": "https://xdj-a.netlify.app"}))
    with mock.patch("urllib.request.urlopen", side_effect=AssertionError("pas d'appel réseau")):
        assert publish.ensure_site("TOK", cfg) == {"id": "s1", "url": "https://xdj-a.netlify.app"}


def test_ensure_site_creates_random_name(tmp_path):
    cfg = tmp_path / "netlify.json"
    sent = {}

    def fake_open(req, timeout):
        sent["body"] = json.loads(req.data)
        return FakeResp(json.dumps({"id": "s2", "ssl_url": "https://" + sent["body"]["name"] + ".netlify.app"}).encode())

    with mock.patch("urllib.request.urlopen", fake_open):
        site = publish.ensure_site("TOK", cfg)
    assert sent["body"]["name"].startswith("xdj-") and len(sent["body"]["name"]) == 10
    assert json.loads(cfg.read_text()) == site
