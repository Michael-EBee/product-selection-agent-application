import { test, expect } from '@playwright/test';

test.beforeEach(async ({ context }) => {
  await context.route('**/*', route => new URL(route.request().url()).origin === 'http://127.0.0.1:8011' ? route.continue() : route.abort());
});

test('two recommendation types retain assumptions, history and numbers across languages', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('用户名').fill('demo_selector');
  await page.getByLabel('密码', { exact:true }).fill('DEMO_ONLY_Local_Test_123');
  await page.getByRole('button', { name:/^登\s*录$/ }).click();
  await page.getByLabel('五表 XLSX 工作簿', { exact:true }).setInputFiles('../templates/recommendations-demo/simulated.xlsx');
  await page.getByRole('button', { name:'上传新版本',exact:true }).click();
  await expect(page.getByText('静态检查可分析 · 测试用途', { exact:true })).toBeVisible({ timeout:30000 });
  await page.getByLabel('评估日期', { exact:true }).fill('2026-10-16');
  await page.getByRole('button', { name:'选择全部商品',exact:true }).click();
  for (const [sku, source] of [['0001','SIM-SOURCE'],['0002','SIM-US']]) {
    const picker = page.getByRole('combobox', { name:`历史来源 ${sku}`,exact:true });
    await picker.fill(source);
    await picker.press('Enter');
    await picker.press('Escape');
  }
  await expect(page.getByLabel('需求换算系数 0002', { exact:true })).toHaveValue('');
  await page.getByLabel('需求换算系数 0002', { exact:true }).fill('0.5');
  await page.getByLabel('系数依据 0002', { exact:true }).fill('SIMULATED cross-market demo');
  await page.getByRole('button', { name:'English',exact:true }).click();
  await expect(page.getByLabel('Demand conversion factor 0002', { exact:true })).toHaveValue('0.5');
  await expect(page.getByLabel('Evaluation date', { exact:true })).toHaveValue('2026-10-16');
  await page.getByRole('button', { name:'Analyze products',exact:true }).click();
  await expect(page.getByRole('heading', { name:'Existing-product sales priority',exact:true })).toBeVisible({ timeout:30000 });
  await expect(page.getByText('492.00', { exact:true })).toBeVisible();
  const type = page.getByRole('combobox', { name:'Recommendation type',exact:true });
  await type.click();
  await page.getByText('New-listing candidates pending validation', { exact:true }).click();
  await expect(page.getByText('384.00', { exact:true })).toBeVisible();
  await page.getByRole('button', { name:'0002 · SIMULATED 商品 0002',exact:true }).click();
  await expect(page.getByRole('heading', { name:'Historical rolling periods',exact:true })).toBeVisible();
  await expect(page.getByText('2026-09-15 — 2026-10-14', { exact:true })).toBeVisible();
  await expect(page.getByText('America/New_York · Evaluation instant in source timezone: 2026-10-15T09:00:00-04:00', { exact:true })).toBeVisible();
  await expect(page.getByText('Origin warehouse', { exact:true }).first()).toBeVisible();
  await page.getByRole('button', { name:/中\s*文/ }).click();
  await expect(page.getByRole('heading', { name:'待验证的新上架候选',exact:true })).toBeVisible();
  await expect(page.getByText('384.00', { exact:true }).first()).toBeVisible();
  await expect(page.getByLabel('需求换算系数 0002', { exact:true })).toHaveValue('0.5');
  await page.getByRole('combobox', { name:'推荐窗口',exact:true }).click();
  await page.getByText('未来 7 天', { exact:true }).click();
  await expect(page.getByText('-7.00', { exact:true }).first()).toBeVisible();
  await page.screenshot({ path:'../runtime/screenshots/task04-new-listing.png',fullPage:true });
});
