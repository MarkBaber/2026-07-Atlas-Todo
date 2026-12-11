<script lang="ts">
  import Plus from 'lucide-svelte/icons/plus';
  import * as Dialog from '$lib/components/ui/dialog';
  import { Button } from '$lib/components/ui/button';
  import { Input } from '$lib/components/ui/input';
  import { Textarea } from '$lib/components/ui/textarea';
  import { Label } from '$lib/components/ui/label';
  import { startNewApp } from '$lib/apps.svelte';

  let open = $state(false);
  let name = $state('');
  let title = $state('');
  let port = $state('');
  let brief = $state('');
  let busy = $state(false);

  async function submit(ev: SubmitEvent) {
    ev.preventDefault();
    busy = true;
    const body: { name: string; title?: string; port?: number; brief?: string } = { name: name.trim() };
    if (title.trim()) body.title = title.trim();
    if (port.trim()) body.port = Number(port);
    if (brief.trim()) body.brief = brief.trim();
    const ok = await startNewApp(body);
    busy = false;
    if (ok) {
      open = false;
      name = title = port = brief = '';
    }
  }
</script>

<Dialog.Root bind:open>
  <Dialog.Trigger>
    {#snippet child({ props })}
      <Button {...props} variant="outline" size="lg" data-testid="new-app-toggle"><Plus aria-hidden="true" />New app</Button>
    {/snippet}
  </Dialog.Trigger>
  <Dialog.Content class="sm:max-w-lg">
    <Dialog.Header>
      <Dialog.Title>New app</Dialog.Title>
      <Dialog.Description>Plays the homelab hl:new-app job. The name becomes the app's hostname.</Dialog.Description>
    </Dialog.Header>
    <form class="grid gap-3" onsubmit={submit} id="new-app-form">
      <div class="grid gap-1.5"><Label for="new-app-name">Name</Label><Input id="new-app-name" bind:value={name} required pattern={'[a-z][a-z0-9\\-]{1,30}'} maxlength={31} placeholder="my-app" /></div>
      <div class="grid gap-1.5"><Label for="new-app-title">Title</Label><Input id="new-app-title" bind:value={title} maxlength={100} /></div>
      <div class="grid gap-1.5"><Label for="new-app-port">Port</Label><Input id="new-app-port" type="number" bind:value={port} min={1} max={65535} /></div>
      <div class="grid gap-1.5"><Label for="new-app-brief">Brief</Label><Textarea id="new-app-brief" bind:value={brief} rows={4} maxlength={8000} /></div>
      <Dialog.Footer><Button type="submit" disabled={busy}>Create app</Button></Dialog.Footer>
    </form>
  </Dialog.Content>
</Dialog.Root>
