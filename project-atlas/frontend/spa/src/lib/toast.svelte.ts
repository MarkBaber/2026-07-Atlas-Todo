// Minimal toast store; rendered by components/Toaster.svelte (role=status live region).
export type ToastKind = 'success' | 'error' | 'info';
export interface Toast { id: number; kind: ToastKind; title: string; description?: string }

export const toasts = $state<{ items: Toast[] }>({ items: [] });
let seq = 0;

export function dismiss(id: number): void {
  toasts.items = toasts.items.filter((t) => t.id !== id);
}

export function toast(kind: ToastKind, title: string, description?: string, ms = 5000): number {
  const id = ++seq;
  toasts.items = [...toasts.items.slice(-3), { id, kind, title, description }];
  if (ms > 0) setTimeout(() => dismiss(id), ms);
  return id;
}
export const toastSuccess = (t: string, d?: string) => toast('success', t, d);
export const toastError = (t: string, d?: string) => toast('error', t, d, 8000);
export const toastInfo = (t: string, d?: string) => toast('info', t, d);
