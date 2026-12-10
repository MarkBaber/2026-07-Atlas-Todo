"""Pin the token widget (FE-05) to docs/architecture.md section 4.6 and TokenStatus.

No JS runtime is available to the project gate, so these checks read the files as text.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WIDGET = (ROOT / "frontend" / "static" / "js" / "token_widget.js").read_text(encoding="utf-8")
INDEX = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
ARCH = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")


def test_index_loads_token_widget_after_app():
    assert INDEX.index("static/js/app.js") < INDEX.index("static/js/token_widget.js")


def test_widget_markup_has_root_meter_countdown_and_run_button():
    start = INDEX.index('data-token-widget')
    block = INDEX[start:INDEX.index("</section>", start)]
    for hook in ("data-token-meter", "data-token-countdown", "data-token-usage", "data-token-state"):
        assert hook in block, f"widget markup lacks {hook}"
    assert "<button" in block and "data-run" in block


def test_estimated_label_is_always_visible():
    # Architecture risk table: the timer is an estimate, so the label must not be hidden.
    start = INDEX.index("data-token-estimated")
    tag = INDEX[INDEX.rindex("<", 0, start):INDEX.index(">", start)]
    assert "hidden" not in tag
    assert "estimated" in INDEX[start:INDEX.index("</", start)].lower()


def test_run_button_starts_disabled_inside_a_tooltip_gate():
    # Disabled buttons swallow hover, so the tooltip lives on the wrapper span.
    gate = INDEX[INDEX.index("data-run-gate"):]
    assert "disabled" in gate[:gate.index("</span>") + len("</span>")]
    assert "title=" in INDEX[INDEX.rindex("<", 0, INDEX.index("data-run-gate")):INDEX.index(">", INDEX.index("data-run-gate"))]


def test_widget_reads_store_only_and_never_fetches_or_commits():
    assert "store.subscribe" in WIDGET
    assert "fetch(" not in WIDGET
    assert "commit(" not in WIDGET
    assert "localStorage" not in WIDGET and "sessionStorage" not in WIDGET
    # Reset ETA and budget labels come from the API: never parse them as HTML.
    assert "innerHTML" not in WIDGET


def test_warn_and_block_thresholds_match_architecture():
    # Architecture 4.6: soft warning at 80 %, hard block at 100 %.
    assert "80 %" in ARCH or "80%" in ARCH
    assert "TOKEN_WARN_RATIO = 0.8" in WIDGET
    assert "remaining <= 0" in WIDGET
    assert "'block'" in WIDGET and "'warn'" in WIDGET


def test_run_button_disabled_exactly_when_blocked():
    assert "runButton.disabled = level === 'block'" in WIDGET or "runButton.disabled = blocked" in WIDGET
    assert "data-run" in INDEX


def test_countdown_tooltip_shows_reset_eta():
    assert "resets in" in WIDGET
    assert "runGate.title" in WIDGET


def test_countdown_ticks_and_refetches_once_after_reset():
    assert "setInterval(" in WIDGET
    assert "window.Atlas.refreshAll()" in WIDGET
