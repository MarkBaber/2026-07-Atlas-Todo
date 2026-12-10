// Token widget: estimated rolling-window budget, reset countdown, warn and block states.
// Reads the store (window.Atlas.store) and never fetches or commits. Budget numbers are a
// local estimate (docs/architecture.md 4.6), so the widget always shows the "estimated" label.
'use strict';

const TOKEN_WARN_RATIO = 0.8; // soft warning at 80 % of budget
const TOKEN_TICK_MS = 1000; // countdown refresh

/**
 * @param {{window_usage: number, budget: number, remaining: number}} tokens TokenStatus
 * @returns {'ok'|'warn'|'block'}
 */
function tokenLevel(tokens) {
  if (tokens.remaining <= 0) return 'block';
  if (tokens.budget > 0 && tokens.window_usage >= TOKEN_WARN_RATIO * tokens.budget) return 'warn';
  return 'ok';
}

/**
 * @param {string|null} resetEta RFC 3339 reset time from TokenStatus
 * @param {number} nowMs current time in ms
 * @returns {string} e.g. "2h 05m" or "4m 09s"; empty when unknown
 */
function formatCountdown(resetEta, nowMs) {
  if (!resetEta) return '';
  const target = Date.parse(resetEta);
  if (Number.isNaN(target)) return '';
  const total = Math.max(0, Math.ceil((target - nowMs) / 1000));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const pad = (n) => String(n).padStart(2, '0');
  return h > 0 ? `${h}h ${pad(m)}m` : `${m}m ${pad(s)}s`;
}

const STATE_LABEL = Object.freeze({
  ok: 'Budget OK',
  warn: 'Budget at 80 % or more',
  block: 'Blocked until the window resets',
});

/** Mount the widget on the shell markup in index.html. */
function mountTokenWidget() {
  const root = document.querySelector('[data-token-widget]');
  if (!root || !window.Atlas) return;
  const stateEl = root.querySelector('[data-token-state]');
  const meter = root.querySelector('[data-token-meter]');
  const usageEl = root.querySelector('[data-token-usage]');
  const remainingEl = root.querySelector('[data-token-remaining]');
  const countdownEl = root.querySelector('[data-token-countdown]');
  const runGate = root.querySelector('[data-run-gate]');
  const runButton = root.querySelector('[data-run]');

  let lastTokens = window.Atlas.store.get().tokens;
  let refetchedFor = null; // reset_eta we already asked the API to refresh after

  const render = (tokens, nowMs) => {
    if (!tokens) {
      root.dataset.level = 'unknown';
      stateEl.textContent = 'Loading token status…';
      meter.value = 0;
      usageEl.textContent = '';
      remainingEl.textContent = '';
      countdownEl.textContent = '';
      runButton.disabled = true;
      runGate.title = 'Token status not loaded yet';
      return;
    }
    const level = tokenLevel(tokens);
    const countdown = formatCountdown(tokens.reset_eta, nowMs);
    root.dataset.level = level;
    stateEl.textContent = STATE_LABEL[level];
    meter.max = Math.max(tokens.budget, 1);
    meter.value = Math.max(0, tokens.window_usage);
    usageEl.textContent = `${tokens.window_usage} of ${tokens.budget} tokens used (estimated)`;
    remainingEl.textContent = `${Math.max(0, tokens.remaining)} left`;
    countdownEl.textContent = countdown ? `Window resets in ${countdown}` : '';

    runButton.disabled = level === 'block';
    runGate.title = level === 'block'
      ? countdown
        ? `Token window exhausted; resets in ${countdown}`
        : 'Token window exhausted; waiting for reset'
      : '';
    if (level === 'block' && tokens.reset_eta && nowMs >= Date.parse(tokens.reset_eta) && refetchedFor !== tokens.reset_eta) {
      // Reset time passed without a token_window_reset event: ask the API once for fresh state.
      refetchedFor = tokens.reset_eta;
      void window.Atlas.refreshAll();
    }
  };

  window.Atlas.store.subscribe((state) => {
    if (state.tokens !== lastTokens) {
      lastTokens = state.tokens;
      render(lastTokens, Date.now());
    }
  });
  setInterval(() => render(lastTokens, Date.now()), TOKEN_TICK_MS);
  render(lastTokens, Date.now());
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', mountTokenWidget);
} else {
  mountTokenWidget();
}
