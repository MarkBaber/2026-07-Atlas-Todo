"""Pin the task list and task modal (FE-04) to the API contract. No JS runtime is available, so these read text."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
APP = (FRONTEND / "static" / "js" / "app.js").read_text(encoding="utf-8")
TASKS = (FRONTEND / "static" / "js" / "tasks.js").read_text(encoding="utf-8")
CSS = (FRONTEND / "static" / "css" / "style.css").read_text(encoding="utf-8")
INDEX = (FRONTEND / "index.html").read_text(encoding="utf-8")
RESULT = json.loads((ROOT / "contracts" / "schemas" / "claude_run_result.json").read_text(encoding="utf-8"))


def test_index_has_project_view_modal_and_script_after_app():
    assert INDEX.index("static/js/app.js") < INDEX.index("static/js/tasks.js")
    for el in ("project-view", "task-list", "task-modal", "run-start", "run-cancel", "run-clarify",
               "run-question", "run-answer", "run-result", "run-error", "run-state"):
        assert f'id="{el}"' in INDEX
    assert 'role="alert"' in INDEX


def test_project_view_shown_only_on_project_route():
    assert 'body[data-route="project"] #project-view' in CSS


def test_api_wrappers_use_contract_operations():
    assert "call('createClaudeRun', { body })" in APP
    assert "call('answerClaudeRun', { params: { id }, body: { answer } })" in APP
    assert "call('cancelClaudeRun', { params: { id } })" in APP
    assert "createClaudeRun: ['POST', '/api/claude/runs']" in APP
    assert "answerClaudeRun: ['POST', '/api/claude/runs/{id}/input']" in APP


def test_run_submit_body_and_complete_action():
    assert "createClaudeRun({ task_id: openTaskId, mode: 'plan' })" in TASKS
    assert "accepted.run_id" in TASKS
    assert "window.Atlas.completeTask(task.id)" in TASKS


def test_clarify_loop_uses_contract_fields():
    assert "awaiting_input" in TASKS
    assert "clarifications" in RESULT["properties"]
    assert "result.clarifications" in TASKS
    assert "first.question" in TASKS and "first.options" in TASKS
    assert "answerClaudeRun(runId, text)" in TASKS
    assert "'done', 'failed'" in TASKS


def test_error_messages_for_429_and_409():
    assert "status === 429" in TASKS and "reset_eta" in TASKS
    assert "status === 409" in TASKS and "queue" in TASKS.lower()


def test_tasks_safe_and_store_free():
    assert "innerHTML" not in TASKS
    assert "fetch(" not in TASKS
    assert "commit(" not in TASKS
    assert "localStorage" not in TASKS and "sessionStorage" not in TASKS
    assert "preventDefault()" in TASKS
    assert "textContent" in TASKS
