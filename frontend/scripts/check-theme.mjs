// Checks that colours come from the theme. Only src/theme/ may contain colour values,
// palette access and colour or border styles. Pages and modules use instead:
//   - a theme variant: <Typography variant="hint">, <Card variant="outlined">;
//   - a component from src/theme/layout.tsx: <SidePanel>, <MediaPlaceholder>, ...;
//   - a palette role as a prop: <Typography color="textSecondary">, <Button color="error">.
// See docs/guides/theming.md.
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join, sep } from 'node:path';

const SKIP = [join('src', 'theme'), join('src', 'api', 'generated')];

const RULES = [
  { name: 'colour value', pattern: /['"`]#[0-9a-fA-F]{3,8}['"`]|\b(?:rgba?|hsla?|oklch|oklab)\(/ },
  { name: 'palette access', pattern: /\.palette\b|--\w+-palette-/ },
  { name: 'light/dark branch', pattern: /\bapplyStyles\(|palette\.mode\b/ },
  {
    // MUI 9 ignores palette paths in the color prop; use primary, error, textSecondary, ...
    name: 'palette path in color prop (use a name such as textSecondary)',
    pattern: /\bcolor=["'`][a-z]+\.[a-zA-Z]+["'`]/,
  },
  {
    // A url(#id) value points to an SVG gradient or pattern, which takes theme colours.
    name: 'colour or border style',
    pattern:
      /\b(?:color|bgcolor|backgroundColor|background|borderColor|border(?:Top|Right|Bottom|Left)?(?:Color)?|outline(?:Color)?|fill|stroke|stopColor)\s*:\s*(?!['"`]url\()['"`{\d]/,
  },
];

function sourceFiles(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (SKIP.some((skip) => path === skip || path.startsWith(skip + sep))) return [];
    if (statSync(path).isDirectory()) return sourceFiles(path);
    return /\.(tsx?|jsx?)$/.test(name) && !/\.test\.(tsx?|jsx?)$/.test(name) ? [path] : [];
  });
}

let problems = 0;
for (const file of sourceFiles('src')) {
  readFileSync(file, 'utf8')
    .split('\n')
    .forEach((line, index) => {
      if (/^\s*(\/\/|\*|\/\*)/.test(line)) return;
      for (const rule of RULES) {
        if (rule.pattern.test(line)) {
          problems += 1;
          console.error(`${file}:${index + 1}: ${rule.name}: ${line.trim()}`);
        }
      }
    });
}
if (problems) {
  console.error(`\n${problems} styling problem(s). Move colours to src/theme (see docs/guides/theming.md).`);
  process.exit(1);
}
console.log('Theme OK: no colours outside src/theme.');
