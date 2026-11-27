"""Checks that ADR-001 keeps the sections required by task A-04."""
from pathlib import Path

ADR = Path(__file__).resolve().parents[1] / "docs" / "adr" / "001-one-way-sync.md"


def _text() -> str:
    return ADR.read_text(encoding="utf-8")


def test_adr_exists_and_titled() -> None:
    assert _text().startswith("# ADR-001: One-way TODO.md sync in v1")


def test_adr_has_required_sections() -> None:
    headings = {line[3:].strip() for line in _text().splitlines() if line.startswith("## ")}
    assert {"Context", "Decision", "Consequences", "v2 write-back conditions"} <= headings


def test_adr_states_atlas_never_writes_file() -> None:
    assert "never writes to a TODO.md file" in _text()
