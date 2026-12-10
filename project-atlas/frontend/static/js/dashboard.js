// Dashboard project cards: progress ring, streak, empty state. Read-only: draws from window.Atlas.store.
// Projects: GET /api/projects (store.projects). Progress: store.tasks per project (GET /api/tasks?project=),
// or progress_override when set. Streak: GET /api/gamification/state (store.gamification).
// Tags are not drawn: contracts/schemas/project.json carries no tags yet.
// No fetch, no commit, no browser storage. Placeholder styling.
'use strict';

(function () {
  const NS = 'http://www.w3.org/2000/svg';
  const RING_R = 18;
  const RING_C = 2 * Math.PI * RING_R;

  const grid = document.getElementById('project-grid');
  const empty = document.getElementById('project-empty');
  if (!grid || !empty || !window.Atlas) return;

  /**
   * Percent 0..100, same rule as backend/core/progress.py: override wins, archived tasks are not counted.
   * @param {{progress_override?: number|null}} project
   * @param {Array<{status: string}> | undefined} tasks
   * @returns {number|null} null while the tasks are still loading
   */
  function progressFor(project, tasks) {
    if (project.progress_override !== null && project.progress_override !== undefined) {
      return Number(project.progress_override);
    }
    if (!tasks) return null;
    const live = tasks.filter((t) => t.status !== 'archived');
    if (live.length === 0) return 0;
    const done = live.filter((t) => t.status === 'done').length;
    return Math.round((10000 * done) / live.length) / 100;
  }

  /** @param {string} tag */
  function svgEl(tag, attrs) {
    const el = document.createElementNS(NS, tag);
    for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, String(value));
    return el;
  }

  /** @param {number} percent */
  function progressRing(percent) {
    const clamped = Math.min(100, Math.max(0, percent));
    const svg = svgEl('svg', { viewBox: '0 0 44 44', class: 'progress-ring', 'aria-hidden': 'true' });
    const ringAttrs = { cx: 22, cy: 22, r: RING_R, fill: 'none', 'stroke-width': 4 };
    svg.append(svgEl('circle', { ...ringAttrs, class: 'ring-track' }));
    svg.append(
      svgEl('circle', {
        ...ringAttrs,
        class: 'ring-bar',
        'stroke-dasharray': `${(RING_C * clamped) / 100} ${RING_C}`,
        transform: 'rotate(-90 22 22)',
      }),
    );
    return svg;
  }

  /**
   * @param {{name: string, slug: string, status: string, progress_override?: number|null, id: number}} project
   * @param {{tasks: Object<string, Array<{status: string}>>, gamification: {current_streak: number} | null}} state
   */
  function renderCard(project, state) {
    const li = document.createElement('li');
    li.className = 'project-card';

    const percent = progressFor(project, state.tasks[project.id]);
    const label = document.createElement('a');
    label.className = 'project-link';
    label.href = '#/p/' + encodeURIComponent(project.slug);

    const title = document.createElement('strong');
    title.textContent = project.name;
    label.append(title);

    const meta = document.createElement('div');
    meta.className = 'project-meta';
    const progress = document.createElement('span');
    progress.className = 'project-progress';
    progress.textContent = percent === null ? 'Progress: …' : `${Math.round(percent)}% done`;
    const streak = document.createElement('span');
    streak.className = 'project-streak';
    const days = state.gamification ? state.gamification.current_streak : null;
    streak.textContent = days === null ? 'Streak: …' : `Streak: ${days} d`;
    meta.append(progress, streak);

    if (percent !== null) li.append(progressRing(percent));
    li.append(label, meta);
    return li;
  }

  /** @param {any} state store snapshot */
  function render(state) {
    grid.replaceChildren();
    const projects = state.projects;
    empty.hidden = !(Array.isArray(projects) && projects.length === 0);
    if (!Array.isArray(projects)) return;
    for (const project of projects) grid.append(renderCard(project, state));
  }

  window.Atlas.store.subscribe(render);
  render(window.Atlas.store.get());
})();
