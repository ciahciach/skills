"""Owner acceptance and copy-only structural admission, independent of Excel runtime."""

import argparse
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import re
import sqlite3
import sys
from typing import Callable, Iterator
from uuid import uuid4

from excel_pq_job import (PROPOSAL, STAGE_B_JOB, STAGE_B_PINS, STAGE_B_SYNC, STAGE_B_TRIAL,
                          canonical_job_store, command, digest, exclusively, git, job_path, onboarding,
                          workbook_bytes)


PILOT_REPOSITORY = 'ciahciach/pq-integration-sandbox'
PILOT_OWNER = 'ciahciach'


@dataclass(frozen=True)
class FinalResult:
    """Attestation from the trusted integration verifier, not a caller's proposal."""

    job: str
    revision: str
    report_sha256: str
    output_sha256: str
    copy: Path


@dataclass(frozen=True)
class Acceptance:
    owner: str
    result: FinalResult


@dataclass(frozen=True)
class Lease:
    token: str
    copy: Path


def checked_bytes(path: Path, sha256: str) -> bytes:
    if path != path.resolve(strict=True) or path.suffix.lower() != '.xlsx' or not path.is_file():
        raise ValueError('Use an unaliased XLSX workbook.')
    data = workbook_bytes(path)
    if digest(data) != sha256:
        raise ValueError('The workbook does not match the accepted SHA-256.')
    return data


