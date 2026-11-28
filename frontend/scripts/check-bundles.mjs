// Checks the production build (run `npm run build` first): the storefront app must not load
// panel code, MUI X Data Grid or MUI X Charts. It walks every chunk the storefront entry can
// load (static and dynamic imports) and checks the chunk sources and contents.
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

const DIST = 'dist';
const manifest = JSON.parse(readFileSync(join(DIST, '.vite', 'manifest.json'), 'utf8'));

const FORBIDDEN_SOURCES = [/^src\/admin\//, /^src\/layout\/dashboard\//, /node_modules\/@mui\/x-data-grid/, /node_modules\/@mui\/x-charts/];
const FORBIDDEN_CONTENT = ['MuiDataGrid', 'MuiChartsAxis'];

function reachable(entryKey) {
  const seen = new Set();
  const stack = [entryKey];
  while (stack.length) {
    const key = stack.pop();
    if (seen.has(key) || !manifest[key]) continue;
    seen.add(key);
    stack.push(...(manifest[key].imports ?? []), ...(manifest[key].dynamicImports ?? []));
  }
  return [...seen].map((key) => ({ key, ...manifest[key] }));
}

function kilobytes(chunks) {
  const bytes = chunks.reduce((sum, chunk) => sum + readFileSync(join(DIST, chunk.file)).length, 0);
  return Math.round(bytes / 1024);
}

const storefront = reachable('storefront.html');
const panel = reachable('index.html');
if (!storefront.length || !panel.length) {
  console.error('Entries storefront.html and index.html must be in the build manifest.');
  process.exit(1);
}

let problems = 0;
for (const chunk of storefront) {
  const source = chunk.src ?? chunk.key;
  if (FORBIDDEN_SOURCES.some((pattern) => pattern.test(source))) {
    problems += 1;
    console.error(`storefront loads ${source} (${chunk.file})`);
  }
  const code = readFileSync(join(DIST, chunk.file), 'utf8');
  for (const marker of FORBIDDEN_CONTENT.filter((name) => code.includes(name))) {
    problems += 1;
    console.error(`storefront chunk ${chunk.file} contains ${marker}`);
  }
}
if (problems) {
  console.error(`\n${problems} problem(s): the storefront must not import panel code (see docs/frontend.md).`);
  process.exit(1);
}
console.log(`Bundles OK: storefront ${storefront.length} chunks, ${kilobytes(storefront)} KB; panel ${panel.length} chunks, ${kilobytes(panel)} KB (JavaScript, before compression).`);
