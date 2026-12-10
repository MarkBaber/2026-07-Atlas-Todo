from fastapi.testclient import TestClient

from backend.core.config import Settings
from backend.main import create_app


def make_client() -> TestClient:
    settings = Settings(SIM_MODE=True, ANTHROPIC_API_KEY="", _env_file=None)
    return TestClient(create_app(settings), raise_server_exceptions=False)


def test_boots_in_sim_mode_without_key():
    app = create_app(Settings(SIM_MODE=True, ANTHROPIC_API_KEY="", _env_file=None))
    assert app.state.settings.SIM_MODE is True


def test_not_found_is_problem_json():
    r = make_client().get("/api/nope")
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/problem+json")
    body = r.json()
    assert body["status"] == 404 and body["title"]


def test_sse_stream_route_serves_broker_frames():
    import asyncio

    from backend.services import notifications

    app = create_app(Settings(SIM_MODE=True, ANTHROPIC_API_KEY="", _env_file=None))
    route = next(r for r in app.routes if getattr(r, "path", "") == "/api/events/stream")

    async def go():
        resp = await route.endpoint()
        assert resp.media_type == "text/event-stream"
        it = resp.body_iterator
        assert await it.__anext__() == ": connected\n\n"
        notifications.BROKER.send("badge_unlocked", {"key": "first_blood"})
        frame = await asyncio.wait_for(it.__anext__(), 1)
        await it.aclose()
        return frame

    frame = asyncio.run(go())
    assert frame.startswith("event: badge_unlocked\ndata: ")
    assert not notifications.BROKER._subs


def test_each_router_is_mounted(monkeypatch):
    from backend.api import claude, gamification, projects, search, tasks, tokens

    modules = (projects, tasks, search, claude, tokens, gamification)
    for m in modules:
        # Routers are still stubs; give each a probe route so mounting is observable.
        monkeypatch.setattr(m, "router", m.router.__class__(prefix=m.router.prefix))
        m.router.add_api_route("/_probe", lambda: {"ok": True})
    client = TestClient(create_app(Settings(SIM_MODE=True, _env_file=None)))
    for m in modules:
        r = client.get(f"{m.router.prefix}/_probe")
        assert r.status_code == 200, m.router.prefix


def test_unhandled_error_is_problem_json():
    app = create_app(Settings(SIM_MODE=True, _env_file=None))

    @app.get("/api/_boom")
    def boom():
        raise RuntimeError("x")

    r = TestClient(app, raise_server_exceptions=False).get("/api/_boom")
    assert r.status_code == 500
    assert r.headers["content-type"].startswith("application/problem+json")


def test_validation_is_problem_json():
    app = create_app(Settings(SIM_MODE=True, _env_file=None))

    @app.get("/api/_probe")
    def probe(n: int):
        return n

    r = TestClient(app).get("/api/_probe?n=x")
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/problem+json")


def test_startup_creates_tables(tmp_path, monkeypatch):
    """A fresh database (empty production volume) must serve /api/projects, not 500."""
    from fastapi.testclient import TestClient

    from backend.core import database
    from backend.main import create_app

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'fresh.db'}")
    database.reset_engine()
    with TestClient(create_app()) as client:
        assert client.get("/api/projects").status_code == 200
    database.reset_engine()
