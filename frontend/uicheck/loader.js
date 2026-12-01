// The Previsionz loading screen: shown on every full page load until the sign-in and the start page data are in, the full
// animation first, never again on in-app navigation, scaled to phones (also in landscape), and the start-up calls run at once.
const { chromium } = require('playwright');
const { base, check, finish, run, login, fits, sleep } = require('./lib');

const overlay = page => page.locator('.pzl-overlay');
const isShown = page =>
  overlay(page)
    .count()
    .then(count => count > 0);
const gone = page =>
  overlay(page)
    .waitFor({ state: 'detached', timeout: 30000 })
    .then(
      () => true,
      () => false,
    );

async function signedInPage(browser, { width, height, mobile = false, theme = 'light' }) {
  const context = await browser.newContext({
    viewport: { width, height },
    isMobile: mobile,
    hasTouch: mobile,
    colorScheme: theme,
    reducedMotion: 'no-preference',
  });
  const page = await context.newPage();
  await login(page);
  return { context, page };
}

run(async () => {
  const browser = await chromium.launch();
  const { context, page } = await signedInPage(browser, { width: 1280, height: 800 });

  const started = Date.now();
  await page.goto(`${base}/`, { waitUntil: 'commit' });
  await overlay(page).waitFor({ timeout: 5000 });
  check('the loading screen is there right after the page starts', true);
  await sleep(1400);
  check('it is still there after 1.4 s (the animation is not cut short)', await isShown(page));
  check(
    'it is announced as "Loading CertPrepper" and not as the app spinner',
    (await page.locator('.pzl-overlay[aria-label="Loading CertPrepper"]').count()) === 1,
  );
  const leftOnTime = await gone(page);
  const seconds = (Date.now() - started) / 1000;
  check(
    'it goes once everything is in, after the full animation',
    leftOnTime && seconds >= 1.9,
    `${seconds.toFixed(1)} s`,
  );
  check(
    'the start page is complete behind it: providers and the stats row are there',
    (await page.locator('.provider-card').count()) > 0 &&
      (await page.locator('.stats strong').first().innerText()) !== '…',
  );

  await page.getByRole('link', { name: /Import questions/ }).click();
  await page.waitForURL('**/import');
  await page.goBack();
  await page.waitForSelector('.provider-card');
  check('in-app navigation does not bring it back', !(await isShown(page)));

  await page.reload({ waitUntil: 'commit' });
  await overlay(page).waitFor({ timeout: 5000 });
  check('a reload shows it again', true);
  await gone(page);

  await page.goto(`${base}/import`, { waitUntil: 'commit' });
  await overlay(page).waitFor({ timeout: 5000 });
  await gone(page);
  check(
    'a page other than the start page is shown after the same animation',
    (await page.locator('.dropzone, h1').count()) > 0,
  );
  await context.close();

  // everything must be in before it goes, however long that takes: the providers arrive after 4 s
  const late = await signedInPage(browser, { width: 1280, height: 800 });
  await late.page.route('**/api/providers/', async route => {
    await sleep(4000);
    await route.continue();
  });
  await late.page.goto(`${base}/`, { waitUntil: 'commit' });
  await overlay(late.page).waitFor({ timeout: 10000 });
  await sleep(3200);
  check('the minimum of 2 s is over, but the providers are not in: the loading screen stays', await isShown(late.page));
  await gone(late.page);
  check('it goes once they are in, with the providers shown', (await late.page.locator('.provider-card').count()) > 0);
  await late.context.close();

  // the start-up calls run side by side
  const slow = await signedInPage(browser, { width: 1280, height: 800 });
  const times = {};
  await slow.page.route('**/api/**', async route => {
    await sleep(900);
    await route.continue();
  });
  slow.page.on('request', request => {
    const name = ['auth/config', 'auth/me', 'auth/badges', 'providers', 'exams'].find(part =>
      new URL(request.url()).pathname.includes(`/api/${part}`),
    );
    if (name && !(name in times) && !request.url().includes('/questions')) times[name] = Date.now();
  });
  await slow.page.evaluate(() => localStorage.removeItem('certprepper-auth-mode'));
  await slow.page.goto(`${base}/`, { waitUntil: 'commit' });
  await overlay(slow.page).waitFor({ timeout: 10000 });
  await gone(slow.page);
  const starts = Object.values(times);
  const spread = Math.max(...starts) - Math.min(...starts);
  check(
    'config, me, badges, providers and exams are all asked within half a second of each other',
    Object.keys(times).length >= 5 && spread < 500,
    `${Object.keys(times).join(', ')} spread ${spread} ms (each answer delayed 900 ms)`,
  );
  const remembered = await slow.page.evaluate(() => localStorage.getItem('certprepper-auth-mode'));
  check(
    'the sign-in method is remembered after the first visit',
    ['local', 'azure'].includes(remembered),
    String(remembered),
  );
  await slow.context.close();

  // phones: the logo scales, also in landscape; the bar stays in view
  const sizes = [
    [320, 568, false],
    [360, 640, false],
    [390, 844, false],
    [844, 390, true],
    [640, 360, true],
  ];
  for (const [width, height, landscape] of sizes) {
    for (const theme of ['light', 'dark']) {
      const phone = await signedInPage(browser, { width, height, mobile: true, theme });
      await phone.page.goto(`${base}/`, { waitUntil: 'commit' });
      await overlay(phone.page).waitFor({ timeout: 5000 });
      await sleep(1200);
      const box = await phone.page.locator('.pzl-logo').boundingBox();
      const bar = await phone.page.locator('.pzl-bar').boundingBox();
      const label = `${width}x${height}${landscape ? ' landscape' : ''} ${theme}`;
      check(
        `${label}: the logo fits inside the screen`,
        box && box.x >= 0 && box.y >= 0 && box.x + box.width <= width && box.y + box.height <= height,
        JSON.stringify(box),
      );
      check(
        `${label}: the logo is at least 150 px wide and the bar is in view`,
        box.width >= 150 && bar && bar.y + bar.height <= height,
      );
      check(
        `${label}: the page does not scroll sideways under it`,
        await fits(phone.page),
      );
      const colours = await phone.page.evaluate(() => [
        getComputedStyle(document.querySelector('.pzl-overlay')).backgroundColor,
        getComputedStyle(document.body).backgroundColor,
      ]);
      check(`${label}: the screen has the colour of the theme`, colours[0] === colours[1], colours.join(' vs '));
      if (theme === 'light' || landscape)
        await phone.page.screenshot({ path: `loader_${width}x${height}_${theme}.png` });
      await phone.context.close();
    }
  }

  // Static Web Apps (simulated: it answers /.auth/me itself) knows nobody is signed in: the sign-in comes first, no loading screen, no API calls
  const edgeOut = await browser.newContext({ viewport: { width: 1280, height: 800 }, reducedMotion: 'no-preference' });
  const edgeOutPage = await edgeOut.newPage();
  const apiCalls = [];
  await edgeOutPage.route('**/.auth/me', route => route.fulfill({ json: { clientPrincipal: null } }));
  edgeOutPage.on(
    'request',
    request => {
      const { pathname } = new URL(request.url());
      // The page itself pings /api/health/ to wake the API while the person signs in.
      if (pathname.startsWith('/api/') && pathname !== '/api/health/') apiCalls.push(request.url());
    },
  );
  let overlaySeen = false;
  await edgeOutPage.goto(`${base}/`, { waitUntil: 'commit' });
  const signInShownAt = Date.now();
  await edgeOutPage.getByRole('link', { name: 'Sign in with Entra ID' }).waitFor({ timeout: 5000 });
  for (let i = 0; i < 6; i += 1) {
    overlaySeen ||= await isShown(edgeOutPage);
    await sleep(250);
  }
  check(
    'Static Web Apps says signed out: the Entra sign-in is there within a second or two',
    Date.now() - signInShownAt < 6000,
  );
  check('...without any loading screen', !overlaySeen);
  check('...and without a call to the API but the wake-up ping', apiCalls.length === 0, apiCalls.join(', '));
  check(
    '...pointing at the Entra sign-in of Static Web Apps',
    (await edgeOutPage.getByRole('link', { name: 'Sign in with Entra ID' }).getAttribute('href')).startsWith(
      '/.auth/login/aad',
    ),
  );
  await edgeOut.close();

  // Static Web Apps says somebody is signed in: now the loading screen and the parallel calls start
  const edgeIn = await signedInPage(browser, { width: 1280, height: 800 });
  const inCalls = [];
  await edgeIn.page.route('**/.auth/me', route =>
    route.fulfill({ json: { clientPrincipal: { userDetails: 'x', claims: [] } } }),
  );
  edgeIn.page.on(
    'request',
    request => new URL(request.url()).pathname.startsWith('/api/') && inCalls.push(new URL(request.url()).pathname),
  );
  await edgeIn.page.goto(`${base}/`, { waitUntil: 'commit' });
  await overlay(edgeIn.page).waitFor({ timeout: 10000 });
  check('Static Web Apps says signed in: the loading screen shows', true);
  await gone(edgeIn.page);
  check(
    '...and the start-up calls were made',
    ['/api/auth/me/', '/api/providers/', '/api/exams/'].every(path => inCalls.includes(path)),
    inCalls.join(', '),
  );
  await edgeIn.context.close();

  // not on Static Web Apps (local development): the platform does not answer, so the animation runs and then the sign-in shows
  const out = await browser.newContext({ viewport: { width: 1280, height: 800 }, reducedMotion: 'no-preference' });
  const outPage = await out.newPage();
  await outPage.goto(`${base}/`, { waitUntil: 'commit' });
  await overlay(outPage).waitFor({ timeout: 5000 });
  await gone(outPage);
  check(
    'signed out: the sign-in form is there after the animation',
    await outPage.locator('input[type=password]').isVisible(),
  );
  await out.close();

  await finish(browser);
});
