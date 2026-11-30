import pytest

from backend.core.config import Settings

KEYS = [
    "DATABASE_URL", "SIM_MODE", "ANTHROPIC_API_KEY", "CLAUDE_MODEL",
    "TOKEN_WINDOW_HOURS", "TOKEN_WINDOW_BUDGET", "TODO_SCAN_ROOTS", "HOST", "PORT",
]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for k in KEYS:
        monkeypatch.delenv(k, raising=False)


def test_defaults():
    s = Settings(_env_file=None)
    assert s.DATABASE_URL == "sqlite:///./atlas.db"
    assert s.SIM_MODE is True
    assert s.ANTHROPIC_API_KEY == ""
    assert s.CLAUDE_MODEL == "claude-sonnet-4-6"
    assert s.TOKEN_WINDOW_HOURS == 5
    assert s.TOKEN_WINDOW_BUDGET == 1_000_000
    assert s.TODO_SCAN_ROOTS == ""
    assert s.todo_scan_roots_list == []
    assert s.HOST == "127.0.0.1"
    assert s.PORT == 8000


def test_overrides(monkeypatch):
    monkeypatch.setenv("SIM_MODE", "0")
    monkeypatch.setenv("PORT", "9100")
    monkeypatch.setenv("TOKEN_WINDOW_HOURS", "8")
    monkeypatch.setenv("TODO_SCAN_ROOTS", "/a:/b")
    s = Settings(_env_file=None)
    assert s.SIM_MODE is False
    assert s.PORT == 9100
    assert s.TOKEN_WINDOW_HOURS == 8
    assert s.todo_scan_roots_list == ["/a", "/b"]
