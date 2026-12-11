<script lang="ts">
  import ExternalLink from 'lucide-svelte/icons/external-link';
  import Globe from 'lucide-svelte/icons/globe';
  import BookOpen from 'lucide-svelte/icons/book-open';
  import ArrowUpCircle from 'lucide-svelte/icons/circle-arrow-up';
  import Undo2 from 'lucide-svelte/icons/undo-2';
  import DatabaseBackup from 'lucide-svelte/icons/database-backup';
  import ScrollText from 'lucide-svelte/icons/scroll-text';
  import GitMerge from 'lucide-svelte/icons/git-merge';
  import History from 'lucide-svelte/icons/history';
  import X from 'lucide-svelte/icons/x';
  import * as Sheet from '$lib/components/ui/sheet';
  import { Button } from '$lib/components/ui/button';
  import { Badge } from '$lib/components/ui/badge';
  import AppHero from './AppHero.svelte';
  import HealthDot from './HealthDot.svelte';
  import PipelineStatus from './PipelineStatus.svelte';
  import { actionState, healthOf, type Action } from '$lib/apps';
  import { ago, short } from '$lib/format';
  import type { AppInfo } from '$lib/types';

  let {
    app,
    open = $bindable(false),
    checkedAt,
    onaction,
  }: { app: AppInfo | null; open: boolean; checkedAt: number | null; onaction: (app: AppInfo, action: Action) => void } = $props();

  const enabled = $derived(app ? actionState(app) : null);
  const history = $derived(app ? (app.history ?? []).slice(-5).reverse() : []);
  const buttons: { action: Action; label: string; icon: typeof ArrowUpCircle; variant: 'default' | 'outline' }[] = [
    { action: 'promote', label: 'Promote', icon: ArrowUpCircle, variant: 'default' },
    { action: 'rollback', label: 'Rollback', icon: Undo2, variant: 'outline' },
    { action: 'backup', label: 'Backup', icon: DatabaseBackup, variant: 'outline' },
    { action: 'logs', label: 'Logs', icon: ScrollText, variant: 'outline' },
  ];
  function why(action: Action, app: AppInfo): string {
    if (action === 'promote') return 'Promote needs commits behind main and a successful pipeline.';
    if (action === 'rollback') return 'No previous deploy to roll back to.';
    return '';
  }
</script>

