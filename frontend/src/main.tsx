import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Alert, Button, Card, ConfigProvider, Descriptions, Form, Input, Space, Spin, Table, Tag, Typography } from 'antd';
import enUS from 'antd/locale/en_US';
import zhCN from 'antd/locale/zh_CN';
import { QueryClient, QueryClientProvider, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { BrowserRouter, Navigate, Route, Routes, useNavigate, useParams } from 'react-router-dom';
import { api, ApiError, type Identity, type LoginInput, type Scope } from './api';
import { en, zh, type Locale, type Messages } from './i18n';
import 'antd/dist/reset.css';
import './style.css';
import { Imports } from './Imports';
import { SubmissionBoard } from './Decisions';
import { WorkerStatus } from './WorkerStatus';

const queryClient = new QueryClient({ defaultOptions: {
  queries: { retry: false, refetchOnWindowFocus: false }, mutations: { retry: false },
} });

function errorText(error: unknown, t: Messages) {
  return error instanceof ApiError && error.code in t ? t[error.code as keyof Messages] : t.unavailable;
}

function App() {
  const [locale, setLocale] = useState<Locale>(localStorage.getItem('locale') === 'en' ? 'en' : 'zh');
  const t = locale === 'zh' ? zh : en;
  const navigate = useNavigate();
  const cache = useQueryClient();
  const session = useQuery({ queryKey: ['session'], queryFn: ({ signal }) => api.session(signal) });
  const identity = session.data;
  useEffect(() => {
    document.documentElement.lang = locale === 'zh' ? 'zh-CN' : 'en';
    document.title = t.brand;
    localStorage.setItem('locale', locale);
  }, [locale, t.brand]);

  async function replaceSession(next: Identity | null) {
    await cache.cancelQueries();
    cache.clear();
    cache.setQueryData(['session'], next);
    navigate(next ? `/workspaces/${next.scope}` : '/login');
  }
  const login = useMutation({ mutationFn: api.login, onSuccess: replaceSession });
  const logout = useMutation({ mutationFn: () => api.logout(identity!.csrf_token), onSuccess: () => replaceSession(null) });
  const scope = useMutation({ mutationFn: (value: Scope) => api.scope(value, identity!.csrf_token), onSuccess: replaceSession });

  useEffect(() => {
    const error = scope.error ?? logout.error;
    if (error instanceof ApiError && error.status === 401) void replaceSession(null);
  }, [scope.error, logout.error]);

  return <ConfigProvider locale={locale === 'zh' ? zhCN : enUS} theme={{ token: { colorPrimary: '#1b5db5', borderRadius: 8 } }}>
    <header className="topbar">
      <span className="brand">{t.brand}</span>
      <Space aria-label={t.language}>
        <Button size="small" type={locale === 'zh' ? 'primary' : 'default'} onClick={() => setLocale('zh')}>中文</Button>
        <Button size="small" type={locale === 'en' ? 'primary' : 'default'} onClick={() => setLocale('en')}>English</Button>
        {identity && <Button loading={logout.isPending} onClick={() => logout.mutate()}>{t.logout}</Button>}
      </Space>
    </header>
    <main>
      {session.isPending ? <Spin /> : session.error ? <Alert type="error" title={errorText(session.error, t)} /> :
        <Routes>
          <Route path="/login" element={identity ? <Navigate replace to={`/workspaces/${identity.scope}`} /> :
            <Card className="login-card" title={t.intro}>
              <Typography.Paragraph type="secondary">{t.provisioned}</Typography.Paragraph>
              <Form<LoginInput> layout="vertical" onFinish={value => login.mutate(value)}>
                <Form.Item name="username" label={t.username} rules={[{ required: true }]}><Input autoComplete="username" maxLength={64} /></Form.Item>
                <Form.Item name="password" label={t.password} rules={[{ required: true }]}><Input.Password autoComplete="current-password" maxLength={128} /></Form.Item>
                {login.error && <Alert className="feedback" type="error" title={errorText(login.error, t)} />}
                <Button block type="primary" htmlType="submit" loading={login.isPending}>{t.login}</Button>
              </Form>
            </Card>} />
          <Route path="/workspaces/:scope" element={identity ?
            <Workspace identity={identity} t={t} locale={locale} changeScope={value => scope.mutate(value)} busy={scope.isPending}
              error={scope.error ?? logout.error} expired={() => { void replaceSession(null); }} /> : <Navigate replace to="/login" />} />
          <Route path="*" element={<Navigate replace to={identity ? `/workspaces/${identity.scope}` : '/login'} />} />
        </Routes>}
    </main>
  </ConfigProvider>;
}

function Workspace({ identity, t, locale, changeScope, busy, error, expired }: {
  identity: Identity; t: Messages; locale:Locale; changeScope: (scope: Scope) => void; busy: boolean;
  error: unknown; expired: () => void;
}) {
  const { scope } = useParams();
  const valid = scope === 'formal' || scope === 'test';
  const workspace = useQuery({ queryKey: ['workspace', identity.username, scope],
    queryFn: ({ signal }) => api.workspace(scope as Scope, signal), enabled: valid });
  useEffect(() => {
    if (workspace.error instanceof ApiError && workspace.error.status === 401) expired();
  }, [workspace.error]);
  const actions = ['view', 'import', 'analyze', 'scenario', 'ask', 'verify_source', 'submit', 'withdraw_own', 'decide', 'self_review'] as const;
  return <>
    <div className="page-title">
      <div><Typography.Text type="secondary">{t.brand}</Typography.Text><Typography.Title level={1}>{t.workspace}</Typography.Title></div>
      <div className="scope-control"><label htmlFor="usage-scope">{t.scope}</label>
        <select id="usage-scope" value={identity.scope} disabled={busy} onChange={event => changeScope(event.target.value as Scope)}>
          {identity.allowed_scopes.map(value => <option key={value} value={value}>{t[value]}</option>)}
        </select>
      </div>
    </div>
    {error && <Alert className="feedback" type="error" title={errorText(error, t)} />}
    {!valid || workspace.error ? <Card><Alert type="error" title={valid ? errorText(workspace.error, t) : t.invalid_request} />
      <Button className="feedback" href={`/workspaces/${identity.scope}`}>{t.back}</Button></Card> : workspace.isPending ? <Spin /> : <>
      <Alert className="feedback" showIcon type={identity.scope === 'test' ? 'warning' : 'info'}
        title={identity.effective_test_owner ? t.ownerActive : t.ordinary}
        description={identity.scope === 'test' ? t.testNotice : t.formalNotice} />
      <Card className="feedback" title={t.identity}>
        <Descriptions column={{ xs: 1, sm: 3 }} items={[
          { key: 'username', label: t.username, children: identity.username },
          { key: 'role', label: t.role, children: t[identity.role] },
          { key: 'scope', label: t.scope, children: <Tag color={identity.scope === 'test' ? 'orange' : 'blue'}>{t[identity.scope]}</Tag> },
        ]} />
      </Card>
      <WorkerStatus key={`worker/${identity.username}/${identity.scope}`} identity={identity} t={t} expired={expired}/>
      <Imports key={`${identity.username}/${identity.scope}`} identity={identity} t={t} locale={locale} expired={expired} />
      <SubmissionBoard identity={identity} t={t} expired={expired}/>
      <Card title={t.permissions}>
        <Alert className="feedback" type="info" title={t.availability} />
        <Table pagination={false} size="small" rowKey="action" dataSource={actions.map(action => ({ action,
          allowed: workspace.data?.permissions.includes(action) ?? false }))} columns={[
          { title: t.action, dataIndex: 'action', render: (action: typeof actions[number]) => t[action] },
          { title: t.access, dataIndex: 'allowed', render: (allowed: boolean) => <Tag color={allowed ? 'green' : 'default'}>{allowed ? t.allowed : t.denied}</Tag> },
        ]} />
      </Card>
    </>}
  </>;
}

createRoot(document.getElementById('root')!).render(
  <QueryClientProvider client={queryClient}><BrowserRouter><App /></BrowserRouter></QueryClientProvider>,
);
