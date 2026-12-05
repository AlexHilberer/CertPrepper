// Browser check of the question editor: typing and pressing Enter in a field must not move the page.
const { base, check, finish, run, open, makeApi, sleep } = require('./lib');

run(async () => {
  const { browser, context, page } = await open({ width: 1000, height: 700 });
  const { api } = makeApi(context);
  const slug = 'az-900';
  const exam = (await api('GET', `/api/exams/${slug}/`)).json;
  const area = exam.areas.find(item => item.id !== 'none');
  const made = (
    await api('POST', `/api/exams/${slug}/questions/`, {
      type: 'answer_reveal',
      stem: 'UICHECK scroll question',
      answer_text: 'x',
      explanation: 'one',
      area_id: area.id,
    })
  ).json;
  try {
    await page.goto(`${base}/microsoft/${slug}/questions/${made.id}/edit`);
    await page.waitForSelector('#editor-stem');
    const y = () => page.evaluate(() => Math.round(window.scrollY));
    const where = () => page.evaluate(() => `${document.activeElement?.tagName}#${document.activeElement?.id}`);
    for (const id of ['editor-stem', 'editor-explanation']) {
      const field = page.locator(`#${id}`);
      await field.scrollIntoViewIfNeeded();
      await field.click();
      await sleep(300);
      const before = await y();
      await page.keyboard.type(' typing');
      await sleep(300);
      const typed = await y();
      await page.keyboard.press('Enter');
      await sleep(600);
      const after = await y();
      await page.keyboard.type('more');
      await sleep(300);
      check(
        `${id}: typing and Enter keep the page where it is`,
        Math.abs(typed - before) < 5 && Math.abs(after - before) < 5 && Math.abs((await y()) - before) < 5,
        `before ${before}, typed ${typed}, enter ${after}, then ${await y()}, focus ${await where()}`,
      );
    }
  } finally {
    await api('DELETE', `/api/questions/${made.id}/`);
    await api('POST', '/api/admin/deleted/purge/', { kind: 'question', id: made.id });
  }

  const second = await open({ width: 1000, height: 700 });
  const next = second.page;
  await next.goto(`${base}/microsoft/${slug}/new`);
  await next.waitForSelector('#editor-stem');
  await next.locator('#editor-stem').fill('UICHECK never saved');
  const inputs = next.locator(
    '.editor-main input.editor-input[type=text], .editor-main input.editor-input:not([type])',
  );
  const count = await inputs.count();
  const input = inputs.nth(count - 1);
  await input.scrollIntoViewIfNeeded();
  await input.click();
  await next.keyboard.type('an option');
  await sleep(300);
  const top = () => next.evaluate(() => Math.round(window.scrollY));
  const before = await top();
  await next.keyboard.press('Enter');
  await sleep(1200);
  check(
    'Enter in a single-line field does not scroll the page',
    Math.abs((await top()) - before) < 5,
    `before ${before}, after ${await top()}, ${await next.evaluate(() => document.activeElement?.id || document.activeElement?.tagName)}`,
  );
  await second.browser.close();
  await finish(browser);
});
