import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import excel_pq_job as workflow
from test_excel_pq_job import MERGE, PLAN, FixtureDesktop


class OrdinaryStartTest(unittest.TestCase):
    def test_public_start_claims_saves_and_reopens_then_publish_only_reads(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            repo, state, sync_store = (root / name for name in ('repo', 'state', 'sync'))
            for folder in (repo, state, sync_store):
                folder.mkdir()
            base = repo / 'input.xlsx'
            base.write_bytes(b'base')
            sha256 = workflow.digest(b'base')
            proposal = b'proposal'
            plan = workflow.IntegrationPlan(PLAN.issue, PLAN.source_sha, workflow.digest(proposal), sha256, sha256)
            job = workflow.register(state, MERGE, plan, {'maintainer'})
            assert job is not None
            sync = {'workbook': base.name, 'schema': 1, 'versionSha256': sha256, 'manifestSha256': 'a' * 64}
            sync_path = sync_store / 'sync.json'
            sync_bytes = json.dumps(sync).encode()
            sync_path.write_bytes(sync_bytes)

            work = root / 'kilo' / 'pq-pilot-fixture'
            store = work / 'private'
            claim = state / f'{job}.started.json'
            test = self

            class StartDesktop(FixtureDesktop):
                def save(self, path: Path, input_sha256: str) -> workflow.Observation:
                    test.assertEqual(json.loads(claim.read_bytes())['copy'], str(path))
                    test.assertTrue(path.is_relative_to(store))
                    test.assertEqual(path.read_bytes(), b'base')
                    test.assertEqual(input_sha256, sha256)
                    return super().save(path, input_sha256)

                def reopen(self, path: Path, saved_sha256: str) -> workflow.Observation:
                    test.assertEqual(self.saves, 1)
                    test.assertEqual(json.loads(claim.read_bytes())['copy'], str(path))
                    test.assertEqual(saved_sha256, workflow.digest(b'saved'))
                    return super().reopen(path, saved_sha256)

                def recover_readback(self, path: Path, saved_sha256: str) -> workflow.Observation:
                    raise AssertionError('Ordinary start must not use recovery readback')

            desktop = StartDesktop()
            onboarding = workflow.onboarding()
            pilot = SimpleNamespace(
                MAX_XML=onboarding.MAX_XML, read_bounded=onboarding.read_bounded, repo_path=onboarding.repo_path,
                write_once=onboarding.write_once,
                require_private=lambda *paths: None, storage_path=lambda _, path: path,
                verified_export=lambda *args: (sync, {'power-query.json': b'reviewed'}),
                create_pilot_workspace=lambda _: (work, work / 'fixture', store),
            )
            windows = MagicMock(wraps=os)
            windows.name = 'nt'
            git_results = {
                ('rev-parse', '--show-toplevel'): str(repo).encode(),
                ('ls-files', '--', ':(literal)input.xlsx'): b'',
                ('check-ignore', '--', 'input.xlsx'): b'input.xlsx\n',
                ('rev-parse', '--verify', f'{plan.source_sha}^{{commit}}'): plan.source_sha.encode(),
                ('show', f'{plan.source_sha}:{workflow.PROPOSAL}'): proposal,
            }

            def cli(*args: str) -> str:
                output, errors = StringIO(), StringIO()
                argv = ['excel_pq_job.py', '--state', str(state), *args, '--job', job]
                with patch.object(sys, 'argv', argv), redirect_stdout(output), redirect_stderr(errors):
                    try:
                        workflow.main()
                    except SystemExit as error:
                        self.fail(f'CLI exited with {error.code}: {errors.getvalue()}')
                return output.getvalue()

            with (patch.object(workflow, 'os', windows),
                  patch.object(workflow, 'canonical_job_store', return_value=state),
                  patch.object(workflow, 'R1_INPUT_SHA256', sha256),
                  patch.object(workflow, 'NATIVE_RETRY_QUALIFICATION', None),
                  patch.object(workflow, 'git', side_effect=lambda _, *args: git_results[args]),
                  patch.object(workflow, 'onboarding', return_value=pilot),
                  patch.object(workflow, 'version', return_value='fixture'),
                  patch.object(workflow, 'select_qualification', return_value=desktop.qualification),
                  patch.object(workflow.tempfile, 'gettempdir', return_value=directory),
                  patch.object(workflow, 'command', side_effect=AssertionError('Unexpected external command')),
                  patch.object(workflow, 'PilotDesktop', return_value=desktop) as create_desktop):
                report = cli('start', '--issue', str(plan.issue), '--repo', str(repo), '--input', str(base),
                             '--sync-store', str(sync_store), '--baseline', 'baseline', '--controlled-one-writer')
                create_desktop.assert_called_once_with(pilot, work, plan, desktop.qualification,
                                                       allow_forced_cleanup=False)
                self.assertIn('| Verification | simulated |', report)
                self.assertIn('portable-simulation', report)
                self.assertIn('not-accepted', report)
                self.assertIn(workflow.digest(b'saved'), report)
                self.assertEqual((desktop.saves, desktop.reopens), (1, 1))
                copy = Path(json.loads(claim.read_bytes())['copy'])
                verified = state / f'{job}.verified.json'
                mtimes = {path: path.stat().st_mtime_ns for path in (copy, verified)}

                self.assertEqual(cli('publish'), report)
                self.assertEqual((desktop.saves, desktop.reopens), (1, 1))
                self.assertEqual(copy.read_bytes(), b'saved')
                self.assertEqual({path: path.stat().st_mtime_ns for path in mtimes}, mtimes)
                self.assertEqual(base.read_bytes(), b'base')
                self.assertEqual(sync_path.read_bytes(), sync_bytes)
