// Browser check: while an exam loads, the breadcrumb never shows the slug (ai-500) where the code (AI-500) belongs.
const { base, check, finish, run, open } = require('./lib');

run(async () => {
  const { browser, page } = await open({ width: 1280, height: 900 });
  const crumbs = () => page.locator('.breadcrumbs').innerText();
  await page.route('**/api/exams/az-900/**', async route => {
    await new Promise(resolve => setTimeout(resolve, 2500));
    await route.continue();
  });
  await page.goto(`${base}/microsoft/az-900`);
  await page.waitForTimeout(800);
  const early = await crumbs();
  check('direct load: no slug in the breadcrumb while loading', !/az-900/i.test(early), JSON.stringify(early));
  await page.waitForSelector('.exam-hero');
  check('direct load: the code shows once loaded', /AZ-900/.test(await crumbs()), JSON.stringify(await crumbs()));

  await page.goto(`${base}/microsoft`);
  await page.getByText('AZ-900').first().click();
  await page.waitForTimeout(500);
  const fromList = await crumbs();
  check('from the list: the code from the first moment', /AZ-900/.test(fromList), JSON.stringify(fromList));
  await finish(browser);
});
