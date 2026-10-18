import { useEffect, useRef, useState } from 'react';
import { Alert, Button, Card, Descriptions, Input, Select, Space, Table, Typography } from 'antd';
import { useMutation, useQuery } from '@tanstack/react-query';
import { api, ApiError, type Analysis, type DataVersion, type Identity, type ResultDetail, type ScenarioInput, type ScenarioView, type StoragePlan } from './api';
import type { Messages } from './i18n';

type Props = { job:Analysis; identity:Identity; t:Messages; expired:()=>void };
const label = (code:string,t:Messages) => t[code as keyof Messages] ?? code;

export function ScenarioRecord({ scenario:s, t, select }: { scenario:ScenarioView; t:Messages; select?:(id:string)=>void }) {
  return <Card className="feedback" title={t.savedScenario} data-testid="saved-scenario">
    <Alert type="info" title={t.scenarioBoundary}/>
    <Descriptions column={1} items={[
      {key:'parent',label:t.parentAnalysis,children:select?<Button type="link" onClick={()=>select(s.parent_analysis_id)}>{s.parent_analysis_id}</Button>:s.parent_analysis_id},
      {key:'target',label:t.targetSupply,children:`${s.sku} · ${s.target_input_id}`},
      {key:'dates',label:t.supplyDateChanges,children:`${s.original.arrival??'—'} → ${s.proposed.arrival??'—'} / ${s.original.available??'—'} → ${s.proposed.available??'—'}`},
      {key:'actor',label:t.actualActor,children:`${s.actor_name} · ${new Date(s.created_at*1000).toISOString()}`},
      {key:'basis',label:t.delayBasis,children:s.basis},
      {key:'nature',label:t.scenarioNature,children:s.nature==='simulated'?t.simulatedAssumption:t.manualAssumption},
      {key:'storage',label:t.storageReview,children:`${label(`storage_${s.storage.mode}`,t)} · ${s.storage.basis}`},
    ]}/>
    {s.storage.plans.length>0&&<details><summary>{t.replacementStorage}</summary><pre>{JSON.stringify(s.storage.plans,null,2)}</pre></details>}
  </Card>;
}

function Comparison({ before, after, t }: {before:ResultDetail;after:ResultDetail;t:Messages}) {
  return <div data-testid="scenario-comparison"><Table size="small" rowKey="window" pagination={false} dataSource={[7,30].map(window=>({window,
    before:before.windows[String(window)],after:after.windows[String(window)]}))} columns={[
    {title:t.analysisWindow,render:(_,r)=>r.window===7?t.sevenDays:t.thirtyDays},
    {title:`${t.beforeScenario} · ${t.predictedSales}`,render:(_,r)=>r.before.sold?.display??t.unknownResult},
    {title:`${t.afterScenario} · ${t.predictedSales}`,render:(_,r)=>r.after.sold?.display??t.unknownResult},
    {title:`${t.beforeScenario} · ${t.contributionProfit}`,render:(_,r)=>r.before.profit?.display??t.unknownResult},
    {title:`${t.afterScenario} · ${t.contributionProfit}`,render:(_,r)=>r.after.profit?.display??t.unknownResult},
    {title:t.beforeScenario,render:(_,r)=>[...r.before.risks,...r.before.reasons].map(c=>label(c,t)).join(' · ')},
    {title:t.afterScenario,render:(_,r)=>[...r.after.risks,...r.after.reasons].map(c=>label(c,t)).join(' · ')},
  ]} scroll={{x:1000}}/></div>;
}

export function ScenarioComparison({ job, detail, identity, t, expired }:Props & {detail:ResultDetail}) {
  const parent=job.scenario?.parent_analysis_id;
  const before=useQuery({queryKey:['scenario-parent',identity.username,identity.scope,parent,detail.sku],enabled:!!parent,
    queryFn:({signal})=>api.analysisSku(identity.scope,parent!,detail.sku,signal)});
  useEffect(()=>{if(before.error instanceof ApiError&&before.error.status===401)expired();},[before.error]);
  if(!parent)return null;
  return <Card className="feedback" title={t.fixedComparison}>
    {before.error&&<Alert type="error" title={t.unavailable}/>}
    {before.data&&<Comparison before={before.data} after={detail} t={t}/>}
  </Card>;
}

