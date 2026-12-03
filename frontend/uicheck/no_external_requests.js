// Browser check: no screen asks any host but the site itself (no font provider, no CDN), and the fonts load from the site.
const { base, check, finish, run, open } = require('./lib');

run(async () => {
  const { browser, page } = await open({ width: 1280, height: 900 });
  const hosts = new Set();
  const fonts = [];
  page.on('request', request => {
    const url = new URL(request.url());
    if (!['data:', 'blob:'].includes(url.protocol)) hosts.add(url.host);
    if (/\.woff2?$/.test(url.pathname)) fonts.push(url.host);
  });
  for (const path of ['/', '/microsoft', '/microsoft/az-900', '/microsoft/az-900/questions?size=5', '/settings']) {
    await page.goto(base + path);
    await page.waitForLoadState('networkidle');
  }
  const own = new URL(base).host;
  check(
    'only the site is asked',
    [...hosts].every(host => host === own),
    [...hosts].join(', '),
  );
  check('fonts load from the site', fonts.length > 0 && fonts.every(host => host === own), `${fonts.length} files`);
  await finish(browser);
});
