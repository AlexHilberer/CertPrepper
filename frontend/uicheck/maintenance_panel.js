// Browser check of the question panel in Exam maintenance (light rows, loaded on click, Set to unverified beside Check) and the Deleted tab.
const { base, check, finish, run, open, makeApi, overflow } = require('./lib');

run(async () => {
  const { browser, context, page } = await open({ width: 390, height: 900, mobile: true });
  const { api } = makeApi(context);
  const slug = 'az-900';
  const exam = (await api('GET', `/api/exams/${slug}/`)).json;
  const area = exam.areas.find(item => item.id !== 'none');
  const stem = 'UICHECK panel question';
  const made = (
    await api('POST', `/api/exams/${slug}/questions/`, {
      type: 'answer_reveal',
      stem,
      answer_text: 'x',
      explanation: '',
      area_id: area.id,
    })
  ).json;
  try {
    const opened = [];
    page.on('request', request => {
      if (/\/api\/questions\/[^/]+\/$/.test(request.url()) && request.method() === 'GET') opened.push(request.url());
    });
    await page.goto(`${base}/review?exam=${slug}&preset=all&q=${encodeURIComponent(stem)}`);
    const row = page.locator('.review-row', { hasText: stem });
    await row.waitFor({ timeout: 30000 });
    check('the list loads no single question', opened.length === 0, opened.join());
    await row.locator('.check-title').click();
    const dialog = page.getByRole('dialog');
    await dialog.locator('.question-card, article').first().waitFor({ timeout: 20000 });
    check('opening a row loads just that question', new Set(opened).size === 1, opened.join());
    const verify = dialog.getByRole('button', { name: 'Verify', exact: true });
    await verify.waitFor();
    const bar = await verify.evaluate(button => button.parentElement.className);
    check('Verify sits in the check bar', bar.includes('review-bar'), bar);
    const check_ = dialog.getByRole('button', { name: /^Check/ });
    if (await check_.count()) {
      const [a, b] = [await check_.boundingBox(), await verify.boundingBox()];
      check(
        'Check and Verify are side by side or stacked in one bar',
        Math.abs(a.x - b.x) > 1 || Math.abs(a.y - b.y) > 1,
      );
    }
    await verify.click();
    await dialog.getByRole('button', { name: 'Set to unverified' }).waitFor({ timeout: 20000 });
    check('after Verify the panel offers Set to unverified', true);
    await dialog.getByRole('button', { name: 'Set to unverified' }).click();
    await dialog.getByRole('button', { name: 'Verify', exact: true }).waitFor({ timeout: 20000 });
    check('Set to unverified puts Verify back', true);
    check('the open panel does not widen the page', (await overflow(page)).over <= 0);
    await page.keyboard.press('Escape');
    await dialog.waitFor({ state: 'detached' });
    check('closing the panel keeps the list', (await row.count()) === 1);

    await api('DELETE', `/api/questions/${made.id}/`);
    await page.goto(`${base}/admin?tab=deleted`);
    await page.locator('tr', { hasText: stem }).getByRole('button', { name: 'View' }).click();
    const deleted = page.getByRole('dialog');
    await deleted.getByText(stem).first().waitFor({ timeout: 20000 });
    check(
      'the Deleted tab opens the same panel with Restore and Delete for good',
      (await deleted.getByRole('button', { name: 'Restore' }).count()) === 1 &&
        (await deleted.getByRole('button', { name: 'Delete for good' }).count()) === 1,
    );
    check('the deleted panel does not widen the page', (await overflow(page)).over <= 0);
    await deleted.getByRole('button', { name: 'Restore' }).click();
    await page
      .getByText(/restored/)
      .first()
      .waitFor({ timeout: 20000 });
    check(
      'Restore from the panel restores the question',
      (await api('GET', `/api/questions/${made.id}/`)).status === 200,
    );
  } finally {
    await api('DELETE', `/api/questions/${made.id}/`);
    await api('POST', '/api/admin/deleted/purge/', { kind: 'question', id: made.id });
  }
  await finish(browser);
});
