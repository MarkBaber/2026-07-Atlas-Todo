import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import jsonschema
import pytest
from fastapi.testclient import TestClient

from backend.core.config import Settings
from backend.main import create_app

SCHEMA = json.loads((Path(__file__).parent.parent / "contracts/schemas/app.json").read_text())


class Login401(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(401)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *a):
        pass


@pytest.fixture
def live_port():
    srv = HTTPServer(("127.0.0.1", 0), Login401)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def closed_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def make_client(tmp_path, apps_toml: str | None, state: dict | None = None):
    toml = tmp_path / "apps.toml"
    if apps_toml is not None:
        toml.write_text(apps_toml)
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    for name, rec in (state or {}).items():
        (state_dir / f"{name}.json").write_text(json.dumps(rec))
    settings = Settings(
        HOMELAB_APPS_TOML=str(toml),
        HOMELAB_STATE_DIR=str(state_dir),
        GITLAB_TOKEN="",
        _env_file=None,
    )
    return TestClient(create_app(settings))


def toml_for(live, dead):
    return f"""
[host]
domain = "lab.example"
tailnet_ip = "100.1.2.3"
gitlab_url = "http://gl"

[apps.alpha]
title = "Alpha"
description = "First"
gitlab = "grp/alpha"
port = {live}
public_url = "https://alpha.example.org"

[apps.beta]
title = "Beta"
description = "Second"
gitlab = "grp/beta"
port = {dead}
"""


def test_lists_apps_with_state_and_history(tmp_path, live_port, closed_port):
    history = [
        {"at": f"2026-01-0{i}T00:00:00Z", "action": "deploy", "sha": f"s{i}", "result": "ok"}
        for i in range(1, 8)
    ]
    client = make_client(
        tmp_path,
        toml_for(live_port, closed_port),
        {"alpha": {"current": "s7", "previous": "s6", "history": history}},
    )
    r = client.get("/api/apps")
    assert r.status_code == 200
    apps = {a["name"]: a for a in r.json()}
    assert set(apps) == {"alpha", "beta"}
    for a in apps.values():
        jsonschema.validate(a, SCHEMA)
    alpha = apps["alpha"]
    assert alpha["title"] == "Alpha"
    assert alpha["url"] == "https://alpha.lab.example"
    assert alpha["public_url"] == "https://alpha.example.org"
    assert alpha["deployed"] == {"sha": "s7", "previous": "s6", "at": "2026-01-07T00:00:00Z"}
    assert alpha["history"] == history[-5:]
    beta = apps["beta"]
    assert beta["deployed"] == {"sha": None, "previous": None, "at": None}
    assert beta["history"] == []
    assert beta["public_url"] is None
    assert beta["main"]["behind"] is None


def test_health_up_on_401_and_down_when_closed(tmp_path, live_port, closed_port):
    client = make_client(tmp_path, toml_for(live_port, closed_port))
    apps = {a["name"]: a for a in client.get("/api/apps").json()}
    assert apps["alpha"]["health"] == "up"
    assert apps["beta"]["health"] == "down"


def test_main_behind_from_sim_gitlab(tmp_path, live_port, closed_port):
    client = make_client(
        tmp_path,
        toml_for(live_port, closed_port),
        {"alpha": {"current": "abc", "previous": None, "history": []}},
    )
    apps = {a["name"]: a for a in client.get("/api/apps").json()}
    assert apps["alpha"]["main"]["behind"] == 2
    assert apps["alpha"]["main"]["pipeline_status"] == "success"
    assert apps["alpha"]["main"]["pipeline_id"] == 1


def test_missing_apps_toml_is_empty_list(tmp_path):
    client = make_client(tmp_path, None)
    r = client.get("/api/apps")
    assert r.status_code == 200
    assert r.json() == []


# ---- FE-10: app catalogue merge ----

from backend.services import homelab  # noqa: E402

REAL_CATALOG = Path(__file__).parent.parent / "data/app_catalog.toml"
IMG_DIR = Path(__file__).parent.parent / "frontend/static/img/apps"


def catalog_client(tmp_path, catalog: str | None, apps_toml: str | None = None):
    c = tmp_path / "cat.toml"
    if catalog is not None:
        c.write_text(catalog)
    toml = tmp_path / "apps.toml"
    toml.write_text(apps_toml or toml_for(1, 1))
    (tmp_path / "state").mkdir()
    settings = Settings(
        HOMELAB_APPS_TOML=str(toml), HOMELAB_STATE_DIR=str(tmp_path / "state"),
        GITLAB_TOKEN="", APP_CATALOG=str(c), _env_file=None,
    )
    return TestClient(create_app(settings))


def test_catalogue_merged_with_unknown_keys_ignored(tmp_path):
    client = catalog_client(tmp_path, """
[apps.alpha]
synopsis = "Alpha syn."
features = ["a", "b", "c", "d", "e", "f", "g", 5]
tags = ["x"]
image = "alpha.svg"
docs_url = "https://docs.example"
surprise = "ignored"

[apps.ghost]
synopsis = "Not in apps.toml"
""")
    apps = {a["name"]: a for a in client.get("/api/apps").json()}
    assert set(apps) == {"alpha", "beta"}
    a = apps["alpha"]
    jsonschema.validate(a, SCHEMA)
    assert a["synopsis"] == "Alpha syn."
    assert a["features"] == list("abcdef")
    assert a["tags"] == ["x"]
    assert a["image_url"] == "/static/img/apps/alpha.svg"
    assert a["docs_url"] == "https://docs.example"
    assert "surprise" not in a


def test_missing_entry_degrades_gracefully(tmp_path):
    client = catalog_client(tmp_path, '[apps.alpha]\nsynopsis = "S"\n')
    beta = {a["name"]: a for a in client.get("/api/apps").json()}["beta"]
    jsonschema.validate(beta, SCHEMA)
    assert beta["synopsis"] == "Second"
    assert beta["features"] == [] and beta["tags"] == []
    assert beta["image_url"] is None and beta["docs_url"] is None


@pytest.mark.parametrize("body", [None, "not [valid toml", "apps = 3"])
def test_missing_or_broken_catalogue_file(tmp_path, body):
    client = catalog_client(tmp_path, body)
    apps = client.get("/api/apps").json()
    assert len(apps) == 2
    for a in apps:
        jsonschema.validate(a, SCHEMA)
        assert a["synopsis"] == a["description"] and a["image_url"] is None


def test_real_catalogue_entries_are_complete_and_valid():
    import tomllib
    cat = tomllib.loads(REAL_CATALOG.read_text())["apps"]
    assert {"atlas", "cradle"} <= set(cat)
    for name, e in cat.items():
        assert e["synopsis"].strip()
        assert 3 <= len(e["features"]) <= 6
        assert (IMG_DIR / e["image"]).is_file()
        assert homelab.catalog_view(e, "d")["image_url"].startswith("/static/img/apps/")


def test_every_inventory_app_has_a_catalogue_entry():
    import os
    import tomllib
    inv = Path(os.path.expanduser("~/src/homelab/apps.toml"))
    if not inv.is_file():
        pytest.skip("homelab inventory not present")
    names = set(tomllib.loads(inv.read_text()).get("apps", {}))
    cat = tomllib.loads(REAL_CATALOG.read_text())["apps"]
    assert names <= set(cat), f"missing catalogue entries: {names - set(cat)}"


def test_image_served_statically(tmp_path):
    client = catalog_client(tmp_path, "")
    with client:  # the static mount is made at startup
        r = client.get("/static/img/apps/atlas.svg")
    assert r.status_code == 200 and b"<svg" in r.content
