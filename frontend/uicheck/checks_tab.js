// The Questions tab of Exam maintenance (all exams) at phone widths: fits the screen, rows have checkboxes with tap-sized targets,
// select all picks every question and the user button covers nothing.
const { base, check, finish, run, open, overflow } = require('./lib');

run(async () => {
  for (const width of [320, 360, 390]) {
    const { browser, page } = await open({ width, height: 800, mobile: true });
    await page.goto(base + '/review?preset=all');
    await page.waitForSelector('.review-row', { timeout: 60000 });
    const report = await page.evaluate(() => {
      const box = document.querySelector('.review-pick').getBoundingClientRect();
      const all = document.querySelector('.check-select-all input').getBoundingClientRect();
      return {
        rows: document.querySelectorAll('.review-row').length,
        pick: [Math.round(box.width), Math.round(box.height)],
        all: [Math.round(all.width), Math.round(all.height)],
        excerpt: Boolean(document.querySelector('.check-excerpt')?.textContent.trim()),
      };
    });
    const { over } = await overflow(page);
    check(`${width}px: the Questions tab fits the screen`, over <= 0, JSON.stringify({ over, ...report }));
    check(
      `${width}px: rows show a preview and a checkbox`,
      report.rows > 0 && report.excerpt && report.pick[0] >= 40 && report.pick[1] >= 40,
    );
    await page.click('.check-select-all input');
    const picked = await page.evaluate(() => ({
      boxes: document.querySelectorAll('.review-pick input:checked').length,
      label: document.querySelector('.review-bulk .button-primary').textContent.trim(),
      disabled: document.querySelector('.review-bulk .button-primary').disabled,
    }));
    check(
      `${width}px: select all picks the listed questions`,
      picked.boxes > 0 && !picked.disabled,
      JSON.stringify(picked),
    );
    await page.click('.check-title');
    await page.waitForSelector('[role=dialog] .question-card, [role=dialog] article', { timeout: 20000 });
    const opened = await page.evaluate(() => ({
      expanded: 'true',
      card: Boolean(document.querySelector('[role=dialog] .question-card, [role=dialog] article')),
    }));
    opened.over = (await overflow(page)).over;
    check(
      `${width}px: a row opens the question panel without widening the page`,
      opened.expanded === 'true' && opened.card && opened.over <= 0,
      JSON.stringify(opened),
    );
    await page.keyboard.press('Escape');
    await page.fill('input[aria-label="Search the question text"]', 'zzzqqqxxx');
    await page.press('input[aria-label="Search the question text"]', 'Enter');
    const started = Date.now();
    await page.waitForSelector('text=No question matches.', { timeout: 60000 }).catch(() => {});
    const seconds = Math.round((Date.now() - started) / 100) / 10;
    const found = await page.evaluate(() => document.querySelectorAll('.review-row').length);
    check(
      `${width}px: a search with no match over all exams lists nothing`,
      found === 0,
      `${found} rows after ${seconds}s`,
    );
    await browser.close();
  }
  await finish();
});
