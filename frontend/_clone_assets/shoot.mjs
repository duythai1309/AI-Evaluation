// Chụp màn hình các trang (đăng nhập bằng tài khoản test) để đối chiếu UI với Kiln.
//
//   node _clone_assets/shoot.mjs <outDir> [route ...]
//
// route là path sau /projects/<slug> (vd: "", members, setup/models) hoặc path tuyệt
// đối bắt đầu bằng "/" (vd: /login, /projects). Không truyền route → chụp bộ mặc định.
// Cần dev server ở http://localhost:5175 và backend ở :8000.
import { chromium } from 'playwright';
import { mkdirSync, existsSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const BASE = process.env.BASE_URL || 'http://localhost:5175';
const EMAIL = process.env.SHOOT_EMAIL || 'ui-review@example.com';
const PASSWORD = process.env.SHOOT_PASSWORD || 'KilnReview2026!';
const [outDir = 'shots', ...routes] = process.argv.slice(2);

const DEFAULT = [
  '', 'members', 'settings/tags-labels', 'setup/models', 'setup/agents', 'setup/metrics',
  'setup/evaluators', 'runs/datasets', 'runs/golden', 'runs', 'production/setup',
  'production/evals', 'data/builder', 'data/data-builder', 'data/evalain', 'data/sources',
  '/projects', '/login',
];

mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch();
// Backend giới hạn 10 lần login / 15 phút mỗi email — cache cookie phiên theo email
// (~/.cache/eval-shoot/<email>.json) và chỉ đăng nhập lại khi cache hỏng/hết hạn.
const stateDir = path.join(os.homedir(), '.cache', 'eval-shoot');
mkdirSync(stateDir, { recursive: true });
const stateFile = path.join(stateDir, `${EMAIL.replace(/[^a-z0-9.@-]/gi, '_')}.json`);
const context = await browser.newContext({
  viewport: { width: 1440, height: 900 },
  storageState: existsSync(stateFile) ? stateFile : undefined,
});
const page = await context.newPage();

await page.goto(`${BASE}/login`, { waitUntil: 'networkidle' });
await page.waitForTimeout(500);
if (page.url().includes('/login')) {
  await page.fill('input[type="email"]', EMAIL);
  await page.fill('input[type="password"]', PASSWORD);
  await page.check('input[type="checkbox"]').catch(() => {}); // "ghi nhớ" nếu có
  await page.click('button[type="submit"]');
  await page.waitForURL((u) => !u.pathname.startsWith('/login'), { timeout: 15000 });
  await context.storageState({ path: stateFile });
}
// Lấy slug project đầu tiên từ URL sau login (hoặc từ /projects)
let slug = process.env.SHOOT_SLUG || page.url().match(/\/projects\/([^/?#]+)/)?.[1];
if (!slug || slug === 'new') {
  await page.goto(`${BASE}/projects`, { waitUntil: 'networkidle' });
  const hrefs = await page.$$eval('a[href^="/projects/"]', (as) => as.map((a) => a.getAttribute('href')));
  slug = hrefs.map((h) => h.match(/\/projects\/([^/?#]+)/)?.[1]).find((x) => x && x !== 'new');
}
if (!slug) throw new Error('Không tìm thấy project nào cho tài khoản test');

for (const r of routes.length ? routes : DEFAULT) {
  const url = r.startsWith('/') ? `${BASE}${r}` : `${BASE}/projects/${slug}${r ? '/' + r : ''}`;
  const name = (r || 'overview').replace(/^\//, '').replace(/\//g, '_') || 'overview';
  await page.goto(url, { waitUntil: 'networkidle' }).catch(() => {});
  await page.waitForTimeout(600);
  await page.screenshot({ path: path.join(outDir, `${name}.png`), fullPage: true });
  console.log('shot', name, '<-', url);
}
// Refresh token xoay vòng sau mỗi lần refresh → lưu lại state cuối để lần sau không phải login
await context.storageState({ path: stateFile }).catch(() => {});
await browser.close();
