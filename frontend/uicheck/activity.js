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
      const before = await page.locator('.activity-list li').allInnerTexts();
      await page.getByLabel('PDF builds').check();
      await page.waitForTimeout(1500);
      const after = await page.locator('.activity-list li').allInnerTexts();
      check(
        'toggling PDF builds changes the list',
        before.join('|') !== after.join('|'),
        `${before.length} -> ${after.length}`,
      );
      await page.getByLabel('PDF builds').uncheck();
      await page.waitForTimeout(1500);
    }
    await page.screenshot({ path: `${process.env.SHOT_DIR || '.'}/activity-${width}.png`, fullPage: true });
    await browser.close();
  }
  await finish();
});
