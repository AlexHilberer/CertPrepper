// Browser check of the real screens against the dev stack (needs AUTH_MODE=local and TEST_USER_*
// from .env). Run: see frontend/uicheck/README.md.
const { base, check, finish, run, open, makeApi, importJob, sleep } = require('./lib');

run(async () => {
  const { browser, context, page } = await open({ width: 1280, height: 2200 });
  const { api } = makeApi(context);
  const slug = 'az-900';
  // New accounts list practice questions in a random order, and this check looks for a question on the last page.
  await api('PATCH', '/api/auth/preferences/', { random_practice: '', mix_practice: '' });
  const exam = (await api('GET', `/api/exams/${slug}/`)).json;
  const area = exam.areas.find(item => item.id !== 'none');
  const make = async stem =>
    (
      await api('POST', `/api/exams/${slug}/questions/`, {
        type: 'answer_reveal',
        stem,
        answer_text: 'x',
        explanation: '',
        area_id: area.id,
      })
    ).json;
  const created = [];
  const sweep = async () => {
    const first = (await api('GET', `/api/exams/${slug}/questions/?page_size=50&verified_only=0`)).json;
    const pages = Math.ceil(first.count / 50);
    for (const number of [pages, pages - 1]) {
      if (number < 1) continue;
      const listing = (await api('GET', `/api/exams/${slug}/questions/?page_size=50&page=${number}`)).json;
      for (const question of listing?.results ?? [])
        if (String(question.stem).startsWith('UICHECK')) await api('DELETE', `/api/questions/${question.id}/`);
    }
    for (const job of (await api('GET', '/api/imports/')).json ?? [])
      if (job.filename === 'example.zip') await api('DELETE', `/api/imports/${job.id}/`);
  };
  await sweep();

  // ---- verify in Exam maintenance
  for (const name of ['verify one', 'verify two']) created.push(await make(`UICHECK ${name}`));
  await page.goto(`${base}/review?exam=${slug}`);
  const row = text => page.locator('.review-row', { hasText: text });
  await row('UICHECK verify one').waitFor();
  await page.route('**/api/questions/*/verify/', async route => {
    await sleep(2500);
    await route.continue();
  });
  await row('UICHECK verify one').getByRole('button', { name: 'Verify', exact: true }).click();
  const gone = await row('UICHECK verify one')
    .waitFor({ state: 'hidden', timeout: 700 })
    .then(() => true)
    .catch(() => false);
  check('verify: the row leaves the list before the server answered', gone);
  await sleep(3000);
  check(
    'verify: the question really is verified afterwards',
    (await api('GET', `/api/questions/${created[0].id}/`)).json.status === 'Verified',
  );
  await page.unroute('**/api/questions/*/verify/');
  await page.route('**/api/questions/*/verify/', route =>
    route.fulfill({ status: 500, contentType: 'application/json', body: '{"detail":"boom"}' }),
  );
  await row('UICHECK verify two').getByRole('button', { name: 'Verify', exact: true }).click();
  await page.waitForTimeout(600);
  check(
    'verify: a failed save brings the row back with a message',
    (await row('UICHECK verify two').isVisible()) &&
      (await page
        .getByText(/failed/i)
        .first()
        .isVisible()),
  );
  await page.unroute('**/api/questions/*/verify/');

  // ---- delete in the practice runner
  created.push(await make('UICHECK delete one'));
  const listing = (await api('GET', `/api/exams/${slug}/questions/?page_size=10`)).json;
  const lastPage = Math.ceil(listing.count / 10);
  await page.goto(`${base}/${exam.provider.slug}/${slug}/questions?page=${lastPage}&size=10&verified=0`);
  const card = page.locator('article.question-card', { hasText: 'UICHECK delete one' });
  await card.waitFor();
  await page.route('**/api/questions/*/', async route => {
    if (route.request().method() === 'DELETE') {
      await sleep(2500);
    }
    await route.continue();
  });
  await card.getByRole('button', { name: 'Hide' }).click();
  await page.locator('.dialog').getByText('Delete it for everyone').click();
  await page.locator('.dialog').getByRole('button', { name: 'Delete question' }).click();
  const deleted = await card
    .waitFor({ state: 'hidden', timeout: 900 })
    .then(() => true)
    .catch(() => false);
  check('delete: the card leaves the page before the server answered', deleted);
  await sleep(3000);
  const left = await api('GET', `/api/questions/${created[2].id}/`);
  check(
    'delete: the question is really gone afterwards',
    left.status === 404 || left.json?.deleted_at || left.status === 410,
    `status ${left.status}`,
  );
  await page.unroute('**/api/questions/*/');

  // ---- import review
  const job = await importJob(api, context, { exam: 'dp-700' });
  const { status } = job;
  check('import: the example file reaches the review', status === 'review', status);
  await page.goto(`${base}/import/${job.id}?filter=clean`);
  await page.locator('article.import-item').first().waitFor();
  const tabText = async name => await page.getByRole('tab', { name: new RegExp(`^${name}`) }).innerText();
  const before = await tabText('To add');
  await page.route('**/items/*/decision/', async route => {
    await sleep(2500);
    await route.continue();
  });
  const first = page.locator('article.import-item').first();
  const firstLabel = await first.getAttribute('aria-label');
  const listed = await page.locator('article.import-item').count();
  await first.getByRole('button', { name: 'Add' }).click();
  await page.waitForTimeout(500);
  check(
    'import: an added question leaves the list and is counted before the server answered',
    (await page.locator('article.import-item').count()) === listed - 1 &&
      (await page.locator(`article.import-item[aria-label="${firstLabel}"]`).count()) === 0 &&
      (await tabText('To add')) !== before,
    `${before} -> ${await tabText('To add')}`,
  );
  await sleep(3000);
  await page.unroute('**/items/*/decision/');
  check('import: the decision is saved', (await api('GET', `/api/imports/${job.id}/`)).json.counts.accepted === 1);
  await page.route('**/items/*/decision/', route =>
    route.fulfill({ status: 500, contentType: 'application/json', body: '{"detail":"boom"}' }),
  );
  const second = page.locator('article.import-item').nth(1);
  const secondLabel = await second.getAttribute('aria-label');
  const afterOne = await tabText('To add');
  await second.getByRole('button', { name: 'Add' }).click();
  await page.waitForTimeout(1200);
  check(
    'import: a failed save brings the card back and rolls the count back',
    (await tabText('To add')) === afterOne &&
      (await page.locator(`article.import-item[aria-label="${secondLabel}"]`).count()) === 1,
  );
  await page.unroute('**/items/*/decision/');
  await page.goto(`${base}/import/${job.id}?filter=duplicate`);
  await sleep(1500);
  const side = page.locator('.import-item-body.has-side').first();
  if (await side.count()) {
    const [body, question, aside] = await Promise.all([
      side.boundingBox(),
      side.locator('.question-card, article, .card').first().boundingBox(),
      side.locator('.import-side').boundingBox(),
    ]);
    check(
      'import: matches sit to the right of the question',
      aside.x > question.x + question.width - 2 && Math.abs(aside.y - question.y) < 40,
      `question x ${Math.round(question.x)} w ${Math.round(question.width)}, side x ${Math.round(aside.x)}`,
    );
  } else console.log('SKIP  import: no candidate with matches in the example');
  await page.goto(`${base}/import/${job.id}?filter=clean`);
  await page.locator('article.import-item').first().waitFor();
  check(
    'import: no greyed-out discard button on the other tabs',
    (await page.getByRole('button', { name: /Discard very likely duplicates/ }).count()) === 0,
  );
  await page.route('**/api/imports/*/bulk/', async route => {
    await sleep(1500);
    await route.continue();
  });
  await page.getByRole('button', { name: /Add all clean/ }).click();
  const clean_gone = await page
    .locator('article.import-item')
    .first()
    .waitFor({ state: 'detached', timeout: 900 })
    .then(() => true)
    .catch(() => false);
  check(
    'import: "Add all clean" empties the clean tab at once',
    clean_gone || (await page.locator('article.import-item').count()) === 0,
  );
  check(
    'import: a progress banner with a bar shows while the bulk runs',
    await page
      .locator('.task-progress [role=progressbar]')
      .first()
      .waitFor({ timeout: 900 })
      .then(() => true)
      .catch(() => false),
  );
  await page.unroute('**/api/imports/*/bulk/');
  let accepted = 0;
  for (let attempt = 0; attempt < 30; attempt += 1) {
    await sleep(1000);
    accepted = (await api('GET', `/api/imports/${job.id}/`)).json.counts.accepted;
    if (accepted > 5) break;
  }
  await page.goto(`${base}/import/${job.id}?filter=accepted`);
  await page.locator('article.import-item').first().waitFor();
  const stillUsable = await page
    .getByRole('button', { name: 'Undo' })
    .first()
    .isEnabled()
    .catch(() => false);
  check('import: the review stays usable while the bulk runs', stillUsable);
  check('import: "Add all clean" is queued and the worker applies it', accepted > 5, `accepted ${accepted}`);

  // ---- the commit bar and the commit feedback (the request is held and then failed, so nothing is added)
  await page.goto(`${base}/import/${job.id}?filter=accepted`);
  await page.locator('article.import-item').first().waitFor();
  const deleteBox = await page.getByRole('button', { name: 'Delete this import' }).boundingBox();
  const addBox = await page.locator('.import-commit-bar .button-primary').boundingBox();
  check(
    'import: Delete this import and Add to exam share one row',
    Math.abs(deleteBox.y + deleteBox.height / 2 - (addBox.y + addBox.height / 2)) < 3,
    `${Math.round(deleteBox.y)} / ${Math.round(addBox.y)}`,
  );
  await page.route('**/api/imports/*/commit/', async route => {
    await sleep(1800);
    await route.fulfill({ status: 500, contentType: 'application/json', body: '{"detail":"held back by the check"}' });
  });
  await page.locator('.import-commit-bar .button-primary').click();
  check(
    'import: the commit shows a progress banner at once',
    await page
      .getByText('Adding the questions', { exact: true })
      .first()
      .waitFor({ timeout: 700 })
      .then(() => true)
      .catch(() => false),
  );
  await page.screenshot({ path: 'commit-progress.png' });
  await sleep(2500);
  await page.unroute('**/api/imports/*/commit/');

  await sweep();
  await finish(browser);
});
