import assert from 'node:assert/strict';
import test from 'node:test';
import {
  ASSISTANT_OPEN_KEY,
  readAssistantOpen,
  writeAssistantOpen,
} from '../src/features/assistant/assistantOpenState.js';

function memoryStorage(initial = {}) {
  const values = new Map(Object.entries(initial));
  return {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
  };
}

test('assistant dock defaults closed and restores a saved open state', () => {
  assert.equal(readAssistantOpen(memoryStorage()), false);
  assert.equal(readAssistantOpen(memoryStorage({ [ASSISTANT_OPEN_KEY]: '1' })), true);
});

test('assistant dock writes open and closed state', () => {
  const storage = memoryStorage();
  writeAssistantOpen(true, storage);
  assert.equal(storage.getItem(ASSISTANT_OPEN_KEY), '1');
  writeAssistantOpen(false, storage);
  assert.equal(storage.getItem(ASSISTANT_OPEN_KEY), '0');
});
