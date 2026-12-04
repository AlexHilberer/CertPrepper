// Browser check of the tag field: the person's tags of the exam are offered while typing, arrow keys and Enter add one, a typed tag is kept as typed.
const { base, check, finish, run, open, makeApi, fits } = require('./lib');

run(async () => {
  const { browser, context, page } = await open({ width: 390, height: 1800 });
  const { api } = makeApi(context);
  const slug = 'az-900';
  const put = (number, tags) => api('PUT', `/api/exams/${slug}/study/tags/`, { number, tags });
  await api('DELETE', `/api/exams/${slug}/study/tags/?name=Networking`);
  await put(2, ['Networking', 'vnet', 'storage']);
  await page.goto(`${base}/microsoft/${slug}/questions?size=5`);
  await page.waitForSelector('article.question-card');
  const card = page.locator('article.question-card').first();
  await card.getByRole('button', { name: /Add tag|Tags/ }).click();
  const field = page.getByRole('combobox', { name: 'New tag' });
  const list = page.getByRole('listbox', { name: 'Your tags in this exam' });
  const options = () => list.getByRole('option').allTextContents();
  await field.focus();
  check('all tags are offered for an empty field', (await options()).length === 3, String(await options()));
  await field.fill('net');
  check(
    'the list follows the typing (starts first, then contains)',
    (await options()).join() === 'Networking,vnet',
    String(await options()),
  );
  await field.press('ArrowDown');
  check(
    'ArrowDown highlights the first',
    (await page.locator('[role=option].is-active').textContent()) === 'Networking',
  );
  await field.press('Enter');
  await page.waitForTimeout(800);
  const stored = (await api('GET', `/api/exams/${slug}/study/`)).json.tags;
  check(
    'Enter added the highlighted tag with its exact spelling',
    Array.isArray(stored.Networking) && stored.Networking.length === 2,
    JSON.stringify(Object.keys(stored)),
  );
  check(
    'the field was cleared and stays focused',
    (await field.inputValue()) === '' && (await field.evaluate(el => el === document.activeElement)),
  );
  await field.fill('My Odd_Tag');
  await field.press('Enter');
  await page.waitForTimeout(800);
  const after = (await api('GET', `/api/exams/${slug}/study/`)).json.tags;
  check('a typed tag is kept exactly as typed', Object.hasOwn(after, 'My Odd_Tag'), JSON.stringify(Object.keys(after)));
  await field.fill('vn');
  await list.getByRole('option', { name: 'vnet' }).click();
  await page.waitForTimeout(800);
  check('a click adds a suggestion', Object.hasOwn((await api('GET', `/api/exams/${slug}/study/`)).json.tags, 'vnet'));
  check('no horizontal overflow at 390 px', await fits(page));
  await api('PUT', `/api/exams/${slug}/study/tags/`, { number: 1, tags: [] });
  for (const name of ['Networking', 'vnet', 'storage', 'My Odd_Tag'])
    await api('DELETE', `/api/exams/${slug}/study/tags/?name=${encodeURIComponent(name)}`);
  await finish(browser);
});
