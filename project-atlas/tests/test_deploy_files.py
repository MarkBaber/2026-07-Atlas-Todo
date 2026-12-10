"""Static checks of the homelab packaging files (no Docker, no network)."""

from pathlib import Path

import yaml

PROJECT = Path(__file__).resolve().parents[1]
REPO = PROJECT.parent


def _compose() -> dict:
    return yaml.safe_load((PROJECT / "deploy" / "compose.yaml").read_text())


def _service() -> dict:
    return _compose()["services"]["atlas"]


def test_compose_identity():
    c = _compose()
    assert c["name"] == "atlas"
    svc = c["services"]["atlas"]
    assert svc["image"] == "atlas:local"
    assert svc["restart"] == "unless-stopped"


def test_compose_host_networking():
    assert _service()["network_mode"] == "host"


def test_compose_homelab_mount_read_only():
    assert "/srv/homelab:/srv/homelab:ro" in _service()["volumes"]


def test_compose_hardening():
    svc = _service()
    assert svc["read_only"] is True
    assert "/tmp" in svc["tmpfs"]
    assert svc["cap_drop"] == ["ALL"]
    assert "no-new-privileges:true" in svc["security_opt"]
    assert svc["mem_limit"] == "256m"


def test_compose_environment_has_no_secret_values():
    env = _service()["environment"]
    assert env["HOMELAB_APPS_TOML"] == "/srv/homelab/current/apps.toml"
    assert env["GITLAB_TOKEN"] == "${GITLAB_TOKEN:-}"


def test_dockerfile_binds_loopback_8100():
    text = (PROJECT / "Dockerfile").read_text()
    assert '"--host", "127.0.0.1"' in text
    assert '"--port", "8100"' in text
    assert "backend.main:create_app" in text


def test_dockerfile_healthcheck_and_non_root_user():
    lines = (PROJECT / "Dockerfile").read_text().splitlines()
    assert any(line.startswith("HEALTHCHECK") for line in lines)
    assert "http://127.0.0.1:8100/api/apps" in "\n".join(lines)
    users = [line.split()[1] for line in lines if line.startswith("USER ")]
    assert users and users[-1] not in ("root", "0")


def test_gitlab_ci_includes_homelab_deploy():
    ci = yaml.safe_load((REPO / ".gitlab-ci.yml").read_text())
    includes = ci["include"]
    assert {"project": "catana/homelab", "file": "ci/deploy.gitlab-ci.yml"} in includes


def test_dockerignore_excludes_secrets():
    lines = (PROJECT / ".dockerignore").read_text().splitlines()
    assert ".env" in lines
