<script lang="ts">
  import Sun from 'lucide-svelte/icons/sun';
  import Moon from 'lucide-svelte/icons/moon';
  import Monitor from 'lucide-svelte/icons/monitor';
  import Compass from 'lucide-svelte/icons/compass';
  import Trophy from 'lucide-svelte/icons/trophy';
  import Settings from 'lucide-svelte/icons/settings';
  import TokenWidget from './TokenWidget.svelte';
  import { applyTheme, loadTheme, nextTheme, type Theme } from '$lib/theme';
  import type { Route } from '$lib/router';

  let { route }: { route: Route } = $props();
  let theme: Theme = $state(loadTheme());
  function toggle() {
    theme = nextTheme(theme);
    applyTheme(theme);
  }
  const link = 'inline-flex h-9 items-center gap-1.5 rounded-lg px-2.5 text-sm font-medium text-muted-foreground hover:bg-muted hover:text-foreground aria-[current=page]:bg-secondary aria-[current=page]:text-foreground';
</script>

<header class="sticky top-0 z-30 border-b bg-background/80 backdrop-blur supports-[backdrop-filter]:bg-background/70">
  <div class="mx-auto flex h-14 max-w-7xl items-center gap-2 px-4 sm:px-6">
    <a href="#/" class="mr-2 inline-flex items-center gap-2 rounded-lg text-base font-semibold tracking-tight" aria-label="Atlas">
      <span class="grid size-7 place-items-center rounded-lg bg-primary text-primary-foreground" aria-hidden="true"><Compass size={16} /></span>
      <span>Atlas</span>
    </a>
    <nav class="flex items-center gap-0.5" aria-label="Main">
      <a href="#/achievements" class={link} aria-current={route.name === 'achievements' ? 'page' : undefined} aria-label="Achievements"><Trophy size={16} aria-hidden="true" /><span class="hidden sm:inline">Achievements</span></a>
      <a href="#/settings" class={link} aria-current={route.name === 'settings' ? 'page' : undefined} aria-label="Settings"><Settings size={16} aria-hidden="true" /><span class="hidden sm:inline">Settings</span></a>
    </nav>
    <div class="ml-auto flex items-center gap-2">
      <TokenWidget />
      <button
        type="button"
        onclick={toggle}
        aria-label="Theme: {theme} (click to change)"
        title="Theme: {theme}"
        class="inline-flex size-9 items-center justify-center rounded-lg border bg-card hover:bg-muted"
        data-testid="theme-toggle"
      >
        {#if theme === 'light'}<Sun size={16} />{:else if theme === 'dark'}<Moon size={16} />{:else}<Monitor size={16} />{/if}
      </button>
    </div>
  </div>
</header>
