import type { components } from './api-schema';

export type Identity = components['schemas']['SessionView'];
export type LoginInput = components['schemas']['Login'];
export type Scope = components['schemas']['ScopeChange']['scope'];
export type Workspace = components['schemas']['WorkspaceView'];

export class ApiError extends Error {
  constructor(public status: number, public code: string) { super(code); }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(`/api${path}`, { credentials: 'same-origin', ...options });
  if (!response.ok) {
    const body: components['schemas']['ErrorView'] = await response.json();
    throw new ApiError(response.status, body.code);
  }
  return response.status === 204 ? undefined as T : response.json();
}

function write<T>(path: string, body: unknown, csrf?: string): Promise<T> {
  return request<T>(path, { method: 'POST', headers: { 'Content-Type': 'application/json',
    ...(csrf ? { 'X-CSRF-Token': csrf } : {}) }, body: JSON.stringify(body) });
}

export const api = {
  async session(signal?: AbortSignal): Promise<Identity | null> {
    try { return await request<Identity>('/session', { signal }); }
    catch (error) { if (error instanceof ApiError && error.status === 401) return null; throw error; }
  },
  login: (input: LoginInput) => write<Identity>('/session/login', input),
  logout: (csrf: string) => write<void>('/session/logout', {}, csrf),
  scope: (scope: Scope, csrf: string) => write<Identity>('/session/scope', { scope }, csrf),
  workspace: (scope: Scope, signal?: AbortSignal) => request<Workspace>(`/workspaces/${scope}`, { signal }),
};
