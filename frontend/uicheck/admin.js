// Browser check of Admin and Exam maintenance: the preview dialog scrolls, the Cases & scenarios
// list, and deleting a user. Run: see frontend/uicheck/README.md.
const { base, check, finish, run, open, makeApi, pickExam } = require('./lib');

run(async () => {
  const { browser, context, page } = await open({ width: 1280, height: 900 });
  const { api } = makeApi(context);

  // Cases & scenarios
  const exams = (await api('GET', '/api/exams/')).json;
  const withPanels = exams.filter(item => item.has_panels);
  await page.goto(`${base}/review?kind=cases`);
  await page.locator('button[aria-label^="Exam:"]').first().click();
  await page.locator('.search-select-panel .search-select-row').first().waitFor();
  const options = await page.locator('.search-select-panel .search-select-row').allInnerTexts();
  await page.keyboard.press('Escape');
  check(
    'the exam list holds only exams with case studies or scenarios',
    options.length - 1 === withPanels.length && withPanels.length > 0,
    `${options.length - 1} of ${exams.length}`,
  );
  await pickExam(page, withPanels[0].code);
  await page.locator('.panel-admin-item').first().waitFor();
  const details = page.locator('.panel-questions').first();
  await details.locator('summary').click();
  const link = details.locator('a.panel-question-link').first();
  check(
    'each case study lists its questions with a link to the editor',
    (await link.getAttribute('href')).match(/\/questions\/.+\/edit/) !== null &&
      (await details.locator('li').count()) > 0,
  );
  check(
    'the Edit button is still there',
    await page.locator('.panel-admin-item').first().getByRole('button', { name: 'Edit' }).isVisible(),
  );
  await link.click();
  await page.waitForSelector('#editor-stem');
  check('the link opens the question in the editor', page.url().includes('/edit'));

  // the preview dialog scrolls for a long question
  const exam = (await api('GET', '/api/exams/az-900/')).json;
  const area = exam.areas.find(item => item.id !== 'none');
  const paragraphs = Array.from(
    { length: 60 },
    (_, index) => `Paragraph ${index} with plenty of words to make this question very tall for the dialog.`,
  ).join('\n\n');
  const made = (
    await api('POST', '/api/exams/az-900/questions/', {
      type: 'answer_reveal',
      stem: `UICHECK long ${paragraphs}`,
      answer_text: 'x',
      explanation: '',
      area_id: area.id,
    })
  ).json;
  await api('DELETE', `/api/questions/${made.id}/`);
  await page.goto(`${base}/admin?tab=deleted`);
  const row = page.locator('tr', { hasText: `#${made.number}` }).first();
  await row.waitFor();
  await row.getByRole('button', { name: /View/ }).click();
  const body = page.locator('.dialog-body').first();
  await body.waitFor();
  const measure = await body.evaluate(element => {
    const card = element.querySelector('.question-card');
    element.scrollTop = element.scrollHeight;
    return {
      scrollable: element.scrollHeight > element.clientHeight,
      scrolled: element.scrollTop > 0,
      cardClipped: card.scrollHeight > card.offsetHeight + 2,
    };
  });
  check(
    'a long question in the preview dialog is scrollable and not clipped',
    measure.scrollable && measure.scrolled && !measure.cardClipped,
    JSON.stringify(measure),
  );
  await page.keyboard.press('Escape');
  await api('DELETE', `/api/questions/${made.id}/`);

  // delete a user through the dialog
  const rowOf = () => page.locator('tr', { hasText: 'uicheck-temp' });
  await page.goto(`${base}/admin?tab=users`);
  await rowOf().waitFor();
  await rowOf().getByRole('button', { name: 'Delete' }).click();
  const dialog = page.locator('.dialog');
  const confirm = dialog.getByRole('button', { name: 'Delete user' });
  check('deleting asks for the username first', await confirm.isDisabled());
  await dialog.getByLabel('Confirmation').fill('uicheck-temp');
  await confirm.click();
  await rowOf().waitFor({ state: 'detached', timeout: 5000 });
  const listed = (await api('GET', '/api/users/')).json.map(user => user.username);
  check('the user is gone from the page and from the list', !listed.includes('uicheck-temp'));
  const own = page.locator('tr', { hasText: '(you)' }).getByRole('button', { name: 'Delete' });
  check('you cannot delete yourself', await own.isDisabled());

  await finish(browser);
});
