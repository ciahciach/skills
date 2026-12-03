import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const command = fileURLToPath(new URL('../skills/engineering/implement-spec/review-candidate.mjs', import.meta.url));

test('pins complete tracked and untracked changes without changing the checkout and rejects byte drift', (t) => {
  const cwd = mkdtempSync(join(tmpdir(), 'review-candidate-'));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  const git = (...args) => execFileSync('git', args, { cwd, encoding: 'utf8' }).trim();
  const run = (...args) => spawnSync(process.execPath, [command, ...args], { cwd, encoding: 'utf8' });
  git('init', '-q');
  git('config', 'core.autocrlf', 'false');
  writeFileSync(join(cwd, 'tracked.txt'), 'base\n');
  git('add', '--', 'tracked.txt');
  git('-c', 'user.name=Test', '-c', 'user.email=test@example.test', 'commit', '-qm', 'base');
  const base = git('rev-parse', 'HEAD');
  writeFileSync(join(cwd, 'tracked.txt'), 'staged\n');
  git('add', '--', 'tracked.txt');
  writeFileSync(join(cwd, 'tracked.txt'), 'worktree\n');
  writeFileSync(join(cwd, 'new file.txt'), 'new\n');
  writeFileSync(join(cwd, 'unrelated.txt'), 'outside scope\n');
  const index = readFileSync(join(cwd, '.git', 'index'));
  const scope = ['--', 'tracked.txt', 'new file.txt'];

  const pinned = run(base, ...scope);
  assert.equal(pinned.status, 0, pinned.stderr);
  const { candidateId, head, files } = JSON.parse(pinned.stdout);
  assert.match(candidateId, /^sha256:[a-f0-9]{64}$/);
  assert.equal(head, base);
  assert.deepEqual(files.map(({ path, state, before, after }) => [path, state, before?.content, after?.content]), [
    ['new file.txt', 'untracked', undefined, 'new\n'],
    ['tracked.txt', 'modified', 'base\n', 'worktree\n'],
  ]);
  assert.match(files[0].after.sha256, /^[a-f0-9]{64}$/);
  const replay = run(base, '--expect', candidateId, '--', 'new file.txt', 'tracked.txt');
  assert.equal(replay.status, 0, replay.stderr);
  assert.equal(replay.stdout, pinned.stdout);
  assert.deepEqual(readFileSync(join(cwd, '.git', 'index')), index);
  assert.equal(readFileSync(join(cwd, 'tracked.txt'), 'utf8'), 'worktree\n');
  assert.equal(readFileSync(join(cwd, 'new file.txt'), 'utf8'), 'new\n');

  const incomplete = run(base, '--', 'tracked.txt', 'missing.txt');
  assert.notEqual(incomplete.status, 0);
  assert.match(incomplete.stderr, /missing.*missing\.txt/i);
  assert.equal(incomplete.stdout, '');

  writeFileSync(join(cwd, 'new file.txt'), 'NEW\n');
  const stale = run(base, '--expect', candidateId, ...scope);
  assert.notEqual(stale.status, 0);
  assert.match(stale.stderr, /candidate mismatch/i);
  assert.equal(stale.stdout, '');

  rmSync(join(cwd, 'tracked.txt'));
  mkdirSync(join(cwd, 'tracked.txt'));
  writeFileSync(join(cwd, 'tracked.txt', 'replacement'), 'replacement\n');
  const replacement = run(base, '--', 'tracked.txt', 'tracked.txt/replacement');
  assert.equal(replacement.status, 0, replacement.stderr);
  assert.deepEqual(JSON.parse(replacement.stdout).files.map(({ path, state, before, after }) => [path, state, before?.content, after?.content]), [
    ['tracked.txt', 'deleted', 'base\n', undefined],
    ['tracked.txt/replacement', 'untracked', undefined, 'replacement\n'],
  ]);

  rmSync(join(cwd, 'tracked.txt'), { recursive: true });
  writeFileSync(join(cwd, 'tracked.txt'), 'worktree\n');
  git('mv', '-f', 'tracked.txt', 'TRACKED.txt');
  const renamed = run(base, '--', 'tracked.txt', 'TRACKED.txt');
  assert.equal(renamed.status, 0, renamed.stderr);
  assert.deepEqual(JSON.parse(renamed.stdout).files.map(({ path, state }) => [path, state]), [
    ['TRACKED.txt', 'added'],
    ['tracked.txt', 'deleted'],
  ]);
});
