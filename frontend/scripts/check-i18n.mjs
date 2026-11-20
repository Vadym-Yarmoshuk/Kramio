// Checks that every locale has the same keys as en.json and that every static
// t('key') used in src/ exists. Plural suffixes (_one, _few, _many, _other) are
// compared by base key, because languages need different plural forms.
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';

const LOCALES_DIR = 'src/i18n/locales';
const PLURAL = /_(zero|one|two|few|many|other)$/;

function flatten(object, prefix = '') {
  return Object.entries(object).flatMap(([key, value]) =>
    value && typeof value === 'object' ? flatten(value, `${prefix}${key}.`) : [`${prefix}${key}`],
  );
}

const baseKeys = (file) =>
  new Set(flatten(JSON.parse(readFileSync(join(LOCALES_DIR, file), 'utf8'))).map((key) => key.replace(PLURAL, '')));

function sourceFiles(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? sourceFiles(path) : /\.(tsx?|jsx?)$/.test(name) ? [path] : [];
  });
}

const reference = baseKeys('en.json');
let problems = 0;
function report(message) {
  problems += 1;
  console.error(message);
}
for (const file of readdirSync(LOCALES_DIR).filter((name) => name.endsWith('.json') && name !== 'en.json')) {
  const keys = baseKeys(file);
  for (const key of reference) {
    if (!keys.has(key)) report(`${file}: missing ${key}`);
  }
  for (const key of keys) {
    if (!reference.has(key)) report(`${file}: extra ${key}`);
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
console.log(`Translations OK: ${reference.size} keys.`);
