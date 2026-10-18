import type { components } from './api-schema';

export type Identity = components['schemas']['SessionView'];
export type LoginInput = components['schemas']['Login'];
export type Scope = components['schemas']['ScopeChange']['scope'];
export type Workspace = components['schemas']['WorkspaceView'];
export type DataVersion = components['schemas']['VersionView'];
export type ImportFile = components['schemas']['UploadFile'];
export type ImportIssue = components['schemas']['IssueView'];
export type Analysis = components['schemas']['AnalysisView'];
export type AnalysisInput = components['schemas']['AnalysisInput'];
export type WindowResult = components['schemas']['WindowResult'];
export type ResultDetail = components['schemas']['ResultDetail'];
export type ContractVersion = NonNullable<components['schemas']['UploadManifest']['contract_version']>;
export type ReviewInput = components['schemas']['ReviewInput'];
export type ReviewView = components['schemas']['ReviewView'];
export type Submission = components['schemas']['SubmissionView'];
export type CommandResult = components['schemas']['CommandResult'];
export type AnalysisCommandResult = components['schemas']['AnalysisCommandResult'];
export type ScenarioInput = components['schemas']['ScenarioInput'];
export type ScenarioView = components['schemas']['ScenarioView'];
export type ScenarioPreview = components['schemas']['ScenarioPreview'];
export type StoragePlan = components['schemas']['StoragePlan'];
export type AiRequest = components['schemas']['AiRequestView'];
export type QuestionInput = components['schemas']['QuestionInput'];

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
  aiStatus: (scope:Scope,signal?:AbortSignal) => request<components['schemas']['AiStatus']>(`/workspaces/${scope}/ai/status`,{signal}),
  conversation: (scope:Scope,id:string,offset:number,signal?:AbortSignal) => request<components['schemas']['ConversationView']>(`/workspaces/${scope}/analyses/${id}/conversation?offset=${offset}`,{signal}),
  question: (scope:Scope,id:string,body:QuestionInput,csrf:string) => write<AiRequest>(`/workspaces/${scope}/analyses/${id}/questions`,body,csrf),
  aiRequest: (scope:Scope,id:string,signal?:AbortSignal) => request<AiRequest>(`/workspaces/${scope}/ai/requests/${id}`,{signal}),
  retryAi: (scope:Scope,id:string,key:string,language:'zh'|'en',csrf:string) => write<AiRequest>(`/workspaces/${scope}/ai/requests/${id}/retry`,{request_key:key,language},csrf),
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
  sourceReviews: (scope:Scope, version:string, source:string, offset:number, signal?:AbortSignal) => request<components['schemas']['ReviewPage']>(`/workspaces/${scope}/versions/${version}/sources/${source}/reviews?offset=${offset}`, {signal}),
  reviewSource: (scope:Scope, version:string, source:string, body:ReviewInput, csrf:string) => write<CommandResult>(`/workspaces/${scope}/versions/${version}/sources/${source}/reviews`, body, csrf),
  candidateHistory: (scope:Scope, analysis:string, sku:string, window:7|30, offset:number, signal?:AbortSignal) => request<components['schemas']['CandidateHistory']>(`/workspaces/${scope}/analyses/${analysis}/candidates?sku=${encodeURIComponent(sku)}&window=${window}&offset=${offset}`, {signal}),
  submitCandidate: (scope:Scope, body:components['schemas']['SubmitInput'], csrf:string) => write<CommandResult>(`/workspaces/${scope}/submissions`, body, csrf),
  submissions: (scope:Scope, status:string, offset:number, signal?:AbortSignal) => request<components['schemas']['SubmissionPage']>(`/workspaces/${scope}/submissions?offset=${offset}${status ? `&status=${status}` : ''}`, {signal}),
  submission: (scope:Scope, id:string, signal?:AbortSignal) => request<Submission>(`/workspaces/${scope}/submissions/${id}`, {signal}),
  withdraw: (scope:Scope, id:string, body:components['schemas']['WithdrawInput'], csrf:string) => write<CommandResult>(`/workspaces/${scope}/submissions/${id}/withdraw`, body, csrf),
  decide: (scope:Scope, id:string, body:components['schemas']['DecisionInput'], csrf:string) => write<CommandResult>(`/workspaces/${scope}/submissions/${id}/decide`, body, csrf),
  analyze: (scope: Scope, body: AnalysisInput, csrf: string) => write<Analysis>(`/workspaces/${scope}/analyses`, body, csrf),
  supplyPlans: (scope:Scope, id:string, sku:string, signal?:AbortSignal) => request<components['schemas']['SupplyPlanView'][]>(`/workspaces/${scope}/analyses/${id}/supply-plans?sku=${encodeURIComponent(sku)}`,{signal}),
  scenarioPreview: (scope:Scope,id:string,body:ScenarioInput,csrf:string) => write<ScenarioPreview>(`/workspaces/${scope}/analyses/${id}/scenario-preview`,body,csrf),
  saveScenario: (scope:Scope,id:string,body:components['schemas']['ScenarioSave'],csrf:string) => write<Analysis>(`/workspaces/${scope}/analyses/${id}/scenarios`,body,csrf),
  worker: (scope:Scope,signal?:AbortSignal) => request<components['schemas']['WorkerView']>(`/workspaces/${scope}/worker`,{signal}),
  analysisCommand: (scope:Scope,id:string,action:'cancel'|'retry',key:string,csrf:string) => write<AnalysisCommandResult>(`/workspaces/${scope}/analyses/${id}/${action}`,{request_key:key},csrf),
  analyses: (scope: Scope, version: string, offset: number, signal?: AbortSignal) => request<components['schemas']['AnalysisPage']>(`/workspaces/${scope}/analyses?version_id=${encodeURIComponent(version)}&offset=${offset}`, { signal }),
  analysis: (scope: Scope, id: string, signal?: AbortSignal) => request<Analysis>(`/workspaces/${scope}/analyses/${id}`, { signal }),
  analysisResults: (scope: Scope, id: string, window: 7 | 30, offset: number, kind: 'listed' | 'new', signal?: AbortSignal) => request<components['schemas']['ResultsPage']>(`/workspaces/${scope}/analyses/${id}/results?window=${window}&offset=${offset}&kind=${kind}`, { signal }),
  analysisSku: (scope: Scope, id: string, sku: string, signal?: AbortSignal) => request<ResultDetail>(`/workspaces/${scope}/analyses/${id}/sku?sku=${encodeURIComponent(sku)}`, { signal }),
  async analysisProducts(scope: Scope, version: string, signal?: AbortSignal) {
    const choices = new Map<string, { title: string; status: string }>();
    let offset = 0;
    while (true) {
      const page = await api.records(scope, version, 'products', offset, signal);
      for (const row of page.records) {
        const v = row.values as Record<string, unknown>;
        choices.set(String(v.sku), { title: String(v.title || v.sku), status: String(v.listing_status ?? '') });
      }
      offset += page.records.length;
      if (offset >= page.total) break;
      if (!page.records.length) throw new ApiError(503, 'storage_unavailable');
    }
    return Array.from(choices, ([sku, info]) => ({ sku, ...info }));
  },
  async upload(scope: Scope, entries: { file: File; kind: ImportFile['kind'] }[], csrf: string, contract: ContractVersion = 'selection-input-v1'): Promise<DataVersion> {
    const path = `/workspaces/${scope}/versions`;
    const version = await write<DataVersion>(path, { contract_version: contract, files: entries.map(({ file, kind }) => ({ name: file.name, size: file.size, kind })) }, csrf);
    for (let i = 0; i < entries.length; i++) {
      await request(`${path}/${version.id}/files/${version.files[i].id}`, { method: 'PUT',
        headers: { 'Content-Type': 'application/octet-stream', 'X-CSRF-Token': csrf }, body: entries[i].file });
    }
    return write<DataVersion>(`${path}/${version.id}/complete`, {}, csrf);
  },
};
