// Browser check of the Questions tab in Exam maintenance (needs AUTH_MODE=local and TEST_USER_* from .env).
const { base, check, finish, run, open, makeApi, until, pickExam } = require('./lib');

run(async () => {
  const { browser, context, page } = await open({ width: 1280, height: 1600 });
  const { api } = makeApi(context);
  const wait = fn => until(fn, 240);
  const only = text => async () =>
    (await page.locator('.review-row').count()) === 1 &&
    (await page.locator('.review-row').first().innerText()).toLowerCase().includes(text);
  const slug = 'az-900';
  const area = (await api('GET', `/api/exams/${slug}/`)).json.areas.find(item => item.id !== 'none');
  const made = [];
  for (const word of ['zyxwalpha', 'zyxwbeta']) {
    made.push(
      (
        await api('POST', `/api/exams/${slug}/questions/`, {
          type: 'answer_reveal',
          stem: `UICHECK ${word} question about nothing`,
          answer_text: 'x',
          explanation: '',
          area_id: area.id,
        })
      ).json,
    );
  }
  try {
    await page.goto(`${base}/review?preset=all`);
    await page.getByRole('tab', { name: /^Questions/ }).waitFor();
    const search = page.getByLabel('Search the question text');
    const submit = async text => {
      await search.fill(text);
      await search.press('Enter');
    };
    await submit('zy');
    check(
      'a search over all exams needs 3 characters',
      await wait(() => page.getByText('Type at least 3 characters').isVisible()),
    );
    await pickExam(page, 'AZ-900');
    await submit('ZYXWALPHA');
    check('searching a word finds exactly that question', await wait(only('zyxwalpha')));
    check('the search is in the address', page.url().includes('q=ZYXWALPHA'));
    await submit(`#${made[1].number}`);
    check('a number finds its question', await wait(only('zyxwbeta')));
    await submit('zyxwnothing');
    check('no match says so', await wait(() => page.getByText('No question matches.').isVisible()));
    await submit('');
    check(
      'without text the exam is listed with a count',
      await wait(async () => /\d+ questions/.test(await page.locator('.list-summary [role=status]').innerText())),
    );
    await page.screenshot({ path: 'maintenance.png' });
    await page.goto(`${base}/review?kind=areas`);
    await pickExam(page, 'AZ-900');
    await page.getByRole('button', { name: '+ Add area' }).click();
    await page
      .getByLabel(/^Area \d+ name$/)
      .last()
      .fill('UICHECK area');
    check('the Areas tab shows Remove for an admin', (await page.getByRole('button', { name: 'Remove' }).count()) > 0);
    await page.getByRole('button', { name: 'Save areas' }).click();
    check(
      'a new area is saved',
      await wait(async () =>
        (await api('GET', `/api/exams/${slug}/areas/`)).json.areas.some(item => item.name === 'UICHECK area'),
      ),
    );
    await page.screenshot({ path: 'areas.png' });
    await page.goto(`${base}/review?preset=problems`);
    await page.locator('.review-row').first().waitFor({ timeout: 30000 });
    const row = page.locator('.review-row').first();
    const label = (
      await row
        .locator('.review-row-head .chip-danger', { hasText: /^(No area|Reveal only)$/ })
        .first()
        .innerText()
    ).trim();
    const badges = () => row.locator('.chip', { hasText: new RegExp(`^${label}( · accepted)?$`) }).count();
    check(`a closed row shows the problem "${label}" once`, (await badges()) === 1);
    await row.locator('.check-title').click();
    await page.getByRole('dialog').locator('.problem-list').waitFor();
    check(
      `the panel shows the problems of the row`,
      (await page.getByRole('dialog').locator('.problem-list').count()) === 1,
    );
  } finally {
    for (const question of made) await api('DELETE', `/api/questions/${question.id}/`);
    const areas = (await api('GET', `/api/exams/${slug}/areas/`)).json.areas.filter(
      item => item.name !== 'UICHECK area',
    );
    await api('PUT', `/api/exams/${slug}/areas/`, { areas: areas.map(({ id, name }) => ({ id, name })) });
  }
  await finish(browser);
});
