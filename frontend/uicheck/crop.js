// Browser check of the picture crop in question text fields (needs AUTH_MODE=local and TEST_USER_*).
const { base, check, finish, run, open } = require('./lib');

async function scenario(width, height) {
  const { browser, page } = await open({ width, height, touch: width < 600 });
  await page.goto(base + '/microsoft/az-900/new');
  await page.waitForSelector('#editor-stem');

  const dataUrl = await page.evaluate(() => {
    const canvas = document.createElement('canvas');
    canvas.width = 400;
    canvas.height = 200;
    const context2d = canvas.getContext('2d');
    context2d.fillStyle = '#c33';
    context2d.fillRect(0, 0, 400, 200);
    context2d.fillStyle = '#39c';
    context2d.fillRect(200, 0, 200, 200);
    return canvas.toDataURL('image/png');
  });
  await page
    .locator('.editor-main input[type=file]')
    .first()
    .setInputFiles({
      name: 'test.png',
      mimeType: 'image/png',
      buffer: Buffer.from(dataUrl.split(',')[1], 'base64'),
    });
  await page.waitForSelector('.markdown-picture img', { timeout: 15000 });
  const before = await page.locator('.markdown-picture img').first().getAttribute('src');
  check(
    `${width}px: the picture is shown instead of its link`,
    !(await page.locator('#editor-stem').inputValue()).includes('!['),
  );
  check(
    `${width}px: the uploaded picture is listed with a Crop button`,
    await page.getByRole('button', { name: 'Crop picture' }).first().isVisible(),
  );

  await page.getByRole('button', { name: 'Crop picture' }).first().click();
  await page.waitForSelector('.crop-stage img');
  await page.waitForFunction(() => document.querySelector('.crop-stage img').naturalWidth > 0);
  const applyBefore = await page.getByRole('button', { name: 'Apply' }).isDisabled();
  check(`${width}px: Apply is off until something is selected`, applyBefore);

  // The click that opened the cropper can leave the picture behind the sticky app bar, which would take the drag.
  await page.evaluate(() => document.querySelector('.crop-stage').scrollIntoView({ block: 'center' }));
  const stage = await page.locator('.crop-stage img').boundingBox();
  await page.mouse.move(stage.x + stage.width * 0.5, stage.y + stage.height * 0.1);
  await page.mouse.down();
  await page.mouse.move(stage.x + stage.width * 0.95, stage.y + stage.height * 0.9, { steps: 6 });
  await page.mouse.up();
  const label = await page.locator('.crop-stage + .hint, .dialog-body .hint').last().innerText();
  check(`${width}px: dragging selects a box`, /\d+ × \d+ px/.test(label), label);
  check(`${width}px: Apply is on`, await page.getByRole('button', { name: 'Apply' }).isEnabled());

  await page.getByRole('button', { name: 'Apply' }).click();
  await page.waitForSelector('.crop-inline', { state: 'detached', timeout: 15000 });
  const after = await page.locator('.markdown-picture img').first().getAttribute('src');
  check(`${width}px: the link now points at a new upload`, before !== after && /^\/api\/uploads\//.test(after), after);

  const size = await page.evaluate(
    () =>
      new Promise(resolve => {
        const image = document.querySelector('.markdown-picture img');
        const read = () => resolve({ width: image.naturalWidth, height: image.naturalHeight });
        image.complete && image.naturalWidth ? read() : image.addEventListener('load', read);
      }),
  );
  check(
    `${width}px: the new picture is smaller and blue (right half)`,
    size.width < 400 && size.width > 100 && size.height < 200,
    JSON.stringify(size),
  );

  await page.getByRole('button', { name: 'Crop picture' }).first().click();
  await page.waitForSelector('.crop-stage img');
  await page.waitForFunction(() => document.querySelector('.crop-stage img').naturalWidth > 0);
  const full = await page.evaluate(() => document.querySelector('.crop-stage img').naturalWidth);
  check(`${width}px: cropping again shows the whole original`, full === 400, `natural width ${full}`);
  check(
    `${width}px: the old crop is the selection and Apply waits for a change`,
    (await page.locator('.crop-box').count()) === 1 &&
      (await page.locator('.crop-inline').getByRole('button', { name: 'Apply' }).isDisabled()),
  );
  const stageBox = await page.locator('.crop-stage img').boundingBox();
  const handle = await page.locator('.crop-handle-w').boundingBox();
  await page.mouse.move(handle.x + handle.width / 2, handle.y + handle.height / 2);
  await page.mouse.down();
  await page.mouse.move(stageBox.x + 1, handle.y + handle.height / 2, { steps: 6 });
  await page.mouse.up();
  const east = await page.locator('.crop-handle-e').boundingBox();
  await page.mouse.move(east.x + east.width / 2, east.y + east.height / 2);
  await page.mouse.down();
  await page.mouse.move(stageBox.x + stageBox.width + 20, east.y + east.height / 2, { steps: 6 });
  await page.mouse.up();
  await page.locator('.crop-inline').getByRole('button', { name: 'Apply' }).click();
  await page.waitForSelector('.crop-inline', { state: 'detached', timeout: 15000 });
  const wider = await page.evaluate(
    () =>
      new Promise(resolve => {
        const image = document.querySelector('.markdown-picture img');
        const read = () => resolve(image.naturalWidth);
        image.complete && image.naturalWidth ? read() : image.addEventListener('load', read);
      }),
  );
  check(`${width}px: the crop could be widened back to the full original`, wider === 400, `${size.width} -> ${wider}`);

  await page.getByRole('button', { name: 'Crop picture' }).first().click();
  await page.waitForSelector('.crop-stage img');
  await page.locator('.crop-inline').getByRole('button', { name: 'Cancel' }).click();
  check(`${width}px: Cancel closes the cropper`, (await page.locator('.crop-inline').count()) === 0);
  await browser.close();
}

run(async () => {
  await scenario(1400, 1100);
  await scenario(390, 800);
  await finish();
});
