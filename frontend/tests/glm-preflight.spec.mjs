import { test, expect } from '@playwright/test';
import { spawn, spawnSync } from 'node:child_process';
import { createServer } from 'node:net';
import { resolve } from 'node:path';
import { randomUUID } from 'node:crypto';

test('official model path stays unsent without credentials and preserves bilingual fixed results',async({page})=>{
  test.setTimeout(60000);
  const root=resolve('..');
  const python=resolve(root,process.platform==='win32'?'.venv/Scripts/python.exe':'.venv/bin/python');
  const origin='http://127.0.0.1:8016';
  const reservation=createServer();
  await new Promise((done,failed)=>{reservation.once('error',failed);reservation.listen(8016,'127.0.0.1',done);});
  await new Promise((done,failed)=>reservation.close(error=>error?failed(error):done()));
  const env={...process.env,SELECTION_DATA_DIR:resolve(root,`runtime/e2e-glm-${randomUUID()}`),
    SELECTION_PUBLIC_ORIGIN:origin,SELECTION_AI_MODE:'glm',SELECTION_AI_TIMEOUT_SECONDS:'60'};
  delete env.SELECTION_AI_API_KEY;
  delete env.ZAI_API_KEY;
  delete env.SELECTION_AI_ALLOW_SEND;
  function maintenance(args) {
    const result=spawnSync(python,args,{cwd:root,env,windowsHide:true,stdio:'pipe',timeout:20000});
    expect(result.status,'isolated SIMULATED fixture maintenance').toBe(0);
    return result.stdout.toString();
  }
  const fixture=JSON.parse(maintenance(['-c',
    'import json,os; from pathlib import Path; from tests.test_decisions import prepared; '+
    's,c,r,v,a=prepared(Path(os.environ["SELECTION_DATA_DIR"])); print(json.dumps({"version":v,"analysis":a}))']));
  const web=spawn(python,['-m','uvicorn','selection_agent.app:app','--host','127.0.0.1','--port','8016'],
    {cwd:root,env,windowsHide:true,stdio:'ignore'});
  try {
    await expect.poll(async()=>{
      if(web.exitCode!==null)throw new Error('Isolated model preflight fixture failed to start');
      try{return (await fetch(origin+'/login')).status;}catch{return 0;}
    }).toBe(200);
    await page.route('**/*',route=>new URL(route.request().url()).origin===origin?route.continue():route.abort());
    await page.goto(origin+'/login');
    await page.getByLabel('用户名').fill('importer');
    await page.getByLabel('密码',{exact:true}).fill('TEST_ONLY_NotARealPassword_123');
    await page.getByRole('button',{name:/^登\s*录$/}).click();
    await page.getByLabel('用途',{exact:true}).selectOption('test');
    await page.getByRole('button',{name:fixture.version,exact:true}).click();
    await page.getByRole('button',{name:fixture.analysis,exact:true}).click();
    await page.getByRole('button',{name:'0001 · SIMULATED 商品 0001',exact:true}).click();
    const panel=page.getByTestId('ai-conversation');
    await expect(panel.getByText('官方模型通路（仅模拟输入）',{exact:true})).toBeVisible();
    await panel.getByLabel('解释或追问问题',{exact:true}).fill('解释固定模拟利润');
    const asked=page.waitForResponse(r=>r.url().endsWith('/questions')&&r.request().method()==='POST');
    await panel.getByRole('button',{name:'请求解释',exact:true}).click();
    const queued=await(await asked).json();
    expect(queued.status).toBe('queued');expect(queued.provider_kind).toBe('glm');
    maintenance(['-m','selection_agent.cli','ai-worker','--once']);
    await expect(panel.getByText('模型未配置／实际访问关闭',{exact:true})).toBeVisible();
    await expect(panel.getByTestId('ai-answer')).toHaveCount(0);
    await panel.getByText('本次请求与证据映射',{exact:true}).click();
    await expect(panel.getByText('本次未发送，以下为计划摘要',{exact:true})).toBeVisible();
    await expect(panel.getByTestId('ai-audit')).toContainText('glm-4.7-flash');
    await expect(page.getByText('492.00',{exact:true}).first()).toBeVisible();
    await page.getByRole('button',{name:'English',exact:true}).click();
    await expect(panel.getByText('Official model path (simulated inputs only)',{exact:true}).first()).toBeVisible();
    await expect(panel.getByText('Model not configured / real access disabled',{exact:true})).toBeVisible();
    await expect(panel.getByRole('button',{name:'Retry explanation only',exact:true})).toBeVisible();
    await expect(panel.getByRole('cell',{name:'解释固定模拟利润',exact:true})).toBeVisible();
    await expect(page.getByText('492.00',{exact:true}).first()).toBeVisible();
    await panel.getByText('Request and evidence mapping',{exact:true}).click();
    await panel.screenshot({path:'../runtime/screenshots/task10-glm-preflight.png'});
  } finally {
    if(web.exitCode===null){const closed=new Promise(done=>web.once('close',done));web.kill();await closed;}
  }
});
