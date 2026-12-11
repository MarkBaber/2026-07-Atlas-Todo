<script lang="ts">
  let { percent, size = 44 }: { percent: number; size?: number } = $props();
  const R = 18;
  const C = 2 * Math.PI * R;
  const clamped = $derived(Math.min(100, Math.max(0, percent)));
</script>

<svg viewBox="0 0 44 44" width={size} height={size} class="shrink-0" role="img" aria-label="{Math.round(clamped)} percent complete" data-testid="progress-ring">
  <circle cx="22" cy="22" r={R} fill="none" stroke-width="4" class="stroke-muted" />
  <circle
    cx="22" cy="22" r={R} fill="none" stroke-width="4" stroke-linecap="round"
    class="stroke-primary transition-[stroke-dasharray] duration-500 motion-reduce:transition-none"
    stroke-dasharray="{(C * clamped) / 100} {C}"
    transform="rotate(-90 22 22)"
  />
  <text x="22" y="22" text-anchor="middle" dominant-baseline="central" class="fill-foreground text-[11px] font-semibold">{Math.round(clamped)}</text>
</svg>
