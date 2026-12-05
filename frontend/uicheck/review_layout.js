// Layout check of the import review: matches and source pages beside the question, and the compare
// dialog (injects a match and pages into the answer).
const { base, check, finish, run, open, makeApi, importJob, sleep } = require('./lib');
const PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
  'base64',
);

run(async () => {
  const { browser, context, page } = await open({ width: 1280, height: 1400 });
  const { api } = makeApi(context);
  for (const job of (await api('GET', '/api/imports/')).json ?? [])
    if (job.filename === 'example.zip') await api('DELETE', `/api/imports/${job.id}/`);
  const job = await importJob(api, context, { exam: 'dp-700' });
  try {
    const existing = (await api('GET', '/api/exams/az-900/questions/?page_size=1')).json.results[0];
    await page.route(/\/api\/imports\/[^/]+\/items\/\?/, async route => {
      const response = await route.fetch();
      const data = await response.json();
      data.results[0] = { ...data.results[0], matches: [{ score: 0.95, question: existing }], pages: [3, 4] };
      await route.fulfill({ response, json: data });
    });
    await page.route(/\/api\/imports\/[^/]+\/pages\//, route => route.fulfill({ body: PNG, contentType: 'image/png' }));
    await page.goto(`${base}/import/${job.id}?filter=clean`);
    const card = page.locator('article.import-item').first();
    await card.waitFor();
    const question = await card.locator('.import-item-body > :first-child').boundingBox();
    const side = await card.locator('.import-side').boundingBox();
    check(
      'matches and pages sit to the right of the question',
      side.x > question.x + question.width - 2 && Math.abs(side.y - question.y) < 40,
      `question x ${Math.round(question.x)} w ${Math.round(question.width)}, side x ${Math.round(side.x)} w ${Math.round(side.width)}`,
    );
    check(
      'the side shows the closest question and the source pages',
      (await card.getByText('Closest existing questions (1)').isVisible()) &&
        (await card.getByText(/Source pages \(pp\. 3–4\)/).isVisible()),
    );
    await page.screenshot({ path: 'review_side.png' });
    await card.getByRole('button', { name: 'View' }).click();
    const dialog = page.getByRole('dialog');
    await dialog.waitFor();
    const [left, right] = await Promise.all([
      dialog.getByLabel('From the import').boundingBox(),
      dialog.getByLabel('Existing question').boundingBox(),
    ]);
    check(
      'the compare dialog shows both questions next to each other',
      right.x > left.x + left.width - 2 && Math.abs(right.y - left.y) < 5,
      `left x ${Math.round(left.x)}, right x ${Math.round(right.x)}`,
    );
    await page.screenshot({ path: 'review_compare.png' });
    await page.keyboard.press('Escape');
    await page.setViewportSize({ width: 390, height: 1400 });
    await sleep(400);
    const narrowQuestion = await card.locator('.import-item-body > :first-child').boundingBox();
    const narrowSide = await card.locator('.import-side').boundingBox();
    check(
      'on a phone the side column goes below the question',
      narrowSide.y > narrowQuestion.y + narrowQuestion.height - 2,
    );
    // the pages a PDF question was read from, beside it in the Questions tab
    await page.setViewportSize({ width: 1280, height: 1400 });
    await page.route(/\/api\/questions\/browse\//, async route => {
      const response = await route.fetch();
      const data = await response.json();
      if (data.results?.length)
        data.results[0] = {
          ...data.results[0],
          question: {
            ...data.results[0].question,
            source_pages: [
              { page: 7, url: '/api/uploads/sources/x/p0007.jpg' },
              { page: 8, url: '/api/uploads/sources/x/p0008.jpg' },
            ],
            source_file: 'dump.pdf',
          },
        };
      await route.fulfill({ response, json: data });
    });
    await page.route(/\/api\/uploads\/sources\//, route => route.fulfill({ body: PNG, contentType: 'image/png' }));
    // The default tab lists only questions that need review, which the local data may not hold.
    await page.goto(`${base}/review?preset=all`);
    await page.locator('.review-row').first().locator('.check-title').click({ timeout: 60000 });
    const reviewItem = page.getByRole('dialog');
    await reviewItem.locator('.import-side').waitFor();
    // The Check row above the question loads its own answer and pushes the question down: measure after it settled.
    await reviewItem
      .locator('.question-check button')
      .waitFor({ timeout: 8000 })
      .catch(() => {});
    await sleep(300);
    const q = await reviewItem.locator('.import-item-body > :first-child').boundingBox();
    const side2 = await reviewItem.locator('.import-side').boundingBox();
    check(
      'Needs review shows the source pages to the right of the question',
      side2.x > q.x + q.width - 2 &&
        Math.abs(side2.y - q.y) < 40 &&
        (await reviewItem.getByText(/Source pages \(pp\. 7–8\) · dump\.pdf/).isVisible()),
      `question x ${Math.round(q.x)} y ${Math.round(q.y)} w ${Math.round(q.width)}, side x ${Math.round(side2.x)} y ${Math.round(side2.y)}`,
    );
    await page.screenshot({ path: 'verify_source.png' });
  } finally {
    await api('DELETE', `/api/imports/${job.id}/`);
  }
  await finish(browser);
});
