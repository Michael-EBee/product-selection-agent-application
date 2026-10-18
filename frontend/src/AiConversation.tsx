import { useEffect, useRef, useState } from 'react';
import { Alert, Button, Card, Descriptions, Input, Pagination, Select, Table, Tag, Typography } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, ApiError, type AiRequest, type Analysis, type Identity, type QuestionInput } from './api';
import type { Locale, Messages } from './i18n';

const active=(r:AiRequest)=>r.status==='queued'||r.status==='running';
const label=(code:string,t:Messages)=>t[code as keyof Messages]??code;

export function AiConversation({job,sku,window,identity,locale,t,expired}:{job:Analysis;sku:string;window:7|30;identity:Identity;locale:Locale;t:Messages;expired:()=>void}) {
  const cache=useQueryClient();
  const key=['ai',identity.username,identity.scope,job.id];
  const [question,setQuestion]=useState('');
  const [skus,setSkus]=useState<string[]>([sku]);
  const [topic,setTopic]=useState<QuestionInput['topic']>('costs');
  const [historyIds,setHistoryIds]=useState<string[]>([]);
  const [offset,setOffset]=useState(0);
  const [selected,setSelected]=useState<string>();
  const pending=useRef<{signature:string;key:string}|null>(null);
  const status=useQuery({queryKey:[...key,'status'],queryFn:({signal})=>api.aiStatus(identity.scope,signal),refetchInterval:1000});
  const history=useQuery({queryKey:[...key,'history',offset],queryFn:({signal})=>api.conversation(identity.scope,job.id,offset,signal),
    refetchInterval:q=>q.state.data?.requests.some(active)?1000:false});
  const current=useQuery({queryKey:[...key,'request',selected],enabled:!!selected,queryFn:({signal})=>api.aiRequest(identity.scope,selected!,signal),
    refetchInterval:q=>q.state.data&&active(q.state.data)?1000:false});
  const mutation=useMutation({mutationFn:async(input:{body:QuestionInput}|{retry:string;language:Locale})=>{
    const signature=JSON.stringify(input);
    if(pending.current?.signature!==signature)pending.current={signature,key:crypto.randomUUID()};
    return 'body' in input?api.question(identity.scope,job.id,{...input.body,request_key:pending.current.key},identity.csrf_token):
      api.retryAi(identity.scope,input.retry,pending.current.key,input.language,identity.csrf_token);
  },onSuccess:r=>{pending.current=null;setSelected(r.id);setOffset(0);setQuestion('');setHistoryIds([]);void cache.invalidateQueries({queryKey:key});}});
  const error=mutation.error??history.error??current.error??status.error;
  useEffect(()=>{if(error instanceof ApiError&&error.status===401)expired();},[error]);
  useEffect(()=>{if(!selected&&history.data?.requests.length)setSelected(history.data.requests[0].id);},[history.data,selected]);
  useEffect(()=>{if(current.data&&!active(current.data))void cache.invalidateQueries({queryKey:[...key,'history']});},[current.data?.status,current.data?.id]);
  const r=current.data;
  return <Card className="feedback" title={t.aiConversation} data-testid="ai-conversation">
    <Alert type="info" title={status.data?.is_simulated?t.aiSimulated:status.data?.mode==='glm'?t.aiGlm:t.AI_NOT_CONFIGURED} description={t.aiBoundary}/>
    <Typography.Paragraph>{t.aiQueue}: {status.data?.queued??'—'} · {t.aiRunning}: {status.data?.running??'—'} · {t.aiDeadline}: {status.data?.deadline_seconds??60}s</Typography.Paragraph>
    {identity.permissions.includes('ask')&&<>
      <label>{t.aiProducts}<Select mode="multiple" maxCount={5} className="wide-select" aria-label={t.aiProducts} value={skus} onChange={setSkus}
        options={(job.context.skus as string[]).map(value=>({value,label:value}))}/></label>
      <label>{t.aiTopic}<Select className="wide-select" aria-label={t.aiTopic} value={topic} onChange={setTopic}
        options={(['overview','windows','costs','history','risks'] as const).map(value=>({value,label:label(`ai_${value}`,t)}))}/></label>
      <label>{t.aiHistorySelection}<Select mode="multiple" maxCount={3} className="wide-select" aria-label={t.aiHistorySelection} value={historyIds} onChange={setHistoryIds}
        options={history.data?.requests.filter(v=>v.status==='completed').map(v=>({value:v.id,label:`T${String(v.sequence).padStart(5,'0')} · ${String(v.request_body.summary&&(v.request_body.summary as Record<string,unknown>).question)}`}))}/></label>
      <Typography.Paragraph>{t.aiHistoryBoundary}</Typography.Paragraph>
      <label>{t.aiQuestion}<Input.TextArea aria-label={t.aiQuestion} value={question} maxLength={2000} onChange={e=>setQuestion(e.target.value)}/></label>
      <Button type="primary" disabled={!question.trim()||!skus.length} loading={mutation.isPending} onClick={()=>mutation.mutate({body:{request_key:'pending',
        language:locale,question,skus,window,topic,history_ids:historyIds}})}>{t.aiAsk}</Button>
    </>}
    {error&&<Alert className="feedback" type="error" title={error instanceof ApiError?label(error.code,t):t.unavailable}/>}
    <Table rowKey="id" size="small" pagination={false} dataSource={history.data?.requests??[]} columns={[
      {title:t.aiRequest,render:(_,v)=><Button type="link" onClick={()=>setSelected(v.id)}>{`T${String(v.sequence).padStart(5,'0')}`}</Button>},
      {title:t.aiQuestion,render:(_,v)=>String((v.request_body.summary as Record<string,unknown>).question)},
      {title:t.status,render:(_,v)=>label(`ai_${v.status}`,t)},{title:t.actualActor,dataIndex:'actor_name'},
      {title:t.language,dataIndex:'language'},
    ]}/>
    <Pagination current={offset/20+1} pageSize={20} total={history.data?.total??0} showSizeChanger={false} onChange={p=>setOffset((p-1)*20)}/>
    {r&&<Card className="feedback" size="small" title={`T${String(r.sequence).padStart(5,'0')}`}>
      {r.is_simulated&&<Tag color="orange">{t.aiSimulated}</Tag>}
      {r.provider_kind==='glm'&&<Tag>{t.aiGlm}</Tag>}
      <Descriptions column={1} items={[
        {key:'analysis',label:t.analysisId,children:r.analysis_id},{key:'version',label:t.version,children:r.version_id},
        {key:'model',label:t.aiModel,children:String(r.request_body.model??t.AI_NOT_CONFIGURED)},
        {key:'state',label:t.status,children:label(`ai_${r.status}`,t)},
        {key:'language',label:t.language,children:r.language},{key:'created',label:t.timestamp,children:new Date(r.created_at*1000).toISOString()},
        {key:'queue',label:t.aiQueueTime,children:`${r.queue_seconds.toFixed(2)}s`},
        {key:'execution',label:t.aiExecutionTime,children:r.execution_seconds===null?'—':`${r.execution_seconds.toFixed(2)}s`},
        {key:'retry',label:t.aiRetryOf,children:r.retry_of_id??'—'},
      ]}/>
      {r.failure_code&&<Alert type="warning" title={label(r.failure_code,t)}/>}
      {r.status==='failed'&&identity.permissions.includes('ask')&&<Button className="feedback" loading={mutation.isPending}
        onClick={()=>mutation.mutate({retry:r.id,language:locale})}>{t.aiRetry}</Button>}
      {r.answer&&<><Typography.Paragraph data-testid="ai-answer">{r.answer.text}</Typography.Paragraph>
        <Typography.Paragraph>{t.aiCitations}: {r.answer.citations.join(' · ')}</Typography.Paragraph></>}
      <Alert type="info" title={t.aiFreeTextLimit}/>
      <details className="feedback"><summary>{t.aiAudit}</summary>
        <Typography.Paragraph>{r.sent_body?t.aiAttempted:t.aiUnsent}</Typography.Paragraph>
        <pre data-testid="ai-audit">{JSON.stringify(r.sent_body??r.request_body,null,2)}</pre>
        <Typography.Paragraph>{t.aiLocalMapping}</Typography.Paragraph><pre>{JSON.stringify(r.evidence_map,null,2)}</pre>
      </details>
    </Card>}
  </Card>;
}
