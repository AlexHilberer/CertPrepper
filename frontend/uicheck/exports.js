// Browser check of the PDF export UIs: the exam's Export PDF dialog and the Admin PDFs tab fit at 320 and 1280 px. Run: see frontend/uicheck/README.md.
const { base, check, finish, run, open, fits } = require('./lib');

run(async () => {
  for (const width of [320, 1280]) {
    const { browser, page } = await open({ width, height: 800, touch: width < 400 });

    await page.goto(`${base}/microsoft/az-900`);
    await page.getByRole('button', { name: 'Export PDF' }).click();
    const dialog = page.locator('.dialog');
    await dialog.waitFor();
    await dialog
      .locator('.export-count', { hasText: /Up to date|Outdated|Building|Not built|not been built|Failed/ })
      .waitFor();
    const box = await dialog.boundingBox();
    check(
      `${width}px: the export dialog fits the screen`,
      box.x >= 0 && box.x + box.width <= width && (await fits(page)),
    );
    check(
      `${width}px: the dialog shows a download action`,
      (await dialog.locator('.dialog-footer .button-primary').count()) > 0,
    );
    await page.screenshot({ path: `exports-dialog-${width}.png` });
    await page.keyboard.press('Escape');

    await page.goto(`${base}/admin?tab=pdfs`);
    const first = page.locator('details.catalog-provider').first();
    await first.waitFor();
    await first.locator('summary').click();
    await first.locator('tbody tr').first().waitFor();
    const rows = await first.locator('tbody tr').count();
    check(`${width}px: the admin PDFs tab fits and lists variant rows`, rows > 0 && (await fits(page)), `${rows} rows`);
    if (width < 400) {
      const small = await first
        .getByRole('button', { name: /Rebuild|Build/ })
        .evaluateAll(
          buttons => buttons.filter(button => button.offsetParent && button.getBoundingClientRect().height < 40).length,
        );
      check('320px touch: the admin build buttons are at least 40px tall', small === 0, `${small} too small`);
    }
    await page.screenshot({ path: `exports-admin-${width}.png` });
    await browser.close();
  }
  await finish();
});
