<script lang="ts">
  import ExternalLink from 'lucide-svelte/icons/external-link';
  import LoaderCircle from 'lucide-svelte/icons/loader-circle';
  import * as Dialog from '$lib/components/ui/dialog';
  import { Button } from '$lib/components/ui/button';
  import { Badge } from '$lib/components/ui/badge';
  import { job, closeJob } from '$lib/apps.svelte';

  let logEl: HTMLPreElement | undefined = $state();
  $effect(() => {
    void job.log;
    if (logEl) logEl.scrollTop = logEl.scrollHeight;
  });
  const tone = $derived(job.status === 'success' ? 'default' : job.status === 'failed' || job.status.startsWith('failed') || job.status.startsWith('poll') ? 'destructive' : 'secondary');
</script>

<Dialog.Root open={job.open} onOpenChange={(o) => { if (!o) closeJob(); }}>
  <Dialog.Content class="sm:max-w-2xl" data-testid="job-panel">
    <Dialog.Header>
      <Dialog.Title id="job-title" class="capitalize">{job.title}</Dialog.Title>
      <Dialog.Description class="flex flex-wrap items-center gap-2">
        <span>GitLab job status</span>
        <Badge variant={tone} data-testid="job-status" role="status">
          {#if job.running}<LoaderCircle size={12} class="animate-spin motion-reduce:animate-none" aria-hidden="true" />{/if}{job.status}
        </Badge>
        {#if job.webUrl}
          <a class="inline-flex items-center gap-1 text-xs underline-offset-2 hover:underline" href={job.webUrl} target="_blank" rel="noopener" data-testid="job-link">job <ExternalLink size={12} aria-hidden="true" /></a>
        {/if}
      </Dialog.Description>
    </Dialog.Header>
    <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
    <pre
      bind:this={logEl}
      tabindex="0"
      aria-label="Job log"
      aria-live="polite"
      class="max-h-[50vh] min-h-32 overflow-auto whitespace-pre-wrap break-words rounded-lg border bg-muted/60 p-3 font-mono text-xs leading-relaxed"
      data-testid="job-log">{job.log || (job.running ? 'Waiting for output...' : 'No log output.')}</pre>
    <Dialog.Footer><Button variant="outline" onclick={closeJob} data-testid="job-close">Close</Button></Dialog.Footer>
  </Dialog.Content>
</Dialog.Root>
