<script lang="ts">
  import ArrowLeft from 'lucide-svelte/icons/arrow-left';
  import Check from 'lucide-svelte/icons/check';
  import ListChecks from 'lucide-svelte/icons/list-checks';
  import RunDialog from './RunDialog.svelte';
  import ProgressRing from './ProgressRing.svelte';
  import { Button } from '$lib/components/ui/button';
  import { Badge } from '$lib/components/ui/badge';
  import { Skeleton } from '$lib/components/ui/skeleton';
  import { describeError } from '$lib/api';
  import { progressFor } from '$lib/progress';
  import { completeTask, store } from '$lib/store.svelte';
  import { toastSuccess } from '$lib/toast.svelte';
  import type { Task } from '$lib/types';

  let { slug }: { slug: string } = $props();

  let error: string | null = $state(null);
  let busy: Record<number, boolean> = $state({});
  let openTask: Task | null = $state(null);

  const project = $derived(store.projects?.find((p) => p.slug === slug) ?? null);
  const tasks = $derived(project ? store.tasks[project.id] : undefined);
  const pct = $derived(project ? progressFor(project, tasks) : null);
  const current = $derived(openTask ? (tasks?.find((t) => t.id === openTask!.id) ?? openTask) : null);

  async function complete(task: Task) {
    busy[task.id] = true;
    error = null;
    try {
      await completeTask(task.id);
      toastSuccess('Task completed', task.title);
    } catch (e) {
      error = describeError(e);
      busy[task.id] = false;
    }
  }
  const tone = (s: string) => (s === 'done' ? 'default' : s === 'doing' ? 'secondary' : 'outline');
</script>

<div class="space-y-5" data-testid="project-view">
  <a href="#/" class="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"><ArrowLeft size={14} aria-hidden="true" />Back to projects</a>
  <div class="flex items-center gap-4">
    {#if pct !== null}<ProgressRing percent={pct} size={56} />{/if}
    <h1 id="project-title" class="text-2xl font-semibold tracking-tight">{project ? project.name : store.projects === null ? 'Loading…' : 'Project not found'}</h1>
  </div>
  {#if error}<p role="alert" class="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive" data-testid="project-error">{error}</p>{/if}

  {#if store.projects === null || (project && !tasks)}
    <div class="space-y-2" aria-busy="true">{#each [0, 1, 2] as i (i)}<Skeleton class="h-12 rounded-lg" />{/each}</div>
  {:else if project && tasks}
    {#if tasks.length === 0}
      <div class="flex flex-col items-center gap-2 rounded-xl border border-dashed p-10 text-center" data-testid="task-empty"><ListChecks class="size-7 text-muted-foreground" aria-hidden="true" /><p class="font-medium">No tasks yet.</p></div>
    {:else}
      <ul class="divide-y overflow-hidden rounded-xl border bg-card" data-testid="task-list">
        {#each tasks as task (task.id)}
          <li class="flex flex-wrap items-center gap-3 px-4 py-3" data-status={task.status}>
            <button type="button" class="min-w-0 flex-1 basis-full truncate rounded-sm text-left text-sm font-medium hover:underline focus-visible:underline sm:basis-0" data-testid="task-title" onclick={() => (openTask = task)}>{task.title}</button>
            <Badge variant={tone(task.status)} class="font-normal">{task.status}</Badge>
            <Badge variant="outline" class="font-normal">{task.priority}</Badge>
            {#if task.status !== 'done' && task.status !== 'archived'}
              <Button size="sm" variant="outline" disabled={busy[task.id]} onclick={() => complete(task)} data-testid="task-complete"><Check aria-hidden="true" />Complete</Button>
            {/if}
          </li>
        {/each}
      </ul>
    {/if}
  {/if}
</div>

<RunDialog task={current} onclose={() => (openTask = null)} />
