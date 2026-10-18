import { useEffect, useRef, useState } from 'react';
import { Alert, Button, Card, Descriptions, Input, Pagination, Select, Space, Table, Tag, Typography } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, ApiError, type CommandResult, type DataVersion, type Identity, type ReviewInput, type ReviewView, type Submission } from './api';
import type { Messages } from './i18n';
import { ScenarioRecord } from './Scenarios';

const label = (code:string,t:Messages) => t[code as keyof Messages] ?? code;
const timeText = (time:number) => new Date(time*1000).toISOString();
const stateText = (state:string,t:Messages) => label(`review_${state}`,t);
type Props = { identity:Identity; t:Messages; expired:()=>void };

function useCommand({expired}:Props) {
  const cache=useQueryClient();
  const pending=useRef<{signature:string;key:string}|null>(null);
  const mutation=useMutation({ mutationFn:(command:{signature:string;run:(key:string)=>Promise<CommandResult>}) => {
    if (pending.current?.signature!==command.signature) pending.current={signature:command.signature,key:crypto.randomUUID()};
    return command.run(pending.current.key);
  }, onSuccess:()=> { pending.current=null; }, onSettled:()=> {
    for (const name of ['imports','decisions','source-review']) void cache.invalidateQueries({queryKey:[name]});
  }});
  useEffect(()=> { if (mutation.error instanceof ApiError && mutation.error.status===401) expired(); },[mutation.error]);
  return mutation;
}

function Feedback({error,data,t}:{error:unknown;data?:CommandResult;t:Messages}) {
  return <>{error && <Alert className="feedback" type="error" title={error instanceof ApiError ? label(error.code,t) : t.unavailable} />}
    {data && <Alert className="feedback" type={data.executed?'success':'warning'} title={label(data.reason,t)}
      description={(data.blockers??[]).map(b=>`${label(b.code,t)} ${b.source_id ?? ''} ${b.status ? stateText(b.status,t) : ''}`).join(' · ')} />}</>;
}

function ReviewDetails({review,t}:{review:ReviewView;t:Messages}) {
  return <Descriptions column={1} items={[
    {key:'id',label:t.reviewReference,children:review.id},
    {key:'actor',label:t.actualActor,children:`${review.actor_name} · ${label(review.actor_role,t)} · ${timeText(review.created_at)}`},
    {key:'owner',label:t.testOwnerExercise,children:review.test_owner?t.yes:t.no},
    {key:'nature',label:t.simulatedInput,children:review.contains_simulated?t.yes:t.no},
    {key:'status',label:t.status,children:stateText(review.status,t)},
    {key:'method',label:t.reviewMethod,children:review.method},
    ...Object.entries(review.evidence).map(([k,v])=>({key:k,label:label(`evidence_${k}`,t),children:v})),
    {key:'conclusion',label:t.reviewConclusion,children:review.conclusion},
    {key:'limits',label:t.reviewLimitations,children:review.limitations},
  ]} />;
}

const emptyReviewFields={method:'',materials:'',scope:'',mapping:'',natures:'',issues:'',conclusion:'',limitations:''};
const sourceScope=(values:Record<string,unknown>)=>['system','seller','market','channel'].map(k=>String(values[k]??'—')).join(' · ');

