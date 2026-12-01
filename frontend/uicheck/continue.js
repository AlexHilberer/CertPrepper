// Continue on the landing page opens the practice page at the first unanswered question and drops `focus` from the URL.
const { base, check, finish, run, open, makeApi } = require('./lib');
const path = '/api/exams/az-900/progress/';

run(async () => {
  const { browser, context, page } = await open({ width: 390, height: 800, mobile: true });
  const { api } = makeApi(context);
  const send = async (method, body) => {
    const { status } = await api(method, path, body);
    if (status >= 400) throw new Error(`${method} ${path} ${status}`);
  };
  try {
    await api('PATCH', '/api/auth/preferences/', { random_practice: '', mix_practice: '' });
    await send('DELETE');
    for (const number of [1, 2, 3]) await send('PUT', { number, correct: 1, total: 1 });
    await page.goto(base + '/microsoft/az-900');
    await page.getByRole('link', { name: 'Continue practicing' }).click();
    await page.waitForSelector('#question-4');
    await page.waitForFunction(() => !location.search.includes('focus='));
    await page.waitForTimeout(1500);
    const box = await page.evaluate(() => {
      const r = document.getElementById('question-4').getBoundingClientRect();
      const bar = document.querySelector('.runner-controls').getBoundingClientRect();
      return {
        top: r.top,
        bottom: r.bottom,
        height: innerHeight,
        barBottom: bar.bottom,
        margin: getComputedStyle(document.getElementById('question-4')).scrollMarginTop,
      };
    });
    check('question 4 is in the window', box.top >= 0 && box.top < box.height && box.bottom > 0, JSON.stringify(box));
    check('focus is gone from the URL', !page.url().includes('focus='), page.url());
  } finally {
    await send('DELETE').catch(() => {});
  }
  await finish(browser);
});
