import test from 'node:test';
import assert from 'node:assert/strict';

import {
  clampFrame,
  defaultFrame,
  moveFrame,
  resizeFrame,
} from '../src/features/assistant/floatingFrame.js';

const viewport = { width: 1200, height: 800 };

test('default chat window appears near the bottom-right at compact size', () => {
  assert.deepEqual(defaultFrame(viewport), {
    x: 796,
    y: 256,
    width: 380,
    height: 520,
  });
});

test('dragging cannot move the chat window outside the viewport', () => {
  const start = defaultFrame(viewport);
  assert.equal(moveFrame(start, -5000, -5000, viewport).x, 16);
  const moved = moveFrame(start, 5000, 5000, viewport);
  assert.equal(moved.x, 804);
  assert.equal(moved.y, 264);
});

test('resizing respects minimum size', () => {
  const resized = resizeFrame(defaultFrame(viewport), -1000, -1000, viewport);
  assert.equal(resized.width, 320);
  assert.equal(resized.height, 360);
});

test('resizing from the left keeps the right edge fixed', () => {
  const start = defaultFrame(viewport);
  const resized = resizeFrame(start, -100, 0, viewport, 'w');
  assert.equal(resized.x, start.x - 100);
  assert.equal(resized.width, start.width + 100);
  assert.equal(resized.x + resized.width, start.x + start.width);
});

test('resizing from the top-left keeps bottom-right fixed', () => {
  const start = defaultFrame(viewport);
  const resized = resizeFrame(start, -80, -60, viewport, 'nw');
  assert.equal(resized.x + resized.width, start.x + start.width);
  assert.equal(resized.y + resized.height, start.y + start.height);
});

test('left and top edges stop moving after minimum size is reached', () => {
  const start = defaultFrame(viewport);
  const resized = resizeFrame(start, 1000, 1000, viewport, 'nw');
  assert.equal(resized.width, 320);
  assert.equal(resized.height, 360);
  assert.equal(resized.x + resized.width, start.x + start.width);
  assert.equal(resized.y + resized.height, start.y + start.height);
});

test('saved oversized frame is clamped after viewport becomes smaller', () => {
  const frame = clampFrame(
    { x: 900, y: 700, width: 900, height: 700 },
    { width: 700, height: 600 }
  );
  assert.deepEqual(frame, { x: 16, y: 16, width: 668, height: 568 });
});
