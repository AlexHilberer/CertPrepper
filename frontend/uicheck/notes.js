// Browser check of private notes: the button shows only after an answer is revealed, the note is written in Markdown, saved by itself and read rendered; the sheet fits a phone.
const { base, check, finish, run, open, makeApi, fits } = require('./lib');

async function openCard(page, slug) {
  await page.goto(`${base}/microsoft/${slug}/questions?size=5`);
  await page.waitForSelector('article.question-card');
  return page.locator('article.question-card').first();
}

run(async () => {
  const slug = 'az-900';
  for (const size of [
    { width: 390, height: 800 },
    { width: 1280, height: 900 },
  ]) {
    const { browser, context, page } = await open(size);
    const { api } = makeApi(context);
    const card = await openCard(page, slug);
    const first = Number((await card.getAttribute('id')).replace('question-', ''));
    await api('PUT', `/api/exams/${slug}/study/notes/${first}/`, { text: '' });
    const label = `${size.width}px`;
    check(`${label}: no Notes button before the answer is shown`, (await card.locator('.note-button').count()) === 0);
    await card.getByRole('button', { name: 'Show solution' }).click();
    await card.locator('.note-button').click();
    const dialog = page.getByRole('dialog');
    await dialog.getByLabel('Note').fill('**remember** this');
    await dialog.getByText(/^Saved/).waitFor({ timeout: 15000 });
    check(
      `${label}: the note is saved by itself`,
      (await api('GET', `/api/exams/${slug}/study/notes/${first}/`)).json.text === '**remember** this',
    );
    await dialog.getByRole('button', { name: 'Preview', exact: true }).click();
    check(
      `${label}: the preview renders the Markdown`,
      (await dialog.locator('.markdown-preview strong').textContent()) === 'remember',
    );
    await dialog.getByRole('button', { name: 'Write', exact: true }).click();
    const box = await dialog.boundingBox();
    check(`${label}: the dialog fits the screen`, box.x >= 0 && box.x + box.width <= size.width && (await fits(page)));
    if (size.width < 640) check(`${label}: it is a bottom sheet`, Math.abs(box.y + box.height - size.height) < 2);
    await dialog.getByRole('button', { name: 'Done' }).click();
    check(`${label}: view mode renders the Markdown`, (await dialog.locator('strong').textContent()) === 'remember');
    await dialog.getByRole('button', { name: 'Close', exact: true }).last().click();
    check(`${label}: the button shows there is a note`, (await card.locator('.note-button.has-note').count()) === 1);
    await api('PUT', `/api/exams/${slug}/study/notes/${first}/`, { text: '' });
    if (size.width > 640) await finish(browser);
    else await browser.close();
  }
});
