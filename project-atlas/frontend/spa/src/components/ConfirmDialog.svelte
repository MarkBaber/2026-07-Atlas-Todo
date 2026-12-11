<script lang="ts">
  import * as AlertDialog from '$lib/components/ui/alert-dialog';
  import { confirmText, type Action } from '$lib/apps';
  import type { AppInfo } from '$lib/types';

  let {
    pending,
    onconfirm,
    oncancel,
  }: { pending: { app: AppInfo; action: Action } | null; onconfirm: () => void; oncancel: () => void } = $props();
</script>

<AlertDialog.Root open={pending !== null} onOpenChange={(o) => { if (!o) oncancel(); }}>
  <AlertDialog.Content data-testid="confirm-dialog">
    <AlertDialog.Header>
      <AlertDialog.Title>{pending ? confirmText(pending.app, pending.action) : ''}</AlertDialog.Title>
      <AlertDialog.Description>
        {pending?.action === 'promote'
          ? 'This plays the hl:promote GitLab job and deploys main to production.'
          : 'This plays the hl:rollback GitLab job and redeploys the previous version.'}
      </AlertDialog.Description>
    </AlertDialog.Header>
    <AlertDialog.Footer>
      <AlertDialog.Cancel>Cancel</AlertDialog.Cancel>
      <AlertDialog.Action onclick={onconfirm} data-testid="confirm-action">
        {pending?.action === 'rollback' ? 'Roll back' : 'Promote'}
      </AlertDialog.Action>
    </AlertDialog.Footer>
  </AlertDialog.Content>
</AlertDialog.Root>
