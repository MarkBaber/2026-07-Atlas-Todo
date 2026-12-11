<script lang="ts">
  import * as Popover from '$lib/components/ui/popover';
  import { Badge } from '$lib/components/ui/badge';

  let { features, max = 4, name }: { features: string[]; max?: number; name: string } = $props();
  const shown = $derived(features.slice(0, max));
  const rest = $derived(features.slice(max));
</script>

{#if features.length}
  <ul class="flex flex-wrap gap-1.5" aria-label="Features of {name}">
    {#each shown as f (f)}
      <li class="min-w-0 max-w-full">
        <Badge variant="secondary" class="h-6 max-w-[10.5rem] font-normal" title={f}>
          <span class="truncate">{f}</span>
        </Badge>
      </li>
    {/each}
    {#if rest.length}
      <li class="relative z-10">
        <Popover.Root>
          <Popover.Trigger
            class="inline-flex h-5 items-center rounded-full border border-dashed px-2 text-xs font-medium text-muted-foreground hover:bg-muted hover:text-foreground"
            aria-label="Show {rest.length} more features of {name}"
          >
            +{rest.length} more
          </Popover.Trigger>
          <Popover.Content class="w-80" align="start">
            <p class="text-xs font-medium text-muted-foreground">More features</p>
            <ul class="list-disc space-y-1 pl-4">
              {#each rest as f (f)}<li>{f}</li>{/each}
            </ul>
          </Popover.Content>
        </Popover.Root>
      </li>
    {/if}
  </ul>
{/if}
