import { useEffect, useRef, useState } from 'react';
import { Alert, Button, Card, Descriptions, Input, Pagination, Select, Table, Tag, Typography } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, ApiError, type Analysis, type AnalysisInput, type DataVersion, type Identity, type ResultDetail, type WindowResult } from './api';
import type { Messages } from './i18n';

const active = (job: Analysis) => ['queued', 'running'].includes(job.status);
const valueText = (v: { display: string } | null | undefined, t: Messages) => v?.display ?? t.unknownResult;
const precision = (v: { numerator: string; denominator: string } | null | undefined, t: Messages) => v ? `${v.numerator} / ${v.denominator}` : t.unknownResult;
const statusText = (status: string, t: Messages) => status === 'queued' ? t.analysisQueued : status === 'running' ? t.analysisRunning : status === 'completed' ? t.analysisCompleted : t.analysisFailed;
const label = (code: string, t: Messages) => t[code as keyof Messages] ?? code;

export function Analyses({ version, identity, t, expired }: { version: DataVersion; identity: Identity; t: Messages; expired: () => void }) {
  const scope = identity.scope;
  const cache = useQueryClient();
  const key = ['analyses', identity.username, scope, version.id];
  const [date, setDate] = useState('');
  const [timezone, setTimezone] = useState('Australia/Sydney');
  const [skus, setSkus] = useState<string[]>([]);
  const [commonSources, setCommonSources] = useState<string[]>([]);
  const [sourceOverrides, setSourceOverrides] = useState<Record<string, string[]>>({});
  const [selected, setSelected] = useState<string>();
  const [offset, setOffset] = useState(0);
  const pendingKey = useRef<{ signature: string; key: string } | null>(null);
  const products = useQuery({ queryKey: [...key, 'products'], queryFn: ({ signal }) => api.analysisProducts(scope, version.id, signal) });
  const listing = useQuery({ queryKey: [...key, 'list', offset], queryFn: ({ signal }) => api.analyses(scope, version.id, offset, signal),
    refetchInterval: q => q.state.data?.analyses.some(active) ? 1000 : false });
  const current = useQuery({ queryKey: [...key, 'job', selected], enabled: !!selected,
    queryFn: ({ signal }) => api.analysis(scope, selected!, signal), refetchInterval: q => q.state.data && active(q.state.data) ? 1000 : false });
  const mutation = useMutation({ mutationFn: (body: AnalysisInput) => api.analyze(scope, body, identity.csrf_token),
    onSuccess: job => { pendingKey.current = null; setSelected(job.id); setOffset(0); void cache.invalidateQueries({ queryKey: key }); } });
  const error = mutation.error ?? products.error ?? listing.error ?? current.error;
  useEffect(() => { if (error instanceof ApiError && error.status === 401) expired(); }, [error]);
  const sourceOptions = version.sources.map(s => { const v = s.values as Record<string, unknown>; return {
    value: String(v.source_id), label: ['source_id', 'seller', 'market', 'channel'].map(k => String(v[k] ?? '—')).join(' · '),
  }; });
  function start() {
    const context: AnalysisInput['context'] = { evaluation_date: date, timezone, skus,
      history_sources: Object.fromEntries(skus.map(sku => [sku, sourceOverrides[sku] ?? commonSources])), assumptions: {} };
    const signature = JSON.stringify(context);
    if (pendingKey.current?.signature !== signature) pendingKey.current = { signature, key: crypto.randomUUID() };
    mutation.mutate({ version_id: version.id, request_key: pendingKey.current.key, context });
  }
  return <Card className="feedback" title={t.existingAnalysis}>
    <Typography.Paragraph>{t.analysisBoundary}</Typography.Paragraph>
    {identity.permissions.includes('analyze') && <>
      <div className="analysis-form">
        <label>{t.evaluationDate}<Input type="date" aria-label={t.evaluationDate} value={date} onChange={e => setDate(e.target.value)} /></label>
        <label>{t.businessTimezone}<Input aria-label={t.businessTimezone} value={timezone} onChange={e => setTimezone(e.target.value)} /></label>
      </div>
      <label>{t.skuScope}<Select mode="multiple" className="wide-select" aria-label={t.skuScope} value={skus}
        onChange={setSkus} loading={products.isPending} options={products.data?.map(v => ({ value: v.sku, label: `${v.sku} · ${v.title}` }))} /></label>
      <Button className="feedback" onClick={() => setSkus(products.data?.map(v => v.sku) ?? [])} disabled={products.isPending}>{t.selectAllExisting}</Button>
      <label className="file-picker">{t.defaultHistory}<Select mode="multiple" className="wide-select" aria-label={t.defaultHistory}
        value={commonSources} onChange={setCommonSources} options={sourceOptions} /></label>
      {skus.length > 0 && <Table size="small" rowKey="sku" dataSource={skus.map(sku => ({ sku }))} pagination={{ pageSize: 10, showSizeChanger: false }} columns={[
        { title: 'SKU', dataIndex: 'sku' },
        { title: t.historySources, render: (_, r) => <Select mode="multiple" className="wide-select" aria-label={`${t.historySources} ${r.sku}`}
          value={sourceOverrides[r.sku] ?? commonSources} options={sourceOptions} onChange={value => setSourceOverrides(old => ({ ...old, [r.sku]: value }))} /> },
      ]} />}
      <Button type="primary" disabled={!date || !timezone || !skus.length} loading={mutation.isPending} onClick={start}>{t.startExistingAnalysis}</Button>
    </>}
    {error && <Alert className="feedback" type="error" title={error instanceof ApiError ? label(error.code, t) : t.unavailable} />}
    <Typography.Title level={3}>{t.analysisHistory}</Typography.Title>
    <Table rowKey="id" size="small" loading={listing.isPending} pagination={false} dataSource={listing.data?.analyses ?? []} columns={[
      { title: t.analysisId, dataIndex: 'id', render: (id: string) => <Button type="link" onClick={() => setSelected(id)}>{id}</Button> },
      { title: t.evaluationDate, render: (_, job: Analysis) => String(job.context.evaluation_date) },
      { title: t.status, render: (_, job: Analysis) => statusText(job.status, t) },
    ]} />
    <Pagination current={offset / 20 + 1} pageSize={20} total={listing.data?.total ?? 0} showSizeChanger={false} onChange={p => setOffset((p-1)*20)} />
    {current.data && <>
      <Descriptions className="feedback" column={1} items={[
        { key: 'id', label: t.analysisId, children: current.data.id },
        { key: 'version', label: t.version, children: current.data.version_id },
        { key: 'date', label: t.evaluationDate, children: `${String(current.data.context.evaluation_date)} · ${String(current.data.context.timezone)}` },
        { key: 'scope', label: t.scope, children: t[current.data.scope] },
        { key: 'rule', label: t.ruleVersion, children: current.data.rule_version },
        { key: 'fingerprint', label: t.fingerprint, children: current.data.fingerprint ?? '—' },
      ]} />
      <Alert type={current.data.status === 'failed' ? 'error' : current.data.status === 'completed' ? 'success' : 'info'}
        title={statusText(current.data.status, t)} description={current.data.failure_code ? label(current.data.failure_code, t) : `${current.data.completed_skus} / ${current.data.total_skus} SKU`} />
      {current.data.status === 'completed' && <Results key={current.data.id} job={current.data} identity={identity} t={t} expired={expired} />}
    </>}
  </Card>;
}

