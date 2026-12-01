"""Structure check for ADR-002: every v2 candidate has a trigger condition and a design sketch."""
import re
from pathlib import Path

ADR_DIR = Path(__file__).resolve().parent.parent / "docs" / "adr"
ADR = ADR_DIR / "002-v2-candidates.md"
CANDIDATES = ["TODO.md write-back", "Subtasks", "GitHub Issues source", "Auth and multi-user"]


def _sections() -> dict[str, str]:
    parts = re.split(r"^### \d+\. (.+)$", ADR.read_text(), flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2]))


def _after(body: str, marker: str, stop: str | None) -> str:
    text = body.split(marker, 1)[1]
    return text.split(stop, 1)[0] if stop and stop in text else text


def test_adr_lists_all_candidates():
    assert list(_sections()) == CANDIDATES


def test_each_candidate_has_trigger_and_sketch():
    for name, body in _sections().items():
        assert "**Trigger condition.**" in body, name
        assert "**Design sketch.**" in body, name
        trigger = _after(body, "**Trigger condition.**", "**Design sketch.**")
        sketch = _after(body, "**Design sketch.**", None)
        assert len(trigger.split()) >= 10, name
        assert len(sketch.split()) >= 20, name


def test_related_adr_links_resolve():
    header = ADR.read_text().splitlines()[2]
    links = re.findall(r"\]\(([^)]+\.md)\)", header)
    assert links, "Related line should link the ADRs it depends on"
    for link in links:
        assert (ADR_DIR / link).is_file(), link
    assert "Accepted" in (ADR_DIR / "001-one-way-sync.md").read_text().splitlines()[2]


def test_write_back_sketch_covers_adr_001_conditions():
    sketch = _sections()["TODO.md write-back"]
    assert "supersede" in sketch
    for term in ("opt-in", "Stable identity", "unresolved `Conflict`", "content_hash",
                 "undo", "sim"):
        assert term.lower() in sketch.lower(), term
