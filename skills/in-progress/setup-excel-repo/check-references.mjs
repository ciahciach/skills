import { readFileSync, realpathSync } from 'node:fs';
import { dirname, isAbsolute, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const required = [
  'SKILL.md',
  'engineering-conventions.md',
  'references/excel-setup.md',
  'references/repo-contract.md',
  'references/excel-standard.md',
  'references/shared-glossary-setup.md',
  'references/shared-glossary.md',
];

const installPath = dirname(fileURLToPath(import.meta.url));
const inside = (path) => !isAbsolute(path) && path !== '..' && !path.startsWith(`..${sep}`);
try {
  const root = realpathSync(installPath);
  const pending = required.map((file) => resolve(root, file));
  const seen = new Set();

  for (const file of pending) {
    const name = relative(root, file);
    if (seen.has(file)) continue;
    seen.add(file);

    if (!inside(name)) throw new Error(`Reference leaves the skill: ${name}`);

    let text;
    try {
      const physical = realpathSync(file);
      if (!inside(relative(root, physical))) throw new Error('resolves outside the skill');
      text = readFileSync(physical, 'utf8');
      if (!text.trim()) throw new Error('file is empty');
    } catch (error) {
      throw new Error(`Cannot read ${name}: ${error.message}`);
    }

    for (const [, link] of text.matchAll(/\]\(([^\s()#]+\.md)(?:#[^\s()]*)?\)/g)) {
      if (!/^(?:[a-z][a-z\d+.-]*:|\/\/)/i.test(link)) {
        pending.push(resolve(dirname(file), link));
      }
    }
  }

  console.log(`setup-excel-repo: verified ${seen.size} local Markdown files in ${installPath}`);
} catch (error) {
  console.error(`Incomplete setup-excel-repo package at ${installPath}: ${error.message}`);
  process.exitCode = 1;
}
