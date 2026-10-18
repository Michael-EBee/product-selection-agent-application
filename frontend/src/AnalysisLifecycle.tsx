import { useEffect, useRef } from 'react';
import { Alert, Button, Card, Descriptions, Table, Typography } from 'antd';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api, ApiError, type Analysis, type Identity } from './api';
import type { Messages } from './i18n';

const label=(code:string,t:Messages)=>t[code as keyof Messages]??code;
const timestamp=(value:number|null)=>value===null?'—':new Date(value*1000).toISOString();

export function AnalysisLifecycle({job,identity,t,expired,select}:{job:Analysis;identity:Identity;t:Messages;expired:()=>void;select:(id:string)=>void}) {
  const cache=useQueryClient();
  const pending=useRef<{action:string;key:string}|null>(null);
  const command=useMutation({mutationFn:(action:'cancel'|'retry')=>{
    if(pending.current?.action!==action)pending.current={action,key:crypto.randomUUID()};
    return api.analysisCommand(identity.scope,job.id,action,pending.current.key,identity.csrf_token);
  },onSuccess:data=>{
    pending.current=null;
    if(data.job.id!==job.id)select(data.job.id);
  },onSettled:()=>{
    void cache.invalidateQueries({queryKey:['analyses']});
    void cache.invalidateQueries({queryKey:['decisions']});
  }});
  useEffect(()=>{if(command.error instanceof ApiError&&command.error.status===401)expired();},[command.error]);
  const timing=job.timing;
  return <Card className="feedback" title={t.queueProgress}>
    <Typography.Paragraph>{t.queueRule}</Typography.Paragraph>
    {job.status!=='completed'&&job.completed_skus>0&&<Alert type="warning" title={t.partialNotPublished}/>}
    <Descriptions column={1} items={[
      {key:'owner',label:t.actualActor,children:job.owner_name},
      {key:'retry',label:t.retryOf,children:job.retry_of_id??'—'},
      {key:'batch',label:t.batchProgress,children:job.total_batches===null?t.legacyBatches:`${job.completed_batches} / ${job.total_batches}`},
      {key:'received',label:t.receivedAt,children:timestamp(timing.received_at)},
      {key:'validation',label:t.validationPeriod,children:`${timestamp(timing.validation_started_at)} → ${timestamp(timing.validation_finished_at)}`},
      {key:'queued',label:t.queuedAt,children:timestamp(job.created_at)},
      {key:'start',label:t.executionStarted,children:timestamp(job.started_at)},
      {key:'finished',label:t.executionFinished,children:timestamp(job.finished_at)},
      {key:'published',label:t.publishedAt,children:timestamp(job.published_at)},
      {key:'wait',label:t.queueSeconds,children:timing.queue_seconds},
      {key:'validationTime',label:t.validationSeconds,children:timing.validation_seconds??'—'},
      {key:'executionTime',label:t.executionSeconds,children:timing.execution_seconds??'—'},
      {key:'total',label:t.precheckExecutionSeconds,children:timing.precheck_and_execution_seconds??'—'},
    ]}/>
    {job.owner_name===identity.username&&identity.permissions.includes('analyze')&&<>
      {job.status==='queued'&&<Button loading={command.isPending} onClick={()=>command.mutate('cancel')}>{t.cancelQueued}</Button>}
      {job.status==='failed'&&<Button loading={command.isPending} onClick={()=>command.mutate('retry')}>{t.retryAnalysis}</Button>}
    </>}
    {command.error&&<Alert className="feedback" type="error" title={command.error instanceof ApiError?label(command.error.code,t):t.unavailable}/>}
    {command.data&&<Alert className="feedback" type={command.data.executed?'success':'warning'} title={label(command.data.reason,t)}/>}
    <Table rowKey="number" size="small" pagination={false} dataSource={job.batches} columns={[
      {title:t.batchNumber,dataIndex:'number'},{title:t.processedSkus,dataIndex:'sku_count'},
      {title:t.timestamp,render:(_,row)=>timestamp(row.finished_at)},
    ]}/>
  </Card>;
}
