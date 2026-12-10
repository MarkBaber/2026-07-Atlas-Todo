import type { paths } from './api-types';

export type { paths };

export class ApiError extends Error {
  constructor(public status: number, public problem: unknown) {
    super(`API ${status}`);
  }
}

/** Typed GET: the path must exist in contracts/openapi.yaml with a GET operation. */
export async function apiGet<P extends keyof paths>(
  path: P,
  init?: RequestInit,
): Promise<paths[P] extends { get: { responses: { 200: { content: { 'application/json': infer R } } } } } ? R : unknown> {
  const res = await fetch(path as string, { ...init, headers: { accept: 'application/json' } });
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, body);
  return body;
}
