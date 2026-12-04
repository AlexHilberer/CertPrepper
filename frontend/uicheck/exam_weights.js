// Browser check of the remembered exam-mode area weights: stored per exam on blur, restored after a reload, cleared by Reset.
const { base, check, finish, run, open, makeApi, fits } = require('./lib');

run(async () => {
  const { browser, context, page } = await open({ width: 390, height: 1800 });
  const { api } = makeApi(context);
  await api('PATCH', '/api/auth/preferences/', { exam_weights: {} });
  const inputs = page.locator('.exam-weight');

  await page.goto(`${base}/microsoft/az-900/exam`);
  await page.waitForSelector('.exam-setup');
  const hasAreas = (await page.locator('.exam-weights').count()) > 0;
  check('exam has an areas section', hasAreas);
  if (hasAreas) {
    check('closed while nothing is stored', !(await page.locator('.exam-weights').evaluate(el => el.open)));
    await page.locator('.exam-weights summary').click();
    await inputs.first().fill('3');
    await inputs.first().blur();
    await page.waitForTimeout(800);
    const saved = (await api('GET', '/api/auth/me/')).json.preferences.exam_weights;
    check('saved for this exam only', Object.keys(saved).join() === 'az-900', JSON.stringify(saved));

    await page.reload();
    await page.waitForSelector('.exam-setup');
    check('open again with the stored weights', await page.locator('.exam-weights').evaluate(el => el.open));
    check('the value is back', (await inputs.first().inputValue()) === '3');
    check('no horizontal overflow at 390 px', await fits(page));

    await page.goto(`${base}/microsoft/ai-900/exam`).catch(() => {});
    const other = await page
      .locator('.exam-weight')
      .first()
      .inputValue()
      .catch(() => '');
    check('another exam has no weights', other === '');

    await page.goto(`${base}/microsoft/az-900/exam`);
    await page.waitForSelector('.exam-setup');
    await page.getByRole('button', { name: 'Reset to equal' }).click();
    await page.waitForTimeout(800);
    check(
      'reset clears the stored entry',
      Object.keys((await api('GET', '/api/auth/me/')).json.preferences.exam_weights).length === 0,
    );
    check('reset empties the inputs', (await inputs.first().inputValue()) === '');
  }
  await api('PATCH', '/api/auth/preferences/', { exam_weights: {} });
  await browser.close();
  finish();
});
