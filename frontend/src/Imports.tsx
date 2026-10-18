import { useEffect, useState } from 'react';
import { Alert, Button, Card, Descriptions, Pagination, Select, Space, Spin, Table, Tag, Typography } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, ApiError, type DataVersion, type Identity, type ImportFile, type ImportIssue, type ContractVersion } from './api';
import type { Messages } from './i18n';
import { Analyses } from './Analyses';

const groups = ['products', 'sales', 'inventory', 'costs', 'sources'] as const;
const active = (v: DataVersion) => ['queued', 'validating'].includes(v.status);

export function Imports({ identity, t, expired }: { identity: Identity; t: Messages; expired: () => void }) {
  const cache = useQueryClient();
  const scope = identity.scope;
  const key = ['imports', identity.username, scope];
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<string>();
  const [mode, setMode] = useState<'workbook' | 'csv'>('workbook');
  const [contract, setContract] = useState<ContractVersion>('selection-input-v1');
  const templatePrefix = contract === 'selection-input-v2' ? 'v2-' : '';
  const [files, setFiles] = useState<Partial<Record<ImportFile['kind'], File[]>>>({});
  const listing = useQuery({ queryKey: [...key, 'list', offset], queryFn: ({ signal }) => api.versions(scope, offset, signal),
    refetchInterval: query => query.state.data?.versions.some(active) ? 1000 : false });
  const detail = useQuery({ queryKey: [...key, 'version', selected], enabled: !!selected,
    queryFn: ({ signal }) => api.version(scope, selected!, signal),
    refetchInterval: query => query.state.data && active(query.state.data) ? 1000 : false });
  const upload = useMutation({ mutationFn: () => api.upload(scope,
    [...(mode === 'workbook' ? ['workbook'] as const : groups), 'attachment' as const].flatMap(kind =>
      (files[kind] ?? []).map(file => ({ kind, file }))), identity.csrf_token, contract),
    onSuccess: version => { setSelected(version.id); setOffset(0); },
    onSettled: () => { void cache.invalidateQueries({ queryKey: key }); } });
  const error = upload.error ?? listing.error ?? detail.error;
  useEffect(() => { if (error instanceof ApiError && error.status === 401) expired(); }, [error]);
  const errorMessage = error instanceof ApiError && error.code in t ? t[error.code as keyof Messages] : t.unavailable;

  function picker(kind: ImportFile['kind']) {
    return <label key={kind} className="file-picker">{t[kind]}<input aria-label={t[kind]} type="file"
      accept={kind === 'workbook' ? '.xlsx' : kind === 'attachment' ? undefined : '.csv'} multiple={kind === 'attachment'}
      disabled={upload.isPending} onChange={event => setFiles(old => ({ ...old, [kind]: Array.from(event.target.files ?? []) }))} /></label>;
  }
  const complete = mode === 'workbook' ? !!files.workbook?.length : groups.every(g => files[g]?.length);
  return <>
    <Card className="feedback" title={t.dataVersions}>
      <Typography.Paragraph>{t.importBoundary}</Typography.Paragraph>
      <Space wrap>
        <a href={`/api/workspaces/${scope}/templates/${templatePrefix}template.xlsx`}>{t.xlsxTemplate}</a>
        <a href={`/api/workspaces/${scope}/templates/${templatePrefix}csv.zip`}>{t.csvTemplate}</a>
        <a href={`/api/workspaces/${scope}/templates/${templatePrefix}simulated.xlsx`}>{t.simulatedXlsx}</a>
        <a href={`/api/workspaces/${scope}/templates/${templatePrefix}simulated-csv.zip`}>{t.simulatedCsv}</a>
        <a href={`/api/workspaces/${scope}/templates/${templatePrefix}guide.md`}>{t.fieldGuide}</a>
        <a href={`/api/workspaces/${scope}/templates/mixed-simulated.xlsx`}>{t.mixedDemoXlsx}</a>
        <a href={`/api/workspaces/${scope}/templates/mixed-simulated-csv.zip`}>{t.mixedDemoCsv}</a>
      </Space>
      {identity.permissions.includes('import') && <div className="feedback">
        <label>{t.dateInputMode} <Select aria-label={t.dateInputMode} value={contract} disabled={upload.isPending}
          onChange={value => { setContract(value); setFiles({}); }} options={[
            { value:'selection-input-v1',label:t.dateOnly },{ value:'selection-input-v2',label:t.intradayTimes },
          ]} /></label>
        <Select aria-label={t.importFormat} value={mode} disabled={upload.isPending} onChange={value => { setMode(value); setFiles({}); }}
          options={[{ value: 'workbook', label: 'XLSX' }, { value: 'csv', label: 'CSV (UTF-8)' }]} />
        <div key={mode}>{mode === 'workbook' ? picker('workbook') : groups.map(picker)}{picker('attachment')}</div>
        <Button type="primary" disabled={!complete} loading={upload.isPending} onClick={() => upload.mutate()}>{t.uploadVersion}</Button>
      </div>}
      {error && <Alert className="feedback" type="error" title={errorMessage} />}
      <Table className="feedback" loading={listing.isPending} size="small" rowKey="id" pagination={false}
        dataSource={listing.data?.versions ?? []} columns={[
          { title: t.version, dataIndex: 'id', render: (id: string) => <Button type="link" onClick={() => setSelected(id)}>{id}</Button> },
          { title: t.status, dataIndex: 'status', render: (status: string) => t[status as keyof Messages] ?? status },
          { title: t.scope, dataIndex: 'scope', render: (value: 'test' | 'formal') => <Tag>{t[value]}</Tag> },
        ]} />
      <Pagination current={offset / 20 + 1} pageSize={20} total={listing.data?.total ?? 0} showSizeChanger={false}
        onChange={page => setOffset((page - 1) * 20)} />
    </Card>
    {selected && (detail.isPending ? <Spin /> : detail.data && <VersionDetail key={selected} version={detail.data} identity={identity} t={t} expired={expired} />)}
  </>;
}

