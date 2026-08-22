import fs from 'node:fs';
import path from 'node:path';

const htmlDir = '_clone_assets/html';
const outDir = 'src/pages/html';
fs.mkdirSync(outDir, { recursive: true });

const files = fs.readdirSync(htmlDir).filter(f => f.endsWith('.json'));
const manifest = [];

for (const f of files) {
  const raw = fs.readFileSync(path.join(htmlDir, f), 'utf8');
  const data = JSON.parse(raw);
  let main = data.main || '';
  // Strip outer <main ...> ... </main> wrapper, keep inner HTML
  const open = main.match(/^<main[^>]*>/i);
  if (open) {
    main = main.slice(open[0].length);
    main = main.replace(/<\/main>\s*$/i, '');
  }
  const name = f.replace(/\.json$/, '');
  fs.writeFileSync(path.join(outDir, name + '.html'), main, 'utf8');
  manifest.push({ name, url: data.url, bytes: main.length });
}

// Extract sidebar once (from overview) for reference
const ov = JSON.parse(fs.readFileSync(path.join(htmlDir, '01-overview.json'), 'utf8'));
fs.writeFileSync(path.join(outDir, '_sidebar.html'), ov.aside || '', 'utf8');

console.log(JSON.stringify(manifest, null, 2));
