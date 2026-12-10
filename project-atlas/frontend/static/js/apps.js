// Apps page: the homelab front door. Plain JS, no build step.
// Uses GET /api/apps, POST /api/apps/{name}/actions/{action}, GET /api/apps/{name}/jobs/{id},
// POST /api/apps/new and GET /api/apps/new/jobs/{id}.
'use strict';

const APPS_REFRESH_MS = 30000;
const JOB_POLL_MS = 3000;
const JOB_DONE = ['success', 'failed', 'canceled', 'skipped'];

let jobTimer = null;

function el(tag, attrs, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === 'class') node.className = v;
    else if (k === 'text') node.textContent = v;
    else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) node.setAttribute(k, v === true ? '' : v);
  }
  for (const kid of kids) if (kid != null) node.append(kid);
  return node;
}

function short(sha) { return sha ? String(sha).slice(0, 8) : 'none'; }

function ago(iso) {
  if (!iso) return 'unknown time';
  const secs = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (Number.isNaN(secs)) return String(iso);
  if (secs < 90) return 'just now';
  if (secs < 5400) return Math.round(secs / 60) + ' min ago';
  if (secs < 129600) return Math.round(secs / 3600) + ' h ago';
  return Math.round(secs / 86400) + ' d ago';
}

function actionState(app) {
  const main = app.main || {};
  const dep = app.deployed || {};
  return {
    promote: (main.behind || 0) > 0 && main.pipeline_status === 'success',
    rollback: !!dep.previous,
    backup: true,
    logs: true,
  };
}

function renderWork(app) {
  const work = app.work;
  if (!work) return el('p', { class: 'app-meta app-work-none', text: 'Work: unavailable' });
  const mrs = work.open_mrs || [];
  const t = work.tasks || {};
  const next = (work.next || []).map(n => n.id).join(', ');
  const summary = mrs.length + ' MRs open · ' + (t.review || 0) + ' to review · ' +
    (t.todo || 0) + ' todo · ' + (t.blocked || 0) + ' blocked' + (next ? ' · next ' + next : '');
  const list = el('ul');
  for (const mr of mrs) {
    const st = mr.pipeline_status || 'none';
    list.append(el('li', {},
      el('span', { class: 'pipe-dot pipe-' + st.replace(/[^a-z_]/g, ''), title: 'pipeline: ' + st }),
      el('a', { href: mr.web_url, text: '!' + mr.iid + ' ' + mr.title }),
      mr.task_id ? ' (' + mr.task_id + ')' : null));
  }
  for (const n of work.next || []) list.append(el('li', { class: 'app-meta', text: 'next: ' + n.id + ' ' + n.title }));
  return el('details', { class: 'app-work' }, el('summary', { text: summary }), list);
}

function renderCard(app) {
  const dep = app.deployed || {};
  const main = app.main || {};
  const enabled = actionState(app);
  const health = ['up', 'error', 'down'].includes(app.health) ? app.health : 'down';

  const links = el('span', { class: 'app-links' },
    el('a', { href: app.url, text: app.title || app.name }));
  if (app.public_url) {
    links.append(' ', el('a', { href: app.public_url, class: 'app-public', text: 'public' }));
  }
  const behind = (main.behind == null ? '?' : main.behind) + ' behind main';
  const pipe = main.pipeline_status || 'no pipeline';

  const history = (app.history || []).slice(-5).reverse();
  const hist = el('details', { class: 'app-history' }, el('summary', { text: 'History (' + history.length + ')' }));
  const hl = el('ul');
  for (const h of history) {
    hl.append(el('li', { text: short(h.sha) + ' ' + (h.result || 'ok') + ' ' + ago(h.at) }));
  }
  hist.append(hl);

  const btn = (action, label) => el('button', {
    type: 'button', 'data-action': action, disabled: !enabled[action],
    onclick: () => startAction(app, action),
  }, label);

  return el('li', { class: 'app-card', 'data-app': app.name },
    el('div', { class: 'app-head' },
      el('span', { class: 'health-dot health-' + health, title: 'health: ' + health }),
      links),
    app.description ? el('p', { class: 'app-desc', text: app.description }) : null,
    el('p', { class: 'app-meta', text: 'Deployed ' + short(dep.sha) + ' · ' + ago(dep.at) }),
    el('p', { class: 'app-meta', text: behind + ' · pipeline ' + pipe }),
    renderWork(app),
    hist,
    el('div', { class: 'app-actions' },
      btn('promote', 'Promote'), btn('rollback', 'Rollback'), btn('backup', 'Backup'), btn('logs', 'Logs')));
}

