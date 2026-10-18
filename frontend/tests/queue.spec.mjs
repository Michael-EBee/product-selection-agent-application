import { test, expect } from '@playwright/test';
import { spawn, spawnSync } from 'node:child_process';
import { createServer } from 'node:net';
import { resolve } from 'node:path';
import { randomUUID } from 'node:crypto';

test('cancel and linked full retry keep histories, timings and language',async({page})=>{
  const root=resolve('..');
  const python=resolve(root,process.platform==='win32'?'.venv/Scripts/python.exe':'.venv/bin/python');
  const origin='http://127.0.0.1:8012';
  // Refuse an occupied port before starting or interacting with this isolated fixture.
  const reservation=createServer();
  await new Promise((done,failed)=>{reservation.once('error',failed);reservation.listen(8012,'127.0.0.1',done);});
  await new Promise((done,failed)=>reservation.close(error=>error?failed(error):done()));
  const env={...process.env,SELECTION_DATA_DIR:resolve(root,`runtime/e2e-queue-${randomUUID()}`),SELECTION_PUBLIC_ORIGIN:origin};
  function maintenance(args) {
    const result=spawnSync(python,args,{cwd:root,env,windowsHide:true,stdio:'pipe',timeout:20000});
    expect(result.status,'SIMULATED fixture maintenance').toBe(0);
  }
  maintenance(['-m','selection_agent.cli','seed-demo']);
  const web=spawn(python,['-m','uvicorn','selection_agent.app:app','--host','127.0.0.1','--port','8012'],{cwd:root,env,windowsHide:true,stdio:'ignore'});
  try {
    await expect.poll(async()=>{
      if(web.exitCode!==null)throw new Error('Isolated queue fixture failed to start');
      try{return (await fetch(origin+'/login')).status;}catch{return 0;}
    }).toBe(200);
    await page.route('**/*',route=>new URL(route.request().url()).origin===origin?route.continue():route.abort());
    await page.goto(origin+'/login');
    await page.getByLabel('用户名').fill('demo_selector');
    await page.getByLabel('密码',{exact:true}).fill('DEMO_ONLY_Local_Test_123');
    await page.getByRole('button',{name:/^登\s*录$/}).click();
    await page.getByLabel('五表 XLSX 工作簿',{exact:true}).setInputFiles('../templates/selection-v1/simulated.xlsx');
    const uploaded=page.waitForResponse(r=>r.url().endsWith('/complete')&&r.request().method()==='POST');
    await page.getByRole('button',{name:'上传新版本',exact:true}).click();
    await uploaded;
    await expect(page.getByText('计算服务: 尚未启动',{exact:true})).toBeVisible();
    maintenance(['-m','selection_agent.cli','worker','--once']);
    await expect(page.getByText('静态检查可分析 · 测试用途',{exact:true})).toBeVisible();
    await page.getByLabel('评估日期',{exact:true}).fill('2026-10-16');
    await page.getByRole('button',{name:'选择全部商品',exact:true}).click();
    await page.getByRole('combobox',{name:'默认历史来源（可逐 SKU 调整）',exact:true}).click();
    await page.getByText('SIM-SOURCE · SIM-SELLER · Amazon_AU · Amazon',{exact:true}).click();
    await page.getByRole('heading',{name:'本版本分析历史',exact:true}).click();
    await page.getByRole('button',{name:/发起商品分析$/}).click();
    await page.getByRole('button',{name:'取消本人排队任务',exact:true}).click();
    await expect(page.getByText('排队任务已取消',{exact:true})).toBeVisible();
    await expect(page.getByText('已取消',{exact:true}).first()).toBeVisible();
    const enqueued=page.waitForResponse(r=>r.url().endsWith('/analyses')&&r.request().method()==='POST');
    await page.getByRole('button',{name:/发起商品分析$/}).click();
    await enqueued;
    maintenance(['-c',"import sqlite3; from selection_agent.config import Settings; c=sqlite3.connect(Settings.from_env().database_path); c.execute(\"CREATE TRIGGER simulated_ui_fault BEFORE INSERT ON analysis_results BEGIN SELECT RAISE(ABORT,'SIMULATED UI storage fault'); END\"); c.commit()"]);
    maintenance(['-m','selection_agent.cli','worker','--once']);
    await expect(page.getByRole('button',{name:'按原依据整次重试',exact:true})).toBeVisible();
    maintenance(['-c',"import sqlite3; from selection_agent.config import Settings; c=sqlite3.connect(Settings.from_env().database_path); c.execute('DROP TRIGGER simulated_ui_fault'); c.commit()"]);
    const response=page.waitForResponse(r=>r.url().endsWith('/retry')&&r.request().method()==='POST');
    await page.getByRole('button',{name:'按原依据整次重试',exact:true}).click();
    const result=await(await response).json();
    expect(result.executed).toBe(true);
    expect(result.job.retry_of_id).toBeTruthy();
    await page.getByRole('button',{name:'English',exact:true}).click();
    await expect(page.getByRole('cell',{name:`Original failed task : ${result.job.retry_of_id}`,exact:true})).toBeVisible();
    maintenance(['-m','selection_agent.cli','worker','--once']);
    await expect(page.getByRole('heading',{name:'Existing-product sales priority',exact:true})).toBeVisible();
    await expect(page.getByRole('cell',{name:'Processed / total batches : 1 / 1',exact:true})).toBeVisible();
    await expect(page.getByRole('cell',{name:/Complete results published \(UTC\) : \d{4}-/})).toBeVisible();
    await expect(page.getByText('492.00',{exact:true})).toBeVisible();
    await page.screenshot({path:'../runtime/screenshots/task06-queue-retry.png',fullPage:true});
  } finally {
    if(web.exitCode===null){
      const closed=new Promise(done=>web.once('close',()=>done()));
      web.kill();
      await closed;
    }
  }
});
