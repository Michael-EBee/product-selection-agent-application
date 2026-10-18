import { test, expect } from '@playwright/test';
import { spawn, spawnSync } from 'node:child_process';
import { createServer } from 'node:net';
import { resolve } from 'node:path';
import { randomUUID } from 'node:crypto';

test('unconfigured AI preserves results and manual linked retry survives Web restart',async({page})=>{
  test.setTimeout(60000);
  const root=resolve('..');
  const python=resolve(root,process.platform==='win32'?'.venv/Scripts/python.exe':'.venv/bin/python');
  const origin='http://127.0.0.1:8013';
  const reservation=createServer();
  await new Promise((done,failed)=>{reservation.once('error',failed);reservation.listen(8013,'127.0.0.1',done);});
  await new Promise((done,failed)=>reservation.close(error=>error?failed(error):done()));
  const env={...process.env,SELECTION_DATA_DIR:resolve(root,`runtime/e2e-ai-${randomUUID()}`),SELECTION_PUBLIC_ORIGIN:origin,
    SELECTION_AI_MODE:'disabled',SELECTION_AI_STUB_FAULT:'none',SELECTION_AI_TIMEOUT_SECONDS:'60'};
  function maintenance(args) {
    const result=spawnSync(python,args,{cwd:root,env,windowsHide:true,stdio:'pipe',timeout:20000});
    expect(result.status,'SIMULATED fixture maintenance').toBe(0);
  }
  let web;
  async function start() {
    web=spawn(python,['-m','uvicorn','selection_agent.app:app','--host','127.0.0.1','--port','8013'],{cwd:root,env,windowsHide:true,stdio:'ignore'});
    await expect.poll(async()=>{
      if(web.exitCode!==null)throw new Error('Isolated AI fixture failed to start');
      try{return (await fetch(origin+'/login')).status;}catch{return 0;}
    }).toBe(200);
  }
  async function stop() {
    if(web&&web.exitCode===null){
      const closed=new Promise(done=>web.once('close',()=>done()));
      web.kill();
      await closed;
    }
  }
  maintenance(['-m','selection_agent.cli','seed-demo']);
  try {
    await start();
    await page.route('**/*',route=>new URL(route.request().url()).origin===origin?route.continue():route.abort());
    await page.goto(origin+'/login');
    await page.getByLabel('用户名').fill('demo_selector');
    await page.getByLabel('密码',{exact:true}).fill('DEMO_ONLY_Local_Test_123');
    await page.getByRole('button',{name:/^登\s*录$/}).click();
    await page.getByLabel('五表 XLSX 工作簿',{exact:true}).setInputFiles('../templates/selection-v1/simulated.xlsx');
    const uploaded=page.waitForResponse(r=>r.url().endsWith('/complete')&&r.request().method()==='POST');
    await page.getByRole('button',{name:'上传新版本',exact:true}).click();
    await uploaded;
    maintenance(['-m','selection_agent.cli','worker','--once']);
    await expect(page.getByText('静态检查可分析 · 测试用途',{exact:true})).toBeVisible();
    await page.getByLabel('评估日期',{exact:true}).fill('2026-10-16');
    await page.getByRole('button',{name:'选择全部商品',exact:true}).click();
    await page.getByRole('combobox',{name:'默认历史来源（可逐 SKU 调整）',exact:true}).click();
    await page.getByText('SIM-SOURCE · SIM-SELLER · Amazon_AU · Amazon',{exact:true}).click();
    await page.getByRole('heading',{name:'本版本分析历史',exact:true}).click();
    const enqueued=page.waitForResponse(r=>r.url().endsWith('/analyses')&&r.request().method()==='POST');
    await page.getByRole('button',{name:'发起商品分析',exact:true}).click();
    await enqueued;
    maintenance(['-m','selection_agent.cli','worker','--once']);
    await expect(page.getByText('已完成',{exact:true}).first()).toBeVisible();
    await page.getByRole('button',{name:'0001 · SIMULATED 商品 0001',exact:true}).click();
    const panel=page.getByTestId('ai-conversation');
    await expect(panel.getByText('模型未配置／实际访问关闭',{exact:true})).toBeVisible();
    await panel.getByLabel('解释或追问问题',{exact:true}).fill('解释固定利润');
    const failed=page.waitForResponse(r=>r.url().endsWith('/questions')&&r.request().method()==='POST');
    await panel.getByRole('button',{name:'请求解释',exact:true}).click();
    const original=await(await failed).json();
    expect(original.failure_code).toBe('AI_NOT_CONFIGURED');
    expect(original.sent_body).toBeNull();
    await expect(panel.getByRole('button',{name:'仅重试解释',exact:true})).toBeVisible();
    await expect(panel.getByTestId('ai-answer')).toHaveCount(0);
    await expect(page.getByText('492.00',{exact:true}).first()).toBeVisible();
    await stop();
    env.SELECTION_AI_MODE='stub';
    await start();
    await page.reload();
    await page.getByRole('button',{name:original.version_id,exact:true}).click();
    await page.getByRole('button',{name:original.analysis_id,exact:true}).click();
    await page.getByRole('button',{name:'0001 · SIMULATED 商品 0001',exact:true}).click();
    await page.getByRole('button',{name:'English',exact:true}).click();
    const retried=page.waitForResponse(r=>r.url().endsWith('/retry')&&r.request().method()==='POST');
    await panel.getByRole('button',{name:'Retry explanation only',exact:true}).click();
    const retry=await(await retried).json();
    expect(retry.id).not.toBe(original.id);
    expect(retry.retry_of_id).toBe(original.id);
    expect(retry.analysis_id).toBe(original.analysis_id);
    expect(retry.language).toBe('en');
    expect(retry.status).toBe('queued');
    await expect(panel.getByText('Explanation queued',{exact:true}).first()).toBeVisible();
    maintenance(['-m','selection_agent.cli','ai-worker','--once']);
    await expect(panel.getByTestId('ai-answer')).toContainText('SIMULATED REPLY');
    await expect(panel.getByRole('cell',{name:'解释固定利润',exact:true})).toHaveCount(2);
    await expect(panel.getByRole('cell',{name:'zh',exact:true})).toBeVisible();
    await expect(panel.getByText('Explanation failed; results remain available',{exact:true})).toBeVisible();
    await expect(page.getByText('492.00',{exact:true}).first()).toBeVisible();
    await panel.screenshot({path:'../runtime/screenshots/task08-ai-recovery.png'});
  } finally {
    await stop();
  }
});
