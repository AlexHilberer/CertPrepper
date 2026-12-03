// Browser check of the index cards scope screen: Start is available at once, nothing is requested before the click,
// the loading (with a spinner) comes after it, and a scope without cards returns to the screen with a message.
const { base, check, finish, run, open, fits } = require('./lib');

run(async () => {
  const { browser, page } = await open({ width: 1280, height: 900 });
  const numbersRequests = [];
  page.on('request', request => {
    if (request.url().includes('numbers=1')) numbersRequests.push(request.url());
  });
  await page.goto(`${base}/microsoft/az-900/cards`);
  const start = page.getByRole('button', { name: 'Start' });
  await start.waitFor();
  check('Start is available at once', await start.isEnabled());
  await page.waitForTimeout(1500);
  check('nothing is requested before the click', numbersRequests.length === 0, String(numbersRequests.length));

  await page.route('**/api/exams/*/questions/?*numbers=1*', async route => {
    await new Promise(resolve => setTimeout(resolve, 1500));
    await route.continue();
  });
  await start.click();
  await page.locator('[role=status][aria-label=Loading]').first().waitFor({ timeout: 3000 });
  check('a spinner shows after the click and the setup form is gone', (await start.count()) === 0);
  await page.waitForSelector('article.question-card', { timeout: 20000 });
  check(
    'one request for the matching cards, then the first card',
    numbersRequests.length === 1,
    String(numbersRequests.length),
  );
  await page.unroute('**/api/exams/*/questions/?*numbers=1*');

  await page.route('**/api/exams/*/questions/?*numbers=1*', route =>
    route.fulfill({ json: { count: 0, next: null, previous: null, results: [], numbers: [] } }),
  );
  await page.goto(`${base}/microsoft/az-900/cards`);
  await start.waitFor();
  await start.click();
  await page.getByText('No card matches these filters.').waitFor({ timeout: 5000 });
  check('a scope without cards returns to the screen with a message', await start.isEnabled());
  await page.setViewportSize({ width: 360, height: 800 });
  check('360px: no horizontal overflow', await fits(page));
  await finish(browser);
});
