<script lang="ts">
  import ExternalLink from 'lucide-svelte/icons/external-link';
  import Globe from 'lucide-svelte/icons/globe';
  import BookOpen from 'lucide-svelte/icons/book-open';
  import GitCommitHorizontal from 'lucide-svelte/icons/git-commit-horizontal';
  import AppHero from './AppHero.svelte';
  import HealthDot from './HealthDot.svelte';
  import PipelineStatus from './PipelineStatus.svelte';
  import FeatureChips from './FeatureChips.svelte';
  import { Badge } from '$lib/components/ui/badge';
  import { healthOf } from '$lib/apps';
  import { ago, short } from '$lib/format';
  import { cn } from '$lib/utils';
  import type { AppInfo } from '$lib/types';

  let {
    app,
    view = 'grid',
    checkedAt,
    onopen,
  }: { app: AppInfo; view?: 'grid' | 'list'; checkedAt: number | null; onopen: (app: AppInfo) => void } = $props();

  const health = $derived(healthOf(app));
  const behind = $derived(app.main?.behind);
  const synopsis = $derived(app.synopsis || app.description);
  const checked = $derived(checkedAt ? ago(new Date(checkedAt).toISOString()) : 'not yet');
  const linkCls =
    'relative z-10 inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-xs font-medium text-muted-foreground hover:bg-muted hover:text-foreground';
</script>

<article
  class={cn(
    'group relative flex overflow-hidden rounded-xl border bg-card text-card-foreground shadow-xs transition hover:-translate-y-0.5 hover:shadow-md focus-within:ring-2 focus-within:ring-ring/60 motion-reduce:transition-none motion-reduce:hover:translate-y-0',
    view === 'grid' ? 'flex-col' : 'flex-col sm:flex-row',
  )}
  data-testid="app-card"
  data-app={app.name}
  data-view={view}
>
  <div class={cn('relative shrink-0', view === 'list' && 'sm:w-52')}>
    <AppHero {app} class={view === 'list' ? 'sm:absolute sm:inset-0 sm:aspect-auto sm:h-full' : ''} />
    <span
      class="absolute left-3 top-3 inline-flex items-center gap-1.5 rounded-full bg-background/85 px-2 py-1 text-xs font-medium shadow-xs backdrop-blur"
      title="Health: {health}. Last checked {checked}."
    >
      <HealthDot {health} />
      <span class="capitalize">{health}</span>
      <span class="hidden font-normal text-muted-foreground {view === 'grid' ? 'sm:inline' : ''}" data-testid="checked-at">· {checked}</span>
    </span>
  </div>

  <div class="flex min-w-0 flex-1 flex-col gap-3 p-4">
    <div class="space-y-1.5">
      <h3 class="text-base font-semibold leading-tight tracking-tight">
        <button
          type="button"
          class="rounded-sm text-left outline-none after:absolute after:inset-0 after:z-0 focus-visible:underline"
          data-card-open
          aria-label="Open details for {app.title || app.name}"
          onclick={() => onopen(app)}
        >
          {app.title || app.name}
        </button>
      </h3>
      {#if app.tags?.length}
        <ul class="flex flex-wrap gap-1" aria-label="Tags">
          {#each app.tags as t (t)}<li><Badge variant="outline" class="font-normal">{t}</Badge></li>{/each}
        </ul>
      {/if}
    </div>

    {#if synopsis}<p class="line-clamp-3 text-sm leading-relaxed text-muted-foreground">{synopsis}</p>{/if}

    <FeatureChips features={app.features ?? []} name={app.title || app.name} />

    <div class="mt-auto flex flex-wrap items-center gap-x-3 gap-y-1 border-t pt-3 text-xs text-muted-foreground">
      <span class="inline-flex items-center gap-1" title="Deployed {ago(app.deployed?.at)}">
        <GitCommitHorizontal size={13} aria-hidden="true" />
        <code class="font-mono text-foreground" data-testid="deployed-sha">{short(app.deployed?.sha)}</code>
      </span>
      <span
        class={behind ? 'font-medium text-foreground' : ''}
        data-testid="behind"
      >{behind == null ? '?' : behind} behind main</span>
      <PipelineStatus status={app.main?.pipeline_status} />
    </div>

    <div class="-mx-1.5 flex flex-wrap items-center gap-0.5">
      <a href={app.url} class={linkCls} target="_blank" rel="noopener" aria-label="Open {app.title || app.name}"><ExternalLink size={13} aria-hidden="true" />Open</a>
      {#if app.public_url}
        <a href={app.public_url} class={linkCls} target="_blank" rel="noopener" aria-label="Public site of {app.title || app.name}"><Globe size={13} aria-hidden="true" />Public</a>
      {/if}
      {#if app.docs_url}
        <a href={app.docs_url} class={linkCls} target="_blank" rel="noopener" aria-label="Docs for {app.title || app.name}"><BookOpen size={13} aria-hidden="true" />Docs</a>
      {/if}
    </div>
  </div>
</article>