function Results({ job, identity, t, expired }: { job: Analysis; identity: Identity; t: Messages; expired: () => void }) {
  const [window, setWindow] = useState<7 | 30>(30);
  const [offset, setOffset] = useState(0);
  const [sku, setSku] = useState<string>();
  const key = ['analysis-results', identity.username, identity.scope, job.id];
  const page = useQuery({ queryKey: [...key, window, offset], queryFn: ({ signal }) => api.analysisResults(identity.scope, job.id, window, offset, signal) });
  const detail = useQuery({ queryKey: [...key, 'sku', sku], enabled: !!sku,
    queryFn: ({ signal }) => api.analysisSku(identity.scope, job.id, sku!, signal) });
  const error = page.error ?? detail.error;
  useEffect(() => { if (error instanceof ApiError && error.status === 401) expired(); }, [error]);
  return <>
    <Typography.Title level={3}>{t.recommendations}</Typography.Title>
    <label>{t.analysisWindow} <Select aria-label={t.analysisWindow} value={window} onChange={(v: 7 | 30) => { setWindow(v); setOffset(0); }}
      options={[{ value: 30, label: t.thirtyDays }, { value: 7, label: t.sevenDays }]} /></label>
    <Typography.Paragraph>{t.normalRecommendations}: {page.data?.ranked ?? '—'} · {t.deferred}: {page.data?.deferred ?? '—'}</Typography.Paragraph>
    {error && <Alert type="error" title={t.unavailable} />}
    <Table rowKey="sku" size="small" scroll={{ x: 900 }} loading={page.isPending} pagination={false} dataSource={page.data?.results ?? []} columns={[
      { title: t.rank, render: (_, r) => r.windows[String(window)].rank ?? t.deferred },
      { title: t.product, render: (_, r) => <Button type="link" onClick={() => setSku(r.sku)}>{r.sku} · {r.title}</Button> },
      { title: t.predictedSales, render: (_, r) => valueText(r.windows[String(window)].sold, t) },
      { title: t.availableSupply, render: (_, r) => valueText(r.windows[String(window)].available, t) },
      { title: t.contributionProfit, render: (_, r) => valueText(r.windows[String(window)].profit, t) },
      { title: t.sellThrough, render: (_, r) => valueText(r.windows[String(window)].sell_through, t) },
      { title: t.problem, render: (_, r) => r.windows[String(window)].reasons.map(c => <Tag key={c}>{label(c,t)}</Tag>) },
    ]} />
    <Pagination current={offset / 20 + 1} pageSize={20} total={page.data?.total ?? 0} showSizeChanger={false} onChange={p => setOffset((p-1)*20)} />
    {detail.data && <SkuDetail detail={detail.data} window={window} t={t} />}
  </>;
}

