import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { lstatSync, readdirSync, readFileSync, readlinkSync } from 'node:fs';
import { join } from 'node:path';

const sha256 = (bytes) => createHash('sha256').update(bytes).digest('hex');
const text = (bytes) => {
  const value = bytes.toString('utf8');
  return Buffer.from(value).equals(bytes) ? value : null;
};

function git(...args) {
  return execFileSync('git', ['--no-replace-objects', '--literal-pathspecs', ...args], {
    env: { ...process.env, GIT_OPTIONAL_LOCKS: '0', GIT_NO_LAZY_FETCH: '1' },
    maxBuffer: 32 * 1024 * 1024,
    stdio: ['ignore', 'pipe', 'pipe'],
  });
}

function records(...args) {
  const output = text(git(...args));
  if (output === null) throw new Error('Git returned a non-UTF-8 path');
  return output.split('\0').slice(0, -1);
}

function snapshot(mode, bytes) {
  const content = bytes.includes(0) ? null : text(bytes);
  return { mode, sha256: sha256(bytes), encoding: content === null ? 'base64' : 'utf8', content: content ?? bytes.toString('base64') };
}

function fromWorktree(root, path, indexMode, filemode) {
  const parts = path.split('/');
  let location = root;
  for (const [i, part] of parts.entries()) {
    // On a case-insensitive filesystem, the old name of a case-only rename can still resolve.
    if (!readdirSync(location).includes(part)) return null;
    location = join(location, part);
    const stat = lstatSync(location, { throwIfNoEntry: false });
    if (!stat) return null;
    if (i < parts.length - 1) {
      if (stat.isDirectory()) continue;
      if (stat.isFile() || stat.isSymbolicLink()) return null;
      throw new Error(`Unsupported ancestor of ${JSON.stringify(path)}`);
    }
    if (stat.isDirectory()) return null;
    if (stat.isSymbolicLink()) return snapshot('120000', readlinkSync(location, { encoding: 'buffer' }));
    if (!stat.isFile()) throw new Error(`Not a regular file or symlink: ${JSON.stringify(path)}`);
    const symlinkPlaceholder = indexMode === '120000' &&
      git('config', '--type=bool', '--default=true', 'core.symlinks').toString().trim() === 'false';
    const executable = filemode ? (stat.mode & 0o100) !== 0 : indexMode === '100755';
    const mode = symlinkPlaceholder ? '120000' : executable ? '100755' : '100644';
    return snapshot(mode, readFileSync(location));
  }
}

function main([base, ...args]) {
  let expected;
  if (args[0] === '--expect') [, expected] = args.splice(0, 2);
  if (!/^(?:[a-f0-9]{40}|[a-f0-9]{64})$/.test(base ?? '') || args.shift() !== '--' || args.length === 0 ||
      (expected !== undefined && !/^sha256:[a-f0-9]{64}$/.test(expected))) {
    throw new Error('Usage: node review-candidate.mjs <full-base-commit> [--expect <candidate-id>] -- <repo-relative-file>...');
  }
  const scope = [...new Set(args)].sort();
  for (const path of scope) {
    if (path.includes('\\') || (process.platform === 'win32' && path.includes(':')) ||
        path.split('/').some((part) => !part || part === '.' || part === '..' || part.toLowerCase() === '.git')) {
      throw new Error(`Expected a literal repo-relative file: ${JSON.stringify(path)}`);
    }
  }
  const root = git('rev-parse', '--show-prefix').toString();
  if (root.trim()) throw new Error('Run from the target worktree root');
  const worktree = git('rev-parse', '--show-toplevel').toString('utf8').replace(/\r?\n$/, '');
  if (git('rev-parse', '--verify', `${base}^{commit}`).toString().trim() !== base) throw new Error('Base must be a full commit ID');
  const head = git('rev-parse', '--verify', 'HEAD^{commit}').toString().trim();
  const filemode = git('config', '--type=bool', '--default=true', 'core.filemode').toString().trim() === 'true';
  const baseEntries = new Map(records('ls-tree', '-rz', '--full-tree', base, '--', ...scope).map((entry) => {
    const tab = entry.indexOf('\t');
    return [entry.slice(tab + 1), entry.slice(0, tab).split(' ')];
  }));
  const tracked = new Map();
  for (const entry of records('ls-files', '-t', '--stage', '-z', '--', ...scope)) {
    const tab = entry.indexOf('\t');
    const [flag, mode, , stage] = entry.slice(0, tab).split(' ');
    const path = entry.slice(tab + 1);
    if (flag === 'S' || stage !== '0' || mode === '160000') throw new Error(`Unsupported index entry: ${JSON.stringify(path)}`);
    tracked.set(path, mode);
  }
  const untracked = new Set(records('ls-files', '--others', '--exclude-standard', '-z', '--', ...scope));

  const files = scope.map((path) => {
    const [mode, type, oid] = baseEntries.get(path) ?? [];
    if (type && type !== 'blob') throw new Error(`Not a file in the base: ${JSON.stringify(path)}`);
    const before = oid ? snapshot(mode, git('cat-file', 'blob', oid)) : null;
    const after = fromWorktree(worktree, path, tracked.get(path), filemode);
    if (after ? !tracked.has(path) && !untracked.has(path) : !before || untracked.has(path)) {
      throw new Error(`Missing, ignored or undiscoverable file: ${JSON.stringify(path)}`);
    }
    const state = !after ? 'deleted'
      : !tracked.has(path) ? 'untracked'
      : !before ? 'added'
      : before.sha256 === after.sha256 && before.mode === after.mode ? 'unchanged' : 'modified';
    return { path, state, before, after };
  });
  const payload = { version: 1, base, head, scope, files };
  const candidateId = `sha256:${sha256(JSON.stringify(payload))}`;
  if (expected !== undefined && candidateId !== expected) throw new Error(`Candidate mismatch: expected ${expected}, got ${candidateId}`);
  process.stdout.write(`${JSON.stringify({ candidateId, ...payload }, null, 2)}\n`);
}

try {
  main(process.argv.slice(2));
} catch (error) {
  console.error(error.stderr?.toString().trim() || error.message);
  process.exitCode = 1;
}
