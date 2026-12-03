// Admin > Backups at 320 and 1280 px with mocked endpoints: list, Newest mark, Archive tier, start, status, delete, 409. Run: see frontend/uicheck/README.md.
const { base, check, finish, run, open, fits } = require('./lib');

const json = (route, status, body) =>
  route.fulfill({ status, contentType: 'application/json', body: body === undefined ? '' : JSON.stringify(body) });

const backup = (stamp, createdAt, tier, size) => ({
  stamp,
  created_at: createdAt,
  size,
  rows: 41230,
  tables: 12,
  images: 1830,
  bytes: size * 3,
  includes_exports: false,
  tier,
});

run(async () => {
  for (const width of [320, 1280]) {
    const { browser, page } = await open({ width, height: 800, touch: width < 400 });
    let backups = [
      backup('20261117T131800Z', '2026-11-17T13:18:00+00:00', 'Hot', 84_500_000),
      backup('20261110T030000Z', '2026-11-10T03:00:00+00:00', 'Archive', 1_300_000_000),
    ];
    let request = null;
    let post = 0;
    let postStatus = 202;
    const deleted = [];
    let keepOnServer = false;
    await page.route('**/api/admin/backups/**', route => {
      const req = route.request();
      const url = new URL(req.url());
      if (req.method() === 'DELETE') {
        deleted.push(url.pathname);
        if (!keepOnServer) backups = backups.filter(item => !url.pathname.includes(item.stamp));
        return json(route, 204);
      }
      if (req.method() === 'POST') {
        post += 1;
        if (postStatus === 409) return json(route, 409, { detail: 'A backup is already running.' });
        request = { id: 'r1', status: 'queued', requested_by: 'me', stamp: null, error: null, archive_missing: false };
        return json(route, 202, { request });
      }
      return json(route, 200, {
        backups,
        request,
        schedule: 'Saturdays at 03:00 UTC',
        target: 'this storage account',
      });
    });

    await page.goto(`${base}/admin?tab=backups`);
    const rows = page.locator('.data-table tbody tr');
    await rows.first().waitFor();
    check(`${width}px: two backups are listed`, (await rows.count()) === 2);
    check(`${width}px: the newest row is marked`, (await rows.first().getByText('Newest').count()) === 1);
    check(`${width}px: sizes are shown`, (await rows.first().innerText()).includes('84.5 MB'));
    check(
      `${width}px: the Archive row has no download link and a tier explanation`,
      (await rows.nth(1).locator('a[download]').count()) === 0 &&
        ((await rows.nth(1).locator('.chip').getAttribute('title')) ?? '').includes('rehydrated'),
    );
    check(
      `${width}px: the newest row links the download`,
      (await rows.first().locator('a[download]').getAttribute('href')) ===
        '/api/admin/backups/20261117T131800Z/download/',
    );
    check(`${width}px: nothing overflows`, await fits(page));
    await page.screenshot({ path: `backups-list-${width}.png` });

    const backUp = page.getByRole('button', { name: 'Back up now' });
    if (width < 400) {
      const heights = await page
        .locator('.data-table .card-action, .catalog-head .button-primary')
        .evaluateAll(items => items.map(item => item.getBoundingClientRect().height));
      check(
        `${width}px: buttons are at least 40px tall`,
        heights.every(height => height >= 39.5),
        heights.join(','),
      );
    }

    postStatus = 409;
    await backUp.click();
    await page.getByRole('dialog').getByRole('button', { name: 'Back up now' }).click();
    await page.getByText('A backup is already running.').waitFor();
    check(`${width}px: a 409 shows the server message`, post === 1);
    await page
      .getByRole('dialog')
      .getByRole('button', { name: /Cancel/ })
      .click();

    postStatus = 202;
    await backUp.click();
    await page.getByRole('dialog').getByRole('button', { name: 'Back up now' }).click();
    await page.getByText('Waiting for the backup job to start…').waitFor();
    check(`${width}px: POST sent and the status shows queued`, post === 2 && (await backUp.isDisabled()));
    await page.screenshot({ path: `backups-queued-${width}.png` });
    backups = [backup('20261117T140000Z', '2026-11-17T14:00:00+00:00', 'Hot', 85_000_000), ...backups];
    request = { id: 'r1', status: 'done', stamp: '20261117T140000Z', archive_missing: false };
    await page.getByText('Backup 2026-11-17 14:00 UTC finished').waitFor({ timeout: 15000 });
    check(`${width}px: the status turns to done and the list refreshes`, (await rows.count()) === 3);
    check(`${width}px: Back up now is enabled again`, await backUp.isEnabled());

    await rows.nth(1).getByRole('button', { name: 'Delete' }).click();
    const dialog = page.getByRole('dialog');
    check(
      `${width}px: the delete dialog names the archive`,
      (await dialog.innerText()).includes('Delete backup 2026-11-17 13:18?'),
    );
    keepOnServer = true;
    await dialog.getByRole('button', { name: 'Delete' }).click();
    await dialog.waitFor({ state: 'detached' });
    await page.waitForFunction(() => document.querySelectorAll('.data-table tbody tr').length === 2);
    check(
      `${width}px: DELETE sent and the row is gone`,
      deleted.length === 1 && deleted[0].includes('20261117T131800Z'),
    );
    check(`${width}px: the row stays gone although the list still returns it`, (await rows.count()) === 2);
    check(`${width}px: still nothing overflows`, await fits(page));
    await browser.close();
  }
  await finish();
});
