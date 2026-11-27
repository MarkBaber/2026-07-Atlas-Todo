"""Pin contracts/sse-events.md against docs/architecture.md."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CATALOGUE = (ROOT / "contracts" / "sse-events.md").read_text(encoding="utf-8")
ARCHITECTURE = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")

EXPECTED_EVENTS = {
    "run_status",
    "run_completed",
    "token_debit",
    "token_window_reset",
    "badge_unlocked",
    "todo_synced",
    "streak_at_risk",
}


def _sections() -> dict[str, str]:
    """Map event name -> section body for each `### `name`` heading."""
    parts = re.split(r"^### `([a-z_]+)`\n", CATALOGUE, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def _fields(body: str) -> dict[str, str]:
    """Map payload field name -> type from the section's field table."""
    return dict(re.findall(r"^\| `([a-z_]+)` \| ([^|]+?) \|", body, flags=re.M))


def test_every_event_documented_exactly_once():
    headings = re.findall(r"^### `([a-z_]+)`$", CATALOGUE, flags=re.M)
    assert sorted(headings) == sorted(EXPECTED_EVENTS)


def test_index_lists_every_event():
    index = CATALOGUE.split("## 2. Event index")[1].split("## 3. Events")[0]
    indexed = set(re.findall(r"^\| `([a-z_]+)` \|", index, flags=re.M))
    assert indexed == EXPECTED_EVENTS


def test_every_event_has_payload_schema_with_ts():
    for name, body in _sections().items():
        fields = _fields(body)
        assert fields, f"{name}: no payload fields"
        assert fields.get("ts") == "datetime", f"{name}: missing ts"


def test_architecture_named_events_are_documented():
    # Event names architecture.md uses for SSE messages and event-log types.
    for name in ("run_completed", "badge_unlocked", "todo_synced"):
        assert name in ARCHITECTURE
        assert name in _sections()


def test_run_statuses_match_architecture():
    sections = _sections()
    lifecycle = re.search(r"status\{([a-z_,]+)\},\s+prompt_context", ARCHITECTURE)
    assert lifecycle
    statuses = set(lifecycle.group(1).split(","))
    documented = set(re.findall(r"`([a-z_]+)`", sections["run_status"].split("| `status` |")[1].split("\n")[0]))
    documented |= set(re.findall(r"`([a-z_]+)`", sections["run_completed"].split("| `status` |")[1].split("\n")[0]))
    assert documented == statuses


def test_badge_keys_match_architecture():
    gamification = ARCHITECTURE.split("## 9. Gamification System")[1].split("## 10.")[0]
    badges = gamification.split("**Badges")[1].split("- **Unlock path")[0]
    arch_keys = set(re.findall(r"\b([a-z_]+)\((?:\d|project|first|10)", badges))
    row = next(l for l in _sections()["badge_unlocked"].splitlines() if l.startswith("| `key`"))
    assert set(re.findall(r"`([a-z_]+)`", row)) - {"key"} == arch_keys


def test_error_categories_match_architecture():
    arch = re.search(r"\{(rate_limit, overloaded, auth, bad_request, timeout)\}", ARCHITECTURE)
    assert arch
    row = next(l for l in _sections()["run_completed"].splitlines() if l.startswith("| `error_category`"))
    documented = set(re.findall(r"`([a-z_]+)`", row.split("failed`:")[1]))
    assert documented == set(arch.group(1).split(", "))
