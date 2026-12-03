// The own-unverified PDF end to end: build it through the queue, download it, and see it go outdated when the person's own
// unverified question changes. Needs the exporter worker and az-900 question 9001 (unverified, created by the test user).
const { base, check, finish, run, open, makeApi, until } = require('./lib');

run(async () => {
  const { browser, context } = await open({ width: 1280, height: 900 });
  const { api } = makeApi(context);
  const listing = async () => (await api('GET', '/api/exams/az-900/exports/?unverified=own')).json.variants;
  const variant = async () => (await listing()).find(item => item.content === 'questions');
  const first = await variant();
  check('the own variants carry the owner', first.options.owner === process.env.U, JSON.stringify(first.options));
  const asked = await api('POST', '/api/exams/az-900/exports/', { key: first.key });
  check('building is accepted', asked.status === 202);
  const isReady = await until(async () => (await variant()).state === 'ready', 480);
  check('the PDF is built and up to date', isReady, (await variant()).state);
  const built = await variant();
  const file = await context.request.get(base + built.url);
  check('the PDF downloads', file.status() === 200 && (await file.body()).subarray(0, 4).toString() === '%PDF');
  const again = await api('POST', '/api/exams/az-900/exports/', { key: first.key });
  check('exporting again builds a fresh PDF', again.json.state === 'building', again.json.state);
  await until(async () => (await variant()).state === 'ready', 480);
  const solutions = (await listing()).find(item => item.content === 'solutions');
  await api('POST', '/api/exams/az-900/exports/', { key: solutions.key });
  const replaced = (await listing()).find(item => item.key === first.key);
  check('another variant of the exam replaces the earlier PDF', replaced.url === null && replaced.state === 'missing');
  const question = (await api('GET', '/api/questions/az-900.9001/')).json;
  const body = {
    type: question.type,
    area_id: question.area_id,
    stem: 'Unverified test 9001, reworded',
    explanation: question.explanation,
    answer_text: question.answer_text,
    payload: question.payload,
  };
  await until(async () => (await listing()).find(item => item.key === solutions.key).state === 'ready', 480);
  const edited = await api('PATCH', '/api/questions/az-900.9001/', body);
  check('the own question can be edited', edited.status === 200, JSON.stringify(edited.json));
  check(
    'the PDF goes outdated when the own question changed',
    (await listing()).find(item => item.key === solutions.key).state === 'outdated',
  );
  await finish(browser);
});
