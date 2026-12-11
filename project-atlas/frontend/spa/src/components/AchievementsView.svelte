<script lang="ts">
  import Award from 'lucide-svelte/icons/award';
  import { Skeleton } from '$lib/components/ui/skeleton';
  import { store } from '$lib/store.svelte';

  const BADGE_LABELS: Record<string, string> = {
    first_blood: 'First blood', decathlon: 'Decathlon', half_century: 'Half century', double_century: 'Double century',
    week_streak: 'Week streak', monk: 'Monk', delegator: 'Delegator', finisher: 'Finisher', archivist: 'Archivist',
  };
  const labelFor = (k: string) => (Object.prototype.hasOwnProperty.call(BADGE_LABELS, k) ? BADGE_LABELS[k] : k);
  function fmt(iso: string) {
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? '' : d.toLocaleDateString();
  }
</script>

<div class="space-y-5" data-testid="achievements-view">
  <h1 class="text-2xl font-semibold tracking-tight">Achievements</h1>
  {#if store.achievements === null}
    <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3" aria-busy="true">{#each [0, 1, 2] as i (i)}<Skeleton class="h-20 rounded-xl" />{/each}</div>
  {:else if store.achievements.length === 0}
    <div class="flex flex-col items-center gap-2 rounded-xl border border-dashed p-10 text-center" data-testid="achievements-empty"><Award class="size-7 text-muted-foreground" aria-hidden="true" /><p class="font-medium">No badges yet.</p><p class="text-sm text-muted-foreground">Complete tasks to unlock your first one.</p></div>
  {:else}
    <ul class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3" id="achievement-grid">
      {#each store.achievements as a (a.id)}
        <li class="flex items-center gap-3 rounded-xl border bg-card p-4 shadow-xs" data-testid="badge-card">
          <span class="grid size-10 place-items-center rounded-full bg-accent text-accent-foreground" aria-hidden="true"><Award size={20} /></span>
          <div class="min-w-0"><strong class="block truncate text-sm">{labelFor(a.key)}</strong><time class="text-xs text-muted-foreground" datetime={a.unlocked_at}>{fmt(a.unlocked_at)}</time></div>
        </li>
      {/each}
    </ul>
  {/if}
</div>
