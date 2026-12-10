<script lang="ts">
  import Sun from 'lucide-svelte/icons/sun';
  import Moon from 'lucide-svelte/icons/moon';
  import Monitor from 'lucide-svelte/icons/monitor';
  import { applyTheme, loadTheme, nextTheme, type Theme } from './lib/theme';
  import { parseRoute } from './lib/router';

  let theme: Theme = $state(loadTheme());
  let route = $state(parseRoute(location.hash));

  $effect(() => {
    const onHash = () => (route = parseRoute(location.hash));
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  });

  function toggle() {
    theme = nextTheme(theme);
    applyTheme(theme);
  }
</script>

<header class="flex items-center justify-between border-b border-border bg-card px-4 py-3">
  <a href="#/" class="text-lg font-semibold tracking-tight">Atlas</a>
  <button
    type="button"
    onclick={toggle}
    aria-label="Theme: {theme} (click to change)"
    class="rounded-lg p-2 hover:bg-muted"
    data-testid="theme-toggle"
  >
    {#if theme === 'light'}<Sun size={18} />{:else if theme === 'dark'}<Moon size={18} />{:else}<Monitor size={18} />{/if}
  </button>
</header>

<main class="mx-auto max-w-6xl p-4" data-testid="outlet">
  {#if route.name === 'home'}
    <h1 class="text-2xl font-semibold">Atlas</h1>
    <p class="text-muted-foreground">New frontend scaffold. The catalogue homepage lands in the next step.</p>
  {:else}
    <p class="text-muted-foreground">Route: {route.name}</p>
  {/if}
</main>
