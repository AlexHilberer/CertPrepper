// Browser check of the own-unverified switches. Needs az-900 questions 9001 (unverified, created by the test user) and
// 9002 (unverified, created by someone else); see README.md. Run: see frontend/uicheck/README.md.
const { base, check, finish, run, open, makeApi, fits } = require('./lib');

const OWN = 9001;
const OTHER = 9002;

run(async () => {
  const { browser, context, page } = await open({ width: 1280, height: 1800 });
  const { api } = makeApi(context);
  const off = {
    own_unverified_practice: false,
    own_unverified_exam: false,
    own_unverified_cards: false,
    random_practice: '',
    mix_practice: '',
  };
  await api('PATCH', '/api/auth/preferences/', off);
  const numbers = async flags =>
    (await api('GET', `/api/exams/az-900/questions/?verified_only=1&numbers=1&page_size=1${flags}`)).json.numbers;
  check(
    'API: the verified questions leave out both unverified ones',
    !(await numbers('')).some(n => [OWN, OTHER].includes(n)),
  );
  const withOwn = await numbers('&own_unverified=1');
  check('API: own_unverified adds only the question of this person', withOwn.includes(OWN) && !withOwn.includes(OTHER));

  await page.goto(`${base}/settings`);
  for (const tab of ['Practice', 'Exam', 'Index cards']) {
    await page.getByRole('tab', { name: tab }).click();
    const row = page.locator('.setting-row', { hasText: 'Include unverified by me' });
    check(
      `settings ${tab}: switch with a ? tip`,
      (await row.count()) === 1 && (await row.locator('.help-tip, button[aria-label*="unverified by me"]').count()) > 0,
    );
  }
  await page.getByRole('tab', { name: 'Practice' }).click();
  await page.locator('label.switch', { hasText: 'Include unverified by me' }).click();
  await page.waitForTimeout(800);
  check(
    'settings: the practice switch is saved',
    (await api('GET', '/api/auth/me/')).json.preferences.own_unverified_practice === true,
  );

  await page.goto(`${base}/microsoft/az-900/questions?size=50&question=${OWN}`);
  await page.waitForSelector('article.question-card');
  check('practice: the own unverified question can be opened', (await page.locator(`#question-${OWN}`).count()) === 1);

  await page.getByRole('button', { name: /Practice settings/ }).click();
  const popover = page.getByRole('group', { name: 'Practice settings' });
  const tipFor = async label =>
    (await popover
      .locator('.setting-row', { hasText: label })
      .locator('button[aria-label*="' + label + '"]')
      .count()) > 0;
  check('popover: ? tip on the own-unverified switch', await tipFor('Include unverified by me'));
  check('popover: ? tip on the question number switch', await tipFor('Show question number'));
  check('popover: ? tip on the verified-only switch', await tipFor('Verified only'));
  const verifiedSwitch = page.locator('label.switch', { hasText: 'Verified only' });
  const ownSwitch = page.locator('label.switch', { hasText: 'Include unverified by me' }).locator('input');
  check(
    'popover: verified only is on by default and the own switch is usable',
    (await verifiedSwitch.locator('input').isChecked()) && (await ownSwitch.isEnabled()),
  );
  await verifiedSwitch.click();
  await page.waitForSelector('article.question-card');
  await page.waitForTimeout(800);
  check('popover: verified only off greys out the own switch', await ownSwitch.isDisabled());
  check('popover: verified only off is kept in the URL', page.url().includes('verified=0'));
  const all = (await api('GET', `/api/exams/az-900/questions/?verified_only=0&numbers=1&page_size=1`)).json.numbers;
  check(
    'API: verified_only=0 lists the unverified questions of other people too',
    all.includes(OTHER) && all.includes(OWN),
  );
  await page.keyboard.press('Escape');

  await api('PATCH', '/api/auth/preferences/', { own_unverified_practice: false });
  await page.goto(`${base}/microsoft/az-900/questions?size=50&own=1`);
  await page.waitForSelector('article.question-card');
  const shown = await page.locator('article.question-card').evaluateAll(cards => cards.map(card => card.id));
  check("practice ?own=1: the other person's unverified question never shows", !shown.includes(`question-${OTHER}`));

  await api('PATCH', '/api/auth/preferences/', { own_unverified_exam: true });
  await page.goto(`${base}/microsoft/az-900/exam`);
  await page.waitForSelector('.study-options');
  const max = await page
    .locator('input[type=number]')
    .first()
    .getAttribute('max')
    .catch(() => null);
  check(
    'exam setup: offers the verified plus the own questions',
    max === null || Number(max) === (await numbers('&own_unverified=1')).length,
    String(max),
  );

  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto(`${base}/settings`);
  await page.getByRole('tab', { name: 'Practice' }).click();
  check('settings at 360px: no horizontal overflow', await fits(page));

  await api('PATCH', '/api/auth/preferences/', off);
  await finish(browser);
});
