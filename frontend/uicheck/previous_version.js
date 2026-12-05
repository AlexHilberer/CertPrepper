// A question the verifier changed: the note in the Questions tab, the side-by-side dialog fits the screen, restoring works.
// Seed first: manage.py shell -c "from exams.questions import verification; ..." (see the README).
const { base, check, finish, run, open, overflow } = require('./lib');
const width = Number(process.env.WIDTH || 390);

run(async () => {
  const { browser, page } = await open({ width, height: 800, mobile: true });
  await page.goto(base + '/review?exam=az-900');
  await page.waitForSelector('.review-row .check-title', { timeout: 20000 });
  check(
    `${width}px: the row says the verifier changed it`,
    (await page.locator('.review-row .chip:has-text("Changed by the verifier")').count()) > 0,
  );
  await page.click('.review-row:has(.chip:has-text("Changed by the verifier")) .check-title');
  await page.waitForSelector('.previous-version', { timeout: 20000 });
  check(`${width}px: the note shows on a question the verifier changed`, true);
  await page.click('.previous-version button');
  await page.waitForSelector('.compare-dialog-grid section');
  const dialog = await page.evaluate(() => {
    const w = document.documentElement.clientWidth;
    const topDialog = [...document.querySelectorAll('.dialog')].at(-1);
    const box = topDialog.getBoundingClientRect();
    return {
      sections: document.querySelectorAll('.compare-dialog-grid section').length,
      dialogRight: Math.round(box.right),
      width: w,
      hint: topDialog.querySelector('.hint').textContent,
    };
  });
  dialog.over = (await overflow(page)).over;
  check(
    `${width}px: two versions side by side, inside the screen`,
    dialog.sections === 2 && dialog.over <= 0 && dialog.dialogRight <= dialog.width + 1,
    JSON.stringify(dialog),
  );
  await page.click('text=Restore the earlier version');
  await page.waitForSelector('.previous-version', { state: 'detached', timeout: 15000 });
  check(`${width}px: restoring puts the earlier version back and the note goes`, true);
  await finish(browser);
});
