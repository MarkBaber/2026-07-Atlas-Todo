// Settings page (#/settings): prefs form and ledger correction form.
// Prefs: GET/PATCH /api/prefs. Correction: POST /api/tokens/ledger/correction (appends an audited row).
// Errors are problem+json (ApiError.problem). Server data is written with textContent/value only.
// No commit, no browser storage. Placeholder styling.
'use strict';

(function () {
  const $ = (id) => document.getElementById(id);
  const form = $('prefs-form');
  const corrForm = $('correction-form');
  const errorBox = $('settings-error');
  if (!form || !corrForm || !errorBox || !window.Atlas) return;

  const NOTIFY_KEYS = ['streak_at_risk', 'reset', 'run_finished', 'badge'];
  const roots = $('pref-scan-roots');
  const budget = $('pref-token-budget');
  const gamification = $('pref-gamification');
  const status = $('prefs-status');
  const corrStatus = $('correction-status');
  const delta = $('correction-delta');
  const reason = $('correction-reason');
  let loaded = false;

  /** Human text for a problem+json error: title, detail, and per-field errors when present. */
  function describeError(err) {
    const problem = err && err.problem;
    if (!problem || typeof problem !== 'object') return (err && err.message) || 'Request failed';
    const parts = [problem.title || (err && err.message) || 'Request failed'];
    if (problem.detail) parts.push(String(problem.detail));
    if (Array.isArray(problem.errors)) {
      for (const e of problem.errors) {
        parts.push(typeof e === 'string' ? e : [e.field || e.loc, e.message || e.msg].filter(Boolean).join(': '));
      }
    }
    return parts.join(' - ');
  }

  function showError(err) {
    errorBox.textContent = describeError(err);
    errorBox.hidden = false;
  }

  function clearError() {
    errorBox.textContent = '';
    errorBox.hidden = true;
  }

  /** @param {any} prefs contracts/schemas/prefs.json */
  function fill(prefs) {
    roots.value = (prefs.scan_roots || []).join('\n');
    budget.value = String(prefs.token_budget);
    gamification.checked = prefs.gamification_enabled === true;
    const notifications = prefs.notifications || {};
    for (const key of NOTIFY_KEYS) $('pref-notify-' + key).checked = notifications[key] !== false;
  }

  /** @returns {object} PrefsUpdate body */
  function collect() {
    const notifications = {};
    for (const key of NOTIFY_KEYS) notifications[key] = $('pref-notify-' + key).checked;
    return {
      scan_roots: roots.value.split('\n').map((l) => l.trim()).filter((l) => l !== ''),
      token_budget: Number(budget.value),
      gamification_enabled: gamification.checked,
      notifications,
    };
  }

  async function load() {
    try {
      fill(await window.Atlas.api.getPrefs());
      loaded = true;
      clearError();
    } catch (err) {
      showError(err);
    }
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    status.textContent = '';
    clearError();
    const body = collect();
    if (!Number.isInteger(body.token_budget) || body.token_budget < 1) {
      showError(new Error('Token budget must be a whole number of at least 1'));
      return;
    }
    try {
      fill(await window.Atlas.api.updatePrefs(body));
      status.textContent = 'Saved';
      void window.Atlas.refreshAll();
    } catch (err) {
      showError(err);
    }
  });

  corrForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    corrStatus.textContent = '';
    clearError();
    const value = Number(delta.value);
    const why = reason.value.trim();
    if (!Number.isInteger(value) || value === 0) {
      showError(new Error('Delta must be a non-zero whole number'));
      return;
    }
    if (why === '' || why.length > 80) {
      showError(new Error('Reason is required (1-80 characters)'));
      return;
    }
    try {
      const row = await window.Atlas.api.createTokenCorrection({ delta: value, reason: why });
      corrStatus.textContent = `Correction recorded (row ${row.id})`;
      delta.value = '';
      reason.value = '';
      void window.Atlas.refreshAll();
    } catch (err) {
      showError(err);
    }
  });

  function onRoute() {
    if (window.Atlas.route().name === 'settings' && !loaded) void load();
  }
  window.addEventListener('hashchange', onRoute);
  onRoute();
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', onRoute);
})();
