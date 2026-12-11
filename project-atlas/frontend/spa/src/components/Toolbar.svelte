<script lang="ts">
  import Search from 'lucide-svelte/icons/search';
  import LayoutGrid from 'lucide-svelte/icons/layout-grid';
  import List from 'lucide-svelte/icons/list';
  import X from 'lucide-svelte/icons/x';
  import { Input } from '$lib/components/ui/input';
  import type { Filters, HealthFilter, SortKey } from '$lib/apps';

  let {
    filters = $bindable(),
    tags,
    view = $bindable(),
    total,
    shown,
    searchEl = $bindable(null),
  }: { filters: Filters; tags: string[]; view: 'grid' | 'list'; total: number; shown: number; searchEl?: HTMLInputElement | null } = $props();

  const healths: { v: HealthFilter; label: string }[] = [
    { v: 'all', label: 'All' },
    { v: 'up', label: 'Up' },
    { v: 'down', label: 'Down' },
    { v: 'error', label: 'Error' },
  ];
  const chip = 'inline-flex h-7 items-center rounded-full border px-3 text-xs font-medium transition-colors hover:bg-muted aria-pressed:border-primary aria-pressed:bg-primary aria-pressed:text-primary-foreground';
  function toggleTag(t: string) {
    filters.tags = filters.tags.includes(t) ? filters.tags.filter((x) => x !== t) : [...filters.tags, t];
  }
</script>

<div class="space-y-3" role="search" aria-label="Filter apps">
  <div class="flex flex-wrap items-center gap-2">
    <div class="relative min-w-0 flex-1 basis-56">
      <Search class="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
      <Input
        bind:ref={searchEl}
        type="search"
        placeholder="Search apps, tags, features  ( / )"
        aria-label="Search apps"
        class="h-9 pl-8 pr-8"
        bind:value={filters.query}
        data-testid="search"
      />
      {#if filters.query}
        <button type="button" class="absolute right-1.5 top-1/2 -translate-y-1/2 rounded p-1 text-muted-foreground hover:text-foreground" aria-label="Clear search" onclick={() => { filters.query = ''; searchEl?.focus(); }}><X size={14} /></button>
      {/if}
    </div>

    <label class="flex items-center gap-2 text-xs text-muted-foreground">
      <span class="sr-only sm:not-sr-only">Sort</span>
      <select
        class="h-9 rounded-lg border border-input bg-background px-2.5 text-sm text-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring/60"
        aria-label="Sort apps"
        data-testid="sort"
        value={filters.sort}
        onchange={(e) => (filters.sort = e.currentTarget.value as SortKey)}
      >
        <option value="name">Name</option>
        <option value="health">Health (worst first)</option>
        <option value="behind">Most behind main</option>
        <option value="deployed">Recently deployed</option>
      </select>
    </label>

    <div class="inline-flex rounded-lg border p-0.5" role="group" aria-label="Layout">
      <button type="button" class="rounded-md p-1.5 text-muted-foreground hover:text-foreground aria-pressed:bg-secondary aria-pressed:text-foreground" aria-pressed={view === 'grid'} aria-label="Grid view" data-testid="view-grid" onclick={() => (view = 'grid')}><LayoutGrid size={16} /></button>
      <button type="button" class="rounded-md p-1.5 text-muted-foreground hover:text-foreground aria-pressed:bg-secondary aria-pressed:text-foreground" aria-pressed={view === 'list'} aria-label="List view" data-testid="view-list" onclick={() => (view = 'list')}><List size={16} /></button>
    </div>
  </div>

  <div class="flex flex-wrap items-center gap-x-4 gap-y-2">
    <div class="flex flex-wrap items-center gap-1.5" role="group" aria-label="Filter by health">
      {#each healths as h (h.v)}
        <button type="button" class={chip} aria-pressed={filters.health === h.v} data-testid="health-{h.v}" onclick={() => (filters.health = h.v)}>{h.label}</button>
      {/each}
    </div>
    {#if tags.length}
      <div class="flex flex-wrap items-center gap-1.5" role="group" aria-label="Filter by tag">
        {#each tags as t (t)}
          <button type="button" class={chip} aria-pressed={filters.tags.includes(t)} data-testid="tag-{t}" onclick={() => toggleTag(t)}>{t}</button>
        {/each}
      </div>
    {/if}
    <p class="ml-auto text-xs text-muted-foreground" role="status" aria-live="polite" data-testid="result-count">{shown} of {total} apps</p>
  </div>
</div>
