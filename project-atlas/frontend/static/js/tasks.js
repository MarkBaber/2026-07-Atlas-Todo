// Project task list (#/p/{slug}) and task modal with "Run with Claude" (FE-04).
// Tasks: GET /api/tasks?project=, POST /api/tasks/{id}/complete. Runs: POST /api/claude/runs (202 run_id),
// GET /api/claude/runs/{id}, POST .../input (clarification answer), POST .../cancel.
// 429 problem+json carries reset_eta; 409 means queue full. Cancelled runs end as failed with error "cancelled".
// Server data is written with textContent only. No raw-HTML sinks, no browser storage, no store writes here.
'use strict';

(function () {
  const $ = (id) => document.getElementById(id);
  const list = $('task-list');
  const title = $('project-title');
  const empty = $('task-empty');
  const pageError = $('project-error');
  const modal = $('task-modal');
  if (!list || !title || !modal || !window.Atlas) return;

  const modalTitle = $('task-modal-title');
  const modalMeta = $('task-modal-meta');
  const runError = $('run-error');
  const runState = $('run-state');
  const clarify = $('run-clarify');
  const question = $('run-question');
  const options = $('run-options');
  const answer = $('run-answer');
  const result = $('run-result');
  const summary = $('run-summary');
  const details = $('run-details');
  const startBtn = $('run-start');
  const cancelBtn = $('run-cancel');
  const POLL_MS = 2000;
  const TERMINAL = ['done', 'failed'];

  let openTaskId = null;
  let runId = null;
  let pollTimer = null;

  function describeError(err) {
    const status = err && err.status;
    const problem = err && err.problem;
    if (status === 429) {
      const eta = problem && problem.reset_eta;
      return 'Token budget exhausted' + (eta ? '; resets at ' + eta : '') + '.';
    }
    if (status === 409) return 'Run queue is full or the run cannot accept this action (409). Try again shortly.';
    if (problem && typeof problem === 'object') {
      return [problem.title, problem.detail].filter(Boolean).join(' - ') || (err.message || 'Request failed');
    }
    return (err && err.message) || 'Request failed';
  }

  function showPageError(err) {
    pageError.textContent = describeError(err);
    pageError.hidden = false;
  }

  function showRunError(err) {
    runError.textContent = describeError(err);
    runError.hidden = false;
  }

  function currentProject(state) {
    const route = window.Atlas.route();
    if (route.name !== 'project' || !Array.isArray(state.projects)) return null;
    return state.projects.find((p) => p.slug === route.slug) || null;
  }

  async function complete(task, button) {
    button.disabled = true;
    pageError.hidden = true;
    try {
      await window.Atlas.completeTask(task.id);
    } catch (err) {
      showPageError(err);
      button.disabled = false;
    }
  }

  function renderRow(task) {
    const li = document.createElement('li');
    li.dataset.status = task.status;
    const name = document.createElement('button');
    name.type = 'button';
    name.className = 'task-title';
    name.textContent = task.title;
    name.addEventListener('click', () => openModal(task));
    const meta = document.createElement('span');
    meta.className = 'task-meta';
    meta.textContent = `${task.status} / ${task.priority}`;
    li.append(name, meta);
    if (task.status !== 'done' && task.status !== 'archived') {
      const done = document.createElement('button');
      done.type = 'button';
      done.className = 'task-complete';
      done.textContent = 'Complete';
      done.addEventListener('click', () => void complete(task, done));
      li.append(done);
    }
    return li;
  }

  function renderList(state) {
    const project = currentProject(state);
    list.replaceChildren();
    if (!project) {
      title.textContent = 'Project';
      empty.hidden = true;
      return;
    }
    title.textContent = project.name;
    const tasks = state.tasks[project.id];
    empty.hidden = !(Array.isArray(tasks) && tasks.length === 0);
    if (!Array.isArray(tasks)) return;
    for (const task of tasks) list.append(renderRow(task));
  }

  function findTask(state, id) {
    for (const tasks of Object.values(state.tasks)) {
      const hit = tasks.find((t) => t.id === id);
      if (hit) return hit;
    }
    return null;
  }

  /** Question UI: first clarification from the run result, plus option buttons that fill the answer. */
  function renderClarification(run) {
    const items = (run.result && run.result.clarifications) || [];
    const first = items[0];
    question.textContent = first ? first.question : 'Claude needs more information.';
    options.replaceChildren();
    for (const opt of (first && first.options) || []) {
      const li = document.createElement('li');
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = opt;
      b.addEventListener('click', () => {
        answer.value = opt;
      });
      li.append(b);
      options.append(li);
    }
  }

  function renderRun(run) {
    runState.textContent = 'Run ' + run.id + ': ' + run.status;
    const awaiting = run.status === 'awaiting_input';
    const finished = TERMINAL.includes(run.status);
    const wasHidden = clarify.hidden;
    clarify.hidden = !awaiting;
    if (awaiting && wasHidden) {
      renderClarification(run);
      answer.value = '';
    }
    cancelBtn.hidden = finished;
    startBtn.disabled = !finished;
    result.hidden = !finished;
    if (finished) {
      const r = run.result || {};
      if (run.status === 'failed') {
        summary.textContent = 'Failed: ' + (run.error || (r.error && r.error.message) || r.summary || 'unknown error');
      } else {
        summary.textContent = r.summary || 'Done';
      }
      details.textContent = JSON.stringify(r, null, 2);
    }
  }

  function stopPolling() {
    if (pollTimer !== null) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  async function refreshRun() {
    if (runId === null) return;
    try {
      const run = await window.Atlas.loadRun(runId);
      renderRun(run);
      if (TERMINAL.includes(run.status) || run.status === 'awaiting_input') stopPolling();
    } catch (err) {
      showRunError(err);
      stopPolling();
    }
  }

  function startPolling() {
    stopPolling();
    pollTimer = setInterval(() => void refreshRun(), POLL_MS);
  }

  function resetRunUi() {
    runId = null;
    stopPolling();
    runError.hidden = true;
    runState.textContent = '';
    clarify.hidden = true;
    result.hidden = true;
    cancelBtn.hidden = true;
    startBtn.disabled = false;
  }

  function openModal(task) {
    openTaskId = task.id;
    modalTitle.textContent = task.title;
    modalMeta.textContent = `${task.status} / ${task.priority}`;
    resetRunUi();
    modal.hidden = false;
  }

  function closeModal() {
    openTaskId = null;
    resetRunUi();
    modal.hidden = true;
  }

  startBtn.addEventListener('click', async () => {
    if (openTaskId === null) return;
    runError.hidden = true;
    startBtn.disabled = true;
    try {
      const accepted = await window.Atlas.api.createClaudeRun({ task_id: openTaskId, mode: 'plan' });
      runId = accepted.run_id;
      runState.textContent = 'Run ' + runId + ': queued';
      cancelBtn.hidden = false;
      await refreshRun();
      if (runId !== null && pollTimer === null) {
        const run = window.Atlas.store.get().runs[runId];
        if (run && !TERMINAL.includes(run.status) && run.status !== 'awaiting_input') startPolling();
      }
    } catch (err) {
      showRunError(err);
      startBtn.disabled = false;
    }
  });

  clarify.addEventListener('submit', async (event) => {
    event.preventDefault();
    const text = answer.value.trim();
    if (runId === null || text === '') return;
    runError.hidden = true;
    try {
      const run = await window.Atlas.api.answerClaudeRun(runId, text);
      clarify.hidden = true;
      if (run && run.status) renderRun(run);
      await refreshRun();
      if (!TERMINAL.includes((window.Atlas.store.get().runs[runId] || {}).status)) startPolling();
    } catch (err) {
      showRunError(err);
    }
  });

  cancelBtn.addEventListener('click', async () => {
    if (runId === null) return;
    runError.hidden = true;
    try {
      await window.Atlas.api.cancelClaudeRun(runId);
      await refreshRun();
    } catch (err) {
      showRunError(err);
    }
  });

  $('task-modal-close').addEventListener('click', closeModal);

  // SSE run_status/run_completed land in the store; refresh the open run from the API when its status changes.
  let lastStatus = null;
  window.Atlas.store.subscribe((state) => {
    renderList(state);
    const rec = runId === null ? null : state.runs[runId];
    if (rec && rec.status !== lastStatus) {
      lastStatus = rec.status;
      if (pollTimer === null) void refreshRun();
    }
  });

  // Tasks for every project are loaded by refreshAll at boot; the route only changes which project is drawn.
  window.addEventListener('hashchange', () => renderList(window.Atlas.store.get()));
  renderList(window.Atlas.store.get());
})();
