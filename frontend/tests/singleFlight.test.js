import assert from 'node:assert/strict';
import test from 'node:test';

import { singleFlight } from '../src/utils/singleFlight.js';

test('gộp các lời gọi đồng thời thành một lần chạy', async () => {
  let calls = 0;
  const run = singleFlight(async () => {
    calls += 1;
    await new Promise((r) => setTimeout(r, 10));
    return calls;
  });

  const results = await Promise.all([run(), run(), run()]);

  assert.equal(calls, 1);
  assert.deepEqual(results, [1, 1, 1]);
});

test('lần gọi sau khi đã xong thì chạy lại', async () => {
  let calls = 0;
  const run = singleFlight(async () => ++calls);

  await run();
  await run();

  assert.equal(calls, 2);
});

test('lỗi được truyền cho mọi caller và không kẹt trạng thái', async () => {
  let calls = 0;
  const run = singleFlight(async () => {
    calls += 1;
    throw new Error('hong');
  });

  await assert.rejects(Promise.all([run(), run()]), /hong/);
  assert.equal(calls, 1);

  await assert.rejects(run(), /hong/);
  assert.equal(calls, 2);
});
