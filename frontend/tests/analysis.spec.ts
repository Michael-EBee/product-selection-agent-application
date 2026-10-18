import { test, expect } from '@playwright/test';

test.beforeEach(async ({ context }) => {
  await context.route('**/*', route => new URL(route.request().url()).origin === 'http://127.0.0.1:8011' ? route.continue() : route.abort());
});

test('existing-product analysis exposes fixed windows, costs, evidence and persistent history', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('用户名').fill('demo_selector');
  await page.getByLabel('密码', { exact: true }).fill('DEMO_ONLY_Local_Test_123');
  await page.getByRole('button', { name: /^登\s*录$/ }).click();
  await page.getByLabel('五表 XLSX 工作簿', { exact: true }).setInputFiles('../templates/selection-v1/simulated.xlsx');
  await page.getByRole('button', { name: '上传新版本', exact: true }).click();
  await expect(page.getByText('静态检查可分析 · 测试用途', { exact: true })).toBeVisible({ timeout: 30000 });
  await page.getByLabel('评估日期', { exact: true }).fill('2026-10-16');
  await page.getByRole('button', { name: '选择全部已有商品', exact: true }).click();
  await page.getByRole('combobox', { name: '默认历史来源（可逐 SKU 调整）', exact: true }).click();
  await page.getByText('SIM-SOURCE · SIM-SELLER · Amazon_AU · Amazon', { exact: true }).click();
  await page.getByRole('heading', { name: '本版本分析历史' }).click();
  await page.getByRole('button', { name: '发起已有商品分析', exact: true }).click();
  await expect(page.getByText('已完成', { exact: true }).first()).toBeVisible({ timeout: 30000 });
  await expect(page.getByRole('heading', { name: '已有商品销售优先级' })).toBeVisible();
  await expect(page.getByText('492.00', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: '0001 · SIMULATED 商品 0001', exact: true }).click();
  await expect(page.getByRole('heading', { name: '收入及七项成本' })).toBeVisible();
  await expect(page.getByText('1160.00', { exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: '原始记录与来源依据' })).toBeVisible();
  await page.locator('summary').click();
  await expect(page.getByText('58 / 1', { exact: true }).first()).toBeVisible();
  await page.getByRole('row').filter({ has: page.getByRole('cell', { name: '2026-10-16', exact: true }) }).getByRole('button', { name: '展开行' }).click();
  await expect(page.getByText('29 / 15', { exact: true }).first()).toBeVisible();
  await page.getByRole('combobox', { name: '推荐窗口', exact: true }).click();
  await page.getByText('未来 7 天', { exact: true }).click();
  await expect(page.getByText('13.53', { exact: true }).first()).toBeVisible();
  await expect(page.getByText('114.80', { exact: true }).first()).toBeVisible();
  await page.screenshot({ path: '../runtime/screenshots/task03-analysis.png', fullPage: true });
  await page.getByRole('button', { name: 'English', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Existing-product sales priority' })).toBeVisible();
  await expect(page.getByText('114.80', { exact: true }).first()).toBeVisible();
  await page.reload();
  await page.getByRole('button', { name: /^[0-9a-f-]{36}$/ }).first().click();
  await expect(page.getByText('Analysis history for this version', { exact: true })).toBeVisible();
  const savedJob = page.getByRole('row').filter({ has: page.getByRole('cell', { name: 'Completed', exact: true }) });
  await expect(savedJob).toBeVisible();
  await savedJob.getByRole('button', { name: /^[0-9a-f-]{36}$/ }).click();
  await expect(page.getByRole('heading', { name: 'Existing-product sales priority' })).toBeVisible();
  await expect(page.getByText('492.00', { exact: true })).toBeVisible();
});
