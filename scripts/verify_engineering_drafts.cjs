const selectProject = require('./select_project.cjs');
// Isolated PA and PBX demo projects only. Creates drafts and a formal engineering task.
const { chromium, expect } = require('../frontend/node_modules/@playwright/test');
(async () => {
  if (!process.env.UI_TEST_URL) throw Error('Set UI_TEST_URL to a seeded, isolated instance');
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1440, height: 980 } });
  page.setDefaultTimeout(6000);
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  try {
    await page.goto(process.env.UI_TEST_URL);
    await page.locator('[name=name]').fill('uitest');
    await page.locator('[name=password]').fill('ui-test-password');
    await page.locator('.login form button').click();
    for (const line of ['PA', 'PBX']) {
      if (line === 'PBX') await page.reload();
      await page.getByRole('button', { name: '进入 ' + line + ' 工作台' }).click();
      await selectProject(page);
      await page.getByLabel('生成模式').selectOption('demo');
      await page.locator('nav button').filter({ hasText: '技术研发' }).click();
      const panel = page.locator('.drafts'),
        rows = panel.locator('.draft-row');
      const button = (scope, name) => scope.getByRole('button', { name, exact: true });
      const generate = async () => {
        const next = page.waitForResponse((r) => r.url().endsWith('/engineering-drafts/generate'));
        await button(panel, '从功能方案和 PRD 生成任务').click();
        const res = await next;
        if (!res.ok()) throw Error(await res.text());
        await panel.locator('.draft-row').first().waitFor();
        await expect(panel.locator('button').first()).toBeEnabled();
      };
      await generate();
      if (line === 'PBX') {
        await expect(panel.locator('.draft-track').first()).toHaveText('软件');
        continue;
      }
      const first = rows.first();
      await first.locator('summary').first().click();
      await first.locator('.source-links button').last().click();
      await expect(first.locator('dialog')).toBeVisible();
      await page.keyboard.press('Escape');
      await button(first, '编辑草案').click();
      await first.getByLabel('任务名称').fill('研发人工修订');
      await first.getByRole('combobox', { name: '优先级' }).selectOption('P0');
      await button(first, '保存草案').click();
      await expect(first.locator('summary').first()).toContainText('研发人工修订');
      await first.locator(':scope > input').check();
      await rows.nth(1).locator(':scope > input').check();
      await button(panel, '合并所选草案').click();
      await expect(panel.getByRole('status').last()).toContainText('已合并');
      await generate();
      await expect(panel.locator('.draft-diff').first()).toBeAttached();
      const target = panel
        .locator('.draft-row')
        .filter({ has: page.locator('summary strong', { hasText: '研发人工修订' }) })
        .first();
      await target
        .locator('xpath=ancestor::details[contains(@class,"draft-batch")]')
        .evaluate((node) => (node.open = true));
      if (!(await target.locator('.draft-assign').isVisible())) await target.locator('summary').first().click();
      await target.locator('[name=owner_id]').selectOption({ index: 1 });
      await target.locator('[name=target_version]').fill('v5');
      if (await target.locator('[name=confirm_similar]').count())
        await target.locator('[name=confirm_similar]').check();
      await button(target, '分配并创建任务').click();
      await expect(panel.getByRole('status').last()).toContainText('已分配');
      await expect(panel.locator('button').first()).toBeEnabled();
      const task = page.locator('article:not(.drafts) > details').filter({ hasText: '研发人工修订' }).first();
      await task.locator('summary').first().click();
      await task.locator('.source-links button').first().click();
      await expect(task.locator('dialog')).toBeVisible();
      await page.keyboard.press('Escape');
    }
    expect(errors).toEqual([]);
    console.log('Engineering draft UI passed for PA and PBX');
  } catch (e) {
    console.error(
      errors,
      await page
        .locator('.drafts')
        .first()
        .innerText({ timeout: 800 })
        .catch(() => '')
        .then((s) => s.slice(0, 350)),
    );
    throw e;
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
