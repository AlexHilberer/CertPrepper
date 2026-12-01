// Browser check of the formatting buttons above question text fields (needs AUTH_MODE=local and TEST_USER_*).
const { base, check, finish, run, open, fits } = require('./lib');

async function scenario(width) {
  const { browser, page } = await open({ width, height: 900 });
  await page.goto(base + '/microsoft/az-900/new');
  await page.waitForSelector('#editor-stem');
  const stem = page.locator('#editor-stem');

  await stem.fill('make this bold');
  await stem.evaluate(element => element.setSelectionRange(5, 9));
  await page.locator('.editor-main').getByRole('button', { name: 'Bold' }).first().click();
  check(
    `${width}px: Bold wraps the selected word`,
    (await stem.inputValue()) === 'make **this** bold',
    await stem.inputValue(),
  );
  check(
    `${width}px: the word stays selected afterwards`,
    (await stem.evaluate(element => element.value.slice(element.selectionStart, element.selectionEnd))) === 'this',
  );

  await stem.fill('one\ntwo');
  await stem.evaluate(element => element.setSelectionRange(0, 7));
  await page.locator('.editor-main').getByRole('button', { name: 'Bulleted list' }).first().click();
  check(`${width}px: Bulleted list prefixes each line`, (await stem.inputValue()) === '- one\n- two');
  await page.locator('.editor-main').getByRole('button', { name: 'Bulleted list' }).first().click();
  check(`${width}px: a second click turns it off`, (await stem.inputValue()) === 'one\ntwo');

  const bar = await page.locator('.editor-main .markdown-toolbar').first().boundingBox();
  check(`${width}px: the toolbar fits the screen`, await fits(page), `toolbar ${Math.round(bar.width)}px`);
  await browser.close();
}

run(async () => {
  await scenario(1400);
  await scenario(320);
  await finish();
});
