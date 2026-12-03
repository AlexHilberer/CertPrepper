// Browser check of the PDF dialog: the "Unverified questions" choice (none, only mine, all), the build-on-request note
// and the Build button; no PDF is built. Run: see frontend/uicheck/README.md.
const { base, check, finish, run, open, fits } = require('./lib');

run(async () => {
  const { browser, page } = await open({ width: 1280, height: 900 });
  await page.goto(`${base}/microsoft/az-900`);
  await page.getByRole('button', { name: /Export PDF/ }).click();
  const dialog = page.getByRole('dialog');
  await dialog.waitFor();
  const choices = dialog.getByRole('radio');
  check('three unverified choices: none, only mine, all', (await choices.count()) === 3, String(await choices.count()));
  check('none is the default and no note about building shows', (await dialog.locator('.note').count()) === 0);
  await dialog.getByText('Only mine', { exact: true }).click();
  await dialog.locator('.note').waitFor();
  check(
    'only mine: the note names the own unverified questions',
    /your own unverified/.test(await dialog.locator('.note').innerText()),
  );
  const build = dialog.getByRole('button', { name: /Build this PDF|Rebuild/ });
  await build.waitFor({ timeout: 15000 }).catch(() => {});
  check('only mine: Build this PDF is offered', await build.isVisible());
  await dialog.getByText('All', { exact: true }).click();
  check(
    'all: the note is about unverified questions',
    /PDFs with unverified questions/.test(await dialog.locator('.note').innerText()),
  );
  await dialog.getByText('None', { exact: true }).click();
  check('none: the note is gone', (await dialog.locator('.note').count()) === 0);
  await page.setViewportSize({ width: 360, height: 800 });
  check('dialog at 360px: no horizontal overflow', await fits(page));
  await finish(browser);
});
