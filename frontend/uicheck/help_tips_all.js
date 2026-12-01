// Every "?" tip on every screen with a phone viewport: a tap opens the popover fully on screen and on top, changes nothing else, and an outside tap closes it.
const { base, check, finish, run, open } = require('./lib');

const WIDTH = Number(process.env.WIDTH || 360);
const PAGES = [
  '/',
  '/microsoft/az-900',
  '/microsoft/az-900/questions?size=10',
  '/microsoft/az-900/exam',
  '/microsoft/az-900/new',
  '/settings',
  '/review',
  '/review?preset=problems',
  '/flags',
  '/import',
  '/admin?tab=users',
  '/admin?tab=catalog',
  '/admin?tab=activity',
  '/admin?tab=pdfs',
  '/admin?tab=deleted',
  '/admin?tab=backups',
];

const OPEN_FIRST = {
  '/microsoft/az-900/questions?size=10': page => page.getByRole('button', { name: /Practice settings/ }).click(),
  '/review': page => page.getByRole('button', { name: /^Filters/ }).click(),
  '/review?preset=problems': page => page.getByRole('button', { name: /^Filters/ }).click(),
};

const state = page =>
  page.evaluate(() => ({
    url: location.href,
    checks: [...document.querySelectorAll('input[type=checkbox],input[type=radio]')].map(input => input.checked),
    dialogs: document.querySelectorAll('[role=dialog]').length,
  }));

run(async () => {
  const { browser, page } = await open({ width: WIDTH, height: 700, mobile: true });
  let tested = 0;
  for (const path of PAGES) {
    await page.goto(base + path);
    await page.waitForTimeout(4000);
    await OPEN_FIRST[path]?.(page).catch(() => {});
    await page.waitForTimeout(300);
    const offsets = await page.evaluate(() =>
      [...document.querySelectorAll('h1, h2')]
        .filter(heading => heading.querySelector('.help-tip-button'))
        .map(heading => {
          const range = document.createRange();
          range.selectNodeContents(
            [...heading.childNodes].find(node => node.nodeType === 3 && node.textContent.trim()),
          );
          const text = range.getBoundingClientRect();
          const tip = heading.querySelector('.help-tip-button').getBoundingClientRect();
          return {
            title: heading.innerText.trim().slice(0, 24),
            diff: tip.top + tip.height / 2 - (text.top + text.height / 2),
          };
        }),
    );
    for (const { title, diff } of offsets)
      check(`${path} "${title}": the ? is level with the heading`, Math.abs(diff) <= 2.5, `${diff.toFixed(1)}px off`);
    const total = await page.locator('.help-tip-button').count();
    for (let i = 0; i < total; i += 1) {
      const button = page.locator('.help-tip-button').nth(i);
      if (!(await button.isVisible().catch(() => false))) continue;
      await button.evaluate(node => node.scrollIntoView({ block: 'center' }));
      await page.waitForTimeout(150);
      const before = await state(page);
      const spot = await button.boundingBox();
      const reach = await button.evaluate(
        (node, [dx, dy]) => {
          const rect = node.getBoundingClientRect();
          return document.elementFromPoint(rect.left + rect.width / 2 + dx, rect.top + rect.height / 2 + dy) === node;
        },
        [12, 12],
      );
      await page.touchscreen.tap(spot.x + spot.width / 2, spot.y + spot.height / 2);
      await page.waitForTimeout(150);
      const popover = button.locator('xpath=following-sibling::*[@role="tooltip"]');
      const name = `${path} tip ${i + 1}`;
      const box = await popover.boundingBox().catch(() => null);
      tested += 1;
      check(`${name}: small "?" with a 40px tap area`, spot.width <= 22 && reach, `${Math.round(spot.width)}px wide`);
      if (!box) {
        check(`${name}: opens`, false);
        continue;
      }
      const view = await page.evaluate(() => ({ w: document.documentElement.clientWidth, h: innerHeight }));
      const hit = await popover.evaluate(node => {
        const rect = node.getBoundingClientRect();
        const points = [
          [rect.left + 4, rect.top + 4],
          [rect.right - 4, rect.top + 4],
          [rect.left + 4, Math.min(rect.bottom, innerHeight) - 4],
          [rect.right - 4, Math.min(rect.bottom, innerHeight) - 4],
        ];
        return points.every(([x, y]) => {
          const top = document.elementFromPoint(x, y);
          return top && (node === top || node.contains(top));
        });
      });
      const after = await state(page);
      const side =
        before.url !== after.url ||
        before.dialogs !== after.dialogs ||
        JSON.stringify(before.checks) !== JSON.stringify(after.checks.slice(0, before.checks.length));
      const problems = [];
      if (box.x < 0 || box.x + box.width > view.w)
        problems.push(`sideways ${Math.round(box.x)}..${Math.round(box.x + box.width)} of ${view.w}`);
      if (box.y < 0 || box.y + box.height > view.h)
        problems.push(`vertical ${Math.round(box.y)}..${Math.round(box.y + box.height)} of ${view.h}`);
      if (!hit) problems.push('covered or clipped');
      if (side)
        problems.push(
          `tap changed something else: ${JSON.stringify(before)} -> ${JSON.stringify(after)}`.slice(0, 400),
        );
      check(`${name}: opens in view, on top, no side effect`, problems.length === 0, problems.join('; '));
      if (problems.length) await page.screenshot({ path: `help_tip_${path.replace(/\W+/g, '_')}_${i + 1}.png` });
      if (i === 0) await page.screenshot({ path: `tip_${path.replace(/\W+/g, '_')}.png` });
      await page.mouse.click(2, 2);
      await page.waitForTimeout(100);
      check(`${name}: an outside tap closes`, !(await popover.isVisible()));
      await page.touchscreen.tap(spot.x + spot.width / 2, spot.y + spot.height / 2);
      await page.keyboard.press('Escape');
      check(`${name}: Escape closes`, !(await popover.isVisible()));
    }
  }
  check('some tips were tested', tested >= 20, `${tested} tips`);
  await finish(browser);
});
