import { test, expect } from '@playwright/test';
import { spawn, spawnSync } from 'node:child_process';
import { createServer } from 'node:net';
import { resolve } from 'node:path';
import { randomUUID } from 'node:crypto';

test('delay child, AI failure and recovery keep bilingual fixed histories and missing-title fallback',async({page})=>{
  test.setTimeout(60000);
  const root=resolve('..');
  const python=resolve(root,process.platform==='win32'?'.venv/Scripts/python.exe':'.venv/bin/python');
  const origin='http://127.0.0.1:8015';
  const reservation=createServer();
  await new Promise((done,failed)=>{reservation.once('error',failed);reservation.listen(8015,'127.0.0.1',done);});
  await new Promise((done,failed)=>reservation.close(error=>error?failed(error):done()));
  const env={...process.env,SELECTION_DATA_DIR:resolve(root,`runtime/e2e-local-${randomUUID()}`),SELECTION_PUBLIC_ORIGIN:origin,
    SELECTION_AI_MODE:'stub',SELECTION_AI_STUB_FAULT:'none',SELECTION_AI_TIMEOUT_SECONDS:'60'};
  function maintenance(args) {
    const result=spawnSync(python,args,{cwd:root,env,windowsHide:true,stdio:'pipe',timeout:20000});
    expect(result.status,'SIMULATED fixture maintenance').toBe(0);
  }
  maintenance(['-m','selection_agent.cli','seed-demo']);
  const web=spawn(python,['-m','uvicorn','selection_agent.app:app','--host','127.0.0.1','--port','8015'],{cwd:root,env,windowsHide:true,stdio:'ignore'});
  const businessWrites=[];
  page.on('request',request=>{
    if(request.method()==='POST'&&/\/(analyses|scenarios)$/.test(new URL(request.url()).pathname))businessWrites.push(request.url());
  });
  try {
    await expect.poll(async()=>{
      if(web.exitCode!==null)throw new Error('Isolated joint fixture failed to start');
      try{return (await fetch(origin+'/login')).status;}catch{return 0;}
    }).toBe(200);
    await page.route('**/*',route=>new URL(route.request().url()).origin===origin?route.continue():route.abort());
    await page.goto(origin+'/login');
    await page.getByLabel('用户名').fill('demo_selector');
    await page.getByLabel('密码',{exact:true}).fill('DEMO_ONLY_Local_Test_123');
    await page.getByRole('button',{name:/^登\s*录$/}).click();
    await page.getByLabel('五表 XLSX 工作簿',{exact:true}).setInputFiles('../templates/acceptance-v1/joint-flow/simulated.xlsx');
    const uploaded=page.waitForResponse(r=>r.url().endsWith('/complete')&&r.request().method()==='POST');
    await page.getByRole('button',{name:'上传新版本',exact:true}).click();
    await uploaded;maintenance(['-m','selection_agent.cli','worker','--once']);
    await expect(page.getByText('静态检查可分析 · 测试用途',{exact:true})).toBeVisible();
    await page.getByLabel('评估日期',{exact:true}).fill('2026-10-16');
    await page.getByRole('button',{name:'选择全部商品',exact:true}).click();
    for(const [sku,source] of [['0001','SIM-SOURCE'],['0002','SIM-US']]){
      const picker=page.getByRole('combobox',{name:`历史来源 ${sku}`,exact:true});
      await picker.fill(source);await picker.press('Enter');await picker.press('Escape');
    }
    await page.getByLabel('需求换算系数 0002',{exact:true}).fill('0.5');
    await page.getByLabel('系数依据 0002',{exact:true}).fill('SIMULATED cross-market factor');
    const queued=page.waitForResponse(r=>r.url().endsWith('/analyses')&&r.request().method()==='POST');
    await page.getByRole('button',{name:'发起商品分析',exact:true}).click();
    const parent=await(await queued).json();maintenance(['-m','selection_agent.cli','worker','--once']);
    await expect(page.getByText('已完成',{exact:true}).first()).toBeVisible();
    await page.getByRole('button',{name:'0001 · SIMULATED 商品 0001',exact:true}).click();
    const panel=page.getByTestId('ai-conversation');
    await panel.getByLabel('解释或追问问题',{exact:true}).fill('解释原分析固定利润');
    const asked=page.waitForResponse(r=>r.url().endsWith('/questions')&&r.request().method()==='POST');
    await panel.getByRole('button',{name:'请求解释',exact:true}).click();await asked;
    maintenance(['-m','selection_agent.cli','ai-worker','--once']);
    await expect(panel.getByTestId('ai-answer')).toContainText('模拟回复');
    env.SELECTION_AI_STUB_FAULT='network';
    await page.getByRole('combobox',{name:'目标供应记录',exact:true}).click();
    await page.getByText('SIM-PLAN-1 · 20 · 2026-10-16',{exact:true}).click();
    await page.getByLabel('新到仓日期',{exact:true}).fill('2026-11-09');
    await page.getByLabel('新可售日期或带时区时刻',{exact:true}).fill('2026-11-10');
    await page.getByLabel('延期假设依据',{exact:true}).fill('SIMULATED joint delay');
    await page.getByRole('combobox',{name:'仓储计划处理',exact:true}).click();
    await page.getByText('沿用原计划',{exact:true}).click();
    await page.getByLabel('仓储复核依据',{exact:true}).fill('SIMULATED daily storage still applies');
    await page.getByRole('button',{name:/预览单 SKU 差异$/}).click();
    await expect(page.getByRole('button',{name:'明确保存并重算全部 SKU',exact:true})).toBeEnabled();
    const saving=page.waitForResponse(r=>r.url().endsWith('/scenarios')&&r.request().method()==='POST');
    await page.getByRole('button',{name:'明确保存并重算全部 SKU',exact:true}).click();
    const child=await(await saving).json();maintenance(['-m','selection_agent.cli','worker','--once']);
    await expect(page.getByTestId('saved-scenario')).toContainText(parent.id);
    await expect(page.getByText('已完成',{exact:true}).first()).toBeVisible();
    await page.getByRole('button',{name:'0001 · SIMULATED 商品 0001',exact:true}).click();
    await expect(panel).not.toContainText('解释原分析固定利润');
    await panel.getByLabel('解释或追问问题',{exact:true}).fill('解释子情景固定利润');
    const childAsked=page.waitForResponse(r=>r.url().endsWith('/questions')&&r.request().method()==='POST');
    await panel.getByRole('button',{name:'请求解释',exact:true}).click();await childAsked;
    maintenance(['-m','selection_agent.cli','ai-worker','--once']);
    await expect(panel.getByText('解释通路错误，可手动重试',{exact:true})).toBeVisible();
    await expect(page.getByText('237.00',{exact:true}).first()).toBeVisible();
    await page.getByRole('button',{name:'English',exact:true}).click();
    expect(businessWrites).toHaveLength(2);
    env.SELECTION_AI_STUB_FAULT='none';
    const retrying=page.waitForResponse(r=>r.url().endsWith('/retry')&&r.request().method()==='POST');
    await panel.getByRole('button',{name:'Retry explanation only',exact:true}).click();await retrying;
    maintenance(['-m','selection_agent.cli','ai-worker','--once']);
    await expect(panel.getByTestId('ai-answer')).toContainText('SIMULATED REPLY');
    await panel.screenshot({path:'../runtime/screenshots/task09-joint-ai.png'});
    await page.getByRole('combobox',{name:'Recommendation type',exact:true}).click();
    await page.getByText('New-listing candidates pending validation',{exact:true}).click();
    await page.getByRole('button',{name:'0002 · 0002',exact:true}).click();
    await page.getByRole('combobox',{name:'Recommendation window',exact:true}).click();
    await page.locator('.ant-select-item-option-content').filter({hasText:/^Next 7 days$/}).click();
    await expect(page.getByText('-7.00',{exact:true}).first()).toBeVisible();
    expect(businessWrites).toHaveLength(2);
    await page.reload();
    await page.getByRole('button',{name:child.version_id,exact:true}).click();
    await page.getByRole('button',{name:parent.id,exact:true}).click();
    await page.getByRole('button',{name:'0001 · SIMULATED 商品 0001',exact:true}).click();
    await expect(panel.getByTestId('ai-answer')).toContainText('模拟回复');
    await expect(panel).toContainText('解释原分析固定利润');
    await expect(panel).not.toContainText('解释子情景固定利润');
    expect(businessWrites).toHaveLength(2);
  } finally {
    if(web.exitCode===null){
      const closed=new Promise(done=>web.once('close',()=>done()));web.kill();await closed;
    }
  }
});
