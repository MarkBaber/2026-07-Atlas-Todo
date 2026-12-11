<script lang="ts">
  import { onMount } from 'svelte';
  import { Button } from '$lib/components/ui/button';
  import { Input } from '$lib/components/ui/input';
  import { Label } from '$lib/components/ui/label';
  import { Switch } from '$lib/components/ui/switch';
  import { Textarea } from '$lib/components/ui/textarea';
  import { api, describeError } from '$lib/api';
  import { refreshAll } from '$lib/store.svelte';
  import { toastSuccess } from '$lib/toast.svelte';
  import type { Prefs } from '$lib/types';

  const NOTIFY: { key: string; label: string }[] = [
    { key: 'streak_at_risk', label: 'Streak at risk' },
    { key: 'reset', label: 'Token window reset' },
    { key: 'run_finished', label: 'Run finished' },
    { key: 'badge', label: 'Badge unlocked' },
  ];

  let roots = $state('');
  let budget = $state('');
  let gamification = $state(false);
  let notify: Record<string, boolean> = $state({});
  let error: string | null = $state(null);
  let status = $state('');
  let corrStatus = $state('');
  let delta = $state('');
  let reason = $state('');

  function fill(p: Prefs) {
    roots = (p.scan_roots || []).join('\n');
    budget = String(p.token_budget);
    gamification = p.gamification_enabled === true;
    notify = Object.fromEntries(NOTIFY.map((n) => [n.key, (p.notifications || {})[n.key] !== false]));
  }
  function collect(): Prefs {
    return {
      scan_roots: roots.split('\n').map((l) => l.trim()).filter((l) => l !== ''),
      token_budget: Number(budget),
      gamification_enabled: gamification,
      notifications: { ...notify },
    };
  }
  onMount(async () => {
    try {
      fill(await api.getPrefs());
      error = null;
    } catch (e) {
      error = describeError(e);
    }
  });

  async function save(ev: SubmitEvent) {
    ev.preventDefault();
    status = '';
    error = null;
    const body = collect();
    if (!Number.isInteger(body.token_budget) || body.token_budget < 1) {
      error = 'Token budget must be a whole number of at least 1';
      return;
    }
    try {
      fill(await api.updatePrefs(body));
      status = 'Saved';
      toastSuccess('Settings saved');
      void refreshAll();
    } catch (e) {
      error = describeError(e);
    }
  }
  async function correct(ev: SubmitEvent) {
    ev.preventDefault();
    corrStatus = '';
    error = null;
    const value = Number(delta);
    const why = reason.trim();
    if (!Number.isInteger(value) || value === 0) {
      error = 'Delta must be a non-zero whole number';
      return;
    }
    if (why === '' || why.length > 80) {
      error = 'Reason is required (1-80 characters)';
      return;
    }
    try {
      const row = await api.createTokenCorrection({ delta: value, reason: why });
      corrStatus = `Correction recorded (row ${row.id})`;
      toastSuccess('Ledger correction recorded');
      delta = '';
      reason = '';
      void refreshAll();
    } catch (e) {
      error = describeError(e);
    }
  }
  const card = 'space-y-4 rounded-xl border bg-card p-5 shadow-xs';
</script>

<div class="mx-auto max-w-2xl space-y-6" data-testid="settings-view">
  <div>
    <h1 class="text-2xl font-semibold tracking-tight">Settings</h1>
    <p class="text-sm text-muted-foreground">Scan roots, budget, notifications and ledger corrections.</p>
  </div>
  {#if error}<p role="alert" class="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive" data-testid="settings-error">{error}</p>{/if}

  <form id="prefs-form" class={card} onsubmit={save}>
    <div class="grid gap-1.5"><Label for="pref-scan-roots">Scan roots (one path per line)</Label><Textarea id="pref-scan-roots" rows={4} bind:value={roots} class="font-mono text-xs" /></div>
    <div class="grid gap-1.5"><Label for="pref-token-budget">Token budget</Label><Input id="pref-token-budget" type="number" min={1} step={1} bind:value={budget} class="max-w-48" /></div>
    <div class="flex items-center justify-between gap-4 rounded-lg border p-3">
      <Label for="pref-gamification" class="text-sm font-medium">Gamification enabled</Label>
      <Switch id="pref-gamification" bind:checked={gamification} />
    </div>
    <fieldset class="space-y-2">
      <legend class="mb-1 text-sm font-medium">Notifications</legend>
      {#each NOTIFY as n (n.key)}
        <div class="flex items-center justify-between gap-4 rounded-lg border px-3 py-2">
          <Label for="pref-notify-{n.key}" class="text-sm font-normal">{n.label}</Label>
          <Switch id="pref-notify-{n.key}" checked={notify[n.key] ?? true} onCheckedChange={(v) => (notify[n.key] = v)} />
        </div>
      {/each}
    </fieldset>
    <div class="flex items-center gap-3"><Button type="submit" size="lg" id="prefs-save">Save settings</Button><span role="status" class="text-sm text-muted-foreground" data-testid="prefs-status">{status}</span></div>
  </form>

  <form id="correction-form" class={card} onsubmit={correct}>
    <div><h2 class="text-lg font-semibold">Ledger correction</h2><p class="text-sm text-muted-foreground">Appends an audited row to the token ledger.</p></div>
    <div class="grid gap-1.5"><Label for="correction-delta">Signed delta (tokens, non-zero)</Label><Input id="correction-delta" type="number" step={1} required bind:value={delta} class="max-w-48" /></div>
    <div class="grid gap-1.5"><Label for="correction-reason">Reason (max 80 characters)</Label><Input id="correction-reason" maxlength={80} required bind:value={reason} /></div>
    <div class="flex items-center gap-3"><Button type="submit" size="lg" variant="outline" id="correction-submit">Add correction</Button><span role="status" class="text-sm text-muted-foreground" data-testid="correction-status">{corrStatus}</span></div>
  </form>
</div>
