export const PANEL_MARGIN = 16;
export const MIN_PANEL_WIDTH = 320;
export const MIN_PANEL_HEIGHT = 360;
export const DEFAULT_PANEL_WIDTH = 380;
export const DEFAULT_PANEL_HEIGHT = 520;

const clamp = (value, min, max) => Math.min(Math.max(value, min), max);

export function clampFrame(frame, viewport) {
  const availableWidth = Math.max(240, viewport.width - PANEL_MARGIN * 2);
  const availableHeight = Math.max(280, viewport.height - PANEL_MARGIN * 2);
  const minWidth = Math.min(MIN_PANEL_WIDTH, availableWidth);
  const minHeight = Math.min(MIN_PANEL_HEIGHT, availableHeight);
  const width = clamp(Number(frame.width) || DEFAULT_PANEL_WIDTH, minWidth, availableWidth);
  const height = clamp(Number(frame.height) || DEFAULT_PANEL_HEIGHT, minHeight, availableHeight);
  const maxX = Math.max(PANEL_MARGIN, viewport.width - width - PANEL_MARGIN);
  const maxY = Math.max(PANEL_MARGIN, viewport.height - height - PANEL_MARGIN);
  return {
    x: clamp(Number(frame.x) || PANEL_MARGIN, PANEL_MARGIN, maxX),
    y: clamp(Number(frame.y) || PANEL_MARGIN, PANEL_MARGIN, maxY),
    width,
    height,
  };
}

export function defaultFrame(viewport) {
  const width = Math.min(DEFAULT_PANEL_WIDTH, viewport.width - PANEL_MARGIN * 2);
  const height = Math.min(DEFAULT_PANEL_HEIGHT, viewport.height - PANEL_MARGIN * 2);
  return clampFrame(
    {
      x: viewport.width - width - 24,
      y: viewport.height - height - 24,
      width,
      height,
    },
    viewport
  );
}

export function moveFrame(startFrame, dx, dy, viewport) {
  return clampFrame(
    { ...startFrame, x: startFrame.x + dx, y: startFrame.y + dy },
    viewport
  );
}

export function resizeFrame(startFrame, dx, dy, viewport, edges = 'se') {
  const margin = PANEL_MARGIN;
  const minWidth = Math.min(MIN_PANEL_WIDTH, viewport.width - margin * 2);
  const minHeight = Math.min(MIN_PANEL_HEIGHT, viewport.height - margin * 2);
  const startRight = startFrame.x + startFrame.width;
  const startBottom = startFrame.y + startFrame.height;

  let x = startFrame.x;
  let y = startFrame.y;
  let right = startRight;
  let bottom = startBottom;

  if (edges.includes('w')) {
    x = clamp(startFrame.x + dx, margin, startRight - minWidth);
  } else if (edges.includes('e')) {
    right = clamp(startRight + dx, startFrame.x + minWidth, viewport.width - margin);
  }

  if (edges.includes('n')) {
    y = clamp(startFrame.y + dy, margin, startBottom - minHeight);
  } else if (edges.includes('s')) {
    bottom = clamp(startBottom + dy, startFrame.y + minHeight, viewport.height - margin);
  }

  return {
    x,
    y,
    width: right - x,
    height: bottom - y,
  };
}
