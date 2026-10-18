import { expect, test } from '@playwright/test';

test.beforeEach(async ({ context }) => {
  await context.route('**/*', route => {
    const url = new URL(route.request().url());
    return url.origin === 'http://127.0.0.1:8011' ? route.continue() : route.abort();
  });
});

test('owner changes scope, language, reloads and logs out', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('用户名').fill('demo_owner');
  await page.getByLabel('密码', { exact: true }).fill('DEMO_ONLY_Local_Test_123');
  await page.getByRole('button', { name: /^登\s*录$/ }).click();
  await expect(page.getByText('demo_owner', { exact: true })).toBeVisible();
  await expect(page.getByText('普通角色权限生效')).toBeVisible();
  await page.getByLabel('用途', { exact: true }).selectOption('test');
  await expect(page.getByText('测试所有者权限已启用')).toBeVisible();
  await page.screenshot({ path: '../runtime/screenshots/task01-workspace.png', fullPage: true });
  await page.getByRole('button', { name: 'English', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Workspace' })).toBeVisible();
  await page.getByLabel('Usage scope').selectOption('formal');
  await expect(page.getByText('Ordinary role permissions apply')).toBeVisible();
  await expect(page.getByText('Test owner privileges are active')).toHaveCount(0);
  await page.reload();
  await expect(page.getByText('demo_owner', { exact: true })).toBeVisible();
  await expect(page.getByLabel('Usage scope')).toHaveValue('formal');
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeVisible();
  await page.goto('/workspaces/formal');
  await expect(page).toHaveURL(/\/login$/);
});

test('ordinary user sees failures and cannot enter unassigned scope', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('用户名').fill('demo_selector');
  await page.getByLabel('密码', { exact: true }).fill('DEMO_ONLY_WRONG_PASSWORD');
  await page.getByRole('button', { name: /^登\s*录$/ }).click();
  await expect(page.getByText('用户名或密码不正确')).toBeVisible();
  await page.getByLabel('密码', { exact: true }).fill('DEMO_ONLY_Local_Test_123');
  await page.getByRole('button', { name: /^登\s*录$/ }).click();
  await expect(page.getByText('普通角色权限生效')).toBeVisible();
  await page.goto('/workspaces/formal');
  await expect(page.getByText('没有此用途的访问权限')).toBeVisible();
  await page.goto('/workspaces/test');
  await expect(page.getByText('demo_selector', { exact: true })).toBeVisible();
});
