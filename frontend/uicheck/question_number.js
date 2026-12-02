// Browser check of the optional question number: hidden by default, switched on in Settings, shown in practice, exam and index cards.
const { base, check, finish, run, open, makeApi, fits } = require('./lib');

run(async () => {
  const { browser, context, page } = await open({ width: 1280, height: 1800 });
  const { api } = makeApi(context);
  await api('PATCH', '/api/auth/preferences/', {
    random_practice: '',
    mix_practice: '',
    show_number_practice: false,
    show_number_exam: false,
    show_number_cards: false,
  });
  const url = '/microsoft/az-900';
  const numberOf = async () =>
    (
      await page
        .locator('.question-card .question-number')
        .first()
        .textContent()
        .catch(() => null)
    )?.trim() ?? null;

  await page.goto(`${base}${url}/questions?size=5`);
  await page.waitForSelector('article.question-card');
  check('practice: no number by default', (await page.locator('.question-number').count()) === 0);

  await page.goto(`${base}/settings`);
  await page.getByRole('tab', { name: 'Practice' }).click();
  await page.locator('label.switch', { hasText: 'Show question number' }).click();
  await page.waitForTimeout(800);
  const saved = await api('GET', '/api/auth/me/');
  check(
    'settings: practice switch is saved',
    saved.json.preferences.show_number_practice === true && saved.json.preferences.show_number_exam === false,
  );

  await page.goto(`${base}${url}/questions?size=5`);
  await page.waitForSelector('article.question-card');
  const shown = await numberOf();
  check('practice: a bare number at the top left', /^\d+$/.test(shown ?? ''), String(shown));
  const first = await page.locator('.question-card').first().locator('.question-header > *').first();
  check(
    'practice: the number is the first item of the header',
    await first.evaluate(el => el.classList.contains('question-number')),
  );

  await page.getByRole('button', { name: /Practice settings/ }).click();
  await page.locator('label.switch', { hasText: 'Show question number' }).click();
  await page.waitForTimeout(800);
  check('practice popover: switching off hides it', (await page.locator('.question-number').count()) === 0);

  await page.goto(`${base}/settings`);
  await page.getByRole('tab', { name: 'Index cards' }).click();
  await page.locator('label.switch', { hasText: 'Show question number' }).click();
  await page.getByRole('tab', { name: 'Exam' }).click();
  await page.locator('label.switch', { hasText: 'Show question number' }).click();
  await page.waitForTimeout(800);
  const both = (await api('GET', '/api/auth/me/')).json.preferences;
  check(
    'settings: cards and exam switches are saved',
    both.show_number_cards && both.show_number_exam && !both.show_number_practice,
  );

  await page.goto(`${base}${url}/cards`);
  await page.getByRole('button', { name: /Start/ }).click();
  await page.waitForSelector('article.question-card');
  check('cards: number shown', /^\d+$/.test((await numberOf()) ?? ''));

  await page.goto(`${base}${url}/exam`);
  await page.waitForSelector('.study-options');
  check('exam setup: the switch is on', await page.getByRole('checkbox', { name: 'Show question number' }).isChecked());

  await page.getByRole('button', { name: /Start exam/ }).click();
  await page.waitForSelector('article.question-card');
  check('exam: number shown', /^\d+$/.test((await numberOf()) ?? ''));

  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto(`${base}${url}/cards`);
  await page.getByRole('button', { name: /Start/ }).click();
  await page.waitForSelector('article.question-card');
  check('cards at 360px: no horizontal overflow', await fits(page));

  await api('PATCH', '/api/auth/preferences/', {
    show_number_practice: false,
    show_number_exam: false,
    show_number_cards: false,
  });
  await finish(browser);
});
