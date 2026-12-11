<script lang="ts">
  import { pipelineTone } from '$lib/apps';
  import CircleCheck from 'lucide-svelte/icons/circle-check';
  import CircleX from 'lucide-svelte/icons/circle-x';
  import LoaderCircle from 'lucide-svelte/icons/loader-circle';
  import CircleDashed from 'lucide-svelte/icons/circle-dashed';

  let { status }: { status: string | null | undefined } = $props();
  const tone = $derived(pipelineTone(status));
</script>

<span
  class="inline-flex items-center gap-1 text-xs {tone === 'ok' ? 'text-success' : tone === 'bad' ? 'text-destructive' : 'text-muted-foreground'}"
  data-testid="pipeline-status"
  title="Latest pipeline on main: {status ?? 'none'}"
>
  {#if tone === 'ok'}<CircleCheck size={13} aria-hidden="true" />{:else if tone === 'bad'}<CircleX size={13} aria-hidden="true" />{:else if tone === 'run'}<LoaderCircle size={13} class="animate-spin motion-reduce:animate-none" aria-hidden="true" />{:else}<CircleDashed size={13} aria-hidden="true" />{/if}
  <span>pipeline {status ?? 'none'}</span>
</span>
