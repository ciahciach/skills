"""Exercise structural admission on disposable copies without opening Excel."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest

from excel_pq_job import PROPOSAL, STAGE_B_JOB, STAGE_B_PINS, STAGE_B_SYNC, STAGE_B_TRIAL, command, digest, git, job_path
from excel_structure import FinalResult, Lease, WorkbookGate, pilot_managed_revision, stage_b_result


class StructuralWorkflow(unittest.TestCase):
    def setUp(self):
        store = TemporaryDirectory()
        self.addCleanup(store.cleanup)
        self.store = Path(store.name).resolve()
        self.source = self.store / 'verified.xlsx'
        self.source.write_bytes(b'verified workbook bytes')
        self.revision = 'a' * 40
        self.actor = 'owner'
        self.stopped = False
        self.report = FinalResult('b' * 64, self.revision, digest(b'report B'),
                                  digest(b'verified workbook bytes'), self.source)
        self.gate = self.open_gate()

    def open_gate(self):
        return WorkbookGate(self.store, 'logical-workbook', 'owner', lambda: self.revision, lambda _: self.report,
                            lambda: self.actor, confirm_stopped=lambda _: self.stopped)

    def accept(self):
        return self.gate.accept(self.report.job, self.report.report_sha256, self.report.output_sha256)

    def test_owner_accepts_then_a_separate_claim_allows_write_only_on_a_new_copy(self):
        accepted = self.accept()
        self.assertEqual((accepted.owner, accepted.result), ('owner', self.report))
        lease = self.open_gate().acquire(accepted, self.source)

        def edit(copy, checkpoint):
            checkpoint()
            self.assertNotEqual(copy, self.source)
            self.assertEqual(copy.read_bytes(), b'verified workbook bytes')
            copy.write_bytes(b'changed structure')

        self.gate.write(lease, edit)
        self.stopped = True
        self.gate.release(lease)
        self.assertEqual(lease.copy.read_bytes(), b'changed structure')
        self.assertEqual(self.source.read_bytes(), b'verified workbook bytes')
        self.assertEqual(self.gate.accepted(), accepted)

    def test_only_owner_can_accept_exact_report_and_exact_bytes(self):
        self.actor = 'operator'
        with self.assertRaisesRegex(ValueError, 'Only the workbook owner'):
            self.accept()
        self.actor = 'owner'
        with self.assertRaisesRegex(ValueError, 'verified final report'):
            self.gate.accept(self.report.job, '0' * 64, self.report.output_sha256)
        with self.assertRaisesRegex(ValueError, 'owner-accepted'):
            self.gate.acquire(None, self.source)
        self.source.write_bytes(b'replacement at same path')
        with self.assertRaisesRegex(ValueError, 'accepted SHA-256'):
            self.accept()
        self.assertIsNone(self.gate.accepted())

    def test_hash_is_rechecked_at_acquisition_and_again_before_write(self):
        accepted = self.accept()
        pristine = self.source.read_bytes()
        self.source.write_bytes(b'replacement before claim')
        with self.assertRaisesRegex(ValueError, 'accepted SHA-256'):
            self.gate.acquire(accepted, self.source)
        self.source.write_bytes(pristine)
        lease = self.gate.acquire(accepted, self.source)
        self.source.write_bytes(b'replacement after claim')
        with self.assertRaisesRegex(ValueError, 'accepted SHA-256'):
            self.gate.write(lease, lambda *_: self.fail('write adapter reached'))
        self.assertFalse(lease.copy.exists())

    def test_competing_worktrees_share_a_claim_even_on_distinct_copies(self):
        accepted = self.accept()
        contender = self.open_gate()
        other_tree = self.store / 'other-worktree'
        other_tree.mkdir()
        other = other_tree / self.source.name
        other.write_bytes(self.source.read_bytes())
        lease = self.gate.acquire(accepted, self.source)
        self.assertEqual(contender.accepted(), accepted)
        with self.assertRaisesRegex(ValueError, 'already has a structural writer'):
            contender.acquire(accepted, other)
        with self.assertRaisesRegex(ValueError, 'does not hold'):
            contender.release(Lease('0' * 32, lease.copy))
        self.gate.release(lease)
        self.assertNotEqual(contender.acquire(accepted, other), lease)

    def test_new_managed_merge_refuses_old_acceptance_and_stops_writer_without_promotion(self):
        accepted = self.accept()
        lease = self.gate.acquire(accepted, self.source)

        def edit(copy, checkpoint):
            copy.write_bytes(b'left in private storage')
            self.revision = 'c' * 40
            checkpoint()
            self.fail('continued after the managed merge')

        with self.assertRaisesRegex(ValueError, 'stale'):
            self.gate.write(lease, edit)
        with self.assertRaisesRegex(ValueError, 'already has a structural writer'):
            self.open_gate().acquire(accepted, self.source)
        with self.assertRaisesRegex(ValueError, 'unconfirmed'):
            self.gate.release(lease)
        self.stopped = True
        self.gate.release(lease)
        self.assertEqual(lease.copy.read_bytes(), b'left in private storage')
        self.assertEqual(self.gate.accepted(), accepted)
        with self.assertRaisesRegex(ValueError, 'stale'):
            self.accept()
        with self.assertRaisesRegex(ValueError, 'stale'):
            self.gate.acquire(accepted, self.source)

    def test_error_or_timeout_leaves_base_and_claim_unchanged(self):
        accepted = self.accept()
        for error in (RuntimeError, TimeoutError):
            with self.subTest(error=error):
                self.stopped = False
                lease = self.gate.acquire(accepted, self.source)

                def edit(copy, checkpoint):
                    with self.assertRaisesRegex(ValueError, 'in progress'):
                        self.open_gate().release(lease)
                    raise error('uncertain write')

                with self.assertRaises(error):
                    self.gate.write(lease, edit)
                self.assertEqual(self.gate.accepted(), accepted)
                with self.assertRaisesRegex(ValueError, 'already has a structural writer'):
                    self.open_gate().acquire(accepted, self.source)
                with self.assertRaisesRegex(ValueError, 'do not retry'):
                    self.gate.write(lease, lambda *_: self.fail('duplicate write'))
                with self.assertRaisesRegex(ValueError, 'unconfirmed'):
                    self.gate.release(lease)
                self.stopped = True
                self.gate.release(lease)

    def test_concurrent_acquisition_yields_exactly_one_lease(self):
        accepted = self.accept()
        gates = [self.open_gate(), self.open_gate()]
        ready = Barrier(len(gates), timeout=5)

        def acquire(gate: WorkbookGate) -> Lease | None:
            ready.wait()
            try:
                return gate.acquire(accepted, self.source)
            except ValueError as error:
                self.assertIn('already has a structural writer', str(error))
                return None

        with ThreadPoolExecutor(max_workers=len(gates)) as pool:
            self.assertEqual(sum(lease is not None for lease in pool.map(acquire, gates)), 1)

    def test_reacquisition_checks_latest_accepted_base(self):
        old = self.accept()
        lease = self.gate.acquire(old, self.source)
        self.gate.release(lease)
        self.revision = 'c' * 40
        new_copy = self.store / 'latest.xlsx'
        new_copy.write_bytes(b'different result')
        self.report = replace(self.report, job='c' * 64, copy=new_copy, revision=self.revision,
                              report_sha256=digest(b'new report'), output_sha256=digest(b'different result'))
        new = self.accept()
        with self.assertRaisesRegex(ValueError, 'current owner-accepted base'):
            self.gate.acquire(old, self.source)
        self.gate.acquire(new, new_copy)

    def test_pilot_accepts_only_final_verified_stage_b_evidence(self):
        attempt = '1' * 32
        job_path(self.store, STAGE_B_JOB, '.started').write_text(
            json.dumps({'copy': str(self.source), 'attempt': attempt}), encoding='utf-8')
        report = {**STAGE_B_PINS, 'job': STAGE_B_JOB, 'repository': 'ciahciach/pq-integration-sandbox', 'pr': 11,
                  'merge_sha': 'e51a54cf09b429e117ac343767027fe05db0306e', 'mode': 'synthetic',
                  'evidence_class': 'native-desktop', 'verification': 'verified', 'acceptance': 'not-accepted',
                  'sync_sha256': STAGE_B_SYNC, 'procedure_qualification': STAGE_B_TRIAL,
                  'save_process_exit': 'normal', 'readback_process_exit': 'normal',
                  'output_version': f'pq-{attempt}', 'attempt': attempt, 'output_sha256': self.report.output_sha256,
                  'verified_markdown': 'Final report\n',
                  'checks': {'copy_only': True, 'independent_readback': True, 'm_matches': True,
                             'load_wiring_preserved': True, 'base_unchanged': True, 'refresh': False,
                             'macros': False, 'links_updated': False}}
        path = job_path(self.store, STAGE_B_JOB, '.verified')
        self.revision = str(STAGE_B_PINS['source_sha'])
        gate = WorkbookGate(self.store, 'pilot', 'owner', lambda: self.revision,
                            lambda job: stage_b_result(self.store, job), lambda: self.actor)
        with self.assertRaisesRegex(ValueError, 'final stage B'):
            gate.accept(str(STAGE_B_PINS['predecessor_job']), digest(b'Final report\n'), self.report.output_sha256)
        path.write_text(json.dumps({**report, 'evidence_class': 'portable-simulation'}), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'verified stage B'):
            gate.candidate(STAGE_B_JOB)
        path.write_text(json.dumps(report), encoding='utf-8')
        candidate = gate.candidate(STAGE_B_JOB)
        self.assertEqual(candidate.report_sha256, digest(b'Final report\n'))
        accepted = gate.accept(STAGE_B_JOB, candidate.report_sha256, self.report.output_sha256)
        self.assertEqual(accepted.result.copy, self.source)
        lease = gate.acquire(accepted, self.source)
        with self.assertRaisesRegex(ValueError, 'No qualified structural writer'):
            gate.write(lease, lambda *_: self.fail('unqualified write adapter reached'))
        self.assertFalse(lease.copy.exists())
        gate.release(lease)

    def test_only_mainline_merges_of_managed_logic_change_pilot_revision(self):
        repo = self.store / 'repo'
        repo.mkdir()

        def commit(mark: int, branch: str, path: str, data: str, parents: str = '') -> str:
            return (f'commit refs/heads/{branch}\nmark :{mark}\ncommitter Fixture <fixture@example.invalid> '
                    f'{1000000000 + mark} +0000\ndata 0\n{parents}'
                    f'M 100644 inline {path}\ndata {len(data)}\n{data}\n\n')

        git(repo, 'init', '-b', 'main')
        stream = ''.join((
            commit(1, 'main', PROPOSAL, 'initial M'),
            commit(2, 'docs', 'README.md', 'not managed logic', 'from :1\n'),
            commit(3, 'main', 'README.md', 'not managed logic', 'from :1\nmerge :2\n'),
            commit(4, 'query', PROPOSAL, 'new M', 'from :3\n'),
            commit(5, 'main', PROPOSAL, 'new M', 'from :3\nmerge :4\n'),
            commit(6, 'revert', PROPOSAL, 'initial M', 'from :5\n'),
            commit(7, 'main', PROPOSAL, 'initial M', 'from :5\nmerge :6\n'),
            'get-mark :1\nget-mark :3\nget-mark :5\nget-mark :7\n',
        ))
        base, docs, query, revert = command('git', 'fast-import', '--quiet', cwd=repo,
                                            data=stream.encode()).decode().splitlines()
        self.revision = base
        self.report = replace(self.report, revision=self.revision)
        head = self.revision
        gate = WorkbookGate(self.store, 'logical-workbook', 'owner', lambda: pilot_managed_revision(repo, head),
                            lambda _: self.report, lambda: self.actor, confirm_stopped=lambda _: self.stopped)
        accepted = gate.accept(self.report.job, self.report.report_sha256, self.report.output_sha256)
        lease = gate.acquire(accepted, self.source)

        def edit(copy, checkpoint):
            nonlocal head
            head = docs
            checkpoint()
            head = query
            self.assertEqual(pilot_managed_revision(repo, head), head)
            head = revert
            self.assertEqual(pilot_managed_revision(repo, head), head)

        with self.assertRaisesRegex(ValueError, 'stale'):
            gate.write(lease, edit)


if __name__ == '__main__':
    unittest.main()
