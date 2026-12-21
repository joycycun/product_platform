// Select through the sidebar picker, by project ID or the first visible option.
module.exports = async function selectProject(page, id) {
  await page.locator('#project-switch').click();
  const options = page.locator('#project-options [role=option]');
  await (id ? page.locator('#project-options').locator('[data-project-id="' + id + '"]') : options.first()).click();
};
