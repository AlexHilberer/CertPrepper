// Admin > Users with a maintainer who has many exams with long titles, at phone widths: the page fits and the exam list
// opens inside the screen. Seed first: a user `uicheck-many` with role maintainer and several long-titled maintained_exams.
const { base, check, finish, run, open, overflow } = require('./lib');

run(async () => {
  for (const w of [320, 360, 390]) {
    const { browser, page } = await open({ width: w, height: 844, mobile: true });
    await page.goto(base + '/admin?tab=users');
    await page.waitForTimeout(2500);
    const r = { ...(await overflow(page)), rows: await page.locator('.exam-picker').count() };
    check(`${w}px: the users table fits the screen`, r.over <= 0 && r.rows > 0, JSON.stringify(r));
    const btn = page.locator('.exam-picker .filter-button').last();
    if (await btn.count()) {
      await btn.click();
      await page.waitForTimeout(400);
      const o = await page.evaluate(() => {
        const p = document.querySelector('.exam-picker-panel');
        const b = p ? p.getBoundingClientRect() : null;
        return {
          panel: b && [Math.round(b.left), Math.round(b.right), Math.round(b.top), Math.round(b.bottom)],
          W: document.documentElement.clientWidth,
        };
      });
      o.over = (await overflow(page)).over;
      check(
        `${w}px: the exam list opens inside the screen`,
        o.over <= 0 && o.panel[0] >= 0 && o.panel[1] <= o.W && o.panel[3] <= 844,
        JSON.stringify(o),
      );
    }
    await browser.close();
  }
  await finish();
});
