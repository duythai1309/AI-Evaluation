import assert from 'node:assert/strict';
import test from 'node:test';

import { canWrite } from '../src/utils/permissions.js';

test('Viewer không ghi được ở bất kỳ mục nào', () => {
  assert.equal(canWrite('Viewer', 'datasets'), false);
  assert.equal(canWrite('Viewer', 'members'), false);
});

test('Editor ghi được nghiệp vụ nhưng không ghi được mục quản trị', () => {
  assert.equal(canWrite('Editor', 'datasets'), true);
  assert.equal(canWrite('Editor', 'members'), false);
  assert.equal(canWrite('Editor', 'models'), false);
});

test('Admin và Owner ghi được mọi mục', () => {
  for (const role of ['Admin', 'Owner']) {
    assert.equal(canWrite(role, 'datasets'), true);
    assert.equal(canWrite(role, 'members'), true);
  }
});

test('role rỗng hoặc lạ luôn bị từ chối', () => {
  assert.equal(canWrite(null, 'datasets'), false);
  assert.equal(canWrite('KhongCo', 'datasets'), false);
});
