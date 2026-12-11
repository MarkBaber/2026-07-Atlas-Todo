<script lang="ts">
  import Sparkles from 'lucide-svelte/icons/sparkles';
  import Send from 'lucide-svelte/icons/send';
  import Ban from 'lucide-svelte/icons/ban';
  import * as Dialog from '$lib/components/ui/dialog';
  import { Button } from '$lib/components/ui/button';
  import { Input } from '$lib/components/ui/input';
  import { Label } from '$lib/components/ui/label';
  import { Badge } from '$lib/components/ui/badge';
  import { api, describeError } from '$lib/api';
  import { loadRun, store } from '$lib/store.svelte';
  import { toastError, toastSuccess } from '$lib/toast.svelte';
  import { tokenLevel } from '$lib/token';
  import type { ClaudeRun, Task } from '$lib/types';

  let { task, onclose }: { task: Task | null; onclose: () => void } = $props();

  const POLL_MS = 2000;
  const TERMINAL = ['done', 'failed'];

  let runId: number | null = $state(null);
  let run = $state<ClaudeRun | null>(null);
  let error: string | null = $state(null);
  let answer = $state('');
  let pollTimer: ReturnType<typeof setInterval> | null = null;
  let lastStatus: string | null = null;
  let shownQuestion = false;

  const status = $derived(run?.status ?? null);
  const awaiting = $derived(status === 'awaiting_input');
  const finished = $derived(status !== null && TERMINAL.includes(status));
  const first = $derived(run?.result?.clarifications?.[0] ?? run?.questions?.[0] ?? null);
  const blocked = $derived(store.tokens ? tokenLevel(store.tokens) === 'block' : false);

  function stopPolling() {
    if (pollTimer !== null) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }
  function startPolling() {
    stopPolling();
    pollTimer = setInterval(() => void refreshRun(), POLL_MS);
  }
  function reset() {
    runId = null;
    run = null;
    error = null;
    answer = '';
    stopPolling();
    lastStatus = null;
    shownQuestion = false;
  }
  $effect(() => {
    void task;
    reset();
    return stopPolling;
  });

  function applyRun(r: ClaudeRun) {
    if (r.status === 'awaiting_input' && !shownQuestion) {
      shownQuestion = true;
      answer = '';
    }
    if (r.status !== 'awaiting_input') shownQuestion = false;
    run = r;
  }

  async function refreshRun() {
    if (runId === null) return;
    try {
      const r = await loadRun(runId);
      applyRun(r);
      if (TERMINAL.includes(r.status) || r.status === 'awaiting_input') stopPolling();
    } catch (e) {
      error = describeError(e);
      stopPolling();
    }
  }

  async function start() {
    if (!task) return;
    error = null;
    try {
      const accepted = await api.createClaudeRun({ task_id: task.id, mode: 'plan' });
      runId = accepted.run_id;
      run = { id: runId, task_id: task.id, status: 'queued' };
      await refreshRun();
      const rec = store.runs[runId];
      if (pollTimer === null && rec && !TERMINAL.includes(rec.status ?? '') && rec.status !== 'awaiting_input') startPolling();
    } catch (e) {
      error = describeError(e);
      toastError('Could not start the run', error);
    }
  }

  async function send(ev: SubmitEvent) {
    ev.preventDefault();
    const text = answer.trim();
    if (runId === null || text === '') return;
    error = null;
    try {
      const r = await api.answerClaudeRun(runId, text);
      if (r && r.status) applyRun(r);
      await refreshRun();
      if (!TERMINAL.includes(store.runs[runId]?.status ?? '') && store.runs[runId]?.status !== 'awaiting_input') startPolling();
    } catch (e) {
      error = describeError(e);
    }
  }

  async function cancel() {
    if (runId === null) return;
    error = null;
    try {
      await api.cancelClaudeRun(runId);
      await refreshRun();
    } catch (e) {
      error = describeError(e);
    }
  }

  // SSE run_status/run_completed land in the store; refresh the open run when its status changes.
  $effect(() => {
    const rec = runId === null ? null : store.runs[runId];
    if (rec && rec.status !== lastStatus) {
      lastStatus = rec.status ?? null;
      if (pollTimer === null) void refreshRun();
    }
  });
  // Toast the terminal outcome once.
  let toasted: number | null = null;
  $effect(() => {
    if (run && finished && toasted !== run.id) {
      toasted = run.id;
      (run.status === 'done' ? toastSuccess : toastError)(`Run ${run.id} ${run.status}`);
    }
  });

  const summary = $derived.by(() => {
    if (!run || !finished) return '';
    const r = run.result ?? {};
    if (run.status === 'failed') return 'Failed: ' + (run.error || r.error?.message || r.summary || 'unknown error');
    return r.summary || 'Done';
  });
</script>

<Dialog.Root open={task !== null} onOpenChange={(o) => { if (!o) { reset(); onclose(); } }}>
  <Dialog.Content class="sm:max-w-xl" data-testid="task-modal">
    <Dialog.Header>
      <Dialog.Title>{task?.title}</Dialog.Title>
      <Dialog.Description data-testid="task-modal-meta">{task?.status} / {task?.priority}</Dialog.Description>
    </Dialog.Header>

    {#if error}<p role="alert" class="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive" data-testid="run-error">{error}</p>{/if}
    {#if blocked && !run}<p class="text-sm text-warning">The token window is exhausted; the server may reject a new run until it resets.</p>{/if}
    {#if run}<p role="status" class="flex items-center gap-2 text-sm" data-testid="run-state">Run {run.id}: <Badge variant={run.status === 'failed' ? 'destructive' : run.status === 'done' ? 'default' : 'secondary'}>{run.status}</Badge></p>{/if}

    {#if awaiting}
      <form class="space-y-3 rounded-lg border bg-muted/40 p-3" onsubmit={send} data-testid="run-clarify">
        <p class="text-sm font-medium" data-testid="run-question">{first ? first.question : 'Claude needs more information.'}</p>
        {#if first?.options?.length}
          <ul class="flex flex-wrap gap-1.5" aria-label="Suggested answers">
            {#each first.options as opt (opt)}
              <li><Button type="button" variant="outline" size="sm" onclick={() => (answer = opt)}>{opt}</Button></li>
            {/each}
          </ul>
        {/if}
        <div class="grid gap-1.5"><Label for="run-answer">Your answer</Label><Input id="run-answer" bind:value={answer} required /></div>
        <Button type="submit" size="lg"><Send aria-hidden="true" />Send answer</Button>
      </form>
    {/if}

    {#if finished && run}
      <div class="space-y-2" data-testid="run-result">
        <p class="text-sm font-medium" data-testid="run-summary">{summary}</p>
        <pre class="max-h-60 overflow-auto rounded-lg border bg-muted/60 p-3 font-mono text-xs">{JSON.stringify(run.result ?? {}, null, 2)}</pre>
      </div>
    {/if}

    <Dialog.Footer class="gap-2">
      {#if run && !finished}<Button variant="outline" onclick={cancel} data-testid="run-cancel"><Ban aria-hidden="true" />Cancel run</Button>{/if}
      <Button onclick={start} disabled={run !== null && !finished} data-testid="run-start"><Sparkles aria-hidden="true" />Run with Claude</Button>
    </Dialog.Footer>
  </Dialog.Content>
</Dialog.Root>
