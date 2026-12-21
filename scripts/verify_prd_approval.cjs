const selectProject = require('./select_project.cjs');
// Run only against a disposable seeded PA/PBX environment.
const { chromium, expect } = require('../frontend/node_modules/@playwright/test');
(async () => {
  const base = process.env.UI_TEST_URL;
  if (!base) throw Error('Set UI_TEST_URL to an isolated demo instance');
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', (e) => errors.push(e.message));
    page.setDefaultTimeout(10000);
    await page.goto(base);
    await page.locator('[name=name]').fill('uitest');
    await page.locator('[name=password]').fill('ui-test-password');
    await page.locator('.login form button').click();
    const button = (name) => page.getByRole('button', { name, exact: true });
    const navigate = async () => {
      await button('进入 PA 工作台').click();
      await selectProject(page);
      await page.getByLabel('生成模式').selectOption('demo');
      await button('产品设计').click();
      await page.locator('.subnav').getByRole('button', { name: 'PRD 文档' }).click();
    };
    await navigate();
    const editor = page.getByLabel('PRD 文档内容');
    await expect(page.locator('.prd-analysis')).toContainText('已批准 PRD v1');
    const text = '# 新版 PRD\n## 广播\n仅用于模拟验证，规格待确认';
    await editor.fill(text);
    await page.getByLabel('决定负责人').fill('产品主管');
    await page.getByLabel('结论与依据').fill('已核对本次正文');
    await button('保存并批准 PRD，生成研发草案').click();
    await expect(page.locator('.prd-analysis')).toContainText('已批准 PRD v2');
    await expect(page.locator('.prd-analysis')).toContainText('解析完成', { timeout: 12000 });
    const link = await page.locator('.prd-analysis a').getAttribute('href');
    expect((await page.request.get(base + link)).ok()).toBeTruthy();
    await button('查看研发草案').click();
    await expect(page.locator('.draft-row').first()).toBeVisible();
    await page.locator('.draft-row summary').first().click();
    await page.locator('.draft-row').first().getByRole('button', { name: 'PRD v2' }).click();
    await expect(page.locator('dialog[open]')).toContainText('仅用于模拟验证');
    await page.reload();
    await navigate();
    await expect(editor).toHaveValue(text);
    await expect(page.locator('.prd-analysis')).toContainText('已批准 PRD v2');
    expect(errors).toEqual([]);
    console.log('PRD approved, parsed, linked, downloaded and reloaded.');
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