async function loadApps() {
  const status = document.getElementById('apps-status');
  try {
    const res = await fetch('/api/apps');
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const apps = await res.json();
    const list = document.getElementById('apps-list');
    list.replaceChildren(...apps.map(renderCard));
    status.textContent = apps.length ? '' : 'No apps in the inventory.';
  } catch (e) {
    status.textContent = 'Could not load apps: ' + e.message;
  }
}

function confirmText(app, action) {
  const dep = app.deployed || {};
  if (action === 'promote') {
    return 'Promote ' + app.name + ' to ' + short((app.main || {}).sha) + '?';
  }
  return 'Roll back ' + app.name + ' to ' + short(dep.previous) + '?';
}

function showPanel(title) {
  document.getElementById('job-panel').hidden = false;
  document.getElementById('job-title').textContent = title;
  document.getElementById('job-status').textContent = 'starting';
  document.getElementById('job-log').textContent = '';
  document.getElementById('job-link').hidden = true;
}

async function startAction(app, action) {
  if ((action === 'promote' || action === 'rollback') && !window.confirm(confirmText(app, action))) return;
  clearTimeout(jobTimer);
  showPanel(action + ' ' + app.name);
  try {
    const res = await fetch('/api/apps/' + encodeURIComponent(app.name) + '/actions/' + action, { method: 'POST' });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const job = await res.json();
    pollJob(app.name, job.job_id);
  } catch (e) {
    document.getElementById('job-status').textContent = 'failed to start: ' + e.message;
  }
}

async function startNewApp(body) {
  clearTimeout(jobTimer);
  showPanel('new app ' + body.name);
  try {
    const res = await fetch('/api/apps/new', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      let detail = 'HTTP ' + res.status;
      try { const p = await res.json(); if (p.detail) detail += ': ' + (typeof p.detail === 'string' ? p.detail : 'invalid input'); } catch (e) { /* no body */ }
      throw new Error(detail);
    }
    const job = await res.json();
    pollJob(null, job.job_id);
  } catch (e) {
    document.getElementById('job-status').textContent = 'failed to start: ' + e.message;
  }
}

function submitNewApp(ev) {
  ev.preventDefault();
  const val = id => document.getElementById(id).value.trim();
  const body = { name: val('new-app-name') };
  if (val('new-app-title')) body.title = val('new-app-title');
  if (val('new-app-port')) body.port = Number(val('new-app-port'));
  if (val('new-app-brief')) body.brief = val('new-app-brief');
  startNewApp(body);
}

// name === null polls the homelab project's job (the hl:new-app run).
async function pollJob(name, jobId) {
  let done = false;
  try {
    const base = name === null ? '/api/apps/new' : '/api/apps/' + encodeURIComponent(name);
    const res = await fetch(base + '/jobs/' + jobId);
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const job = await res.json();
    document.getElementById('job-status').textContent = job.status;
    const log = document.getElementById('job-log');
    log.textContent = job.log || '';
    log.scrollTop = log.scrollHeight;
    const link = document.getElementById('job-link');
    if (job.web_url) { link.href = job.web_url; link.hidden = false; }
    done = JOB_DONE.includes(job.status);
  } catch (e) {
    document.getElementById('job-status').textContent = 'poll error: ' + e.message;
  }
  if (done) loadApps();
  else jobTimer = setTimeout(() => pollJob(name, jobId), JOB_POLL_MS);
}

document.getElementById('job-close').addEventListener('click', () => {
  clearTimeout(jobTimer);
  document.getElementById('job-panel').hidden = true;
});
document.getElementById('new-app-toggle').addEventListener('click', () => {
  const form = document.getElementById('new-app-form');
  form.hidden = !form.hidden;
});
document.getElementById('new-app-form').addEventListener('submit', submitNewApp);
loadApps();
setInterval(loadApps, APPS_REFRESH_MS);
