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
  const group = page.getByRole('group', { name: 'Show' });
  await group.waitFor();
  const stages = await group.getByRole('button').allTextContents();
  check(
    'stages are Marked, Poor, Medium, Good (no All)',
    stages.join() === 'Marked as difficult,Poor,Medium,Good',
    stages.join(),
  );
  check(
    'Marked as difficult is on at the start',
    (await group.getByRole('button', { name: 'Marked as difficult' }).getAttribute('aria-pressed')) === 'true',
  );
  const numbers = async () =>
    (await page.locator('.stats-number').allTextContents()).map(text => text.replace(/[^\d]/g, ''));
  check('only the marked question is listed', (await numbers()).join() === '1', (await numbers()).join());
  await group.getByRole('button', { name: 'Marked as difficult' }).click();
  check('clicking the active stage shows every stage', (await numbers()).length >= 3, (await numbers()).join());
  const tagGroup = page.getByRole('group', { name: 'My tags' }).last();
  await tagGroup.getByRole('button', { name: /^Storage/ }).click();
  check('a tag narrows the list', (await numbers()).join() === '1', (await numbers()).join());
  await tagGroup.getByRole('button', { name: /^VNet/ }).click();
  check('several tags match any of them', (await numbers()).sort().join() === '1,2', (await numbers()).join());
  await group.getByRole('button', { name: 'Poor' }).click();
  check('stage and tags combine', (await numbers()).sort().join() === '1,2', (await numbers()).join());
  await group.getByRole('button', { name: 'Medium' }).click();
  check(
    'Medium with these tags matches nothing',
    (await numbers()).length === 0 && (await page.getByText('No question matches the filter.').count()) === 1,
  );
  check('no horizontal overflow at 390 px', await fits(page));
  await api('PUT', `${study}/tags/`, { number: 1, tags: [], marked: false });
  await api('PUT', `${study}/tags/`, { number: 2, tags: [] });
  await api('DELETE', `${study}/`);
  await finish(browser);
});