export function SourceReviews(props:Props & {version:DataVersion}) {
  const {identity,t,version,expired}=props;
  const cache=useQueryClient();
  const [selected,setSelected]=useState<string>();
  const [offset,setOffset]=useState(0);
  const [status,setStatus]=useState<ReviewInput['status']>('insufficient');
  const [fields,setFields]=useState(emptyReviewFields);
  const command=useCommand(props);
  const selectedValues=version.sources.find(s=>String(s.id)===selected)?.values as Record<string,unknown>|undefined;
  const history=useQuery({queryKey:['source-review',identity.username,identity.scope,version.id,selected,offset],enabled:!!selected,
    queryFn:({signal})=>api.sourceReviews(identity.scope,version.id,selected!,offset,signal)});
  useEffect(()=> {if(history.error instanceof ApiError && history.error.status===401) expired();},[history.error]);
  function save() {
    const {method,conclusion,limitations,...evidence}=fields;
    const body={status,method,conclusion,limitations,evidence};
    command.mutate({signature:JSON.stringify([version.id,selected,body]),run:key=>api.reviewSource(identity.scope,version.id,selected!,{...body,request_key:key},identity.csrf_token)});
  }
  return <>
    <Button onClick={()=>{void cache.invalidateQueries({queryKey:['imports']});if(selected)void history.refetch();}}>{t.refreshReviews}</Button>
    <Table rowKey={s=>String(s.id)} size="small" dataSource={version.sources} pagination={{pageSize:20,showSizeChanger:false}}
      expandable={{expandedRowRender:s=><pre>{JSON.stringify(s,null,2)}</pre>}} columns={[
        {title:t.sources,render:(_,s)=><Button type="link" disabled={command.isPending} onClick={()=>{
          if(String(s.id)!==selected){setFields(emptyReviewFields);setStatus('insufficient');command.reset();}
          setSelected(String(s.id));setOffset(0);
        }}>{String((s.values as Record<string,unknown>).source_id)}</Button>},
        {title:t.sourceScope,render:(_,s)=>sourceScope(s.values as Record<string,unknown>)},
        {title:t.status,render:(_,s)=><Tag>{stateText(String(s.verification),t)}</Tag>},
      ]} />
    {selected && <Card className="feedback" title={`${t.sourceReviewHistory} · ${selectedValues?.source_id} · ${sourceScope(selectedValues??{})}`}>
      <Typography.Paragraph>{t.reviewBoundary}</Typography.Paragraph>
      {history.data && <Alert type={history.data.current.status==='reviewed'?'info':'warning'} title={`${t.currentReview}: ${stateText(history.data.current.status,t)}`} />}
      {identity.permissions.includes('verify_source') && <>
        <label>{t.reviewStatus}<Select className="wide-select" aria-label={t.reviewStatus} value={status} onChange={setStatus}
          options={(['pending','reviewed','insufficient','conflict'] as const).map(value=>({value,label:stateText(value,t)}))} /></label>
        {Object.entries(fields).map(([k,v])=><label className="file-picker" key={k}>{label(k==='method'?'reviewMethod':k==='conclusion'?'reviewConclusion':k==='limitations'?'reviewLimitations':`evidence_${k}`,t)}
          <Input.TextArea aria-label={label(k==='method'?'reviewMethod':k==='conclusion'?'reviewConclusion':k==='limitations'?'reviewLimitations':`evidence_${k}`,t)}
            value={v} maxLength={4000} onChange={e=>setFields(old=>({...old,[k]:e.target.value}))} /></label>)}
        <Button type="primary" disabled={!Object.values(fields).every(v=>v.trim())} loading={command.isPending} onClick={save}>{t.appendReview}</Button>
      </>}
      <Feedback error={command.error??history.error} data={command.data} t={t}/>
      <Table rowKey="id" size="small" pagination={false} dataSource={history.data?.reviews??[]} expandable={{expandedRowRender:r=><ReviewDetails review={r} t={t}/>}} columns={[
        {title:t.status,render:(_,r)=>stateText(r.status,t)},{title:t.actualActor,dataIndex:'actor_name'},
        {title:t.timestamp,render:(_,r)=>timeText(r.created_at)},{title:t.reviewConclusion,dataIndex:'conclusion'},
      ]}/>
      <Pagination current={offset/20+1} pageSize={20} total={history.data?.total??0} showSizeChanger={false} onChange={p=>setOffset((p-1)*20)}/>
    </Card>}
  </>;
}

