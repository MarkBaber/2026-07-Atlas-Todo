<script lang="ts">
  import CircleCheck from 'lucide-svelte/icons/circle-check';
  import CircleX from 'lucide-svelte/icons/circle-x';
  import Info from 'lucide-svelte/icons/info';
  import X from 'lucide-svelte/icons/x';
  import { dismiss, toasts } from '$lib/toast.svelte';
  import { store } from '$lib/store.svelte';
  import { toastSuccess } from '$lib/toast.svelte';

  const BADGE_LABELS: Record<string, string> = {
    first_blood: 'First blood', decathlon: 'Decathlon', half_century: 'Half century', double_century: 'Double century',
    week_streak: 'Week streak', monk: 'Monk', delegator: 'Delegator', finisher: 'Finisher', archivist: 'Archivist',
  };
  let last: unknown = null;
  $effect(() => {
    const b = store.badgeToast;
    if (b && b !== last) {
      last = b;
      toastSuccess('Badge unlocked', BADGE_LABELS[b.key] ?? b.key);
    }
  });
</script>

<div class="pointer-events-none fixed inset-x-0 bottom-0 z-[100] flex flex-col items-center gap-2 p-4 sm:items-end" role="region" aria-label="Notifications">
  <div role="status" aria-live="polite" class="flex w-full max-w-sm flex-col gap-2">
    {#each toasts.items as t (t.id)}
      <div class="pointer-events-auto flex items-start gap-3 rounded-xl border bg-popover p-3 text-sm text-popover-foreground shadow-lg animate-in fade-in slide-in-from-bottom-2" data-testid="toast" data-kind={t.kind}>
        {#if t.kind === 'success'}<CircleCheck size={18} class="mt-0.5 shrink-0 text-success" aria-hidden="true" />{:else if t.kind === 'error'}<CircleX size={18} class="mt-0.5 shrink-0 text-destructive" aria-hidden="true" />{:else}<Info size={18} class="mt-0.5 shrink-0 text-primary" aria-hidden="true" />{/if}
        <div class="min-w-0 flex-1"><p class="font-medium">{t.title}</p>{#if t.description}<p class="break-words text-muted-foreground">{t.description}</p>{/if}</div>
        <button type="button" class="rounded p-0.5 text-muted-foreground hover:text-foreground" aria-label="Dismiss notification" onclick={() => dismiss(t.id)}><X size={14} /></button>
      </div>
    {/each}
  </div>
</div>