export function Scenarios({ job, detail, version, identity, t, expired, saved }:Props & {detail:ResultDetail;version:DataVersion;saved:(job:Analysis)=>void}) {
  const [target,setTarget]=useState<string>();
  const [arrival,setArrival]=useState('');
  const [available,setAvailable]=useState('');
  const [basis,setBasis]=useState('');
  const [nature,setNature]=useState<'plan'|'simulated'>('plan');
  const [mode,setMode]=useState<ScenarioInput['storage']['mode']>();
  const [storageBasis,setStorageBasis]=useState('');
  const [plans,setPlans]=useState<StoragePlan[]>([]);
  const pending=useRef<{signature:string;key:string}|null>(null);
  const listing=useQuery({queryKey:['scenario-plans',identity.username,identity.scope,job.id,detail.sku],
    queryFn:({signal})=>api.supplyPlans(identity.scope,job.id,detail.sku,signal)});
  const selected=listing.data?.find(p=>p.input_id===target)?.values as Record<string,string>|undefined;
  const body:ScenarioInput|null=selected&&mode?{target_input_id:target!,original:{arrival:selected.arrival_date||null,available:selected.available_at||selected.available_date||null},
    proposed:{arrival:arrival||null,available:available||null},basis,nature,storage:{mode,basis:storageBasis,plans:mode==='replace'?plans:[]}}:null;
  const signature=JSON.stringify(body);
  const preview=useMutation({mutationFn:async(input:ScenarioInput)=>({signature:JSON.stringify(input),data:await api.scenarioPreview(identity.scope,job.id,input,identity.csrf_token)})});
  const save=useMutation({mutationFn:(input:ScenarioInput)=>{
    const sig=JSON.stringify(input);
    if(pending.current?.signature!==sig)pending.current={signature:sig,key:crypto.randomUUID()};
    return api.saveScenario(identity.scope,job.id,{...input,request_key:pending.current.key,confirm:true},identity.csrf_token);
  },onSuccess:result=>{pending.current=null;saved(result);}});
  const error=listing.error??preview.error??save.error;
  useEffect(()=>{if(error instanceof ApiError&&error.status===401)expired();},[error]);
  const currentPreview=preview.data?.signature===signature?preview.data.data:null;
  const canPreview=!!body&&!!basis.trim()&&!!storageBasis.trim()&&(mode!=='replace'||plans.length>0);
  const sourceOptions=version.sources.map(s=>({value:s.id,label:String((s.values as Record<string,unknown>).source_id)}));
  function updatePlan(index:number,change:Partial<StoragePlan>){setPlans(old=>old.map((p,i)=>i===index?{...p,...change}:p));}
  return <Card className="feedback" title={t.delayScenario}>
    <Typography.Paragraph>{t.delayInstructions}</Typography.Paragraph>
    {error&&<Alert type="error" title={error instanceof ApiError?label(error.code,t):t.unavailable}/>}
    <label>{t.targetSupply}<Select className="wide-select" aria-label={t.targetSupply} value={target} loading={listing.isPending}
      onChange={id=>{setTarget(id);setBasis('');setMode(undefined);setStorageBasis('');setPlans([]);setNature('plan');
        const v=listing.data?.find(p=>p.input_id===id)?.values as Record<string,string>;setArrival(v.arrival_date||'');setAvailable(v.available_at||v.available_date||'');}}
      options={listing.data?.map(p=>{const v=p.values as Record<string,string>;return{value:p.input_id,label:`${v.record_id} · ${v.quantity} · ${v.available_at||v.available_date||'—'}`};})}/></label>
    {listing.data?.length===0&&<Alert type="info" title={t.noSupplyPlans}/>}
    {selected&&<>
      <Descriptions className="feedback" column={1} items={[
        {key:'record',label:t.targetSupply,children:`${selected.record_id} · ${selected.source_id} · ${selected.stock_ref} · ${selected.location} · ${selected.quantity}`},
        {key:'arrival',label:t.originalArrival,children:selected.arrival_date||'—'},
        {key:'available',label:t.originalAvailable,children:selected.available_at||selected.available_date||'—'},
        {key:'scope',label:t.affectedScope,children:`${detail.sku} · ${String(job.context.skus)} · ${job.version_id} · ${job.id}`},
      ]}/>
      <label>{t.newArrival}<Input type="date" aria-label={t.newArrival} value={arrival} onChange={e=>setArrival(e.target.value)}/></label>
      <label>{t.newAvailable}<Input aria-label={t.newAvailable} value={available} onChange={e=>setAvailable(e.target.value)}/></label>
      <label>{t.delayBasis}<Input.TextArea aria-label={t.delayBasis} value={basis} maxLength={4000} onChange={e=>setBasis(e.target.value)}/></label>
      <label>{t.scenarioNature}<Select className="wide-select" aria-label={t.scenarioNature} value={nature} onChange={setNature}
        options={[{value:'plan',label:t.manualAssumption},{value:'simulated',label:t.simulatedAssumption}]}/></label>
      <Typography.Paragraph>{t.originalStorage}: {detail.evidence.map(r=>r.values as Record<string,unknown>).filter(v=>v.item==='w')
        .map(v=>`${v.warehouse_scope}: ${v.valid_from} — ${v.valid_to} / ${v.aud_amount??t.unknownResult} AUD / ${v.source_id}`).join(' · ')||t.unknownResult}</Typography.Paragraph>
      <label>{t.storageReview}<Select className="wide-select" aria-label={t.storageReview} value={mode} onChange={setMode}
        options={(['keep','replace','unknown'] as const).map(value=>({value,label:label(`storage_${value}`,t)}))}/></label>
      <label>{t.storageBasis}<Input.TextArea aria-label={t.storageBasis} value={storageBasis} maxLength={4000} onChange={e=>setStorageBasis(e.target.value)}/></label>
      {mode==='replace'&&<>
        <Typography.Paragraph>{t.storagePlanNotice}</Typography.Paragraph>
        {plans.map((plan,index)=><Card key={index} size="small" title={`${t.replacementStorage} ${index+1}`}>
          <label>{t.sources}<Select className="wide-select" aria-label={`${t.storageSource} ${index+1}`} value={plan.source_input_id||undefined} options={sourceOptions} onChange={source_input_id=>updatePlan(index,{source_input_id})}/></label>
          {(['warehouse_scope','valid_from','valid_to','aud_amount','original_ref','basis','tax_basis'] as const).map(field=><label key={field}>{label(`storage_${field}`,t)}
            <Input aria-label={`${label(`storage_${field}`,t)} ${index+1}`} type={field==='valid_from'||field==='valid_to'?'date':'text'} value={plan[field]??''}
              onChange={e=>updatePlan(index,{[field]:field==='aud_amount'?e.target.value||null:e.target.value})}/></label>)}
          <Select aria-label={`${t.scenarioNature} ${index+1}`} value={plan.nature} onChange={nature=>updatePlan(index,{nature})}
            options={[{value:'plan',label:t.manualAssumption},{value:'simulated',label:t.simulatedAssumption}]}/>
          <Button onClick={()=>setPlans(old=>old.filter((_,i)=>i!==index))}>{t.removeStoragePlan}</Button>
        </Card>)}
        <Button onClick={()=>setPlans(old=>[...old,{source_input_id:'',warehouse_scope:'',valid_from:'',valid_to:'',aud_amount:null,nature:'plan',original_ref:'',basis:'',tax_basis:''}])}>{t.addStoragePlan}</Button>
      </>}
      <Space wrap className="feedback">
        <Button disabled={!canPreview||save.isPending} loading={preview.isPending} onClick={()=>body&&preview.mutate(body)}>{t.previewScenario}</Button>
        <Button type="primary" disabled={!currentPreview||preview.isPending} loading={save.isPending} onClick={()=>body&&save.mutate(body)}>{t.saveScenario}</Button>
      </Space>
      {currentPreview&&<><Alert type="info" title={t.previewBoundary}/><Comparison before={currentPreview.before} after={currentPreview.after} t={t}/></>}
    </>}
  </Card>;
}
