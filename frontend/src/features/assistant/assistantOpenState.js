export const ASSISTANT_OPEN_KEY = 'eval-platform:assistant-open';

export function readAssistantOpen(storage = globalThis.localStorage) {
  try {
    return storage?.getItem(ASSISTANT_OPEN_KEY) === '1';
  } catch {
    return false;
  }
}

export function writeAssistantOpen(open, storage = globalThis.localStorage) {
  try {
    storage?.setItem(ASSISTANT_OPEN_KEY, open ? '1' : '0');
  } catch {
    // Storage có thể bị chặn; trạng thái React vẫn hoạt động trong phiên.
  }
}