<Sheet.Root bind:open>
  <Sheet.Content side="right" showCloseButton={false} class="w-full gap-0 overflow-y-auto p-0 data-[side=right]:w-full data-[side=right]:sm:max-w-xl" data-testid="app-drawer">
    {#if app && enabled}
      <Sheet.Close class="absolute right-3 top-3 z-10 inline-flex size-8 items-center justify-center rounded-full bg-background/85 text-foreground shadow-xs backdrop-blur hover:bg-background" aria-label="Close details"><X size={16} aria-hidden="true" /></Sheet.Close>
      <AppHero {app} class="aspect-[1200/500] shrink-0" />
      <div class="flex flex-col gap-6 p-5">
        <Sheet.Header class="gap-2 p-0 pr-8">
          <Sheet.Title class="text-xl font-semibold tracking-tight">{app.title || app.name}</Sheet.Title>
          <div class="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-sm text-muted-foreground">
            <span class="inline-flex items-center gap-1.5"><HealthDot health={healthOf(app)} /><span class="capitalize">{healthOf(app)}</span>{#if checkedAt}<span>· checked {ago(new Date(checkedAt).toISOString())}</span>{/if}</span>
          </div>
          {#if app.tags?.length}
            <ul class="flex flex-wrap gap-1" aria-label="Tags">
              {#each app.tags as t (t)}<li><Badge variant="outline" class="font-normal">{t}</Badge></li>{/each}
            </ul>
          {/if}
          <Sheet.Description class="text-sm leading-relaxed text-foreground/80">{app.synopsis || app.description || 'No description.'}</Sheet.Description>
        </Sheet.Header>

        <section aria-labelledby="actions-h" class="space-y-2">
          <h4 id="actions-h" class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Actions</h4>
          <div class="grid grid-cols-2 gap-2 min-[480px]:grid-cols-4">
            {#each buttons as b (b.action)}
              <Button
                type="button"
                variant={b.variant}
                class="h-9"
                data-action={b.action}
                disabled={!enabled[b.action]}
                title={!enabled[b.action] ? why(b.action, app) : ''}
                onclick={() => onaction(app, b.action)}
              >
                <b.icon aria-hidden="true" />{b.label}
              </Button>
            {/each}
          </div>
          {#if !enabled.promote}<p class="text-xs text-muted-foreground">{why('promote', app)}</p>{/if}
        </section>

        {#if app.features?.length}
          <section aria-labelledby="features-h" class="space-y-2">
            <h4 id="features-h" class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Features</h4>
            <ul class="list-disc space-y-1.5 pl-5 text-sm marker:text-muted-foreground" data-testid="drawer-features">
              {#each app.features as f (f)}<li>{f}</li>{/each}
            </ul>
          </section>
        {/if}

        <section aria-labelledby="deploy-h" class="space-y-2">
          <h4 id="deploy-h" class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Deployment</h4>
          <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
            <dt class="text-muted-foreground">Deployed</dt>
            <dd><code class="font-mono">{short(app.deployed?.sha)}</code> · {ago(app.deployed?.at)}</dd>
            <dt class="text-muted-foreground">Previous</dt>
            <dd><code class="font-mono">{short(app.deployed?.previous)}</code></dd>
            <dt class="text-muted-foreground">Main</dt>
            <dd class="flex flex-wrap items-center gap-x-3"><code class="font-mono">{short(app.main?.sha)}</code><span>{app.main?.behind == null ? '?' : app.main.behind} behind main</span><PipelineStatus status={app.main?.pipeline_status} /></dd>
          </dl>
        </section>

        {#if app.work}
          <section aria-labelledby="work-h" class="space-y-2">
            <h4 id="work-h" class="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground"><GitMerge size={13} aria-hidden="true" />Work</h4>
            <p class="text-sm text-muted-foreground">
              {app.work.open_mrs.length} MRs open · {app.work.tasks.review} to review · {app.work.tasks.todo} todo · {app.work.tasks.blocked} blocked{app.work.next.length ? ' · next ' + app.work.next.map((n) => n.id).join(', ') : ''}
            </p>
            <ul class="space-y-1 text-sm">
              {#each app.work.open_mrs as mr (mr.iid)}
                <li class="flex items-center gap-2"><PipelineStatus status={mr.pipeline_status} /><a class="truncate underline-offset-2 hover:underline" href={mr.web_url} target="_blank" rel="noopener">!{mr.iid} {mr.title}</a>{#if mr.task_id}<span class="text-muted-foreground">({mr.task_id})</span>{/if}</li>
              {/each}
              {#each app.work.next as n (n.id)}<li class="text-muted-foreground">next: {n.id} {n.title}</li>{/each}
            </ul>
          </section>
        {/if}

        <section aria-labelledby="hist-h" class="space-y-2">
          <h4 id="hist-h" class="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground"><History size={13} aria-hidden="true" />Deploy history ({history.length})</h4>
          {#if history.length}
            <ol class="divide-y rounded-lg border text-sm" data-testid="drawer-history">
              {#each history as h, i (i)}
                <li class="flex items-center justify-between gap-3 px-3 py-2">
                  <span class="flex items-center gap-2"><code class="font-mono">{short(h.sha)}</code><Badge variant={h.result === 'failed' ? 'destructive' : 'secondary'} class="font-normal">{h.action ?? 'deploy'} {h.result || 'ok'}</Badge></span>
                  <span class="text-xs text-muted-foreground">{ago(h.at)}</span>
                </li>
              {/each}
            </ol>
          {:else}
            <p class="text-sm text-muted-foreground">No deploys recorded yet.</p>
          {/if}
        </section>

        <div class="flex flex-wrap gap-2 border-t pt-4">
          <Button variant="outline" size="sm" href={app.url} target="_blank" rel="noopener"><ExternalLink aria-hidden="true" />Open app</Button>
          {#if app.public_url}<Button variant="outline" size="sm" href={app.public_url} target="_blank" rel="noopener"><Globe aria-hidden="true" />Public site</Button>{/if}
          {#if app.docs_url}<Button variant="outline" size="sm" href={app.docs_url} target="_blank" rel="noopener"><BookOpen aria-hidden="true" />Docs</Button>{/if}
        </div>
      </div>
    {/if}
  </Sheet.Content>
</Sheet.Root>
