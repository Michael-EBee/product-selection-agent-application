import type { components } from './api-schema';

export type Identity = components['schemas']['SessionView'];
export type LoginInput = components['schemas']['Login'];
export type Scope = components['schemas']['ScopeChange']['scope'];
export type Workspace = components['schemas']['WorkspaceView'];
export type DataVersion = components['schemas']['VersionView'];
export type ImportFile = components['schemas']['UploadFile'];
export type ImportIssue = components['schemas']['IssueView'];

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
  versions: (scope: Scope, offset = 0, signal?: AbortSignal) => request<components['schemas']['VersionPage']>(`/workspaces/${scope}/versions?offset=${offset}`, { signal }),
  version: (scope: Scope, id: string, signal?: AbortSignal) => request<DataVersion>(`/workspaces/${scope}/versions/${id}`, { signal }),
  records: (scope: Scope, id: string, group: string, offset: number, signal?: AbortSignal) => request<components['schemas']['RecordPage']>(`/workspaces/${scope}/versions/${id}/records/${group}?offset=${offset}`, { signal }),
  contextReports: (scope: Scope, id: string, signal?: AbortSignal) => request<components['schemas']['ContextReportView'][]>(`/workspaces/${scope}/versions/${id}/context-checks`, { signal }),
  async upload(scope: Scope, entries: { file: File; kind: ImportFile['kind'] }[], csrf: string): Promise<DataVersion> {
    const path = `/workspaces/${scope}/versions`;
    const version = await write<DataVersion>(path, { files: entries.map(({ file, kind }) => ({ name: file.name, size: file.size, kind })) }, csrf);
    for (let i = 0; i < entries.length; i++) {
      await request(`${path}/${version.id}/files/${version.files[i].id}`, { method: 'PUT',
        headers: { 'Content-Type': 'application/octet-stream', 'X-CSRF-Token': csrf }, body: entries[i].file });
    }
    return write<DataVersion>(`${path}/${version.id}/complete`, {}, csrf);
  },
};
