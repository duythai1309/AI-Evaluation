import fs from 'node:fs';
import path from 'node:path';

const srcDir = '_clone_assets/overlays';
const outDir = 'src/pages/overlays';
fs.mkdirSync(outDir, { recursive: true });

// page file (without ext) -> route path used in App.jsx
const PAGE_ROUTE = {
  '02-members': '/projects/greenfood-support/members',
  '03-tags-labels': '/projects/greenfood-support/settings/tags-labels',
  '04-models': '/projects/greenfood-support/setup/models',
  '05-connectors': '/projects/greenfood-support/setup/agents',
  '06-evaluators': '/projects/greenfood-support/setup/metrics',
  '07-evaluation-set': '/projects/greenfood-support/setup/evaluators',
  '08-datasets': '/projects/greenfood-support/runs/datasets',
  '09-offline-eval': '/projects/greenfood-support/runs',
  '10-online-eval-setup': '/projects/greenfood-support/production/setup',
  '11-online-eval': '/projects/greenfood-support/production/evals',
};

const files = fs.readdirSync(srcDir).filter((f) => f.endsWith('.json'));
const manifest = {}; // route -> [ {trigger, type, scrimClass, file} ]
const summary = [];

for (const f of files) {
  const data = JSON.parse(fs.readFileSync(path.join(srcDir, f), 'utf8'));
  const base = f.replace(/\.json$/, '');
  const pageKey = base.split('__')[0];
  const route = PAGE_ROUTE[pageKey];
  const html = data.overlayHTML || data.panelHTML || data.html || '';
  const type = data.type || (data.mode === 'inflow' ? 'menu' : data.scrimClass ? 'drawer' : 'modal');
  const trigger = data.trigger || (base.includes('add-dataset') ? 'Add dataset' : base.includes('tag-filter') ? 'Tag:' : '');

  summary.push({ file: f, route, trigger, type, bytes: html.length, error: data.error || null });

  if (!route || !html || !trigger) continue;

  const htmlFile = base + '.html';
  fs.writeFileSync(path.join(outDir, htmlFile), html, 'utf8');

  (manifest[route] ||= []).push({
    trigger,
    match: base.includes('tag-filter') ? 'startsWith' : 'equals',
    type,
    scrimClass: data.scrimClass || 'drawer-scrim is-open',
    file: htmlFile,
  });
}

fs.writeFileSync(path.join(outDir, 'manifest.json'), JSON.stringify(manifest, null, 2), 'utf8');
console.table(summary);
console.log('\nRoutes with overlays:', Object.keys(manifest).length);