class WorkbookGate:
    """Trusted local workflow boundary; all worktrees must use the same private store and workbook ID."""

    def __init__(self, store: Path, workbook: str, owner: str, current_revision: Callable[[], str],
                 final_result: Callable[[str], FinalResult], actor: Callable[[], str], *,
                 confirm_stopped: Callable[[Lease], bool] | None = None,
                 private: Callable[..., None] = lambda *paths: None):
        if (store != store.resolve(strict=True) or not store.is_dir() or not owner.strip()
                or not re.fullmatch(r'[a-z0-9][a-z0-9._/-]*', workbook)):
            raise ValueError('Use a canonical private store and configured workbook and owner identities.')
        self._store = store
        self._key = digest(f'structure:{workbook}'.encode())
        self._path = store / f'{self._key}.structure.sqlite3'
        self._owner = owner
        self._current_revision = current_revision
        self._final_result = final_result
        self._actor = actor
        self._confirm_stopped = confirm_stopped
        self._private = private
        private(store, self._path, store / f'{self._key}.lock.sqlite3')
        with self._db(write=True) as db:
            db.execute('CREATE TABLE IF NOT EXISTS accepted (id INTEGER PRIMARY KEY CHECK (id = 1), receipt TEXT NOT NULL)')
            db.execute('''CREATE TABLE IF NOT EXISTS lease (id INTEGER PRIMARY KEY CHECK (id = 1),
                          token TEXT NOT NULL, source TEXT NOT NULL, started INTEGER NOT NULL DEFAULT 0)''')

    @contextmanager
    def _db(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self._path)) as db, db:
            if write:
                db.execute('BEGIN IMMEDIATE')
            yield db

    @staticmethod
    def _accepted(db: sqlite3.Connection) -> Acceptance | None:
        row = db.execute('SELECT receipt FROM accepted').fetchone()
        if row is None:
            return None
        receipt = json.loads(row[0])
        result = receipt['result']
        result['copy'] = Path(result['copy'])
        return Acceptance(receipt['owner'], FinalResult(**result))

    def accepted(self) -> Acceptance | None:
        """Read the last acceptance for planning, even if stale or exclusively held."""
        with self._db() as db:
            return self._accepted(db)

    def _require_current(self, result: FinalResult) -> None:
        if not re.fullmatch(r'[0-9a-f]{40}', result.revision) or self._current_revision() != result.revision:
            raise ValueError('A managed merge made the workbook base stale; stop without promotion.')

    def candidate(self, job: str) -> FinalResult:
        """Identify the final report and output to present for explicit approval."""
        return self._final_result(job)

    def accept(self, job: str, report_sha256: str, output_sha256: str) -> Acceptance:
        """Record explicit approval by the authenticated owner of the displayed report and output hashes."""
        actor = self._actor()
        if actor != self._owner:
            raise ValueError('Only the workbook owner can accept a copy.')
        if not all(re.fullmatch(r'[0-9a-f]{64}', value) for value in (job, report_sha256, output_sha256)):
            raise ValueError('Accept the exact job, report SHA-256 and output SHA-256.')
        result = self.candidate(job)
        if (result.job, result.report_sha256, result.output_sha256) != (job, report_sha256, output_sha256):
            raise ValueError('The owner approval does not match the verified final report and output.')
        receipt = Acceptance(actor, result)
        with self._db(write=True) as db:
            if db.execute('SELECT 1 FROM lease').fetchone():
                raise ValueError('Cannot replace the accepted base while a writer holds the workbook.')
            self._private(result.copy)
            checked_bytes(result.copy, result.output_sha256)
            self._require_current(result)
            db.execute('INSERT OR REPLACE INTO accepted VALUES (1, ?)', (json.dumps(asdict(receipt), default=str),))
        return receipt

    def acquire(self, expected: Acceptance | None, source: Path) -> Lease:
        with self._db(write=True) as db:
            if db.execute('SELECT 1 FROM lease').fetchone():
                raise ValueError('The workbook already has a structural writer.')
            current = self._accepted(db)
            if current is None or current != expected or current.owner != self._owner:
                raise ValueError('Structural writing requires the current owner-accepted base.')
            self._private(source)
            checked_bytes(source, current.result.output_sha256)
            self._require_current(current.result)
            token = uuid4().hex
            db.execute('INSERT INTO lease (id, token, source) VALUES (1, ?, ?)', (token, str(source)))
        return Lease(token, self._copy(token))

    def _copy(self, token: str) -> Path:
        return self._store / f'structure-{token}' / 'workbook.xlsx'

    def _held(self, db: sqlite3.Connection, lease: Lease) -> tuple[Path, bool]:
        row = db.execute('SELECT source, started FROM lease WHERE token = ?', (lease.token,)).fetchone()
        if row is None or lease.copy != self._copy(lease.token):
            raise ValueError('This lease does not hold the workbook.')
        return Path(row[0]), bool(row[1])

    def write(self, lease: Lease, edit: Callable[[Path, Callable[[], None]], None]) -> None:
        """Run one trusted edit attempt. The adapter checks at each safe write boundary."""
        if self._confirm_stopped is None:
            raise ValueError('No qualified structural writer and stop verifier for this workbook.')

        def checkpoint() -> None:
            with self._db() as db:
                self._held(db, lease)
                current = self._accepted(db)
                assert current is not None
                self._require_current(current.result)

        def run() -> None:
            with self._db(write=True) as db:
                source, started = self._held(db, lease)
                if started:
                    raise ValueError('The lease already started an attempt; do not retry it.')
                current = self._accepted(db)
                assert current is not None
                self._private(source)
                data = checked_bytes(source, current.result.output_sha256)
                self._require_current(current.result)
                db.execute('UPDATE lease SET started = 1')
            lease.copy.parent.mkdir()
            with lease.copy.open('xb') as stream:
                stream.write(data)
            checkpoint()
            edit(lease.copy, checkpoint)
            checkpoint()

        exclusively(self._store, self._key, run)

    def release(self, lease: Lease) -> None:
        """Drop only this lease after affirmative stop evidence; never promote the working copy."""
        def finish() -> None:
            with self._db(write=True) as db:
                _, started = self._held(db, lease)
                if started and (self._confirm_stopped is None or self._confirm_stopped(lease) is not True
                                or lease.copy.with_name('~$' + lease.copy.name).exists()):
                    raise ValueError('Write stop is unconfirmed; the workbook remains held.')
                db.execute('DELETE FROM lease WHERE token = ?', (lease.token,))

        exclusively(self._store, self._key, finish)