export function CandidateActions(props:Props & {analysis:string;sku:string;window:7|30}) {
  const {identity,t,analysis,sku,window,expired}=props;
  const [offset,setOffset]=useState(0);
  const command=useCommand(props);
  const history=useQuery({queryKey:['decisions',identity.username,identity.scope,'candidate',analysis,sku,window,offset],
    queryFn:({signal})=>api.candidateHistory(identity.scope,analysis,sku,window,offset,signal)});
  useEffect(()=>{if(history.error instanceof ApiError && history.error.status===401)expired();},[history.error]);
  function submit(previous_id:string|null=null) {
    const body={analysis_id:analysis,sku,window,previous_id};
    command.mutate({signature:JSON.stringify(body),run:key=>api.submitCandidate(identity.scope,{...body,request_key:key},identity.csrf_token)});
  }
  return <Card className="feedback" title={t.candidateSubmission}>
    <Typography.Paragraph>{t.submissionBoundary}</Typography.Paragraph>
    <Button onClick={()=>{void history.refetch();}}>{t.refreshReviews}</Button>
    {history.data && <Alert type={history.data.eligibility.allowed?'info':'warning'} title={history.data.eligibility.allowed?t.candidateReady:t.candidateBlocked}
      description={history.data.eligibility.blockers.map(b=>`${label(b.code,t)} ${b.source_id??''} ${b.status?stateText(b.status,t):''}`).join(' · ')}/>}
    {identity.permissions.includes('submit') && <Button type="primary" className="feedback" loading={command.isPending} disabled={!history.data?.eligibility.allowed} onClick={()=>submit()}>{t.submitCurrentCandidate}</Button>}
    <Feedback error={command.error??history.error} data={command.data} t={t}/>
    <Table rowKey="id" size="small" pagination={false} dataSource={history.data?.submissions??[]} expandable={{expandedRowRender:s=><SubmissionDetails {...props} submission={s}/>}} columns={[
      {title:t.submissionReference,dataIndex:'id'},{title:t.status,render:(_,s)=>label(s.status,t)},
      {title:t.analysisId,dataIndex:'analysis_id'},{title:t.analysisWindow,render:(_,s)=>s.window===30?t.thirtyDays:t.sevenDays},
      {title:t.action,render:(_,s)=>identity.permissions.includes('submit')&&s.status!=='pending'&&<Button disabled={!history.data?.eligibility.allowed} loading={command.isPending} onClick={()=>submit(s.id)}>{t.reconsiderCurrent}</Button>},
    ]}/>
    <Pagination current={offset/20+1} pageSize={20} total={history.data?.total??0} showSizeChanger={false} onChange={p=>setOffset((p-1)*20)}/>
  </Card>;
}

function SubmissionDetails(props:Props & {submission:Submission}) {
  const {submission:s,identity,t}=props;
  const command=useCommand(props);
  const [reason,setReason]=useState('');
  const own=s.events[0]?.actor_name===identity.username;
  function decide(decision:'accepted'|'rejected') {
    command.mutate({signature:JSON.stringify([s.id,decision,reason]),run:key=>api.decide(identity.scope,s.id,{request_key:key,decision,reason},identity.csrf_token)});
  }
  return <>
    <Descriptions column={1} items={[
      {key:'id',label:t.submissionReference,children:s.id},{key:'version',label:t.version,children:s.version_id},
      {key:'analysis',label:t.analysisId,children:s.analysis_id},{key:'date',label:t.evaluationDate,children:`${s.evaluation_date} · ${s.timezone}`},
      {key:'rule',label:t.ruleVersion,children:s.rule_version},{key:'previous',label:t.previousSubmission,children:s.previous_id??'—'},
      {key:'scope',label:t.scope,children:t[s.scope]},{key:'simulation',label:t.simulatedInput,children:s.contains_simulated?t.yes:t.no},
      {key:'status',label:t.status,children:label(s.status,t)},
    ]}/>
    {(s.other_versions||s.newer_analyses)&&<Alert type="info" title={t.fixedOldBasis}/>}
    {s.scenario&&<ScenarioRecord scenario={s.scenario} t={t}/>}
    <Table rowKey="window" size="small" pagination={false} dataSource={Object.values(s.candidate.windows)} columns={[
      {title:t.analysisWindow,render:(_,w)=>w.window===30?t.thirtyDays:t.sevenDays},
      {title:t.predictedSales,render:(_,w)=>w.sold?.display??t.unknownResult},{title:t.contributionProfit,render:(_,w)=>w.profit?.display??t.unknownResult},
    ]}/>
    <Typography.Paragraph>{t.currentReview}: {s.eligibility.current_sources.map(v=>`${v.source_id} · ${stateText(v.status,t)}`).join(' / ')}</Typography.Paragraph>
    {!s.eligibility.allowed&&<Alert type="warning" title={t.candidateBlocked} description={s.eligibility.blockers.map(b=>`${label(b.code,t)} ${b.source_id??''}`).join(' · ')}/>}
    {s.status==='pending'&&<>
      <label>{t.decisionReason}<Input.TextArea aria-label={t.decisionReason} value={reason} maxLength={4000} onChange={e=>setReason(e.target.value)}/></label>
      <Space wrap className="feedback">
        {identity.permissions.includes('withdraw_own')&&own&&<Button loading={command.isPending} onClick={()=>command.mutate({signature:JSON.stringify([s.id,'withdraw',reason]),run:key=>api.withdraw(identity.scope,s.id,{request_key:key,reason},identity.csrf_token)})}>{t.withdrawCandidate}</Button>}
        {identity.permissions.includes('decide')&&(!own||identity.effective_test_owner)&&<>
          <Button type="primary" disabled={!reason.trim()||!s.eligibility.allowed} loading={command.isPending} onClick={()=>decide('accepted')}>{t.acceptCandidate}</Button>
          <Button disabled={!reason.trim()||!s.eligibility.allowed} loading={command.isPending} onClick={()=>decide('rejected')}>{t.rejectCandidate}</Button>
        </>}
      </Space>
      {identity.permissions.includes('decide')&&own&&!identity.effective_test_owner&&<Alert type="warning" title={t.self_review_forbidden}/>}
    </>}
    <Feedback error={command.error} data={command.data} t={t}/>
    <Typography.Title level={4}>{t.submissionEvents}</Typography.Title>
    <Table rowKey="id" size="small" pagination={false} dataSource={s.events} expandable={{expandedRowRender:e=><>
      <Typography.Paragraph>{label(e.actor_role,t)} · {t.testOwnerExercise}: {e.test_owner?t.yes:t.no}</Typography.Paragraph>
      {e.reviews.map(r=><Card key={r.id} size="small" title={`${t.reviewReference}: ${r.id}`}><ReviewDetails review={r} t={t}/></Card>)}
    </>}} columns={[
      {title:t.action,render:(_,e)=>label(e.kind,t)},{title:t.actualActor,dataIndex:'actor_name'},
      {title:t.timestamp,render:(_,e)=>timeText(e.created_at)},{title:t.decisionReason,dataIndex:'reason'},
    ]}/>
  </>;
}

