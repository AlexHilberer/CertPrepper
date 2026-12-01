// The question editor's sticky footer at phone widths: the user button must not cover Cancel, Save or Save & verify.
const { base, check, finish, run, open } = require('./lib');

const covered = () => {
  const button = document.querySelector('.user-button').getBoundingClientRect();
  return [...document.querySelectorAll('.editor-footer button, .editor-footer a')]
    .filter(el => {
      const box = el.getBoundingClientRect();
      const x =
        Math.max(box.left, button.left) + (Math.min(box.right, button.right) - Math.max(box.left, button.left)) / 2;
      const y =
        Math.max(box.top, button.top) + (Math.min(box.bottom, button.bottom) - Math.max(box.top, button.top)) / 2;
      const overlaps =
        Math.min(box.right, button.right) > Math.max(box.left, button.left) &&
        Math.min(box.bottom, button.bottom) > Math.max(box.top, button.top);
      const top = document.elementFromPoint(x, y);
      return box.width > 0 && overlaps && top && top.closest('.user-menu');
    })
    .map(el => (el.textContent || '').trim());
};

const layout = () => {
  const footer = document.querySelector('.editor-footer');
  const box = footer.getBoundingClientRect();
  // The chips row scrolls sideways on purpose, so only the buttons outside it must fit.
  const parts = [...footer.querySelectorAll('button, a')]
    .filter(el => !el.closest('.editor-footer-chips'))
    .map(el => el.getBoundingClientRect())
    .filter(b => b.width > 0);
  const overlapping = parts.some((a, i) =>
    parts.some(
      (b, j) => i < j && a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1,
    ),
  );
  const summary = document.querySelector('.error-summary');
  return {
    height: Math.round(box.height),
    overlapping,
    outside:
      innerWidth > document.documentElement.clientWidth || parts.some(b => b.right > innerWidth + 1 || b.left < -1),
    hasSummary: !!summary,
    summaryInside: !!summary && footer.contains(summary),
    small: parts.filter(b => b.height < 39).length,
  };
};

run(async () => {
  for (const width of [320, 360, 390, 412]) {
    const { browser, page } = await open({ width, height: 800, mobile: true });
    await page.goto(base + '/microsoft/az-900/questions?size=10');
    await page.waitForSelector('article.question-card');
    const href = await page.evaluate(() => document.querySelector('a[href$="/edit"]').href);
    for (const [name, url] of [
      ['edit', href],
      ['review edit', href + '?review=1'],
      ['new', base + '/microsoft/az-900/new'],
    ]) {
      await page.goto(url);
      await page.waitForSelector('#editor-stem');
      await page.waitForTimeout(500);
      for (const height of [800, 420]) {
        await page.setViewportSize({ width, height });
        await page.waitForTimeout(200);
        const hidden = await page.evaluate(covered);
        check(
          `${width}x${height}: the user button leaves the ${name} footer free`,
          hidden.length === 0,
          JSON.stringify(hidden),
        );
      }
    }
    await page.goto(href + '?review=1');
    await page.waitForSelector('#editor-stem');
    await page.fill('#editor-stem', '');
    await page.click('.editor-footer button[type=submit]');
    await page.waitForSelector('.error-summary');
    for (const [w, h] of [
      [320, 568],
      [320, 420],
      [360, 800],
      [390, 800],
    ]) {
      if (w !== width) continue;
      await page.setViewportSize({ width: w, height: h });
      await page.waitForTimeout(300);
      const l = await page.evaluate(layout);
      const info = JSON.stringify(l);
      check(`${w}x${h}: review footer is at most 120px tall`, l.height <= 120, info);
      check(`${w}x${h}: footer buttons do not overlap or leave the screen`, !l.overlapping && !l.outside, info);
      check(`${w}x${h}: the problem count sits above the bar, not inside it`, l.hasSummary && !l.summaryInside, info);
      check(`${w}x${h}: footer buttons are tap sized`, l.small === 0, info);
      if (process.env.SHOT_DIR) await page.screenshot({ path: `${process.env.SHOT_DIR}/footer_${w}x${h}.png` });
    }
    await browser.close();
  }
  await finish();
});
