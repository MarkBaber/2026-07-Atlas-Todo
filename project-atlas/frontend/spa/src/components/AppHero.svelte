<script lang="ts">
  import { fallbackArt, imageSrc } from '$lib/apps';
  import { cn } from '$lib/utils';
  import type { AppInfo } from '$lib/types';

  let { app, class: className = '' }: { app: AppInfo; class?: string } = $props();
  let failed = $state(false);
  const src = $derived(imageSrc(app.image_url));
  const art = $derived(fallbackArt(app.name));
</script>

<div class={cn('relative aspect-[1200/630] w-full overflow-hidden bg-muted', className)} data-testid="app-hero">
  {#if src && !failed}
    <img {src} alt="" loading="lazy" class="size-full object-cover" onerror={() => (failed = true)} />
  {:else}
    <div class="grid size-full place-items-center" style:background={art.background} data-testid="hero-fallback">
      <span class="select-none text-5xl font-semibold text-white/90 drop-shadow-sm" aria-hidden="true">{art.initial}</span>
    </div>
  {/if}
  <div class="pointer-events-none absolute inset-0 ring-1 ring-inset ring-black/5 dark:ring-white/10"></div>
</div>
