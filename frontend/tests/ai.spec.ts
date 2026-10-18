import { test, expect } from '@playwright/test';

test.beforeEach(async ({context})=>{
  await context.route('**/*',route=>new URL(route.request().url()).origin==='http://127.0.0.1:8011'?route.continue():route.abort());
});

test('local AI audit, language history and sensitive text rejection keep fixed recommendations',async({page})=>{
  await page.goto('/login');
  await page.getByLabel('用户名').fill('demo_selector');
  await page.getByLabel('密码',{exact:true}).fill('DEMO_ONLY_Local_Test_123');
  await page.getByRole('button',{name:/^登\s*录$/}).click();
  await page.getByLabel('五表 XLSX 工作簿',{exact:true}).setInputFiles('../templates/selection-v1/simulated.xlsx');
  await page.getByRole('button',{name:'上传新版本',exact:true}).click();
  await expect(page.getByText('静态检查可分析 · 测试用途',{exact:true})).toBeVisible({timeout:30000});
  await page.getByLabel('评估日期',{exact:true}).fill('2026-10-16');
  await page.getByRole('button',{name:'选择全部商品',exact:true}).click();
  await page.getByRole('combobox',{name:'默认历史来源（可逐 SKU 调整）',exact:true}).click();
  await page.getByText('SIM-SOURCE · SIM-SELLER · Amazon_AU · Amazon',{exact:true}).click();
  await page.getByRole('heading',{name:'本版本分析历史'}).click();
  await page.getByRole('button',{name:'发起商品分析',exact:true}).click();
  await expect(page.getByText('已完成',{exact:true}).first()).toBeVisible({timeout:30000});
  await page.getByRole('button',{name:'0001 · SIMULATED 商品 0001',exact:true}).click();
  const panel=page.getByTestId('ai-conversation');
  await expect(panel.getByText('模拟回复／测试替身',{exact:true})).toBeVisible();
  await panel.getByLabel('解释或追问问题',{exact:true}).fill('API_KEY=FAKE_TEST_ONLY_NOT_A_CREDENTIAL');
  await panel.getByRole('button',{name:'请求解释',exact:true}).click();
  await expect(panel.getByText('内容包含禁止字段，或不符合仅模拟输入的模型通路条件，请核对后再试。',{exact:true})).toBeVisible();
  await panel.getByLabel('解释或追问问题',{exact:true}).fill('解释固定利润与风险');
  const saved=page.waitForResponse(r=>r.url().endsWith('/questions')&&r.request().method()==='POST'&&r.status()===202);
  await panel.getByRole('button',{name:/请求解释$/}).click();
  const first=await(await saved).json();
  await expect(panel.getByTestId('ai-answer')).toContainText('模拟回复',{timeout:10000});
  await panel.getByText('本次请求与证据映射',{exact:true}).click();
  await expect(panel.getByTestId('ai-audit')).toContainText('492.00');
  await expect(panel.getByTestId('ai-audit')).not.toContainText('SIM-SELLER');
  await page.getByRole('button',{name:'English',exact:true}).click();
  await expect(panel.getByTestId('ai-answer')).toContainText('模拟回复');
  await panel.getByLabel('Explanation or follow-up question',{exact:true}).fill('Explain the fixed profit');
  await panel.getByRole('button',{name:'Request explanation',exact:true}).click();
  await expect(panel.getByTestId('ai-answer')).toContainText('SIMULATED REPLY',{timeout:10000});
  await expect(page.getByText('492.00',{exact:true}).first()).toBeVisible();
  await panel.screenshot({path:'../runtime/screenshots/task08-ai.png'});
  await page.reload();
  await page.getByRole('button',{name:first.version_id,exact:true}).click();
  await page.getByRole('button',{name:first.analysis_id,exact:true}).click();
  await page.getByRole('button',{name:'0001 · SIMULATED 商品 0001',exact:true}).click();
  await expect(page.getByTestId('ai-conversation')).toContainText('解释固定利润与风险');
});
