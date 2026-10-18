import { test, expect, type Page } from '@playwright/test';

async function signIn(page:Page, username:string) {
  await page.goto('/login');
  await page.getByLabel('用户名').fill(username);
  await page.getByLabel('密码',{exact:true}).fill('DEMO_ONLY_Local_Test_123');
  await page.getByRole('button',{name:/^登\s*录$/}).click();
}

test('ordinary source review, submission, decision and later conflict retain both histories',async({browser})=>{
  test.setTimeout(60_000);
  const selectorContext=await browser.newContext();
  const reviewerContext=await browser.newContext();
  for(const context of [selectorContext,reviewerContext])
    await context.route('**/*',route=>new URL(route.request().url()).origin==='http://127.0.0.1:8011'?route.continue():route.abort());
  const selector=await selectorContext.newPage();
  const reviewer=await reviewerContext.newPage();
  await signIn(selector,'demo_selector');
  await selector.getByLabel('五表 XLSX 工作簿',{exact:true}).setInputFiles('../templates/selection-v1/simulated.xlsx');
  const created=selector.waitForResponse(r=>r.url().endsWith('/versions')&&r.request().method()==='POST');
  await selector.getByRole('button',{name:'上传新版本',exact:true}).click();
  const version=await(await created).json();
  await expect(selector.getByText('静态检查可分析 · 测试用途',{exact:true})).toBeVisible({timeout:30000});
  await selector.getByLabel('评估日期',{exact:true}).fill('2026-10-16');
  await selector.getByRole('button',{name:'选择全部商品',exact:true}).click();
  await selector.getByRole('combobox',{name:'默认历史来源（可逐 SKU 调整）',exact:true}).click();
  await selector.getByText('SIM-SOURCE · SIM-SELLER · Amazon_AU · Amazon',{exact:true}).click();
  await selector.getByRole('heading',{name:'本版本分析历史',exact:true}).click();
  await selector.getByRole('button',{name:'发起商品分析',exact:true}).click();
  await expect(selector.getByRole('heading',{name:'已有商品销售优先级',exact:true})).toBeVisible({timeout:30000});
  await selector.getByRole('button',{name:'0001 · SIMULATED 商品 0001',exact:true}).click();
  await expect(selector.getByRole('button',{name:'提交当前候选',exact:true})).toBeDisabled();
  await signIn(reviewer,'demo_supervisor');
  await reviewer.getByRole('button',{name:version.id,exact:true}).click();
  await reviewer.getByRole('button',{name:'SIM-SOURCE',exact:true}).click();
  const evidence={
    '复核方法':'SIMULATED original comparison',
    '原始材料或记录引用':'SIMULATED workbook and retained originals',
    '业务范围证据':'SIM-SELLER / Amazon_AU / 2026-10-16',
    '原记录到模板／SKU 映射':'SIMULATED field and SKU mapping',
    '事实、计划与模拟性质':'All values remain simulated; dates remain planned',
    '缺失与冲突检查':'SIMULATED no critical discrepancy',
    '复核结论':'SIMULATED review exercise complete',
    '限制与待补证':'Test use only; no real source verification',
  };
  for(const [name,value] of Object.entries(evidence)) await reviewer.getByLabel(name,{exact:true}).fill(value);
  await reviewer.getByRole('combobox',{name:'新的复核状态',exact:true}).click();
  await reviewer.getByText('已按约定复核',{exact:true}).click();
  await reviewer.getByRole('button',{name:'追加复核记录',exact:true}).click();
  await expect(reviewer.getByText('复核记录已追加',{exact:true})).toBeVisible();
  await selector.getByRole('button',{name:'刷新核验与候选状态',exact:true}).last().click();
  await expect(selector.getByRole('button',{name:'提交当前候选',exact:true})).toBeEnabled();
  await selector.getByRole('button',{name:'提交当前候选',exact:true}).click();
  await expect(selector.getByText('提交已生效',{exact:true})).toBeVisible();
  await reviewer.getByRole('button',{name:'刷新团队候选',exact:true}).click();
  await reviewer.getByRole('button',{name:'0001 · SIMULATED 商品 0001',exact:true}).click();
  await expect(reviewer.getByText('492.00',{exact:true})).toBeVisible();
  await reviewer.getByLabel('决定理由／撤回说明',{exact:true}).fill('SIMULATED review of both windows');
  await reviewer.getByRole('button',{name:'English',exact:true}).click();
  await expect(reviewer.getByLabel('Decision reason / withdrawal note',{exact:true})).toHaveValue('SIMULATED review of both windows');
  await reviewer.getByRole('button',{name:'Accept candidate',exact:true}).click();
  await expect(reviewer.getByText('Accepted',{exact:true}).first()).toBeVisible();
  await reviewer.getByRole('combobox',{name:'New review status',exact:true}).click();
  await reviewer.getByText('Conflict found',{exact:true}).click();
  await reviewer.getByLabel('Review conclusion',{exact:true}).fill('SIMULATED later conflict found');
  await reviewer.getByRole('button',{name:'Append review record',exact:true}).click();
  await expect(reviewer.getByText('Current review: SIM-SOURCE · Conflict found',{exact:true})).toBeVisible();
  await expect(reviewer.getByText('Accepted',{exact:true}).first()).toBeVisible();
  await reviewer.getByRole('row').filter({has:reviewer.getByRole('cell',{name:'Accepted',exact:true})}).getByRole('button',{name:'Expand row',exact:true}).click();
  await expect(reviewer.getByRole('cell',{name:'Status : Reviewed under the agreed method',exact:true})).toBeVisible();
  await reviewer.screenshot({path:'../runtime/screenshots/task05-decision-conflict.png',fullPage:true});
  await selectorContext.close();
  await reviewerContext.close();
});

