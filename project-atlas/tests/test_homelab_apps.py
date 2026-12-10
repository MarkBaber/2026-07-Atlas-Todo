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