function SkuDetail({ detail, window, t }: { detail: ResultDetail; window: 7 | 30; t: Messages }) {
  const w: WindowResult = detail.windows[String(window)];
  const metricKeys = ['demand', 'available', 'sold', 'unmet', 'remaining', 'sell_through'] as const;
  const metricLabels = [t.unconstrainedDemand,t.availableSupply,t.predictedSales,t.unmetDemand,t.endingStock,t.sellThrough];
  const fees = [{ item: 'p', value: w.revenue }, ...Object.entries(w.costs).map(([item,value]) => ({ item,value })), { item: 'profit', value: w.profit }];
  return <Card className="feedback" title={`${detail.sku} · ${detail.title} · ${window === 30 ? t.thirtyDays : t.sevenDays}`}>
    <Alert type={w.deferred ? 'warning' : 'info'} title={label(w.action,t)}
      description={[...w.reasons,...w.risks].map(c => label(c,t)).join(' · ')} />
    <Descriptions className="feedback" column={{ xs: 1, md: 2 }} items={metricKeys.map((k,i) => ({ key:k,label:metricLabels[i],children:valueText(w[k],t) }))} />
    <details><summary>{t.exactBasis}</summary>
      <Descriptions column={1} items={metricKeys.map((k,i) => ({ key:k,label:metricLabels[i],children:precision(w[k],t) }))} />
    </details>
    <Typography.Title level={4}>{t.windowFees}</Typography.Title>
    <Typography.Paragraph>{t.roundingRule}</Typography.Paragraph>
    <Table rowKey="item" size="small" pagination={false} dataSource={fees} columns={[
      { title: t.costItem, render: (_, r) => label(r.item,t) },
      { title: 'AUD', render: (_, r) => valueText(r.value,t) },
      { title: t.exactBasis, render: (_, r) => precision(r.value,t) },
    ]} />
    <Typography.Paragraph>{t.unroundedProfit}: {precision(w.unrounded_profit,t)} AUD · {t.dailyDemand}: {precision(detail.daily_rate,t)}</Typography.Paragraph>
    <Typography.Title level={4}>{t.dailyTrajectory}</Typography.Title>
    <Table rowKey="date" size="small" scroll={{ x: 1000 }} dataSource={detail.trajectory} pagination={{ pageSize: 10, showSizeChanger: false }} columns={[
      { title: t.businessDate, dataIndex: 'date' },
      ...(['opening','supply','available','demand','sold','unmet','remaining','storage'] as const).map(k => ({ title:label(k,t), render: (_: unknown,r: ResultDetail['trajectory'][number]) => valueText(r[k],t) })),
    ]} expandable={{ expandedRowRender: r => <Descriptions column={1} items={(['opening','supply','available','demand','sold','unmet','remaining','storage'] as const)
      .map(k => ({ key:k,label:label(k,t),children:precision(r[k],t) }))} /> }} />
    <Typography.Title level={4}>{t.unitParameters}</Typography.Title>
    <Table rowKey="item" size="small" pagination={false} dataSource={Object.entries(detail.unit_parameters).map(([item,value]) => ({ item,value }))} columns={[
      { title: t.costItem, render: (_,r) => label(r.item,t) }, { title: t.exactBasis, render: (_,r) => precision(r.value,t) },
    ]} />
    <Typography.Title level={4}>{t.originalEvidence}</Typography.Title>
    <Table rowKey={(_,i) => i!} size="small" dataSource={detail.evidence} pagination={{ pageSize: 10, showSizeChanger: false }}
      expandable={{ expandedRowRender: r => <pre>{JSON.stringify(r,null,2)}</pre> }} columns={[
        { title: t.recordId, render: (_,r) => String((r.values as Record<string,unknown>).record_id) },
        { title: t.sources, render: (_,r) => String((r.values as Record<string,unknown>).source_id) },
        { title: t.location, render: (_,r) => { const l=r.location as Record<string,unknown>; return `${l.file} ${l.sheet ?? ''} ${t.row} ${l.row}`; } },
      ]} />
  </Card>;
}
