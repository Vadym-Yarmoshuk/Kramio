// Checks that every locale has the same keys as its en.json and that every static
// t('key') used in src/ exists. Covers the Core locales (src/i18n/locales) and every
// module's locales (src/modules/<name>/locales). Plural suffixes (_one, _few, _many,
// _other) are compared by base key, because languages need different plural forms.
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';

const LOCALE_DIRS = ['src/i18n/locales'];
const MODULES_DIR = 'src/modules';
const PLURAL = /_(zero|one|two|few|many|other)$/;

if (existsSync(MODULES_DIR)) {
  for (const name of readdirSync(MODULES_DIR)) {
    const dir = join(MODULES_DIR, name, 'locales');
    if (existsSync(dir) && statSync(dir).isDirectory()) LOCALE_DIRS.push(dir);
  }
}

function flatten(object, prefix = '') {
  return Object.entries(object).flatMap(([key, value]) =>
    value && typeof value === 'object' ? flatten(value, `${prefix}${key}.`) : [`${prefix}${key}`],
  );
}

const baseKeys = (path) =>
  new Set(flatten(JSON.parse(readFileSync(path, 'utf8'))).map((key) => key.replace(PLURAL, '')));

function sourceFiles(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    // Tests may use fixture keys of fake modules, so only application code is checked.
    const isSource = /\.(tsx?|jsx?)$/.test(name) && !/\.test\.(tsx?|jsx?)$/.test(name);
    return statSync(path).isDirectory() ? sourceFiles(path) : isSource ? [path] : [];
  });
}

let problems = 0;
function report(message) {
  problems += 1;
  console.error(message);
}

const reference = new Set();
for (const dir of LOCALE_DIRS) {
  const english = join(dir, 'en.json');
  if (!existsSync(english)) {
    report(`${dir}: en.json is required as the reference language`);
    continue;
  }
  const dirReference = baseKeys(english);
  for (const key of dirReference) {
    if (reference.has(key)) report(`${english}: key ${key} is defined twice (Core and module, or two modules)`);
    reference.add(key);
  }
  for (const file of readdirSync(dir).filter((name) => name.endsWith('.json') && name !== 'en.json')) {
    const keys = baseKeys(join(dir, file));
    for (const key of dirReference) {
      if (!keys.has(key)) report(`${join(dir, file)}: missing ${key}`);
    }
    for (const key of keys) {
      if (!dirReference.has(key)) report(`${join(dir, file)}: extra ${key}`);
    }
  }
}

for (const file of sourceFiles('src')) {
  for (const match of readFileSync(file, 'utf8').matchAll(/\bt\(\s*'([a-zA-Z0-9_.]+)'/g)) {
    if (!reference.has(match[1])) report(`${file}: unknown key ${match[1]}`);
  }
}
if (problems) {
  console.error(`\n${problems} translation problem(s).`);
  process.exit(1);
}
const moduleCount = LOCALE_DIRS.length - 1;
console.log(`Translations OK: ${reference.size} keys${moduleCount ? ` (Core + ${moduleCount} module(s))` : ''}.`);
