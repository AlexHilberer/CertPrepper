// Saves the docs screenshots (docs/images) from a synthetic demo exam it imports; copy the PNGs from SHOTS_OUT to docs/images; needs AUTH_MODE=local.
const fs = require('fs');
const { base, check, finish, run, login, open, makeApi, importJob, until } = require('./lib');

const SIZE = { width: 1280, height: 800 };
const DEMO = { provider_name: 'Northwind Learning', code: 'DEMO-101', title: 'Data Platform Practice Exam' };
const slugs = { provider: 'northwind-learning', exam: 'demo-101' };
const out = name => `${process.env.SHOT_DIR}/${name}.png`;

async function ensureDemo(api, context) {
  const verifyAll = async () => {
    const listed = (await api('GET', `/api/exams/${slugs.exam}/questions/?page_size=50`)).json.results;
    for (const question of listed) {
      const response = await api('POST', `/api/questions/${question.id}/verify/`, undefined, {
        'If-Match': question.version,
      });
      if (response.status >= 400) console.log('VERIFY', response.status);
    }
  };
  if ((await api('GET', `/api/exams/${slugs.exam}/`)).status === 200) return verifyAll();
  const job = await importJob(api, context, { new_exam: { ...DEMO, areas: undefined } });
  check('the demo import reached review', job.status === 'review', job.status);
  await api('POST', `/api/imports/${job.id}/bulk/`, { action: 'accept_clean' });
  const settled = async () => {
    const { counts, stage } = (await api('GET', `/api/imports/${job.id}/`)).json;
    return counts.accepted === 15 && !stage;
  };
  await until(settled, 1200);
  const commit = await api('POST', `/api/imports/${job.id}/commit/`);
  check('the demo import was committed', commit.status === 202, String(commit.status));
  const count = async () => (await api('GET', `/api/exams/${slugs.exam}/questions/?page_size=1`)).json?.count;
  await until(async () => (await count()) === 14, 1200);
  check('the demo exam holds 14 questions', (await count()) === 14);
  await verifyAll();
}

// The dev bank holds real exams, so the lists the shots show are cut down to the demo exam.
async function onlyDemo(page) {
  await page.route(/\/api\/(providers|exams|imports)\/(\?.*)?$/, async route => {
    const response = await route.fetch();
    const data = await response.json();
    if (route.request().url().includes('/imports/'))
      return route.fulfill({ response, json: data.filter(job => job.filename === 'example.zip').slice(0, 1) });
    const keep = item => [item.slug, item.provider?.slug].some(slug => Object.values(slugs).includes(slug));
    await route.fulfill({ response, json: Array.isArray(data) ? data.filter(keep) : data });
  });
}

async function shot(page, path, name, ready, hideUser = true) {
  await page.goto(base + path);
  await ready(page);
  await page.addStyleTag({ content: '*{animation:none!important;transition:none!important}time{visibility:hidden}.action-badge{display:none}' + (hideUser ? '.user-button{display:none}' : '') });
  await page.waitForTimeout(600);
  await page.mouse.move(1, 300);
  await page.evaluate(() => document.activeElement?.blur());
  await page.screenshot({ path: out(name) });
}

async function run1(browser, { theme, width, height, mobile }) {
  const context = await browser.newContext({
    viewport: { width, height },
    isMobile: mobile,
    hasTouch: mobile,
    colorScheme: theme,
    reducedMotion: 'reduce',
  });
  const page = await context.newPage();
  await login(page);
  await onlyDemo(page);
  return { context, page };
}

run(async () => {
  const first = await open({ ...SIZE, theme: 'dark' });
  const { browser, context, page } = first;
  const { api } = makeApi(context);
  await ensureDemo(api, context);
  await onlyDemo(page);
  const exam = `/${slugs.provider}/${slugs.exam}`;
  const home = p => p.getByText('Northwind Learning').first().waitFor();

  await shot(page, '/', 'home', home, false);
  await shot(page, '/import', 'import', p => p.waitForSelector('.dropzone'));
  await shot(page, '/admin?tab=catalog', 'admin', async p => {
    await p.getByText('Northwind Learning').first().click();
    await p.getByText('DEMO-101').first().waitFor();
  });
  await shot(page, `/review?exam=${slugs.exam}&preset=all`, 'review', async p => {
    await p.getByRole('button', { name: /^Filters/ }).click();
    await p.getByText(/Fabric workspace/).first().waitFor({ timeout: 60000 });
    await p.evaluate(() => window.scrollTo(0, 0));
  });
  await shot(page, `${exam}/questions?page_size=5`, 'practice', async p => {
    const card = p.locator('article.question-card').first();
    await card.locator('input[type=radio]').nth(1).check();
    await card.evaluate(el => window.scrollBy(0, el.getBoundingClientRect().top - 205));
  });
  await shot(page, `${exam}/exam`, 'exam-mode', async p => {
    await p.getByLabel(/Questions \(1 to/).fill('10');
    await p.getByLabel('Time in minutes').fill('15');
    await p.getByRole('button', { name: 'Start exam' }).click();
    await p.locator('[role=timer]').waitFor();
    await p.locator('input[type=radio]').nth(1).check();
  });

  // Some results first, so the study screens have something to show.
  const results = (mode, items) => api('POST', `/api/exams/${slugs.exam}/study/results/`, { mode, results: items });
  const answer = (number, correct) => ({ number, correct, total: 1 });
  for (const item of [answer(1, 1), answer(2, 1), answer(3, 0), answer(4, 1), answer(5, 0)]) {
    await api('PUT', `/api/exams/${slugs.exam}/progress/`, item);
  }
  await results('cards', [answer(1, 1), answer(1, 1), answer(2, 1), answer(3, 0), answer(6, 1), answer(7, 0)]);
  await api('PUT', `/api/exams/${slugs.exam}/study/tags/`, { number: 3, tags: ['networking'], marked: true });
  await shot(page, exam, 'study', p => p.locator('.study-panel .study-tile').first().waitFor());
  await shot(page, `${exam}/cards`, 'cards', async p => {
    await p.getByRole('button', { name: 'Start', exact: true }).click();
    await p.locator('article.question-card').waitFor();
  });
  await shot(page, `${exam}/statistics`, 'statistics', p => p.getByText('Questions, weakest first').waitFor());
  await shot(page, '/settings', 'settings', p => p.getByText('Study modes').waitFor());

  const phone = await run1(browser, { theme: 'dark', width: 360, height: 740, mobile: true });
  await shot(phone.page, '/', 'mobile-home', home, false);

  const sizes = fs.readdirSync(process.env.SHOT_DIR).filter(f => f.endsWith('.png'));
  for (const f of sizes) console.log(f, Math.round(fs.statSync(`${process.env.SHOT_DIR}/${f}`).size / 1024) + ' KB');
  await finish(browser);
});
