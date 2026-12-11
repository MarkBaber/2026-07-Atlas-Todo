<script lang="ts">
  import { cn } from '$lib/utils';
  import type { Health } from '$lib/types';

  let { health, class: className = '' }: { health: Health; class?: string } = $props();
  const tone = { up: 'bg-success', error: 'bg-warning', down: 'bg-destructive' } as const;
</script>

<span
  class={cn('relative inline-flex size-2.5 shrink-0 rounded-full', tone[health], className)}
  data-health={health}
  data-testid="health-dot"
  role="img"
  aria-label="Health: {health}"
>
  {#if health === 'up'}<span class="absolute inset-0 animate-ping rounded-full bg-success opacity-40 motion-reduce:hidden"></span>{/if}
</span>
