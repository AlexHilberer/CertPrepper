// Shared pieces of the browser checks: result lines, login, API calls, the example import and the overflow measurement.
const { chromium } = require('playwright');
const fs = require('fs');

const base = 'http://localhost:5173';
const results = [];

const check = (name, ok, extra = '') => {
  results.push(ok);
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${extra ? '  ' + extra : ''}`);
};

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

const until = async (fn, tries = 40) => {
  for (let i = 0; i < tries; i += 1) {
    if (await fn().catch(() => false)) return true;
    await sleep(250);
  }
  return false;
};

async function finish(browser) {
  await browser?.close();
  const passed = results.every(Boolean);
  console.log(passed ? 'ALL PASSED' : 'SOME FAILED');
  process.exit(passed ? 0 : 1);
}

const run = main =>
  main().catch(error => {
    console.error('ERROR', error);
    process.exit(2);
  });

async function login(page) {
  await page.goto(base + '/login');
  await page.fill('input[autocomplete=username]', process.env.U);
  await page.fill('input[type=password]', process.env.P);
  await page.click('button[type=submit]');
  await page.waitForSelector('.user-button', { timeout: 20000 });
}

// `reducedMotion` defaults to 'reduce' so the loading screen is gone after about half a second; loader.js asks for the full animation.
async function open({ width, height, mobile = false, touch = mobile, theme, reducedMotion = 'reduce' } = {}) {
  const browser = await chromium.launch();
  const context = await browser.newContext({
    viewport: { width, height },
    isMobile: mobile,
    hasTouch: touch,
    colorScheme: theme,
    reducedMotion,
  });
  const page = await context.newPage();
  await login(page);
  return { browser, context, page };
}

const csrfOf = async context => (await context.cookies()).find(cookie => cookie.name === 'csrftoken')?.value ?? '';

function makeApi(context) {
  const csrf = () => csrfOf(context);
  const api = async (method, path, data, headers = {}) => {
    const response = await context.request.fetch(base + path, {
      method,
      headers: { 'X-CSRFToken': await csrf(), 'X-Requested-With': 'CertPrepper', 'Content-Type': 'application/json', ...headers },
      data: data ? JSON.stringify(data) : undefined,
    });
    return { status: response.status(), json: await response.json().catch(() => null) };
  };
  return { api, csrf };
}

// Without `start` the job is only uploaded.
async function importJob(api, context, start) {
  const upload = await context.request.fetch(base + '/api/imports/', {
    method: 'POST',
    headers: { 'X-CSRFToken': await csrfOf(context), 'X-Requested-With': 'CertPrepper' },
    multipart: {
      file: {
        name: 'example.zip',
        mimeType: 'application/zip',
        buffer: fs.readFileSync('/public/certprepper-questions-example.zip'),
      },
    },
  });
  const { id } = await upload.json();
  if (!start) return { id };
  const started = await api('POST', `/api/imports/${id}/start/`, start);
  if (started.status >= 400) console.log('START', started.status, JSON.stringify(started.json));
  let status = '';
  for (let attempt = 0; attempt < 60 && status !== 'review'; attempt += 1) {
    await sleep(1000);
    status = (await api('GET', `/api/imports/${id}/`)).json.status;
  }
  return { id, status };
}

async function overflow(page) {
  return page.evaluate(() => {
    const width = document.documentElement.clientWidth;
    const wide = [...document.querySelectorAll('body *')]
      .filter(el => {
        const box = el.getBoundingClientRect();
        return box.width > 0 && (box.right > width + 1 || box.left < -1);
      })
      .slice(0, 6)
      .map(el => {
        const box = el.getBoundingClientRect();
        return `${el.tagName.toLowerCase()}.${String(el.className).split(' ')[0]} ${Math.round(box.left)}..${Math.round(box.right)}`;
      });
    return { over: document.documentElement.scrollWidth - width, width, wide };
  });
}

const fits = async page => (await overflow(page)).over <= 0;

/** Chooses an exam in the page's search select (the "Exam" picker of Exam maintenance) by a word of its label. */
async function pickExam(page, text) {
  await page.locator('button[aria-label^="Exam:"]').first().click();
  const search = page.getByLabel('Search Exam');
  if (await search.count()) await search.fill(text);
  await page.locator('.search-select-panel .search-select-row', { hasText: text }).first().click();
}

module.exports = { base, check, finish, run, login, open, makeApi, importJob, overflow, fits, until, sleep, pickExam };