function Issues({ issues, t }: { issues: ImportIssue[]; t: Messages }) {
  return <Table size="small" rowKey={(_, i) => i!} dataSource={issues} pagination={{ pageSize: 20, showSizeChanger: false }} columns={[
    { title: t.severity, dataIndex: 'severity', render: (value: string) => t[value as keyof Messages] ?? value },
    { title: t.problem, dataIndex: 'code', render: (code: string) => <><strong>{code}</strong><br /><span>{t[code as keyof Messages] ?? code}</span></> },
    { title: 'SKU', dataIndex: 'skus', render: (skus: string[]) => skus.join(', ') },
    { title: t.location, render: (_, p: ImportIssue) => `${p.location.file ?? ''} ${p.location.sheet ?? ''} ${t.row} ${p.location.row ?? ''} ${p.field}` },
  ]} />;
}

function VersionDetail({ version, identity, t, expired }: { version: DataVersion; identity: Identity; t: Messages; expired: () => void }) {
  const [group, setGroup] = useState<string>('products');
  const [offset, setOffset] = useState(0);
  const scope = identity.scope;
  const key = ['imports', identity.username, scope, 'version', version.id];
  const records = useQuery({ queryKey: [...key, 'records', group, offset], enabled: version.status === 'ready',
    queryFn: ({ signal }) => api.records(scope, version.id, group, offset, signal) });
  const reports = useQuery({ queryKey: [...key, 'context'],
    queryFn: ({ signal }) => api.contextReports(scope, version.id, signal) });
  return <><Card className="feedback" title={`${t.version}: ${version.id}`}>
    <Alert className="feedback" type={version.status === 'ready' ? 'info' : version.status === 'invalid' || version.status === 'failed' || version.status === 'interrupted' ? 'error' : 'warning'}
      title={`${t[version.status as keyof Messages] ?? version.status} · ${t[scope]}`}
      description={version.status === 'ready' ? t.contextBoundary : version.failure_code ?? t.pendingValidation} />
    <Descriptions column={1} items={[
      { key: 'contract', label: t.contract, children: version.contract_version },
      { key: 'fingerprint', label: t.fingerprint, children: version.fingerprint ?? '—' },
      { key: 'counts', label: t.recordCounts, children: Object.entries(version.counts).map(([g, n]) => `${t[g as keyof Messages] ?? g}: ${n}`).join(' · ') },
      { key: 'deferred', label: t.deferred, children: version.deferred_skus.join(', ') || '—' },
    ]} />
    <Typography.Title level={3}>{t.staticReport}</Typography.Title>
    <Issues issues={version.issues} t={t} />
    <Typography.Title level={3}>{t.privateFiles}</Typography.Title>
    <Table rowKey="id" size="small" pagination={false} dataSource={version.files} columns={[
      { title: t.fileName, dataIndex: 'name', render: (name: string, f: DataVersion['files'][number]) => f.received_size || f.complete ?
        <a href={`/api/workspaces/${scope}/versions/${version.id}/files/${f.id}`}>{name}{f.complete ? '' : ` (${t.partial})`}</a> : name },
      { title: t.savedBytes, render: (_, f: DataVersion['files'][number]) => `${f.received_size} / ${f.expected_size}` },
      { title: 'SHA-256', dataIndex: 'sha256' },
    ]} />
    <Typography.Title level={3}>{t.sources}</Typography.Title>
    <Typography.Paragraph>{t.sourceBoundary}</Typography.Paragraph>
    <Table rowKey={(_, i) => i!} size="small" dataSource={version.sources} pagination={{ pageSize: 20 }}
      expandable={{ expandedRowRender: s => <pre>{JSON.stringify(s, null, 2)}</pre> }} columns={[
      { title: t.sources, render: (_, s) => String((s.values as Record<string, unknown>)?.source_id ?? '') },
      { title: t.sourceScope, render: (_, s) => { const v = s.values as Record<string, unknown>; return ['system', 'seller', 'market', 'channel'].map(k => String(v[k] ?? '—')).join(' · '); } },
      { title: t.status, render: () => <Tag>{t.sourcePending}</Tag> },
    ]} />
    {version.status === 'ready' && <>
      <Typography.Title level={3}>{t.normalizedRecords}</Typography.Title>
      <Select value={group} aria-label={t.recordGroup} onChange={value => { setGroup(value); setOffset(0); }}
        options={groups.map(value => ({ value, label: t[value] }))} />
      {records.error && <Alert type="error" title={t.unavailable} />}
      <Table rowKey={(_, i) => i!} size="small" loading={records.isPending} pagination={false} dataSource={records.data?.records ?? []}
        expandable={{ expandedRowRender: r => <pre>{JSON.stringify(r, null, 2)}</pre> }} columns={[
          { title: t.recordId, render: (_, r) => String((r.values as Record<string, unknown>)?.record_id ?? '') },
          { title: t.product, render: (_, r) => { const v = r.values as Record<string, unknown>; return String(v.title ?? v.sku ?? '—'); } },
          { title: t.sources, render: (_, r) => String((r.values as Record<string, unknown>)?.source_id ?? '') },
          { title: t.location, render: (_, r) => { const l = r.location as Record<string, unknown>; return `${l.file ?? ''} ${l.sheet ?? ''} ${t.row} ${l.row ?? ''}`; } },
        ]} />
      <Pagination current={offset / 100 + 1} pageSize={100} showSizeChanger={false} total={records.data?.total ?? 0}
        onChange={page => setOffset((page - 1) * 100)} />
    </>}
    <Typography.Title level={3}>{t.contextReports}</Typography.Title>
    <Typography.Paragraph>{t.contextBoundary}</Typography.Paragraph>
    {reports.error && <Alert type="error" title={t.unavailable} />}
    {reports.data?.map(r => <Card key={r.id} title={r.id} className="feedback">
      <pre>{JSON.stringify(r.context, null, 2)}</pre><Issues issues={r.issues} t={t} />
    </Card>)}
  </Card>{version.status === 'ready' && <Analyses version={version} identity={identity} t={t} expired={expired} />}</>;
}