test('review drafts and feedback stay with the selected source',async({browser})=>{
  const context=await browser.newContext();
  await context.route('**/*',route=>new URL(route.request().url()).origin==='http://127.0.0.1:8011'?route.continue():route.abort());
  const page=await context.newPage();
  await signIn(page,'demo_selector');
  await page.getByLabel('五表 XLSX 工作簿',{exact:true}).setInputFiles('../templates/recommendations-demo/simulated.xlsx');
  const created=page.waitForResponse(r=>r.url().endsWith('/versions')&&r.request().method()==='POST');
  await page.getByRole('button',{name:'上传新版本',exact:true}).click();
  const version=await(await created).json();
  await expect(page.getByText('静态检查可分析 · 测试用途',{exact:true})).toBeVisible({timeout:30000});
  await page.getByRole('button',{name:'退出登录',exact:true}).click();
  await signIn(page,'demo_supervisor');
  await page.getByRole('button',{name:version.id,exact:true}).click();
  await page.getByRole('button',{name:'SIM-SOURCE',exact:true}).click();
  for(const name of ['复核方法','原始材料或记录引用','业务范围证据','原记录到模板／SKU 映射','事实、计划与模拟性质','缺失与冲突检查','复核结论','限制与待补证'])
    await page.getByLabel(name,{exact:true}).fill('SIMULATED evidence for SIM-SOURCE only');
  await page.getByRole('combobox',{name:'新的复核状态',exact:true}).click();
  await page.getByText('已按约定复核',{exact:true}).click();
  await expect(page.getByRole('button',{name:'追加复核记录',exact:true})).toBeEnabled();
  await page.getByRole('button',{name:'追加复核记录',exact:true}).click();
  await expect(page.getByText('复核记录已追加',{exact:true})).toBeVisible();
  await page.getByRole('button',{name:'SIM-US',exact:true}).click();
  await expect(page.getByLabel('复核方法',{exact:true})).toHaveValue('');
  await expect(page.getByRole('button',{name:/追加复核记录$/})).toBeDisabled();
  await expect(page.locator('#root').getByText('证据不足／无法判断',{exact:true})).toBeVisible();
  await expect(page.getByText('复核记录已追加',{exact:true})).not.toBeVisible();
  await expect(page.getByText('来源复核历史 · SIM-US · SIMULATED-ERP · SIM-SELLER · Amazon_US · Amazon',{exact:true})).toBeVisible();
  await page.getByRole('button',{name:'SIM-SOURCE',exact:true}).click();
  await expect(page.getByLabel('复核方法',{exact:true})).toHaveValue('');
  await context.close();
});
