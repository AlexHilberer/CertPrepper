// Browser check of the practice runner: the options popover, the two separate shuffles and what
// happens to remembered answers. Run: see frontend/uicheck/README.md.
const { base, check, finish, run, open, makeApi } = require('./lib');

run(async () => {
  const { browser, context, page } = await open({ width: 1280, height: 1800 });
  const { api } = makeApi(context);
  await api('DELETE', '/api/exams/az-900/progress/');
  // New accounts start with random order and mixed answers on, and this check starts from both off.
  await api('PATCH', '/api/auth/preferences/', { random_practice: '', mix_practice: '' });
  const url = '/microsoft/az-900/questions?size=10';

  await page.route('**/api/flags/mine/**', async route => {
    await new Promise(resolve => setTimeout(resolve, 3000));
    await route.continue();
  });
  await page.goto(base + url);
  await page.waitForSelector('article.question-card');
  check(
    'no loading icon while the questions are shown (the flags load quietly)',
    (await page.locator('[role=status][aria-label=Loading]').count()) === 0,
  );
  await page.unroute('**/api/flags/mine/**');
  await page.route('**/api/exams/*/progress/answers/**', async route => {
    await new Promise(resolve => setTimeout(resolve, 2500));
    await route.continue();
  });
  await page.goto(base + url);
  await page.waitForTimeout(1200);
  const waitingCards = await page.locator('article.question-card').count();
  const waitingSpinner = await page.locator('[role=status][aria-label=Loading]').count();
  await page.waitForSelector('article.question-card', { timeout: 8000 });
  check(
    'while your saved answers load, the spinner shows instead of questions, never both',
    waitingCards === 0 && waitingSpinner > 0 && (await page.locator('[role=status][aria-label=Loading]').count()) === 0,
    `cards ${waitingCards}, spinner ${waitingSpinner} while waiting`,
  );
  await page.unroute('**/api/exams/*/progress/answers/**');
  check(
    'the bar only keeps page size, Practice settings and Export',
    (await page.locator('.runner-controls .toolbar > *').count()) === 3 &&
      (await page.getByRole('button', { name: /Practice settings/ }).isVisible()),
  );
  check(
    'no loose switches are left in the bar',
    (await page.locator('.runner-controls .toolbar .switch').count()) === 0,
  );
  await page.getByRole('button', { name: /Practice settings/ }).click();
  const panel = page.getByRole('group', { name: 'Practice settings' });
  check(
    'the options open in a panel with filter, switches and both shuffles',
    (await panel.isVisible()) &&
      (await panel.getByText('My own unverified questions').isVisible()) &&
      (await panel.getByText('Show solutions immediately').isVisible()) &&
      (await panel.getByText('Random question order').isVisible()) &&
      (await panel.getByText('Mix answer options').isVisible()),
  );
  const helps = await panel.getByRole('button', { name: /^Help:/ }).count();
  check(
    'every setting has a ? that explains it',
    helps >= 5 && (await panel.locator('.setting-block .help-tip-button').first().isVisible()),
    `${helps} help buttons`,
  );
  await panel.getByRole('button', { name: 'Help: Mix answer options' }).hover();
  check(
    'hovering a ? shows its explanation',
    await panel.getByRole('tooltip').filter({ hasText: 'Shuffle the answer options' }).isVisible(),
  );
  await page.screenshot({ path: 'settings.png' });
  await panel.getByText('Random question order').click();
  await page.waitForFunction(() => location.search.includes('random='));
  check('random order sets only random=', !page.url().includes('mix='));
  check(
    'no number is shown on the button',
    (await page.locator('.options-badge').count()) === 0 &&
      !/\d/.test(await page.getByRole('button', { name: /Practice settings/ }).innerText()),
  );
  await page
    .getByRole('button', { name: /Practice settings/ })
    .click()
    .catch(() => {});
  if (!(await panel.isVisible().catch(() => false)))
    await page.getByRole('button', { name: /Practice settings/ }).click();
  await panel.getByText('Mix answer options').click();
  await page.waitForFunction(() => location.search.includes('mix='));
  check('mixing adds mix= next to random=', page.url().includes('random=') && page.url().includes('mix='));
  const before = new URL(page.url()).searchParams.get('random');
  await panel.getByRole('button', { name: /Shuffle again/ }).click();
  await page.waitForFunction(seed => new URLSearchParams(location.search).get('random') !== seed, before);
  check('"Shuffle again" changes only the order seed', page.url().includes('mix='));
  await page.keyboard.press('Escape');
  await page.mouse.click(5, 5);
  check('the panel closes on an outside click', !(await panel.isVisible().catch(() => false)));

  // remembered answers: order only keeps them, mixing options does not store them
  const bodies = [];
  await page.route('**/api/exams/az-900/progress/', async route => {
    if (route.request().method() === 'PUT') bodies.push(route.request().postDataJSON());
    await route.continue();
  });
  const answerFirstChoice = async () => {
    const card = page.locator('article.question-card', { has: page.locator('.choice') }).first();
    await card.locator('.choice').first().click();
    await page.waitForTimeout(800);
  };
  await page.goto(`${base}${url}&random=111`);
  await page.waitForSelector('article.question-card');
  await answerFirstChoice();
  check(
    'order shuffled only: the selected answer is saved',
    bodies.length > 0 &&
      bodies[bodies.length - 1].response !== null &&
      bodies[bodies.length - 1].response !== undefined,
    JSON.stringify(bodies[bodies.length - 1]),
  );
  bodies.length = 0;
  // mixed options: the answer is saved by the original option and shown again, on the same option, under another mix
  const pickInMixed = async () => {
    await page.goto(`${base}${url}&mix=222`);
    await page.waitForSelector('article.question-card');
    const card = page.locator('article.question-card', { has: page.locator('.choice') }).first();
    const number = (await card.getAttribute('id')).replace('question-', '');
    const choice = card.locator('.choice').nth(1);
    const text = (await choice.innerText())
      .replace(/^[A-Z]\)?\s*/, '')
      .replace(/[✓✗]/g, '')
      .replace(/\s+/g, ' ')
      .trim();
    await choice.click();
    await page.waitForTimeout(800);
    return { number, text };
  };
  bodies.length = 0;
  const picked = await pickInMixed();
  const last = bodies[bodies.length - 1];
  check(
    'options mixed: the selected answer is saved too',
    Boolean(last) && Array.isArray(last.response) && last.response.length === 1,
    JSON.stringify(last),
  );
  const selectedText = async () => {
    const card = page
      .locator(`article#question-${picked.number}`)
      .first();
    return (
      await card
        .locator('.choice.is-selected')
        .first()
        .innerText()
        .catch(() => '')
    )
      .replace(/^[A-Z]\)?\s*/, '')
      .replace(/[✓✗]/g, '')
      .replace(/\s+/g, ' ')
      .trim();
  };
  await page.goto(`${base}${url}&mix=333`);
  await page.waitForSelector('article.question-card');
  check(
    'the answer is shown again on the same option under another mix',
    (await selectedText()) === picked.text,
    `${picked.text} / ${await selectedText()}`,
  );
  await page.goto(`${base}${url}`);
  await page.waitForSelector('article.question-card');
  check('and without mixing', (await selectedText()) === picked.text);
  await api('DELETE', '/api/exams/az-900/progress/');
  await finish(browser);
});
