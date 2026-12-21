const selectProject = require('./select_project.cjs');
// Run on an isolated PA/PBX demo instance. Creates a design file and a review.
const { chromium, expect } = require('../frontend/node_modules/@playwright/test');
const base = process.env.UI_TEST_URL;
if (!base) throw Error('Set UI_TEST_URL to an isolated seeded instance');
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.UI_TEST_BROWSER || undefined });
  try {
    const p = await browser.newPage({ locale: 'zh-CN', viewport: { width: 1440, height: 1000 } });
    p.setDefaultTimeout(7000);
    const errors = [];
    p.on('pageerror', (e) => errors.push(e.message));
    await p.route('**/translate', (r) =>
      r.fulfill({
        json: {
          translations: Object.fromEntries(
            r
              .request()
              .postDataJSON()
              .texts.map((t) => [t, 'Sample content']),
          ),
        },
      }),
    );
    await p.goto(base);
    await p.locator('[name=name]').fill(process.env.UI_TEST_USER || 'uitest');
    await p.locator('[name=password]').fill(process.env.UI_TEST_PASSWORD || 'ui-test-password');
    await p.locator('form button').click();
    await p
      .getByRole('button', { name: /进入 PA / })
      .first()
      .click();
    await selectProject(p);
    await p.locator('nav button').filter({ hasText: '技术研发' }).click();
    await p.locator('.subnav').getByRole('button', { name: '设计文件与评审', exact: true }).click();
    const lang = (value) => p.locator('.language-select').first().selectOption(value);
    await lang('en');
    const picker = p.locator('.file-picker'),
      input = picker.locator('input');
    await expect(picker).toContainText('No file selected');
    await expect(input).toHaveAttribute('aria-label', 'Design files');
    const sample = {
      name: 'sample-' + Date.now() + '.txt',
      mimeType: 'text/plain',
      buffer: Buffer.from('sample'),
    };
    await input.setInputFiles({ ...sample, name: 'invalid.exe' });
    await expect(picker.getByRole('alert')).toContainText('Unsupported format');
    await lang('zh');
    await expect(picker.getByRole('alert')).toContainText('不支持此格式');
    await input.setInputFiles(sample);
    await lang('en');
    await expect(picker).toContainText('Change file');
    await expect(picker).toContainText(sample.name);
    await expect(picker).not.toContainText(/\p{Script=Han}/u);
    const response = (path) => p.waitForResponse((r) => r.url().endsWith(path) && r.request().method() === 'POST');
    const upload = response('/files');
    await p.getByRole('button', { name: 'Upload and save new version' }).click();
    expect((await upload).ok()).toBeTruthy();
    await expect(picker).toContainText('No file selected');
    const review = p
      .locator('article')
      .filter({ has: p.getByRole('heading', { name: sample.name }) })
      .locator('details[open] form');
    const select = review.locator('select[name=conclusion]');
    await expect(select.locator('option[value="通过"]')).toHaveText('Approved');
    await select.selectOption({ label: 'Approved' });
    await review.locator('textarea').fill('Reviewed sample');
    const result = response('/reviews');
    await review.locator('button').click();
    const saved = await result;
    expect(saved.request().postDataJSON().conclusion).toBe('通过');
    expect(saved.ok()).toBeTruthy();
    expect(errors).toEqual([]);
    console.log('Bilingual file selection, validation, upload and review passed.');
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
