"""Pin static/js/app.js to contracts/openapi.yaml and contracts/sse-events.md.

No JS runtime is available to the project gate, so these checks read app.js as text.
"""
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
APP = (ROOT / "frontend" / "static" / "js" / "app.js").read_text(encoding="utf-8")
SPEC = yaml.safe_load((ROOT / "contracts" / "openapi.yaml").read_text(encoding="utf-8"))
SSE_DOC = (ROOT / "contracts" / "sse-events.md").read_text(encoding="utf-8")
ARCH = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")

HTTP_METHODS = {"get", "post", "patch", "put", "delete"}


def _spec_operations() -> dict[str, tuple[str, str]]:
    """Map operationId -> (METHOD, path) from the OpenAPI document."""
    ops = {}
    for path, item in SPEC["paths"].items():
        for method, op in item.items():
            if method in HTTP_METHODS:
                ops[op["operationId"]] = (method.upper(), path)
    return ops


def _app_operations() -> dict[str, tuple[str, str]]:
    block = APP.split("const OPERATIONS = Object.freeze({")[1].split("});")[0]
    found = re.findall(r"(\w+): \['(GET|POST|PATCH|PUT|DELETE)', '([^']+)'\]", block)
    return {name: (method, path) for name, method, path in found}


def _sse_names_from_app() -> set[str]:
    block = APP.split("const SSE_EVENTS = Object.freeze([")[1].split("]);")[0]
    return set(re.findall(r"'([a-z_]+)'", block))


def _sse_names_from_contract() -> set[str]:
    return set(re.findall(r"^### `([a-z_]+)`$", SSE_DOC, flags=re.M))


def _mutation_region() -> str:
    return APP.split("// MUTATIONS START")[1].split("// MUTATIONS END")[0]


def test_operation_table_matches_openapi():
    assert _app_operations() == _spec_operations()


def test_sse_subscriptions_match_catalogue():
    assert _sse_names_from_app() == _sse_names_from_contract()


def test_every_sse_event_has_a_reducer_case():
    for name in _sse_names_from_contract():
        assert f"case '{name}':" in APP, f"no reducer case for {name}"


def test_single_fetch_call_site_is_the_typed_client():
    assert len(re.findall(r"\bfetch\(", APP)) == 1
    client = APP.split("async function call(")[1].split("\n}\n")[0]
    assert "fetch(API_BASE + path" in client


def test_store_commits_only_inside_mutation_region():
    # Exactly one `commit(` is the method definition in createStore; every other call
    # must sit between the MUTATIONS markers (API responses and SSE reducers only).
    total = len(re.findall(r"\bcommit\(", APP))
    inside = len(re.findall(r"\bcommit\(", _mutation_region()))
    assert total == inside + 1


def test_router_never_writes_the_store():
    router = APP.split("// ROUTER START")[1].split("// ROUTER END")[0]
    assert "commit(" not in router


def test_no_browser_storage_for_state():
    assert "localStorage" not in APP
    assert "sessionStorage" not in APP


def test_eventsource_only_in_sse_subscriber():
    assert len(re.findall(r"new EventSource\(", APP)) == 1
    assert "/api/events/stream" in APP


def test_polling_fallback_interval_is_ten_seconds():
    assert "POLL_MS = 10000" in APP
    assert "10 s" in ARCH or "10 s" in SSE_DOC


def _connect_events() -> str:
    return APP.split("function connectEvents() {")[1].split("\n}\n")[0]


def test_sse_error_engages_polling_fallback():
    # EventSource error -> mark the stream as errored and start the 10 s poll.
    onerror = _connect_events().split("source.onerror = () => {")[1].split("};")[0]
    assert "errored = true" in onerror
    assert "startPolling()" in onerror


def test_sse_recovery_stops_polling_and_refetches_once():
    # Stream opens again -> stop polling; refetch REST state only if an error preceded it.
    onopen = _connect_events().split("source.onopen = () => {")[1].split("};")[0]
    assert "stopPolling()" in onopen
    assert "if (errored)" in onopen
    assert "errored = false" in onopen
    assert "refreshAll()" in onopen


def test_polling_timer_runs_refresh_every_poll_ms_and_is_idempotent():
    body = _connect_events()
    # Only one interval exists at a time, and it is cleared when the stream recovers.
    assert "setInterval(() => void refreshAll(), POLL_MS)" in body
    assert "if (pollTimer === null)" in body
    assert "clearInterval(pollTimer)" in body


def test_routes_match_architecture_pages():
    assert "#/" in ARCH and "#/p/{slug}" in ARCH
    for path in ("'/settings'", "'/achievements'", "'/p/'"):
        assert path in APP, f"router lacks {path}"


VIEW = (ROOT / "frontend" / "static" / "js" / "achievements.js").read_text(encoding="utf-8")
INDEX = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")


def test_badge_unlocked_commits_toast_payload_in_mutation_region():
    # SSE badge_unlocked -> store.badgeToast (commit stays inside the mutation region).
    assert "badgeToast: null" in APP
    reducer = _mutation_region().split("case 'badge_unlocked':")[1].split("case 'todo_synced':")[0]
    assert "store.commit({ badgeToast: payload })" in reducer
    assert "loadAchievements()" in reducer


def test_achievements_view_is_read_only_and_renders_from_store():
    # Grid comes from store.achievements (filled by GET /api/gamification/achievements).
    assert "store.subscribe" in VIEW and "achievements" in VIEW and "badgeToast" in VIEW
    assert "fetch(" not in VIEW
    assert "commit(" not in VIEW
    assert "localStorage" not in VIEW and "sessionStorage" not in VIEW
    # Badge keys and dates are untrusted text: never parse them as HTML.
    assert "innerHTML" not in VIEW


def test_index_loads_app_before_achievements_view_and_has_roots():
    assert INDEX.index("static/js/app.js") < INDEX.index("static/js/achievements.js")
    assert 'id="achievement-grid"' in INDEX
    assert 'id="badge-toast"' in INDEX


def test_manual_smoke_checklist_is_committed():
    # FE-01 acceptance: the manual smoke checklist ships with the change, not only in a chat message.
    checklist = (ROOT / "frontend" / "SMOKE-FE-01.md").read_text(encoding="utf-8")
    assert checklist.count("- [ ]") >= 10
    for needle in ("/api/events/stream", "10 seconds", "#/p/some-slug", "POST /api/tasks/{id}/complete"):
        assert needle in checklist, f"checklist lacks {needle}"
