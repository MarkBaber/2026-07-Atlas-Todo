<script lang="ts">
  import Gauge from 'lucide-svelte/icons/gauge';
  import * as Popover from '$lib/components/ui/popover';
  import { compact, formatCountdown } from '$lib/format';
  import { STATE_LABEL, tokenLevel } from '$lib/token';
  import { refreshAll, store } from '$lib/store.svelte';

  const TICK_MS = 1000;
  let now = $state(Date.now());
  let refetchedFor: string | null = null;

  $effect(() => {
    const t = setInterval(() => (now = Date.now()), TICK_MS);
    return () => clearInterval(t);
  });

  const tokens = $derived(store.tokens);
  const level = $derived(tokens ? tokenLevel(tokens) : null);
  const countdown = $derived(tokens ? formatCountdown(tokens.reset_eta, now) : '');
  const pct = $derived(tokens && tokens.budget > 0 ? Math.min(100, Math.max(0, (100 * tokens.window_usage) / tokens.budget)) : 0);

  // Reset time passed without a token_window_reset event: ask the API once for fresh state.
  $effect(() => {
    if (level === 'block' && tokens?.reset_eta && now >= Date.parse(tokens.reset_eta) && refetchedFor !== tokens.reset_eta) {
      refetchedFor = tokens.reset_eta;
      void refreshAll();
    }
  });
  const bar = { ok: 'bg-primary', warn: 'bg-warning', block: 'bg-destructive' } as const;
</script>

<div data-token-widget data-level={level ?? 'unknown'} data-testid="token-widget">
  <Popover.Root>
    <Popover.Trigger
      class="inline-flex h-9 items-center gap-2 rounded-lg border bg-card px-2.5 text-xs hover:bg-muted"
      aria-label={tokens ? `Token budget: ${tokens.window_usage} of ${tokens.budget} used, estimated. ${STATE_LABEL[level!]}` : 'Token budget loading'}
    >
      <Gauge size={15} class="text-muted-foreground" aria-hidden="true" />
      {#if tokens && level}
        <span class="font-medium tabular-nums" data-token-usage>{compact(tokens.window_usage)} / {compact(tokens.budget)}</span>
        <span class="hidden h-1.5 w-16 overflow-hidden rounded-full bg-muted sm:block" aria-hidden="true"><span class="block h-full rounded-full transition-[width] {bar[level]}" style:width="{pct}%"></span></span>
        {#if countdown && level !== 'ok'}<span class="hidden tabular-nums text-muted-foreground md:inline">{countdown}</span>{/if}
      {:else}
        <span class="text-muted-foreground">Tokens…</span>
      {/if}
    </Popover.Trigger>
    <Popover.Content align="end" class="w-72">
      <div class="flex items-center justify-between">
        <p class="text-sm font-medium">Token budget</p>
        <span class="rounded-full bg-muted px-2 py-0.5 text-[10px] uppercase tracking-wide text-muted-foreground" data-token-estimated>estimated</span>
      </div>
      {#if tokens && level}
        <p class="text-sm" data-token-state>{STATE_LABEL[level]}</p>
        <progress class="sr-only" data-token-meter max={Math.max(tokens.budget, 1)} value={Math.max(0, tokens.window_usage)}></progress>
        <div class="h-2 overflow-hidden rounded-full bg-muted" aria-hidden="true"><div class="h-full rounded-full {bar[level]}" style:width="{pct}%"></div></div>
        <p class="text-xs text-muted-foreground"><span data-token-usage>{tokens.window_usage} of {tokens.budget} tokens used (estimated)</span> · <span data-token-remaining>{Math.max(0, tokens.remaining)} left</span></p>
        {#if countdown}<p class="text-xs text-muted-foreground" data-token-countdown>Window resets in {countdown}</p>{/if}
      {:else}
        <p class="text-sm text-muted-foreground">Loading token status…</p>
      {/if}
    </Popover.Content>
  </Popover.Root>
</div>
