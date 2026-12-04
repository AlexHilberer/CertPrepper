// Browser check of the statistics question table: starts on "Marked as difficult", has Poor, Medium and Good but no All, and the person's tags narrow it.
const { base, check, finish, run, open, makeApi, fits } = require('./lib');

run(async () => {
  const { browser, context, page } = await open({ width: 390, height: 2200 });
  const { api } = makeApi(context);
  const slug = 'az-900';
  const study = `/api/exams/${slug}/study`;
  await api('PUT', `${study}/tags/`, { number: 1, tags: ['VNet', 'Storage'], marked: true });
  await api('PUT', `${study}/tags/`, { number: 2, tags: ['VNet'] });
  await api('POST', `${study}/results/`, {
    mode: 'cards',
    results: [
      { number: 1, correct: 0, total: 1 },
      { number: 2, correct: 1, total: 1 },
      { number: 3, correct: 1, total: 1 },
    ],
  });
  await api('POST', `${study}/results/`, { mode: 'cards', results: [{ number: 3, correct: 1, total: 1 }] });
  await page.goto(`${base}/microsoft/${slug}/statistics`);
  await page.getByRole('button', { name: /Questions, weakest first/ }).click();
  const chips = name => page.getByRole('group', { name }).getByRole('button');
  const difficult = chips('Difficult');
  const stages = chips('How well I know it');
  const tagChips = chips('My tags');
  await stages.first().waitFor();
  check(
    'stages are Poor, Medium, Good (no All)',
    (await stages.allTextContents()).map(t => t.replace(/\s*\d+$/, '')).join() === 'Poor,Medium,Good',
  );
  const numbers = async () =>
    (await page.locator('.stats-number').allTextContents()).map(text => text.replace(/[^\d]/g, ''));
  check(
    'nothing is chosen at the start: every question is listed',
    (await numbers()).length >= 3,
    (await numbers()).join(),
  );
  await tagChips.filter({ hasText: /^Storage/ }).click();
  check('a tag alone shows all its questions', (await numbers()).join() === '1', (await numbers()).join());
  await tagChips.filter({ hasText: /^VNet/ }).click();
  check('several tags match any of them', (await numbers()).sort().join() === '1,2', (await numbers()).join());
  await stages.filter({ hasText: /^Poor/ }).click();
  check('stage and tags combine', (await numbers()).sort().join() === '1,2', (await numbers()).join());
  await stages.filter({ hasText: /^Medium/ }).click();
  check('stages are any-of (Poor or Medium)', (await numbers()).sort().join() === '1,2');
  await stages.filter({ hasText: /^Poor/ }).click();
  check(
    'Medium with these tags matches nothing',
    (await numbers()).length === 0 && (await page.getByText('No question matches the filter.').count()) === 1,
  );
  await stages.filter({ hasText: /^Medium/ }).click();
  await difficult.first().click();
  check(
    'Marked as difficult narrows the tags to the marked question',
    (await numbers()).join() === '1',
    (await numbers()).join(),
  );
  await page.getByRole('link', { name: 'View' }).first().click();
  await page.waitForSelector('article.question-card');
  check(
    'View opens the question with a Back to statistics button',
    (await page.getByRole('link', { name: 'Back to statistics' }).count()) === 1,
  );
  await page.getByRole('link', { name: 'Back to statistics' }).click();
  await page.waitForURL('**/statistics');
  check('Back returns to the statistics page', page.url().endsWith('/statistics'));
  check('no horizontal overflow at 390 px', await fits(page));
  await api('PUT', `${study}/tags/`, { number: 1, tags: [], marked: false });
  await api('PUT', `${study}/tags/`, { number: 2, tags: [] });
  await api('DELETE', `${study}/`);
  await finish(browser);
});
