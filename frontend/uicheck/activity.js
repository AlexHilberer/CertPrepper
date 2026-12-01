// Admin > Activity at phone widths: no sideways overflow, filter controls are tall enough, toggling a kind changes the list.
const { base, check, finish, run, open, overflow } = require('./lib');

run(async () => {
  for (const width of [320, 360, 390]) {
    const { browser, page } = await open({ width, height: 844, mobile: true });
    await page.goto(base + '/admin?tab=activity');
    await page.locator('.activity-list li').first().waitFor();
    const { over } = await overflow(page);
    check(`${width}px: no sideways overflow`, over <= 0, `${over}px`);
    const heights = await page
      .locator('.activity-chip, .activity-filter-actions .button')
      .evaluateAll(items => items.map(item => item.getBoundingClientRect().height));
    check(
      `${width}px: every filter control is at least 40px tall`,
      heights.length >= 7 && Math.min(...heights) >= 40,
      `min ${Math.min(...heights)}`,
    );
    if (width === 390) {
      // The local data may hold no PDF builds, so any of the kinds that does have entries may be the one that changes the list.
      const list = () => page.locator('.activity-list li').allInnerTexts();
      const kinds = page.locator('.activity-chip input[type=checkbox]');
      const total = await kinds.count();
      let changed = false;
      for (let index = 0; index < total && !changed; index += 1) {
        const before = await list();
        await kinds.nth(index).click();
        await page.waitForTimeout(1500);
        changed = before.join('|') !== (await list()).join('|');
        await kinds.nth(index).click();
        await page.waitForTimeout(1500);
      }
      check('toggling a kind of activity changes the list', changed, `${total} kinds tried`);
    }
    await page.screenshot({ path: `${process.env.SHOT_DIR || '.'}/activity-${width}.png`, fullPage: true });
    await browser.close();
  }
  await finish();
});
