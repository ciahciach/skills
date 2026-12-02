import { copyFileSync, mkdirSync, readFileSync } from "node:fs";

const canonical = new URL("../skills/engineering/setup-matt-pocock-skills/", import.meta.url);
const bundled = new URL("../skills/in-progress/setup-excel-repo/references/", import.meta.url);
const files = [
  "excel-setup.md",
  "repo-contract.md",
  "excel-standard.md",
  "shared-glossary-setup.md",
  "shared-glossary.md",
];

const [mode] = process.argv.slice(2);
if (mode === "--write") {
  mkdirSync(bundled, { recursive: true });
  for (const file of files) copyFileSync(new URL(file, canonical), new URL(file, bundled));
} else if (mode === "--check") {
  for (const file of files) {
    const source = readFileSync(new URL(file, canonical));
    const copy = readFileSync(new URL(file, bundled));
    if (!source.equals(copy)) {
      console.error(`Outdated setup-excel-repo reference: ${file}. Run npm run sync-excel-setup-references.`);
      process.exitCode = 1;
    }
  }
} else {
  console.error("Usage: node scripts/sync-excel-setup-references.mjs --write|--check");
  process.exitCode = 1;
}
