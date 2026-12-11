<script lang="ts">
  import { onMount } from 'svelte';
  import SearchX from 'lucide-svelte/icons/search-x';
  import ServerOff from 'lucide-svelte/icons/server-off';
  import RefreshCw from 'lucide-svelte/icons/refresh-cw';
  import AppCard from './AppCard.svelte';
  import AppDrawer from './AppDrawer.svelte';
  import ConfirmDialog from './ConfirmDialog.svelte';
  import JobPanel from './JobPanel.svelte';
  import NewAppDialog from './NewAppDialog.svelte';
  import Toolbar from './Toolbar.svelte';
  import { Button } from '$lib/components/ui/button';
  import { Skeleton } from '$lib/components/ui/skeleton';
  import { allTags, filterSort, type Action, type Filters } from '$lib/apps';
  import { catalogue, loadApps, startAction, startAppsRefresh } from '$lib/apps.svelte';
  import type { AppInfo } from '$lib/types';

  let filters: Filters = $state({ query: '', tags: [], health: 'all', sort: 'name' });
  let view: 'grid' | 'list' = $state((localStorage.getItem('atlas-view') as 'grid' | 'list') || 'grid');
  let searchEl: HTMLInputElement | null = $state(null);
  let selected: string | null = $state(null);
  let drawerOpen = $state(false);
  let pending: { app: AppInfo; action: Action } | null = $state(null);
  let gridEl: HTMLElement | undefined = $state();

  const apps = $derived(catalogue.apps ?? []);
  const visible = $derived(filterSort(apps, filters));
  const tags = $derived(allTags(apps));
  const selectedApp = $derived(apps.find((a) => a.name === selected) ?? null);

  $effect(() => localStorage.setItem('atlas-view', view));
  onMount(() => startAppsRefresh());

  function open(app: AppInfo) {
    selected = app.name;
    drawerOpen = true;
  }
  function act(app: AppInfo, action: Action) {
    if (action === 'promote' || action === 'rollback') pending = { app, action };
    else void startAction(app, action);
  }
  function confirm() {
    if (!pending) return;
    const { app, action } = pending;
    pending = null;
    void startAction(app, action);
  }
  function reset() {
    filters = { query: '', tags: [], health: 'all', sort: filters.sort };
  }

  function onWindowKey(e: KeyboardEvent) {
    const t = e.target as HTMLElement | null;
    const typing = t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable);
    if (e.key === '/' && !typing && !e.metaKey && !e.ctrlKey) {
      e.preventDefault();
      searchEl?.focus();
    }
  }
  /** Arrow keys move between card title buttons. */
  function onGridKey(e: KeyboardEvent) {
    const keys = ['ArrowRight', 'ArrowLeft', 'ArrowDown', 'ArrowUp'];
    if (!keys.includes(e.key) || !gridEl) return;
    const items = [...gridEl.querySelectorAll<HTMLElement>('[data-card-open]')];
    const i = items.indexOf(document.activeElement as HTMLElement);
    if (i < 0) return;
    e.preventDefault();
    const cols = view === 'list' ? 1 : getComputedStyle(gridEl).gridTemplateColumns.split(' ').length;
    const delta = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : e.key === 'ArrowDown' ? cols : -cols;
    items[Math.min(items.length - 1, Math.max(0, i + delta))]?.focus();
  }
</script>

<svelte:window onkeydown={onWindowKey} />

<section aria-labelledby="apps-h" class="space-y-5" data-testid="catalogue">
  <div class="flex flex-wrap items-end justify-between gap-3">
    <div>
      <h2 id="apps-h" class="text-xl font-semibold tracking-tight">Apps</h2>
      <p class="text-sm text-muted-foreground">Everything running in the homelab, with health and deploy state.</p>
    </div>
    <NewAppDialog />
  </div>

  {#if catalogue.apps && catalogue.apps.length > 0}
    <Toolbar bind:filters {tags} bind:view total={apps.length} shown={visible.length} bind:searchEl />
  {/if}

  {#if catalogue.loading}
    <div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-3" aria-busy="true" aria-label="Loading apps" data-testid="skeletons">
      {#each [0, 1, 2] as i (i)}
        <div class="overflow-hidden rounded-xl border bg-card">
          <Skeleton class="aspect-[1200/630] w-full rounded-none" />
          <div class="space-y-3 p-4"><Skeleton class="h-5 w-1/2" /><Skeleton class="h-4 w-full" /><Skeleton class="h-4 w-4/5" /><Skeleton class="h-6 w-2/3" /></div>
        </div>
      {/each}
    </div>
  {:else if catalogue.error && !catalogue.apps}
    <div role="alert" class="flex flex-col items-center gap-3 rounded-xl border border-dashed p-10 text-center" data-testid="apps-error">
      <ServerOff class="size-8 text-destructive" aria-hidden="true" />
      <div><p class="font-medium">Could not load apps</p><p class="text-sm text-muted-foreground">{catalogue.error}</p></div>
      <Button variant="outline" onclick={() => void loadApps()}><RefreshCw aria-hidden="true" />Try again</Button>
    </div>
  {:else if apps.length === 0}
    <div class="flex flex-col items-center gap-2 rounded-xl border border-dashed p-10 text-center" data-testid="apps-empty">
      <ServerOff class="size-8 text-muted-foreground" aria-hidden="true" />
      <p class="font-medium">No apps in the inventory.</p>
      <p class="text-sm text-muted-foreground">Create one with New app, or add it to the homelab apps.toml.</p>
    </div>
  {:else if visible.length === 0}
    <div class="flex flex-col items-center gap-3 rounded-xl border border-dashed p-10 text-center" data-testid="no-matches">
      <SearchX class="size-8 text-muted-foreground" aria-hidden="true" />
      <p class="font-medium">No apps match these filters.</p>
      <Button variant="outline" onclick={reset}>Clear filters</Button>
    </div>
  {:else}
    {#if catalogue.error}<p role="alert" class="text-sm text-destructive">Showing the last known list. Refresh failed: {catalogue.error}</p>{/if}
    <!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
    <ul
      bind:this={gridEl}
      onkeydown={onGridKey}
      class={view === 'grid' ? 'grid gap-4 sm:grid-cols-2 xl:grid-cols-3' : 'flex flex-col gap-3'}
      aria-label="Apps"
      data-testid="app-grid"
    >
      {#each visible as app (app.name)}
        <li class="contents"><AppCard {app} {view} checkedAt={catalogue.checkedAt} onopen={open} /></li>
      {/each}
    </ul>
  {/if}
</section>

<AppDrawer app={selectedApp} bind:open={drawerOpen} checkedAt={catalogue.checkedAt} onaction={act} />
<ConfirmDialog {pending} onconfirm={confirm} oncancel={() => (pending = null)} />
<JobPanel />