export function SubmissionBoard(props:Props) {
  const {identity,t,expired}=props;
  const [status,setStatus]=useState('pending');
  const [offset,setOffset]=useState(0);
  const [selected,setSelected]=useState<string>();
  const key=['decisions',identity.username,identity.scope];
  const listing=useQuery({queryKey:[...key,'board',status,offset],queryFn:({signal})=>api.submissions(identity.scope,status,offset,signal)});
  const detail=useQuery({queryKey:[...key,'submission',selected],enabled:!!selected,queryFn:({signal})=>api.submission(identity.scope,selected!,signal)});
  const error=listing.error??detail.error;
  useEffect(()=>{if(error instanceof ApiError&&error.status===401)expired();},[error]);
  return <Card className="feedback" title={t.teamDecisions}>
    <Typography.Paragraph>{t.submissionBoundary}</Typography.Paragraph>
    <Space wrap><Select aria-label={t.submissionFilter} value={status} onChange={v=>{setStatus(v);setOffset(0);}} options={['','pending','accepted','rejected','withdrawn'].map(value=>({value,label:value?label(value,t):t.allSubmissions}))}/>
      <Button onClick={()=>{void listing.refetch();if(selected)void detail.refetch();}}>{t.refreshDecisions}</Button></Space>
    <Feedback error={error} t={t}/>
    <Table rowKey="id" size="small" pagination={false} loading={listing.isPending} dataSource={listing.data?.submissions??[]} columns={[
      {title:t.product,render:(_,s)=><Button type="link" onClick={()=>setSelected(s.id)}>{s.sku} · {s.candidate.title}</Button>},
      {title:t.status,render:(_,s)=>label(s.status,t)},{title:t.analysisWindow,render:(_,s)=>s.window===30?t.thirtyDays:t.sevenDays},
      {title:t.actualActor,render:(_,s)=>s.events[0]?.actor_name},
    ]}/>
    <Pagination current={offset/20+1} pageSize={20} total={listing.data?.total??0} showSizeChanger={false} onChange={p=>setOffset((p-1)*20)}/>
    {detail.data&&<Card className="feedback" title={t.submissionHistory}><SubmissionDetails key={detail.data.id} {...props} submission={detail.data}/></Card>}
  </Card>;
}
