<script lang="ts">
  import { onMount } from 'svelte';
  import TopBar from './components/TopBar.svelte';
  import Home from './components/Home.svelte';
  import ProjectView from './components/ProjectView.svelte';
  import SettingsView from './components/SettingsView.svelte';
  import AchievementsView from './components/AchievementsView.svelte';
  import Toaster from './components/Toaster.svelte';
  import { parseRoute } from './lib/router';
  import { connectEvents, refreshAll } from './lib/store.svelte';

  let route = $state(parseRoute(location.hash));

  onMount(() => {
    const onHash = () => {
      route = parseRoute(location.hash);
      window.scrollTo({ top: 0 });
    };
    window.addEventListener('hashchange', onHash);
    void refreshAll();
    const stop = connectEvents();
    return () => {
      window.removeEventListener('hashchange', onHash);
      stop();
    };
  });
</script>

<a href="#main" class="sr-only z-50 rounded-lg bg-primary px-3 py-2 text-primary-foreground focus:not-sr-only focus:fixed focus:left-3 focus:top-3" onclick={(e) => { e.preventDefault(); document.getElementById('main')?.focus(); }}>Skip to content</a>
<TopBar {route} />
<main id="main" tabindex="-1" class="mx-auto max-w-7xl px-4 py-8 outline-none sm:px-6" data-testid="outlet">
  {#if route.name === 'home'}
    <Home />
  {:else if route.name === 'project'}
    <ProjectView slug={route.slug} />
  {:else if route.name === 'settings'}
    <SettingsView />
  {:else if route.name === 'achievements'}
    <AchievementsView />
  {:else}
    <p class="text-muted-foreground">Page not found. <a class="underline" href="#/">Back to Atlas</a></p>
  {/if}
</main>
<Toaster />
