"""PQ process lifecycle, public diagnostics and R1 Git pinning checks, without Office."""

from hashlib import sha256
import json
from shutil import copytree
import subprocess
import time

from pq_failure_fixture import FailureFixture, PRIVATE, R1_CODE


class StartOnlyQualification(FailureFixture):
    def run_probe(self, scenario, *expected):
        args, env = self.invocation(scenario)
        result = subprocess.run(args, env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 1)
        self.assertNotIn(PRIVATE, result.stdout + result.stderr)
        self.assertIn('Traceback', result.stderr)
        for message in expected:
            self.assertIn(message, result.stderr)
        log = self.work / 'identity.log'
        self.assertTrue(log.is_file())
        log.unlink()

    def test_start_only_reports_read_failure_policy_rejection_and_exit_separately(self):
        for scenario, state, exit_status in (
                ('read-error', 'read did not produce a usable result', 'confirmed normal'),
                ('rejected', 'was read and rejected by the runtime policy', 'confirmed normal'),
                ('cleanup', 'read did not produce a usable result', 'forced cleanup'),
                ('cleanup-rejected', 'was read and rejected by the runtime policy', 'forced cleanup'),
                ('unconfirmed', 'was read and rejected by the runtime policy', 'unconfirmed')):
            with self.subTest(scenario=scenario):
                self.run_probe(scenario, state, f'Excel exit: {exit_status}')

    def test_timeout_does_not_publish_raw_child_streams_or_claim_normal_exit(self):
        self.run_probe('timeout', 'timeout', 'Excel exit: unconfirmed', 'read start-only runtime state')
        self.assertTrue((self.work / 'reading').is_file())


class R1FailureQualification(FailureFixture):
    def test_r1_supervisor_reports_real_worker_failure_and_missing_evidence(self):
        repo = self.root / 'repo'
        sources = repo / 'scripts'
        sources.mkdir(parents=True)
        data = (self.root / 'base.xlsx').read_bytes()
        input_sha = sha256(data).hexdigest()
        code = {}
        for name in R1_CODE:
            raw = (self.root / 'runner' / name).read_bytes()
            (sources / name).write_bytes(raw)
            code[name] = sha256(raw).hexdigest()

        def git(*args):
            return subprocess.check_output(['git', '-c', 'core.autocrlf=false', *args], cwd=repo,
                                           stderr=subprocess.PIPE, timeout=15).decode().strip()

        git('init')
        git('add', 'scripts')
        git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
            '-c', 'commit.gpgsign=false', '-c', f'core.hooksPath={repo / "unused-hooks"}', 'commit', '-m', 'Fixture')
        revision = git('rev-parse', 'HEAD')
        trial = 'e24-125-a1-r1-noop-d01'
        for index, (scenario, reason) in enumerate((('r1-save', 'save_evidence_missing'),
                                                    ('r1-exit', 'normal_exit_evidence_missing'),
                                                    ('r1-denied', 'evidence_read_denied'))):
            with self.subTest(scenario=scenario):
                self.work = self.root / 'kilo' / f'pq-pilot-{index:032x}'
                copytree(self.root / 'runner', self.work / 'runner')
                for name in ('fixture/base.xlsx', 'noop/workbook.xlsx'):
                    path = self.work / name
                    path.parent.mkdir()
                    path.write_bytes(data)
                manifest = json.dumps({'trial': trial, 'revision': revision, 'input_sha256': input_sha,
                                       'code': code}).encode()
                (self.work / 'qualification-input.json').write_bytes(manifest)
                claim = {'trial': trial, 'workspace': self.work.name, 'manifest_sha256': sha256(manifest).hexdigest()}
                for folder in (self.work, self.work.parent):
                    (folder / f'{trial}.claim.json').write_text(json.dumps(claim), encoding='utf-8')
                (self.work / 'report.json').write_text(json.dumps({'phases': {'plan': {
                    'plan': {'baseSha256': input_sha}, 'approved': True, 'afterM': '#table(type table [N = number], {{2}})'
                }}}), encoding='utf-8')
                args, env = self.invocation(scenario, 'r1')
                result = subprocess.run(args, env=env, capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 1)
                self.assertIn(f'qualification evidence: {reason}', result.stderr)
                self.assertNotIn(PRIVATE, result.stdout + result.stderr)
                self.assertTrue((self.work / 'r1-noop.process').is_file())
                self.assertEqual((self.work / 'r1-noop.saved').is_file(), scenario != 'r1-save')
                self.assertFalse((self.work / 'r1-noop.exit').exists())


class SupervisorInterruption(FailureFixture):
    def wait_for(self, ready):
        deadline = time.monotonic() + 8
        while not ready():
            self.assertLess(time.monotonic(), deadline, 'Timed out waiting for synthetic worker')
            time.sleep(0.02)

    def test_detaching_log_reader_does_not_stop_supervisor_or_discard_result(self):
        args, env = self.invocation('detach')
        result = self.work / 'supervisor.result'
        log = self.work / 'identity.log'
        with result.open('wb') as output, subprocess.Popen(args, env=env, stdout=output, stderr=output) as supervisor:
            try:
                self.wait_for((self.work / 'reading').is_file)
                with log.open('rb') as viewer:
                    self.assertIn(b'read start-only runtime state', viewer.read())
                self.assertIsNone(supervisor.poll())
            finally:
                (self.work / 'release').touch()
            self.assertEqual(supervisor.wait(timeout=15), 1)
        self.assertIn(b'verified normal Excel process exit', log.read_bytes())
        self.assertIn(b'was read and rejected', result.read_bytes())
        self.assertNotIn(PRIVATE.encode(), result.read_bytes())

    def test_supervisor_interrupted_before_process_receipt_blocks_restart_and_retry(self):
        args, env = self.invocation('interrupt', 'start')
        with subprocess.Popen(args, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as supervisor:
            try:
                self.wait_for((self.work / 'reading').is_file)
                self.assertEqual(len(list(self.work.glob('save-*.invoked'))), 1)
                self.assertEqual(len(list((self.root / 'state').glob('*.started.json'))), 1)
                self.assertFalse(list(self.work.glob('*.process')))
            finally:
                supervisor.kill()
                supervisor.wait(timeout=10)
                (self.work / 'release').touch()
        log, = self.work.glob('save-*.log')
        self.wait_for(lambda: b"RuntimeError: '" + PRIVATE.encode() in log.read_bytes())
        for operation, expected in (('start', 'already started'), ('retry', 'process identity or exit evidence')):
            args, env = self.invocation('interrupt', operation)
            blocked = subprocess.run(args, env=env, capture_output=True, text=True, timeout=15)
            self.assertEqual(blocked.returncode, 1)
            self.assertIn(expected, blocked.stderr)
            self.assertNotIn('confirmed normal', blocked.stderr)
        self.assertFalse(list(self.work.glob('*.process')))
        self.assertFalse(list((self.root / 'state').glob('*.retry-*.json')))
