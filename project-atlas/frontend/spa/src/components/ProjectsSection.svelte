<script lang="ts">
  import Flame from 'lucide-svelte/icons/flame';
  import FolderKanban from 'lucide-svelte/icons/folder-kanban';
  import Trophy from 'lucide-svelte/icons/trophy';
  import ProgressRing from './ProgressRing.svelte';
  import { Badge } from '$lib/components/ui/badge';
  import { Skeleton } from '$lib/components/ui/skeleton';
  import { progressFor } from '$lib/progress';
  import { store } from '$lib/store.svelte';
</script>

<section aria-labelledby="projects-h" class="space-y-4" data-testid="projects-section">
  <div class="flex flex-wrap items-end justify-between gap-3">
    <div>
      <h2 id="projects-h" class="text-xl font-semibold tracking-tight">Projects</h2>
      <p class="text-sm text-muted-foreground">Progress from TODO.md tasks.</p>
    </div>
    {#if store.gamification}
      <a href="#/achievements" class="inline-flex items-center gap-3 rounded-full border bg-card px-3 py-1.5 text-sm hover:bg-muted" data-testid="gamification-chip" aria-label="Level {store.gamification.level}, {store.gamification.total_xp} XP, streak {store.gamification.current_streak} days. Open achievements.">
        <span class="inline-flex items-center gap-1"><Trophy size={14} class="text-warning" aria-hidden="true" />Lv {store.gamification.level}</span>
        <span class="text-muted-foreground">{store.gamification.total_xp} XP</span>
        <span class="inline-flex items-center gap-1"><Flame size={14} class="text-warning" aria-hidden="true" />{store.gamification.current_streak} d</span>
      </a>
    {/if}
  </div>

  {#if store.projects === null}
    {#if store.loadError}
      <p role="alert" class="rounded-xl border border-dashed p-6 text-sm text-destructive">Could not load projects: {store.loadError}</p>
    {:else}
      <div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-3" aria-busy="true" aria-label="Loading projects">
        {#each [0, 1, 2] as i (i)}<Skeleton class="h-24 rounded-xl" />{/each}
      </div>
    {/if}
  {:else if store.projects.length === 0}
    <div class="flex flex-col items-center gap-2 rounded-xl border border-dashed p-8 text-center" data-testid="project-empty">
      <FolderKanban class="size-7 text-muted-foreground" aria-hidden="true" />
      <p class="font-medium">No projects yet.</p>
      <p class="text-sm text-muted-foreground">Add a TODO.md under a scan root in Settings and Atlas will pick it up.</p>
    </div>
  {:else}
    <ul class="grid gap-3 sm:grid-cols-2 xl:grid-cols-3" data-testid="project-grid">
      {#each store.projects as p (p.id)}
        {@const tasks = store.tasks[p.id]}
        {@const pct = progressFor(p, tasks)}
        {@const live = tasks?.filter((t) => t.status !== 'archived') ?? []}
        <li class="relative flex items-center gap-4 rounded-xl border bg-card p-4 shadow-xs transition hover:shadow-md focus-within:ring-2 focus-within:ring-ring/60 motion-reduce:transition-none" data-testid="project-card">
          {#if pct !== null}<ProgressRing percent={pct} size={52} />{:else}<Skeleton class="size-[52px] rounded-full" />{/if}
          <div class="min-w-0 flex-1 space-y-1">
            <a href="#/p/{encodeURIComponent(p.slug)}" class="block truncate font-medium outline-none after:absolute after:inset-0 after:rounded-xl focus-visible:underline">{p.name}</a>
            <div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
              <span class="project-progress">{pct === null ? 'Progress: …' : `${Math.round(pct)}% done`}</span>
              {#if tasks}<span>{live.filter((t) => t.status === 'done').length}/{live.length} tasks</span>{/if}
              <span class="inline-flex items-center gap-1 project-streak"><Flame size={12} aria-hidden="true" />{store.gamification ? `Streak: ${store.gamification.current_streak} d` : 'Streak: …'}</span>
            </div>
          </div>
          {#if p.status !== 'active'}<Badge variant="secondary" class="font-normal capitalize">{p.status}</Badge>{/if}
        </li>
      {/each}
    </ul>
  {/if}
</section>
