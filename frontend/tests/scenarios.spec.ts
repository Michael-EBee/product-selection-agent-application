import { test, expect } from '@playwright/test';

test.beforeEach(async ({ context }) => {
  await context.route('**/*', route => new URL(route.request().url()).origin === 'http://127.0.0.1:8011' ? route.continue() : route.abort());
});

test('structured delay previews partial fees, saves a child and compares fixed parent history', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('用户名').fill('demo_selector');
  await page.getByLabel('密码', { exact:true }).fill('DEMO_ONLY_Local_Test_123');
  await page.getByRole('button', { name:/^登\s*录$/ }).click();
  await page.getByRole('combobox', { name:'上传格式', exact:true }).click();
  await page.getByText('CSV (UTF-8)', { exact:true }).click();
  for (const [group, label] of [['products','商品'],['sales','日销量'],['inventory','库存与供应'],['costs','成本'],['sources','来源']]) {
    await page.getByLabel(label, { exact:true }).setInputFiles(`../templates/scenarios-demo/${group}.csv`);
  }
  await page.getByRole('button', { name:'上传新版本', exact:true }).click();
  await expect(page.getByText('静态检查可分析 · 测试用途', { exact:true })).toBeVisible({ timeout:30000 });
  await page.getByLabel('评估日期', { exact:true }).fill('2026-10-16');
  await page.getByRole('button', { name:'选择全部商品', exact:true }).click();
  await page.getByRole('combobox', { name:'默认历史来源（可逐 SKU 调整）', exact:true }).click();
  await page.getByText('SIM-SOURCE · SIM-SELLER · Amazon_AU · Amazon', { exact:true }).click();
  await page.getByRole('heading', { name:'本版本分析历史' }).click();
  await page.getByRole('button', { name:'发起商品分析', exact:true }).click();
  await expect(page.getByText('已完成', { exact:true }).first()).toBeVisible({ timeout:30000 });
  await page.getByRole('button', { name:'0001 · SIMULATED 商品 0001', exact:true }).click();
  await page.getByRole('combobox', { name:'目标供应记录', exact:true }).click();
  await page.getByText('SIM-PLAN-1 · 20 · 2026-10-16', { exact:true }).click();
  await page.getByLabel('新到仓日期', { exact:true }).fill('2026-11-09');
  await page.getByLabel('新可售日期或带时区时刻', { exact:true }).fill('2026-11-10');
  await page.getByLabel('延期假设依据', { exact:true }).fill('SIMULATED delay review');
  await page.getByRole('combobox', { name:'仓储计划处理', exact:true }).click();
  await page.getByText('费用暂缺', { exact:true }).click();
  await page.getByLabel('仓储复核依据', { exact:true }).fill('SIMULATED revised fees unavailable');
  await page.getByRole('button', { name:'预览单 SKU 差异', exact:true }).click();
  await expect(page.getByText('单 SKU 预览，不提供全范围排名', { exact:true })).toBeVisible();
  await expect(page.getByTestId('scenario-comparison').getByText('未知／依据不足', { exact:true }).first()).toBeVisible();
  // Any edit invalidates the displayed preview before another save can be confirmed.
  await page.getByRole('combobox', { name:'仓储计划处理', exact:true }).click();
  await page.getByText('沿用原计划', { exact:true }).click();
  await expect(page.getByRole('button', { name:'明确保存并重算全部 SKU', exact:true })).toBeDisabled();
  await page.getByLabel('仓储复核依据', { exact:true }).fill('SIMULATED original daily storage still applies');
  await page.getByRole('button', { name:'预览单 SKU 差异', exact:true }).click();
  await expect(page.getByRole('button', { name:'明确保存并重算全部 SKU', exact:true })).toBeEnabled();
  await page.getByRole('combobox', { name:'仓储计划处理', exact:true }).click();
  await page.getByText('提供替换计划', { exact:true }).click();
  await page.getByLabel('仓储复核依据', { exact:true }).fill('SIMULATED replacement fees reviewed');
  await page.getByRole('button', { name:'添加仓储区间', exact:true }).click();
  await page.getByRole('combobox', { name:'仓储来源 1', exact:true }).click();
  await page.locator('.ant-select-item-option-content').filter({hasText:/^SIM-SOURCE$/}).click();
  for (const [label, value] of [['仓库范围','fba'],['费用起日','2026-10-16'],['费用止日','2026-11-14'],
    ['每日仓储费 AUD（留空为未知）','2'],['费用原始依据引用','SIMULATED fee sheet'],['费用口径依据','SIMULATED AUD/day'],['税费口径','SIMULATED gross']]) {
    await page.getByLabel(`${label} 1`, { exact:true }).fill(value);
  }
  await page.getByRole('button', { name:'预览单 SKU 差异', exact:true }).click();
  await expect(page.getByRole('button', { name:'明确保存并重算全部 SKU', exact:true })).toBeEnabled();
  const saved = page.waitForResponse(r=>r.url().endsWith('/scenarios')&&r.request().method()==='POST');
  await page.getByRole('button', { name:'明确保存并重算全部 SKU', exact:true }).click();
  const child = await (await saved).json();
  await expect(page.getByTestId('saved-scenario')).toContainText(child.scenario.parent_analysis_id);
  await expect(page.getByText('已完成', { exact:true }).first()).toBeVisible({ timeout:30000 });
  await page.getByRole('button', { name:'0001 · SIMULATED 商品 0001', exact:true }).click();
  await expect(page.getByTestId('scenario-comparison')).toContainText('29.67');
  await page.getByTestId('saved-scenario').screenshot({path:'../runtime/screenshots/task07-fixed-assumptions.png'});
  await page.getByTestId('scenario-comparison').screenshot({path:'../runtime/screenshots/task07-comparison.png'});
  await page.screenshot({ path:'../runtime/screenshots/task07-scenario.png', fullPage:true });
  await page.getByRole('button', { name:'English', exact:true }).click();
  await expect(page.getByTestId('saved-scenario')).toContainText('Parent analysis');
  await page.reload();
  await page.getByRole('button', { name:child.version_id, exact:true }).click();
  await page.getByRole('button', { name:child.id, exact:true }).click();
  await expect(page.getByTestId('saved-scenario')).toContainText('SIMULATED delay review');
  await page.getByRole('button', { name:child.scenario.parent_analysis_id, exact:true }).last().click();
  await expect(page.getByTestId('saved-scenario')).toHaveCount(0);
});
