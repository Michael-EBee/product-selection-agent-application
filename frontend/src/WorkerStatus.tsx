import { useEffect } from 'react';
import { Alert } from 'antd';
import { useQuery } from '@tanstack/react-query';
import { api, ApiError, type Identity } from './api';
import type { Messages } from './i18n';

export function WorkerStatus({identity,t,expired}:{identity:Identity;t:Messages;expired:()=>void}) {
  const service=useQuery({queryKey:['worker',identity.username,identity.scope],
    queryFn:({signal})=>api.worker(identity.scope,signal),refetchInterval:1000});
  useEffect(()=>{if(service.error instanceof ApiError&&service.error.status===401)expired();},[service.error]);
  if(service.error)return <Alert className="feedback" type="error" title={t.unavailable}/>;
  if(!service.data)return null;
  const state=t[`worker_${service.data.state}` as keyof Messages];
  return <Alert className="feedback" type={service.data.available?'info':'warning'} title={`${t.workerService}: ${state}`}
    description={`${t.lastHeartbeat}: ${service.data.heartbeat_at===null?'—':new Date(service.data.heartbeat_at*1000).toISOString()} · ${t.heartbeatRule}`}/>;
}
