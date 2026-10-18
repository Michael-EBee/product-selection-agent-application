import { test, expect } from '@playwright/test';

test.beforeEach(async ({ context }) => {
  await context.route('**/*', route => new URL(route.request().url()).origin === 'http://127.0.0.1:8011' ? route.continue() : route.abort());
});

test('five CSV groups create a version with private originals, pending sources and row locations', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('用户名').fill('demo_selector');
  await page.getByLabel('密码', { exact: true }).fill('DEMO_ONLY_Local_Test_123');
  await page.getByRole('button', { name: /^登\s*录$/ }).click();
  await expect(page.getByText('数据版本与导入', { exact: true })).toBeVisible();
  await page.getByRole('combobox', { name: '上传格式' }).click();
  await page.getByText('CSV (UTF-8)', { exact: true }).click();
  for (const [group, label] of [['products', '商品'], ['sales', '日销量'], ['inventory', '库存与供应'], ['costs', '成本'], ['sources', '来源']]) {
    await page.getByLabel(label, { exact: true }).setInputFiles(`../templates/selection-v1/${group}.csv`);
  }
  await page.getByRole('button', { name: '上传新版本', exact: true }).click();
  await expect(page.getByText('静态检查可分析 · 测试用途', { exact: true })).toBeVisible({ timeout: 30000 });
  await expect(page.getByText('来源仍待人工核验', { exact: true })).toBeVisible();
  await expect(page.getByText(/sources\.csv.*行 2/)).toBeVisible();
  await expect(page.getByText(/静态检查可分析不保证任意评估日期可计算/).first()).toBeVisible();
  await page.screenshot({ path: '../runtime/screenshots/task02-import.png', fullPage: true });
  const downloaded = page.waitForEvent('download');
  await page.getByRole('link', { name: 'products.csv', exact: true }).click();
  expect((await downloaded).suggestedFilename()).toBe('products.csv');
  await page.getByRole('button', { name: 'English', exact: true }).click();
  await expect(page.getByText('Static checks allow analysis · Test use', { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText('Data versions and import', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: /^[0-9a-f-]{36}$/ }).first().click();
  await expect(page.getByText('Pending review', { exact: true })).toBeVisible();
});

test('workbook failure shows the original filename and stable parse error', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('用户名').fill('demo_selector');
  await page.getByLabel('密码', { exact: true }).fill('DEMO_ONLY_Local_Test_123');
  await page.getByRole('button', { name: /^登\s*录$/ }).click();
  await page.getByLabel('五表 XLSX 工作簿', { exact: true }).setInputFiles('../tests/fixtures/SIM-broken.xlsx');
  await page.getByRole('button', { name: '上传新版本', exact: true }).click();
  await expect(page.getByText('不可分析 · 测试用途', { exact: true })).toBeVisible({ timeout: 30000 });
  await expect(page.getByText('工作簿不能安全解析', { exact: true })).toBeVisible();
  await expect(page.getByRole('link', { name: 'SIM-broken.xlsx', exact: true })).toBeVisible();
});
