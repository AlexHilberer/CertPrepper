// Browser check of the admin PDFs tab: a Build click shows "Building" at once, even when the list is slow to reload.
const { base, check, finish, run, open } = require('./lib');

run(async () => {
  const { browser, page } = await open({ width: 1280, height: 1000 });
  await page.goto(`${base}/admin?tab=pdfs`);
  await page.waitForSelector('details summary');
  await page.locator('details summary').first().click();
  const table = page.locator('details[open] table').first();
  await table.waitFor();
  const row = table.locator('tbody tr').first();
  const build = row.getByRole('button', { name: /^(Build|Rebuild)$/ });
  await build.waitFor();
  await page.route('**/api/admin/exports/', async route => {
    await new Promise(resolve => setTimeout(resolve, 5000));
    await route.continue();
  });
  const clickedAt = Date.now();
  await build.click();
  await row.getByText('Building', { exact: false }).waitFor({ timeout: 3000 });
  check(
    'the row says Building within three seconds although the list reload takes five',
    Date.now() - clickedAt < 3000,
    `${Date.now() - clickedAt} ms`,
  );
  check('its button is gone', (await row.getByRole('button', { name: /^(Build|Rebuild)$/ }).count()) === 0);
  await finish(browser);
});