def stage_b_result(store: Path, job: str) -> FinalResult:
    """Load the final A-to-B receipt written by the pinned integration procedure."""
    if job != STAGE_B_JOB:
        raise ValueError('Only the final stage B report is eligible for pilot acceptance.')
    report = json.loads(job_path(store, job, '.verified').read_bytes())
    attempt = json.loads(job_path(store, job, '.started').read_bytes())
    expected = {**STAGE_B_PINS, 'job': job, 'repository': PILOT_REPOSITORY, 'pr': 11,
                'merge_sha': 'e51a54cf09b429e117ac343767027fe05db0306e', 'mode': 'synthetic',
                'evidence_class': 'native-desktop', 'verification': 'verified', 'acceptance': 'not-accepted',
                'sync_sha256': STAGE_B_SYNC, 'procedure_qualification': STAGE_B_TRIAL,
                'save_process_exit': 'normal', 'readback_process_exit': 'normal'}
    checks = {'copy_only': True, 'independent_readback': True, 'm_matches': True, 'load_wiring_preserved': True,
              'base_unchanged': True, 'refresh': False, 'macros': False, 'links_updated': False}
    if (any(report.get(key) != value for key, value in expected.items())
            or any(report['checks'].get(key) is not value for key, value in checks.items())
            or not re.fullmatch(r'[0-9a-f]{32}', attempt['attempt']) or report['attempt'] != attempt['attempt']
            or report['output_version'] != f'pq-{attempt["attempt"]}' or not report['verified_markdown'].strip()):
        raise ValueError('No matching verified stage B report and attempt.')
    return FinalResult(job, str(STAGE_B_PINS['source_sha']), digest(report['verified_markdown'].encode('utf-8')),
                       report['output_sha256'], Path(attempt['copy']))


def pilot_managed_revision(repo: Path, head: str) -> str:
    """Resolve the most recent mainline change to the pilot's only managed logic artifact."""
    if (not re.fullmatch(r'[0-9a-f]{40}', head)
            or git(repo, 'rev-parse', '--is-shallow-repository').strip() != b'false'):
        raise ValueError('Resolve the managed revision from an exact head and complete Git history.')
    revision = git(repo, 'log', '--first-parent', '--no-patch', '-1',
                   '--format=%H', head, '--', f':(top,literal){PROPOSAL}').decode().strip()
    if not re.fullmatch(r'[0-9a-f]{40}', revision):
        raise ValueError('The current managed workbook revision could not be established.')
    return revision


def open_pilot_gate(repo: Path) -> WorkbookGate:
    """Use the shared Windows store, not worktree-local or caller-selected lock state."""
    store = canonical_job_store()
    pilot = onboarding()
    pilot.storage_path(repo, store)

    def current() -> str:
        ref = f'repos/{PILOT_REPOSITORY}/git/ref/heads/main'
        head = command('gh', 'api', '--hostname', 'github.com', ref, '--jq', '.object.sha').decode().strip()
        if not re.fullmatch(r'[0-9a-f]{40}', head):
            raise ValueError('GitHub did not return an exact main commit.')
        try:
            git(repo, 'cat-file', '-e', f'{head}^{{commit}}')
        except ValueError:
            # Fetch objects only. Never update the worktree, index, or branch refs.
            git(repo, 'fetch', '--no-tags', '--no-write-fetch-head', '--no-recurse-submodules',
                f'https://github.com/{PILOT_REPOSITORY}.git', head)
        return pilot_managed_revision(repo, head)

    def result(job: str) -> FinalResult:
        pilot.require_private(job_path(store, job, '.verified'), job_path(store, job, '.started'))
        return stage_b_result(store, job)

    def actor() -> str:
        return command('gh', 'api', '--hostname', 'github.com', 'user', '--jq', '.login').decode().strip()

    return WorkbookGate(store, f'{PILOT_REPOSITORY}/52', PILOT_OWNER, current, result, actor,
                        private=pilot.require_private)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--repo', type=Path, required=True, help='Local sandbox Git worktree.')
    commands = cli.add_subparsers(dest='action', required=True)
    for action in ('inspect', 'accept'):
        sub = commands.add_parser(action)
        sub.add_argument('--job', required=True)
        if action == 'accept':
            sub.add_argument('--report-sha256', required=True)
            sub.add_argument('--output-sha256', required=True)
    args = cli.parse_args()
    try:
        gate = open_pilot_gate(args.repo.resolve(strict=True))
        if args.action == 'inspect':
            result = gate.candidate(args.job)
        else:
            accepted = gate.accept(args.job, args.report_sha256, args.output_sha256)
            print(f'Accepted by {accepted.owner}. No structural write lease granted.')
            result = accepted.result
        print(f'Job: {result.job}\nReport SHA-256: {result.report_sha256}\nOutput SHA-256: {result.output_sha256}')
    except Exception as error:
        if type(error) is ValueError:
            sys.exit(f'Blocked: {error}')
        sys.exit(f'Blocked ({type(error).__name__}). Inspect the private job state.')


if __name__ == '__main__':
    main()
