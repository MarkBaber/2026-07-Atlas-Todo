"""Pin the dashboard project cards (FE-03) to the API contract and the store rules.

No JS runtime is available to the project gate, so these checks read the frontend as text.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
APP = (FRONTEND / "static" / "js" / "app.js").read_text(encoding="utf-8")
DASH = (FRONTEND / "static" / "js" / "dashboard.js").read_text(encoding="utf-8")
CSS = (FRONTEND / "static" / "css" / "style.css").read_text(encoding="utf-8")
INDEX = (FRONTEND / "index.html").read_text(encoding="utf-8")
PROJECT_SCHEMA = json.loads((ROOT / "contracts" / "schemas" / "project.json").read_text(encoding="utf-8"))


def test_index_has_dashboard_roots_and_loads_script_after_app():
    assert 'id="dashboard-view"' in INDEX
    assert 'id="project-grid"' in INDEX
    assert 'id="project-empty"' in INDEX
    assert INDEX.index("static/js/app.js") < INDEX.index("static/js/dashboard.js")


def test_dashboard_is_shown_only_on_dashboard_route():
    assert "#dashboard-view" in CSS
    assert 'body[data-route="dashboard"] #dashboard-view' in CSS


def test_dashboard_is_read_only_and_renders_from_store():
    assert "store.subscribe" in DASH
    assert "projects" in DASH and "gamification" in DASH and "tasks" in DASH
    assert "fetch(" not in DASH
    assert "commit(" not in DASH
    assert "localStorage" not in DASH and "sessionStorage" not in DASH
    # Project names and slugs are untrusted text: never parse them as HTML.
    assert "innerHTML" not in DASH


def test_dashboard_renders_streak_from_gamification_state():
    assert "current_streak" in DASH


def test_dashboard_progress_honours_override_and_excludes_archived():
    # Same rule as backend/core/progress.py: override wins; archived tasks are not counted.
    assert "progress_override" in DASH
    assert "'archived'" in DASH
    assert "'done'" in DASH


def test_dashboard_has_empty_state_and_loading_guard():
    # Empty only once projects are loaded and the list is empty; null means still loading.
    assert "Array.isArray(projects)" in DASH
    assert "projects.length === 0" in DASH
    assert "empty.hidden" in DASH


def test_project_cards_link_to_project_detail_route():
    assert "'#/p/'" in DASH
    assert "encodeURIComponent(project.slug)" in DASH


def test_project_tags_are_deferred_until_contract_carries_them():
    # contracts/schemas/project.json has additionalProperties: false and no tags.
    # Tag chips stay unrendered until the contract adds them; then update this test.
    assert "tags" not in PROJECT_SCHEMA["properties"]
    assert "project.tags" not in DASH


def test_refresh_loads_tasks_for_every_project():
    # Progress is derived from per-project tasks, so refresh must fetch them.
    assert "function loadProjectTasks()" in APP
    refresh = APP.split("async function refreshAll() {")[1].split("\n}\n")[0]
    assert "loadProjectTasks()" in refresh
    body = APP.split("async function loadProjectTasks() {")[1].split("\n}\n")[0]
    assert "loadTasks(p.id)" in body


def test_project_text_is_set_via_textcontent():
    assert "title.textContent = project.name" in DASH


def test_progress_ring_is_clamped_and_hidden_while_loading():
    assert "Math.min(100, Math.max(0, percent))" in DASH
    assert "if (percent !== null) li.append(progressRing(percent))" in DASH


def test_streak_shows_placeholder_until_gamification_loaded():
    assert "state.gamification ? state.gamification.current_streak : null" in DASH
    assert "Streak: …" in DASH


def test_index_keeps_all_scripts_after_merge():
    for name in ("app.js", "token_widget.js", "dashboard.js", "achievements.js"):
        assert f"static/js/{name}" in INDEX
