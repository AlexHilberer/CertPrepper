// After the server did not answer, the sign-in page's Retry shows the spinner again, not the loading screen (it is only for the start of the page). Takes about 70 s.
const { base, check, finish, run, open, sleep } = require('./lib');

run(async () => {
  const { browser, page } = await open({ width: 1000, height: 700 });
  let isDown = true;
  await page.route('**/api/auth/me/', route =>
    isDown ? route.fulfill({ status: 502, body: 'gateway' }) : route.continue(),
  );
  await page.goto(`${base}/`, { waitUntil: 'commit' });
  await page.locator('.pzl-overlay').waitFor({ timeout: 10000 });
  check('the start shows the loading screen', true);
  const retry = page.getByRole('button', { name: /retry|try again/i });
  await retry.waitFor({ timeout: 90000 });
  check('the server did not answer: the page offers a retry', true);
  check('the loading screen is gone by then', (await page.locator('.pzl-overlay').count()) === 0);
  isDown = false;
  await retry.click();
  let overlayCame = false;
  for (let i = 0; i < 12; i += 1) {
    overlayCame ||= (await page.locator('.pzl-overlay').count()) > 0;
    await sleep(250);
  }
  check('Retry does not bring the loading screen back', !overlayCame);
  check(
    'the start page appears after the retry',
    await page
      .locator('.provider-card')
      .first()
      .isVisible({ timeout: 15000 })
      .catch(() => false),
  );
  await finish(browser);
});
