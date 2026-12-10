// Achievements grid and badge unlock toast. Read-only: draws from window.Atlas.store.
// Grid data: GET /api/gamification/achievements (store.achievements).
// Toast: badge_unlocked SSE payload (store.badgeToast). No fetch, no commit, no browser storage.
'use strict';

(function () {
  const TOAST_MS = 5000;
  const BADGE_LABELS = Object.freeze({
    first_blood: 'First blood',
    decathlon: 'Decathlon',
    half_century: 'Half century',
    double_century: 'Double century',
    week_streak: 'Week streak',
    monk: 'Monk',
    delegator: 'Delegator',
    finisher: 'Finisher',
    archivist: 'Archivist',
  });

  const grid = document.getElementById('achievement-grid');
  const toast = document.getElementById('badge-toast');
  if (!grid || !toast || !window.Atlas) return;

  /** @param {string} key */
  function labelFor(key) {
    return Object.prototype.hasOwnProperty.call(BADGE_LABELS, key) ? BADGE_LABELS[key] : key;
  }

  /** @param {string} iso */
  function formatDate(iso) {
    const date = new Date(iso);
    return Number.isNaN(date.getTime()) ? '' : date.toLocaleDateString();
  }

  /** @param {Array<{id: number, key: string, unlocked_at: string}> | null} achievements */
  function renderGrid(achievements) {
    grid.replaceChildren();
    if (achievements === null) return;
    for (const item of achievements) {
      const li = document.createElement('li');
      li.className = 'badge-card';
      const name = document.createElement('strong');
      name.textContent = labelFor(item.key);
      const when = document.createElement('time');
      when.textContent = formatDate(item.unlocked_at);
      li.append(name, when);
      grid.append(li);
    }
  }

  let hideTimer = null;
  /** @param {{key: string}} payload */
  function showToast(payload) {
    toast.textContent = `Badge unlocked: ${labelFor(payload.key)}`;
    toast.hidden = false;
    clearTimeout(hideTimer);
    hideTimer = setTimeout(() => {
      toast.hidden = true;
    }, TOAST_MS);
  }

  let lastToast = null;
  window.Atlas.store.subscribe((state) => {
    renderGrid(state.achievements);
    if (state.badgeToast && state.badgeToast !== lastToast) {
      lastToast = state.badgeToast;
      showToast(state.badgeToast);
    }
  });
  renderGrid(window.Atlas.store.get().achievements);
})();
