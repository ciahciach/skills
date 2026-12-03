import json
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict
from importlib import import_module
from io import BytesIO, StringIO, TextIOWrapper
import multiprocessing
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
from zipfile import ZipFile

import excel_pq_job as workflow
import excel_pq_desktop as native
from excel_pq_job import (IntegrationPlan, MergeReceipt, Observation, UnresolvedDesktop, VerifiedInput,
                          digest, intake, markdown, publish, register, select_qualification, start)


PLAN = IntegrationPlan(57, '1' * 40, '2' * 64, 'fixture-v1', '3' * 64)
MERGE = MergeReceipt('owner/repo', 12, '4' * 40, 'maintainer', 'main')


class FixtureDesktop:
    qualification = 'fixture-only'
    environment = 'portable fixture'
    evidence_class = 'portable-simulation'

    def __init__(self):
        self.saves = 0
        self.reopens = 0
        self.wiring = ('Sheet1!B5:B6', 'Connection')
        self.formulas = {'Loaded': 'new', 'Neighbor': 'unchanged'}

    def preflight(self, base, proposal):
        return self.formulas.copy(), ('Sheet1!B5:B6', 'Connection')

    def save(self, copy, input_sha256):
        self.saves += 1
        copy.write_bytes(b'saved')
        return Observation('save-session', digest(b'saved'), False, False, False)

    def reopen(self, copy, saved_sha256):
        self.reopens += 1
        return Observation('read-session', digest(copy.read_bytes()), False, False, False,
                           True, self.formulas, self.wiring)

    def verify_package(self, base, result, folder):
        if result != b'saved':
            raise ValueError('Invalid fixture copy')
        return ['workbookView.xWindow']

    def verify_retry_base(self, base):
        pass

    def confirm_stopped(self, copy) -> str | None:
        return None

    def recover_readback(self, copy, saved_sha256):
        return self.reopen(copy, saved_sha256)


def save_in_other_checkout(checkout, state, job, inputs, saving, release, result):
    os.chdir(checkout)

    class WaitingDesktop(FixtureDesktop):
        def save(self, copy, input_sha256):
            saving.set()
            if not release.wait(10):
                raise RuntimeError('Test did not release the writer')
            return super().save(copy, input_sha256)

    desktop = WaitingDesktop()
    report = start(state, job, 57, inputs, checkout / 'first.xlsx', desktop, single_writer=True)
    result.put((report['output_sha256'], desktop.saves))


def compete_in_checkout(checkout, state, job, inputs, result):
    os.chdir(checkout)
    desktop = FixtureDesktop()
    try:
        start(state, job, 57, inputs, checkout / 'second.xlsx', desktop, single_writer=True)
    except ValueError as error:
        result.put((str(error), desktop.saves))


class IntegrationJobTest(unittest.TestCase):
    def test_stage_b_trial_rejects_unrelated_job_before_any_workbook_access(self):
        with TemporaryDirectory() as directory:
            state = Path(directory).resolve()
            plan = IntegrationPlan(10, '1' * 40, '2' * 64, 'fixture-v2', '3' * 64, '4' * 64)
            job = register(state, MERGE, plan, {'maintainer'})
            assert job is not None
            with (patch.object(workflow, 'workbook_bytes') as read,
                  self.assertRaisesRegex(ValueError, 'pinned stage B job')):
                workflow.run_desktop(state, job, 10, state, state / 'a.xlsx', state, 'baseline', True,
                                     qualify_stage_b=True)
            read.assert_not_called()
            self.assertFalse((state / f'{job}.started.json').exists())

    def test_stage_b_worker_permit_is_bound_to_one_destination_and_consumed_once(self):
        with TemporaryDirectory() as directory:
            state = Path(directory).resolve()
            destination = state / 'b.xlsx'
            job = workflow.STAGE_B_JOB
            input_sha = str(native.STAGE_B_PINS['input_sha256'])
            (state / f'{job}.started.json').write_text(json.dumps({'attempt': 'test', 'copy': str(destination)}),
                                                       encoding='utf-8')
            (state / f'{job}.stage-b-permit.json').write_text(json.dumps({
                'attempt': 'test', 'copy': str(destination), 'host': 'fixture',
                'input_sha256': input_sha,
            }), encoding='utf-8')
            with (patch.object(workflow, 'canonical_job_store', return_value=state),
                  patch.object(workflow.onboarding(), 'require_private'),
                  patch.object(native, 'import_module', return_value=SimpleNamespace(GetComputerName=lambda: 'fixture'))):
                with self.assertRaisesRegex(ValueError, 'canonical attempt'):
                    native.authorize_stage_b_phase('save', state / 'different.xlsx', input_sha)
                native.authorize_stage_b_phase('save', destination, input_sha)
                with self.assertRaises(FileExistsError):
                    native.authorize_stage_b_phase('save', destination, input_sha)

    def test_handoff_requires_publication_on_main_and_the_exact_ignored_local_copy(self):
        with TemporaryDirectory() as directory:
            repo = Path(directory).resolve()
            state = repo / 'state'
            state.mkdir()

            def git(*args):
                return workflow.git(repo, *args).decode().strip()

            def commit(message):
                git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                    '-c', 'commit.gpgsign=false', 'commit', '--allow-empty', '-m', message)
                return git('rev-parse', 'HEAD')

            git('init', '--initial-branch=main')
            (repo / '.gitignore').write_text('*.xlsx\n', encoding='utf-8')
            git('add', '.gitignore')
            source = commit('Prepare base')
            a_merge = commit('Authorize A')
            a_job = register(state, MergeReceipt('owner/repo', 12, a_merge, 'maintainer', 'main'),
                             PLAN, {'maintainer'})
            assert a_job is not None
            output = b'fixture output A'
            version = 'pq-' + '1' * 32
            local = repo / 'a.xlsx'
            report = {**asdict(PLAN), 'job': a_job, 'repository': 'owner/repo', 'pr': 12,
                      'merge_sha': a_merge, 'output_version': version, 'output_sha256': digest(output),
                      'mode': 'synthetic', 'evidence_class': 'native-desktop', 'verification': 'verified',
                      'acceptance': 'not-accepted', 'attempt': '1' * 32, 'sync_sha256': '5' * 64,
                      'checks': {'copy_only': True, 'independent_readback': True, 'm_matches': True,
                                 'load_wiring_preserved': True, 'base_unchanged': True, 'refresh': False,
                                 'macros': False, 'links_updated': False},
                      **dict.fromkeys(('environment', 'qualification', 'procedure_qualification', 'eligibility',
                                       'save_evidence', 'reopen_evidence', 'package_evidence', 'save_process_exit',
                                       'readback_process_exit', 'load_destinations', 'connection_queries',
                                       'data_model_present'), 'test fixture, not a desktop run')}
            report['verified_markdown'] = markdown(report)
            (state / f'{a_job}.verified.json').write_text(json.dumps(report), encoding='utf-8')
            early_merge = commit('Authorize B before proof')
            early_plan = IntegrationPlan(59, a_merge, '2' * 64, version, digest(output), predecessor_job=a_job)
            early_job = register(state, MergeReceipt('owner/repo', 14, early_merge, 'maintainer', 'main'),
                                 early_plan, {'maintainer'})
            assert early_job is not None
            proof = repo / 'excel/integration-evidence' / f'{a_job}.md'
            proof.parent.mkdir(parents=True)
            proof.write_text(publish(state, a_job, markdown), encoding='utf-8')
            git('add', proof.relative_to(repo).as_posix())
            publication = commit('Publish evidence A')
            marker = repo / workflow.MANIFEST.format(pr=13)
            marker.parent.mkdir()
            proposal = repo / workflow.PROPOSAL
            proposal.write_bytes(b'reviewed proposal B')
            git('add', workflow.PROPOSAL)
            b_source = commit('Land proposal B')
            b_plan = IntegrationPlan(58, b_source, digest(proposal.read_bytes()), version, digest(output),
                                     predecessor_job=a_job)
            marker.write_text(json.dumps(asdict(b_plan)), encoding='utf-8')
            git('add', marker.relative_to(repo).as_posix())
            b_merge = commit('Authorize B')
            actual = workflow.command
            remote_main = source

            def transport(*args, **kwargs):
                if args[:2] == ('gh', 'pr'):
                    return json.dumps({'number': 13, 'state': 'MERGED', 'baseRefName': 'main',
                                       'mergeCommit': {'oid': b_merge},
                                       'mergedBy': {'login': 'maintainer', 'is_bot': False}}).encode()
                if args[:3] == ('gh', 'api', '--paginate'):
                    return json.dumps([[{'filename': workflow.MANIFEST.format(pr=13), 'status': 'added'}]]).encode()
                if args[:2] == ('gh', 'api'):
                    return remote_main.encode()
                return actual(*args, **kwargs)

            with patch.object(workflow, 'command', side_effect=transport):
                b_job = intake(state, repo, 'owner/repo', 13, {'maintainer'})
                assert b_job is not None
                with self.assertRaisesRegex(ValueError, 'main'):
                    workflow.check_handoff(state, b_job, 58, repo, local)
                remote_main = b_merge
                with self.assertRaisesRegex(ValueError, 'before the dedicated B merge'):
                    workflow.check_handoff(state, early_job, 59, repo, local)
                with self.assertRaisesRegex(ValueError, 'missing'):
                    workflow.check_handoff(state, b_job, 58, repo, local)
                local.write_bytes(b'wrong output')
                with self.assertRaisesRegex(ValueError, 'SHA-256'):
                    workflow.check_handoff(state, b_job, 58, repo, local)
                local.write_bytes(output)
                self.assertEqual(workflow.check_handoff(state, b_job, 58, repo, local), (version, digest(output)))
                desktop = FixtureDesktop()
                destination = repo / 'b.xlsx'
                inputs = VerifiedInput(b_source, proposal.read_bytes(), version, local)
                with self.assertRaisesRegex(ValueError, 'not qualified'):
                    start(state, b_job, 58, inputs, destination, desktop, single_writer=True)
                self.assertEqual(desktop.saves, 0)
                self.assertFalse(destination.exists())
                self.assertFalse((state / f'{b_job}.started.json').exists())

                proof.write_text('different report\n', encoding='utf-8')
                git('add', proof.relative_to(repo).as_posix())
                remote_main = commit('Replace proof on main')
                with self.assertRaisesRegex(ValueError, 'differs'):
                    workflow.check_handoff(state, b_job, 58, repo, local)
                remote_main = b_merge
                git('add', '-f', local.name)
                with self.assertRaisesRegex(ValueError, 'ignored and untracked'):
                    workflow.check_handoff(state, b_job, 58, repo, local)

    def test_diagnostic_trial_cannot_enter_edit_or_recovery(self):
        work = Path(native.tempfile.gettempdir()).resolve() / 'kilo' / ('pq-pilot-' + '0' * 32)
        copy = work / 'private' / 'candidates' / native.LABEL / 'workbook.xlsx'
        for phase in ('save', 'recover-reopen'):
            with (self.subTest(phase=phase),
                  patch.object(native, 'require_r1_launcher', side_effect=AssertionError('entered launcher')),
                  self.assertRaisesRegex(ValueError, 'outside qualification scope')):
                native.run(phase, copy, native.R1_INPUT_SHA256, native.R1_RUNTIME, work / f'r1-{phase}.invoked',
                           r1_manifest='a' * 64, r1_contract={'trial': 'e24-125-a1-r1-noop-d01'})

    def test_diagnostic_coordinator_stops_after_noop_and_readback(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            base = root / 'base.xlsx'
            base.write_bytes(b'base')
            old = root / f'{native.R1}.claim.json'
            old.write_bytes(b'old claim')
            pilot = MagicMock(write_once=workflow.onboarding().write_once)

            def verify(folder, copy, launch):
                launch(folder, 'noop', copy, digest(b'base'))
                launch(folder, 'reopen', copy, digest(b'saved'))

            with (patch.object(workflow, 'stage_r1_workspace', return_value=(root, base, root)) as stage,
                  patch.object(workflow, 'onboarding', return_value=pilot),
                  patch.object(workflow, 'r1_verify_noop', side_effect=verify),
                  patch.object(workflow, 'r1_phase') as phase,
                  patch.object(workflow, 'r1_recover_saved', side_effect=AssertionError('entered recovery'))):
                report = workflow.coordinate_r1_noop_d01(root, '1' * 40, base)
            self.assertEqual(report['no_op'], 'verified')
            self.assertEqual(stage.call_args.kwargs, {'trial': native.R1_NOOP_D01})
            self.assertEqual([call.args[1] for call in phase.call_args_list], ['noop', 'reopen'])
            self.assertTrue(all(call.kwargs['trial'] == native.R1_NOOP_D01 for call in phase.call_args_list))
            self.assertFalse((root / 'private').exists())
            self.assertEqual(old.read_bytes(), b'old claim')

    def test_r1_subprocess_failure_reports_only_known_code_and_status(self):
        for stderr, reason in ((b'secret C:/private.xlsx\nR1_FAILURE=exit_wait_timeout\n', 'exit_wait_timeout'),
                               (b'R1_FAILURE=C:/private.xlsx\n', 'unclassified')):
            with self.subTest(reason=reason):
                with (patch.object(workflow.subprocess, 'run', return_value=SimpleNamespace(returncode=1, stderr=stderr)),
                      self.assertRaisesRegex(ValueError, f'R1 worker failed: {reason} \\(exit 1\\)') as raised):
                    workflow.command('python.exe', 'qualify-r1', r1_diagnostics=True)
                self.assertNotIn('private.xlsx', str(raised.exception))
                self.assertNotIn('secret', str(raised.exception))

    def test_desktop_worker_failure_preserves_only_known_stages(self):
        diagnostics = b'save returned\nworkbook close returned\nprivate path\nExcel Quit returned\n'
        for outcome in (workflow.subprocess.CompletedProcess([], 1, b'private output', diagnostics),
                        workflow.subprocess.TimeoutExpired('worker', 180, stderr=diagnostics)):
            responses = MagicMock(side_effect=[outcome])
            with (patch.object(workflow.subprocess, 'run', responses),
                  self.assertRaisesRegex(ValueError, 'save returned, workbook close returned, Excel Quit returned') as error):
                workflow.command('python.exe', 'worker', desktop_diagnostics=True)
            self.assertNotIn('private', str(error.exception))

    def test_r1_controller_rejects_wrong_copy_before_loading_helper(self):
        work = Path(native.tempfile.gettempdir()).resolve() / 'kilo' / ('pq-pilot-' + '0' * 32)
        wrong = work / 'unexpected.xlsx'
        for check in (workflow.r1_verify_noop, workflow.r1_recover_saved):
            with (self.subTest(check=check.__name__),
                  patch.object(workflow, 'onboarding', side_effect=AssertionError('loaded helper')),
                  self.assertRaisesRegex(ValueError, 'outside its canonical workspace')):
                check(work, wrong, MagicMock(side_effect=AssertionError('launched worker')))

    def test_r1_worker_acl_refusal_precedes_git_blob_and_helper_reads(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            work = root / 'kilo' / ('pq-pilot-' + '1' * 32)
            worker = work / 'runner' / 'excel_pq_desktop.py'
            copy = work / 'private' / 'candidates' / native.LABEL / 'workbook.xlsx'
            invocation = work / 'r1-save.invoked'
            manifest = 'a' * 64
            contract = {'parent_pid': os.getppid(), 'repo': str(root), 'revision': '1' * 40, 'phase': 'save',
                        'path': str(copy), 'sha256': native.R1_INPUT_SHA256, 'invocation': str(invocation),
                        'manifest_sha256': manifest}
            with (patch.object(native.tempfile, 'gettempdir', return_value=directory),
                  patch.object(native, '__file__', str(worker)),
                  patch.object(native, 'r1_require_private', side_effect=ValueError('ACL denied')) as acl,
                  patch.object(native.subprocess, 'run', side_effect=AssertionError('read Git blobs')),
                  patch.object(Path, 'read_bytes', side_effect=AssertionError('read staged bytes')),
                  patch.object(native, 'import_module', side_effect=AssertionError('executed helper or COM')),
                  self.assertRaisesRegex(ValueError, 'ACL denied')):
                native.run('save', copy, native.R1_INPUT_SHA256, native.R1_RUNTIME, invocation,
                           r1_manifest=manifest, r1_contract=contract)
            paths = acl.call_args.args
            self.assertIn(worker, paths)
            self.assertIn(work / 'report.json', paths)
            self.assertIn(work / 'fixture' / 'base.xlsx', paths)

    def test_r1_save_empty_or_invalid_stdout_recovers_only_with_disk_receipts(self):
        for stdout, complete in ((b'', True), (b'{truncated', True), (b'', False)):
            with self.subTest(stdout=stdout, complete=complete), TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                work = root / 'kilo' / ('pq-pilot-' + '1' * 32)
                runner = work / 'runner'
                runner.mkdir(parents=True)
                for name in workflow.R1_CODE:
                    (runner / name).write_bytes(b'code')
                base = work / 'fixture' / 'base.xlsx'
                base.parent.mkdir()
                base.write_bytes(b'base')
                copy = work / 'private' / 'candidates' / native.LABEL / 'workbook.xlsx'
                copy.parent.mkdir(parents=True)
                copy.write_bytes(b'base')
                revision = '1' * 40
                manifest = json.dumps({'revision': revision}).encode()
                (work / 'qualification-input.json').write_bytes(manifest)
                claim = json.dumps({'trial': native.R1, 'workspace': work.name, 'manifest_sha256': digest(manifest)})
                for folder in (work, work.parent):
                    (folder / f'{native.R1}.claim.json').write_text(claim, encoding='utf-8')
                phases = []
                sha256 = digest(b'saved')

                def command(*args, data=None, r1_diagnostics=False, private_log=None):
                    self.assertTrue(r1_diagnostics)
                    assert data is not None
                    phase = json.loads(data)['phase']
                    phases.append(phase)
                    if phase == 'save':
                        copy.write_bytes(b'saved')
                        if complete:
                            record = {'phase': 'save', 'manifest_sha256': digest(manifest), 'input_sha256': digest(b'base'),
                                      'session': 'a' * 32}
                            birth = '2026-11-30T18:00:00+00:00'
                            for suffix, row in {'process': {**record, 'host': 'fixture', 'worker': [41, birth],
                                                           'excel': [42, birth]}, 'saved': {**record, 'sha256': sha256},
                                                'exit': {**record, 'sha256': sha256}}.items():
                                (work / f'r1-save.{suffix}').write_text(json.dumps(row), encoding='utf-8')
                        return stdout
                    return json.dumps({'session': 'different', 'sha256': sha256, 'queries': workflow.EXPECTED,
                                       'readOnly': True, 'wiring': workflow.WIRING}).encode()

                def launch(folder, phase, path, expected):
                    return workflow.r1_phase(folder, phase, path, expected, repo=root, revision=revision)

                pilot = MagicMock(Blocked=ValueError, write_once=workflow.onboarding().write_once)
                with (patch.object(workflow, 'onboarding', return_value=pilot),
                      patch.object(workflow, 'git', return_value=b'code'),
                      patch.object(workflow, 'command', side_effect=command),
                      patch.object(workflow.tempfile, 'gettempdir', return_value=directory),
                      patch.object(workflow, 'R1_INPUT_SHA256', digest(b'base')),
                      patch.object(native, 'R1_INPUT_SHA256', digest(b'base')),
                      patch.object(workflow, 'exited', return_value=True),
                      patch.object(workflow, 'import_module', return_value=SimpleNamespace(GetComputerName=lambda: 'fixture'))):
                    self.assertEqual(launch(work, 'save', copy, digest(b'base')), {})
                    if complete:
                        self.assertEqual(workflow.r1_recover_saved(work, copy, launch)['sha256'], sha256)
                    else:
                        with self.assertRaisesRegex(ValueError, 'operator'):
                            workflow.r1_recover_saved(work, copy, launch)
                self.assertEqual(phases, ['save', 'recover-reopen'] if complete else ['save'])

    def test_r1_coordinator_uses_reviewed_revision_and_does_not_replay_save(self):
        with TemporaryDirectory() as directory:
            repo = Path(directory).resolve()
            work = repo / 'qualification'
            base = work / 'fixture' / 'base.xlsx'
            base.parent.mkdir(parents=True)
            base.write_bytes(b'base')
            revision = '1' * 40
            edited = work / 'private' / 'candidates' / native.LABEL / 'workbook.xlsx'
            pilot = MagicMock()

            def write(path, data, *, writable=False):
                with path.open('xb') as stream:
                    stream.write(data)

            pilot.write_once.side_effect = write

            def verify_noop(folder, copy, launch):
                self.assertFalse(edited.exists())
                launch(folder, 'noop', copy, digest(b'base'))

            def recover(folder, copy, launch):
                self.assertEqual(copy, edited)
                return launch(folder, 'recover-reopen', copy, digest(b'saved'))

            with (patch.object(workflow, 'onboarding', return_value=pilot),
                  patch.object(workflow, 'R1_INPUT_SHA256', digest(b'base')),
                  patch.object(workflow, 'stage_r1_workspace', return_value=(work, base, work / 'runner')) as stage,
                  patch.object(workflow, 'r1_phase', return_value={'verified': True}) as phase,
                  patch.object(workflow, 'r1_verify_noop', side_effect=verify_noop),
                  patch.object(workflow, 'r1_recover_saved', side_effect=recover)):
                self.assertEqual(workflow.coordinate_r1(repo, revision, base), {'verified': True})
            self.assertEqual(stage.call_args.args[:3], (repo, revision, base))
            self.assertEqual([call.args[1] for call in phase.call_args_list], ['noop', 'save', 'recover-reopen'])
            self.assertTrue(all(call.kwargs == {'repo': repo, 'revision': revision} for call in phase.call_args_list))

    def test_r1_worker_rejects_replaced_manifest_before_com(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            work = root / 'kilo' / ('pq-pilot-' + '1' * 32)
            runner = work / 'runner'
            runner.mkdir(parents=True)
            invocation = work / 'r1-save.invoked'
            original = b'{"trial":"recorded"}'
            manifest_sha = digest(original)
            (work / 'qualification-input.json').write_bytes(b'{"trial":"replaced"}')
            (work / 'e24-125-a1-r1.claim.json').write_text(json.dumps({
                'trial': native.R1, 'workspace': work.name, 'manifest_sha256': manifest_sha,
            }), encoding='utf-8')
            with (patch.object(native.tempfile, 'gettempdir', return_value=directory),
                  patch.object(native, '__file__', str(runner / 'excel_pq_desktop.py')),
                  patch.object(native, 'require_r1_launcher'),
                  patch.object(native, 'import_module', side_effect=AssertionError('entered COM')),
                  self.assertRaisesRegex(ValueError, 'pinned manifest')):
                native.run('save', work / 'private' / 'candidates' / native.LABEL / 'workbook.xlsx',
                           native.R1_INPUT_SHA256, native.R1_RUNTIME, invocation,
                           r1_manifest=manifest_sha)
            self.assertFalse(invocation.with_suffix('.accepted').exists())

    def test_r1_worker_rejects_missing_and_mismatched_contract(self):
        work = Path(native.tempfile.gettempdir()).resolve() / 'kilo' / ('pq-pilot-' + '0' * 32)
        copy = work / 'private' / 'candidates' / native.LABEL / 'workbook.xlsx'
        invocation = work / 'r1-save.invoked'
        with (patch.object(native, 'r1_workspace', side_effect=AssertionError('read workspace')),
              patch.object(native, 'import_module', side_effect=AssertionError('entered COM'))):
            for contract in (None, {'parent_pid': os.getppid(), 'phase': 'noop'}):
                with self.assertRaisesRegex(ValueError, 'independently pinned reviewed launcher'):
                    native.run('save', copy, native.R1_INPUT_SHA256, native.R1_RUNTIME,
                               invocation, r1_manifest='a' * 64, r1_contract=contract)

        child = [sys.executable, '-I', '-B', native.__file__, 'qualify-r1', str(copy), native.R1_INPUT_SHA256]
        for payload in (b'', json.dumps({'phase': 'save', 'parent_pid': 0, 'invocation': str(invocation),
                                         'manifest_sha256': 'bad'}).encode()):
            with self.subTest(payload=payload):
                result = native.subprocess.run(child, input=payload, capture_output=True, timeout=10)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stderr.strip(), b'R1_FAILURE=unclassified')
                self.assertNotIn(b'start dedicated Excel', result.stderr)

    def test_r1_scope_refusal_precedes_workspace_access(self):
        work = Path(native.tempfile.gettempdir()).resolve() / 'kilo' / ('pq-pilot-' + '0' * 32)
        copy = work / 'private' / 'candidates' / native.LABEL / 'workbook.xlsx'
        with (patch.object(native, 'r1_workspace', side_effect=AssertionError('read workspace')),
              patch.object(native, 'require_r1_launcher', side_effect=AssertionError('read launcher')),
              patch.object(Path, 'read_bytes', side_effect=AssertionError('read file')),
              patch.object(native, 'import_module', side_effect=AssertionError('imported helper'))):
            for path, invocation in ((copy, work / 'r1-noop.invoked'),
                                     (work / 'unexpected.xlsx', work / 'r1-save.invoked')):
                with self.subTest(path=path, invocation=invocation), self.assertRaisesRegex(ValueError, 'pinned qualification trial'):
                    native.run('save', path, native.R1_INPUT_SHA256, native.R1_RUNTIME, invocation, r1_manifest='a' * 64)

    def test_r1_worker_rejects_private_directory_outside_namespace_before_reads(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            work = root / 'kilo' / 'private-but-not-a-pilot'
            copy = work / 'private' / 'candidates' / native.LABEL / 'workbook.xlsx'
            copy.parent.mkdir(parents=True)
            invocation = work / 'r1-save.invoked'
            manifest = 'a' * 64
            contract = {'parent_pid': os.getppid(), 'repo': str(root), 'revision': '1' * 40, 'phase': 'save',
                        'path': str(copy), 'sha256': native.R1_INPUT_SHA256, 'invocation': str(invocation),
                        'manifest_sha256': manifest}
            with (patch.object(native.tempfile, 'gettempdir', return_value=directory),
                  patch.object(native, '__file__', str(work / 'runner' / 'excel_pq_desktop.py')),
                  patch.object(native, 'r1_require_private', return_value=None),
                  patch.object(native.subprocess, 'run', side_effect=AssertionError('read Git blobs')),
                  patch.object(Path, 'read_bytes', side_effect=AssertionError('read files')),
                  patch.object(native, 'import_module', side_effect=AssertionError('imported helper or COM')),
                  self.assertRaisesRegex(ValueError, 'pinned qualification trial')):
                native.run('save', copy, native.R1_INPUT_SHA256, native.R1_RUNTIME, invocation,
                           r1_manifest=manifest, r1_contract=contract)

    def test_r1_recovery_requires_both_receipts_and_only_reopens(self):
        with TemporaryDirectory() as directory:
            work = Path(directory).resolve() / 'kilo' / ('pq-pilot-' + '1' * 32)
            (work / 'fixture').mkdir(parents=True)
            (work / 'fixture' / 'base.xlsx').write_bytes(b'base')
            copy = work / 'private' / 'candidates' / native.LABEL / 'workbook.xlsx'
            copy.parent.mkdir(parents=True)
            copy.write_bytes(b'saved')
            sha256 = digest(b'saved')
            (work / 'qualification-input.json').write_bytes(b'manifest')
            phase_record = {'phase': 'save', 'manifest_sha256': digest(b'manifest'),
                            'input_sha256': native.R1_INPUT_SHA256, 'session': 'a' * 32}
            saved = {**phase_record, 'sha256': sha256}
            birth = '2026-11-30T18:00:00+00:00'
            processes = {**phase_record, 'host': 'fixture', 'worker': [41, birth], 'excel': [42, birth]}
            (work / 'r1-save.saved').write_text(json.dumps(saved), encoding='utf-8')
            (work / 'r1-save.process').write_text(json.dumps(processes), encoding='utf-8')
            report = {'sha256': sha256, 'session': 'reopen', 'queries': workflow.EXPECTED,
                      'readOnly': True, 'wiring': list(workflow.WIRING)}
            pilot = MagicMock(Blocked=ValueError)
            with (patch.object(workflow, 'onboarding', return_value=pilot),
                  patch.object(native.tempfile, 'gettempdir', return_value=directory),
                  patch.object(workflow, 'import_module', return_value=SimpleNamespace(GetComputerName=lambda: 'fixture')),
                  patch.object(workflow, 'exited', return_value=False) as exited,
                  patch.object(workflow, 'R1_INPUT_SHA256', digest(b'base')),
                  patch.object(workflow, 'r1_phase', return_value=report) as phase):
                pilot.require_private.side_effect = ValueError('ACL denied')
                with (patch.object(workflow, 'workbook_bytes', side_effect=AssertionError('read workbook')),
                      self.assertRaisesRegex(ValueError, 'ACL denied')):
                    workflow.r1_recover_saved(work, copy, phase)
                pilot.require_private.side_effect = None
                saved_path = work / 'r1-save.saved'
                saved_path.unlink()
                with self.assertRaisesRegex(ValueError, 'save_evidence_missing'):
                    workflow.r1_recover_saved(work, copy, phase)
                saved_path.write_text(json.dumps(saved), encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'normal_exit_evidence_missing'):
                    workflow.r1_recover_saved(work, copy, phase)
                with (patch.object(workflow, 'r1_read_receipt', side_effect=PermissionError('private.xlsx')),
                      self.assertRaisesRegex(ValueError, 'evidence_read_denied') as denied):
                    workflow.r1_recover_saved(work, copy, phase)
                self.assertNotIn('private.xlsx', str(denied.exception))
                (work / 'r1-save.exit').write_text('{"session":"another attempt"}', encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'operator'):
                    workflow.r1_recover_saved(work, copy, phase)
                (work / 'r1-save.exit').write_text(json.dumps(saved), encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'operator'):
                    workflow.r1_recover_saved(work, copy, phase)
                exited.side_effect = PermissionError('private process data')
                with self.assertRaisesRegex(ValueError, 'evidence_read_denied'):
                    workflow.r1_recover_saved(work, copy, phase)
                exited.side_effect = None
                phase.assert_not_called()
                exited.return_value = True
                (work / 'r1-save.process').write_text(json.dumps({**processes, 'excel': [41, birth]}), encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'operator'):
                    workflow.r1_recover_saved(work, copy, phase)
                phase.assert_not_called()
                (work / 'r1-save.process').write_text(json.dumps(processes), encoding='utf-8')
                self.assertEqual(workflow.r1_recover_saved(work, copy, phase), report)
                phase.assert_called_once_with(work, 'recover-reopen', copy, sha256)
            self.assertEqual(copy.read_bytes(), b'saved')

    def test_r1_exit_probe_does_not_treat_access_denial_as_an_absent_process(self):
        class OpenProcessError(OSError):
            pass

        error = OpenProcessError('private process data')
        api = SimpleNamespace(OpenProcess=MagicMock(side_effect=error))
        modules = {'win32api': api, 'win32event': SimpleNamespace(),
                   'pywintypes': SimpleNamespace(error=OpenProcessError)}
        birth = '2026-11-30T18:00:00+00:00'
        with patch.object(native, 'import_module', side_effect=modules.__getitem__):
            error.winerror = 5
            with self.assertRaises(OpenProcessError):
                native.exited(42, birth, classify_read_error=True)
            self.assertFalse(native.exited(42, birth))
            error.winerror = 87
            self.assertTrue(native.exited(42, birth, classify_read_error=True))

    def test_r1_staging_rejects_changed_code_before_creating_private_workspace(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            base = root / 'base.xlsx'
            base.write_bytes(b'approved fixture')
            pilot = MagicMock()
            with (patch.object(workflow, 'onboarding', return_value=pilot),
                  patch.object(workflow, 'git', return_value=b'reviewed bytes'),
                  patch.object(workflow, 'R1_INPUT_SHA256', digest(b'approved fixture'))):
                with self.assertRaisesRegex(ValueError, 'reviewed revision'):
                    workflow.stage_r1_workspace(root, '1' * 40, base, root)
            pilot.create_pilot_workspace.assert_not_called()

    def test_r1_staging_copies_only_matching_input_and_reviewed_code(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            base = root / 'base.xlsx'
            base.write_bytes(b'approved fixture')
            parent = root / 'kilo'
            parent.mkdir()
            work = parent / 'pq-pilot-fixture'
            fixture, store = work / 'fixture', work / 'private'
            fixture.mkdir(parents=True)
            store.mkdir()
            pilot = MagicMock()
            pilot.create_pilot_workspace.return_value = (work, fixture, store)

            def write_new(path, data, *, writable=False):
                with path.open('xb') as stream:
                    stream.write(data)

            def reviewed_blob(repo, command, name):
                return (workflow.TOOLS / name.split('/')[-1]).read_bytes().replace(b'\r\n', b'\n')

            pilot.write_once.side_effect = write_new
            revision = '1' * 40
            with (patch.object(workflow, 'onboarding', return_value=pilot),
                  patch.object(workflow, 'git', side_effect=reviewed_blob),
                  patch.object(workflow.tempfile, 'gettempdir', return_value=directory)):
                with self.assertRaisesRegex(ValueError, 'pinned synthetic input'):
                    workflow.stage_r1_workspace(root, revision, base, parent)
                pilot.create_pilot_workspace.assert_not_called()
                with patch.object(workflow, 'R1_INPUT_SHA256', digest(b'approved fixture')):
                    result = workflow.stage_r1_workspace(root, revision, base, parent)
            self.assertEqual(result, (work, fixture / 'base.xlsx', work / 'runner'))
            self.assertEqual(result[1].read_bytes(), b'approved fixture')
            metadata = json.loads((work / 'qualification-input.json').read_bytes())
            self.assertEqual(metadata['revision'], revision)
            self.assertEqual((parent / 'e24-125-a1-r1.claim.json').read_bytes(),
                             (work / 'e24-125-a1-r1.claim.json').read_bytes())
            worker = result[2] / 'excel_pq_desktop.py'
            self.assertEqual(metadata['code'][worker.name], digest(worker.read_bytes()))
            self.assertIn(worker, [path for call in pilot.require_private.call_args_list for path in call.args])

    def test_portable_qualification_will_not_stage_write_after_failed_noop(self):
        with TemporaryDirectory() as directory:
            state = Path(directory).resolve()
            base = state / 'base.xlsx'
            base.write_bytes(b'base')
            inputs = VerifiedInput(PLAN.source_sha, b'proposal', PLAN.input_version, base)
            job = register(state, MERGE, IntegrationPlan(57, PLAN.source_sha, digest(b'proposal'),
                           PLAN.input_version, digest(b'base')), {'maintainer'})
            assert job is not None
            noop = state / 'no-op' / 'copy.xlsx'
            edited = state / 'edit' / 'copy.xlsx'
            noop.parent.mkdir()
            edited.parent.mkdir()
            desktop = FixtureDesktop()

            def rejected(path):
                self.assertEqual(path, noop)
                self.assertEqual(path.read_bytes(), b'base')
                return False

            with patch.object(workflow, 'R1_INPUT_SHA256', digest(b'base')):
                with self.assertRaisesRegex(ValueError, 'no-op'):
                    workflow.qualification_run(state, job, 57, inputs, noop, edited, desktop, rejected)
                self.assertFalse(edited.exists())
                self.assertEqual(desktop.saves, 0)
                with self.assertRaisesRegex(ValueError, 'operator'):
                    workflow.qualification_run(state, job, 57, inputs, noop, edited, desktop, self.fail)

    def test_portable_qualification_noop_pass_leads_to_recovery_without_resaving(self):
        with TemporaryDirectory() as directory:
            state = Path(directory).resolve()
            base = state / 'base.xlsx'
            base.write_bytes(b'base')
            inputs = VerifiedInput(PLAN.source_sha, b'proposal', PLAN.input_version, base)
            job = register(state, MERGE, IntegrationPlan(57, PLAN.source_sha, digest(b'proposal'),
                           PLAN.input_version, digest(b'base')), {'maintainer'})
            assert job is not None
            noop, edited = (state / name / 'workbook.xlsx' for name in ('no-op', 'edit'))
            noop.parent.mkdir()
            edited.parent.mkdir()

            class InterruptedSave(FixtureDesktop):
                def save(self, copy, input_sha256):
                    self.assert_noop_passed()
                    super().save(copy, input_sha256)
                    raise UnresolvedDesktop('lost result after saving')

                def assert_noop_passed(self):
                    if not (state / 'e24-125-a1-r1.noop.json').is_file():
                        raise AssertionError('No verification of no-op before save')

                def confirm_stopped(self, copy):
                    return 'save-session'

            desktop = InterruptedSave()
            with (patch.object(workflow, 'R1_INPUT_SHA256', digest(b'base')),
                  self.assertRaises(UnresolvedDesktop)):
                workflow.qualification_run(state, job, 57, inputs, noop, edited, desktop,
                                           lambda path: path.read_bytes() == b'base')
            report = workflow.recover(state, job, 57, inputs, lambda _: desktop, self.fail, single_writer=True)
            self.assertEqual(report['output_sha256'], digest(b'saved'))
            self.assertEqual((desktop.saves, desktop.reopens), (1, 1))

    def test_qualification_claim_precedes_activation_and_survives_unresolved_exit(self):
        with TemporaryDirectory() as directory:
            state = Path(directory).resolve()
            fixture = b'synthetic fixture'
            claim = state / 'e24-125-a1-r1.claim.json'
            with patch.object(workflow, 'R1_INPUT_SHA256', digest(fixture)):
                with self.assertRaisesRegex(ValueError, 'pinned synthetic input'):
                    workflow.qualification_claim(state, b'wrong', 'save', self.fail)
                with self.assertRaisesRegex(ValueError, 'outside qualification scope'):
                    workflow.qualification_claim(state, fixture, 'refresh', self.fail)
                self.assertFalse(claim.exists())

                def unresolved():
                    self.assertTrue(claim.is_file())
                    raise UnresolvedDesktop('activation did not return')

                with self.assertRaises(UnresolvedDesktop):
                    workflow.qualification_claim(state, fixture, 'save', unresolved)
                with self.assertRaisesRegex(ValueError, 'operator'):
                    workflow.qualification_claim(state, fixture, 'save', self.fail)

    def test_qualification_interruption_requires_proof_from_the_owned_instance(self):
        with TemporaryDirectory() as directory:
            state = Path(directory).resolve()
            fixture = b'synthetic fixture'
            with patch.object(workflow, 'R1_INPUT_SHA256', digest(fixture)):
                proof = workflow.qualification_claim(state, fixture, 'interrupt', lambda: None)
                self.assertIsNone(proof)
                with self.assertRaisesRegex(ValueError, 'operator'):
                    workflow.qualification_interrupt(state, None, self.fail, self.fail)
                identity = workflow.QualificationIdentity(41, 'worker-created', 42, 'excel-created')
                with self.assertRaisesRegex(ValueError, 'operator'):
                    workflow.qualification_interrupt(state, identity, lambda _: True, self.fail)
                isolated = state / 'simulated-owned-instance'
                isolated.mkdir()
                workflow.qualification_claim(isolated, fixture, 'interrupt', lambda: identity)
                with self.assertRaisesRegex(ValueError, 'operator'):
                    workflow.qualification_interrupt(isolated, identity, lambda _: False, self.fail)
                with self.assertRaisesRegex(ValueError, 'operator'):
                    workflow.qualification_interrupt(isolated, identity, MagicMock(return_value='unknown'), self.fail)
                intent = isolated / 'e24-125-a1-r1.interrupt.json'
                self.assertFalse(intent.exists())
                with (patch.object(workflow, 'write_once', side_effect=OSError('disk unavailable')),
                      self.assertRaisesRegex(ValueError, 'operator')):
                    workflow.qualification_interrupt(isolated, identity, lambda _: True, self.fail)
                self.assertFalse(intent.exists())

                def interrupt(current):
                    self.assertEqual(current, identity)
                    self.assertEqual(json.loads(intent.read_bytes()), {
                        'worker_pid': 41, 'worker_birth': 'worker-created',
                        'excel_pid': 42, 'excel_birth': 'excel-created',
                    })
                    raise UnresolvedDesktop('interruption outcome unknown')

                with self.assertRaises(UnresolvedDesktop):
                    workflow.qualification_interrupt(isolated, identity, lambda _: True, interrupt)
                self.assertTrue(intent.is_file())
                with self.assertRaisesRegex(ValueError, 'operator'):
                    workflow.qualification_interrupt(isolated, identity, lambda _: True, self.fail)

    def test_qualification_rejects_malformed_process_identity(self):
        with TemporaryDirectory() as directory, patch.object(workflow, 'R1_INPUT_SHA256', digest(b'test')):
            for index, (worker_pid, excel_birth) in enumerate(((True, 'birth'), (41.5, 'birth'), ('41', 'birth'),
                                                               (2**32, 'birth'), (41, True), (41, '   '))):
                with self.subTest(worker_pid=worker_pid, excel_birth=excel_birth):
                    state = Path(directory) / f'case-{index}'
                    state.mkdir()
                    fields = json.loads(json.dumps(dict(worker_pid=worker_pid, worker_birth='birth',
                                                        excel_pid=42, excel_birth=excel_birth)))
                    identity = workflow.QualificationIdentity(**fields)
                    with self.assertRaisesRegex(ValueError, 'operator'):
                        workflow.qualification_claim(state, b'test', 'interrupt', lambda: identity)
                    self.assertFalse((state / 'e24-125-a1-r1.owned.json').exists())

    def test_native_job_requires_procedure_qualification_before_access_or_staging(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            with (patch.object(native, 'JOB_PROCEDURE_QUALIFICATION', None),
                  patch.object(workflow, 'workbook_bytes', side_effect=AssertionError('opened workbook')),
                  patch.object(workflow, 'command', side_effect=AssertionError('launched subprocess')),
                  patch.object(workflow, 'onboarding', side_effect=AssertionError('entered staging'))):
                for recovering, retry in ((False, False), (True, False), (True, True)):
                    with self.subTest(recovering=recovering, retry=retry), self.assertRaisesRegex(
                            ValueError, 'No pinned qualification for this job procedure'):
                        workflow.run_desktop(root, '0' * 64, 57, root, root / 'input.xlsx', root, 'baseline', True,
                                             recovering=recovering, retry_invalid=retry)
                    args = ['excel_pq_job.py', '--state', str(root), 'recover' if recovering else 'start',
                            '--job', '0' * 64, '--issue', '57', '--repo', str(root), '--input', str(root / 'input.xlsx'),
                            '--sync-store', str(root), '--baseline', 'baseline', '--controlled-one-writer']
                    if retry:
                        args.append('--retry-invalid')
                    stderr = StringIO()
                    with (patch.object(sys, 'argv', args), redirect_stderr(stderr), self.assertRaises(SystemExit) as exit):
                        workflow.main()
                    self.assertEqual(exit.exception.code, 1)
                    self.assertIn('No pinned qualification for this job procedure', stderr.getvalue())
            with (patch.object(workflow, 'require_job_procedure', return_value='start-and-readback-only'),
                  patch.object(workflow, 'NATIVE_RETRY_QUALIFICATION', None),
                  patch.object(workflow, 'workbook_bytes', side_effect=AssertionError('opened workbook')),
                  patch.object(workflow, 'onboarding', side_effect=AssertionError('entered staging')),
                  self.assertRaisesRegex(ValueError, 'Native retry after an invalid save is not qualified')):
                workflow.run_desktop(root, '0' * 64, 57, root, root / 'input.xlsx', root, 'baseline', True,
                                     recovering=True, retry_invalid=True)
            self.assertEqual(list(root.iterdir()), [])

    def test_enabled_native_gate_rejects_unqualified_synthetic_input_before_workbook_access(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            job = register(root, MERGE, PLAN, {'maintainer'})
            assert job is not None
            self.assertIn('issuecomment-7351715598', workflow.require_job_procedure())
            desktop = FixtureDesktop()
            desktop.evidence_class = 'native-desktop'
            inputs = VerifiedInput(PLAN.source_sha, b'proposal', PLAN.input_version, root / 'input.xlsx')
            with (patch.object(workflow, 'workbook_bytes', side_effect=AssertionError('opened workbook')),
                  patch.object(workflow, 'command', side_effect=AssertionError('launched subprocess'))):
                for recovering in (False, True):
                    with (self.subTest(recovering=recovering), patch.object(workflow.os, 'name', 'nt'),
                          self.assertRaisesRegex(ValueError, 'outside the exact synthetic input')):
                        workflow.run_desktop(root, job, PLAN.issue, root, root / 'input.xlsx', root, 'baseline', True,
                                             recovering=recovering)
                with self.assertRaisesRegex(ValueError, 'outside the exact synthetic input'):
                    workflow.start(root, job, PLAN.issue, inputs, root / 'copy.xlsx', desktop, single_writer=True)
                workflow.write_once(workflow.job_path(root, job, '.started'), {
                    'attempt': '1' * 32, 'copy': str(root / 'copy.xlsx'), 'sync_sha256': None,
                    'formulas': {}, 'wiring': [],
                })
                qualified = VerifiedInput(PLAN.source_sha, b'proposal', native.R1_INPUT_SHA256, root / 'input.xlsx')
                with (patch.object(workflow, 'NATIVE_RETRY_QUALIFICATION', None),
                      self.assertRaisesRegex(ValueError, 'Native retry after an invalid save is not qualified')):
                    workflow.recover(root, job, PLAN.issue, qualified, lambda _: desktop, self.fail, single_writer=True)

    def test_cli_rejects_a_second_job_store_before_intake_or_execution(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            state, other = root / 'state', root / 'other'
            state.mkdir()
            other.mkdir()
            (root / 'input.xlsx').touch()
            job = '1' * 64
            with (patch.object(workflow, 'canonical_job_store', return_value=state),
                  patch.object(workflow, 'require_job_procedure'),
                  patch.object(workflow, 'onboarding'),
                  patch.object(workflow, 'git', return_value=str(root).encode()),
                  patch.object(workflow, 'intake', return_value=job) as intake_job,
                  patch.object(workflow, 'run_desktop', side_effect=AssertionError('entered desktop'))):
                intake_args = ['intake', '--repo', str(root), '--repository', 'owner/repo', '--pr', '12',
                               '--authorized-merger', 'maintainer']
                output = StringIO()
                with (patch.object(sys, 'argv', ['excel_pq_job.py', '--state', str(state), *intake_args]),
                      redirect_stdout(output)):
                    workflow.main()
                self.assertEqual(output.getvalue().strip(), job)
                manual = ['--repo', str(root), '--job', job, '--issue', '57', '--input', str(root / 'input.xlsx'),
                          '--sync-store', str(root), '--baseline', 'baseline', '--controlled-one-writer']
                for args in (intake_args, ['start', *manual], ['recover', *manual, '--retry-invalid']):
                    with self.subTest(action=args[0]):
                        stderr = StringIO()
                        with (patch.object(sys, 'argv', ['excel_pq_job.py', '--state', str(other), *args]),
                              redirect_stderr(stderr), self.assertRaises(SystemExit) as exit):
                            workflow.main()
                        self.assertEqual(exit.exception.code, 1)
                        self.assertIn('canonical job store', stderr.getvalue())
                intake_job.assert_called_once_with(state, root, 'owner/repo', 12, {'maintainer'})
            self.assertEqual(list(other.iterdir()), [])

    def test_native_worker_cannot_use_a_legacy_job_receipt_without_invocation(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            work = root / 'kilo' / 'pq-pilot-fixture'
            copy = work / 'private' / 'candidates' / native.LABEL / 'workbook.xlsx'
            copy.parent.mkdir(parents=True)
            sha256 = digest(b'base')
            (work / 'report.json').write_text(json.dumps({'phases': {
                'plan': {'approved': True, 'afterM': native.EDITED_M,
                         'plan': {'baseSha256': sha256, 'planSha256': 'test', 'integration': {'issue': 57}}},
                'save': {'sha256': sha256},
            }}), encoding='utf-8')
            copy.with_name('plan.json').write_text('{"planSha256":"test"}', encoding='utf-8')
            with (patch.object(native.tempfile, 'gettempdir', return_value=directory),
                  patch.object(native, 'import_module', side_effect=AssertionError('entered Excel'))):
                for action in ('save', 'reopen'):
                    with self.subTest(action=action), self.assertRaisesRegex(ValueError, 'private invocation record'):
                        native.run(action, copy, sha256, workflow.RUNTIME)
            self.assertFalse(copy.exists())

    def test_retry_uses_pinned_inputs_and_never_overwrites_an_invalid_copy(self):
        with (TemporaryDirectory() as directory,
              patch.object(workflow, 'require_native_input'),
              patch.object(workflow, 'NATIVE_RETRY_QUALIFICATION', 'synthetic retry evidence')):
            state = Path(directory).resolve()
            base, copy, fresh = (state / name for name in ('base.xlsx', 'copy.xlsx', 'fresh.xlsx'))
            base.write_bytes(b'base')
            inputs = VerifiedInput(PLAN.source_sha, b'proposal', PLAN.input_version, base)
            job = register(state, MERGE, IntegrationPlan(57, PLAN.source_sha, digest(b'proposal'),
                           PLAN.input_version, digest(b'base')), {'maintainer'})
            assert job is not None

            class InvalidDesktop(FixtureDesktop):
                ambiguous = False
                damaged_base = False
                changes_after_inspection = False

                def save(self, copy, input_sha256):
                    self.saves += 1
                    copy.write_bytes(b'incomplete')
                    raise TimeoutError()

                def confirm_stopped(self, copy):
                    return 'save-session'

                def verify_package(self, base, result, folder):
                    if self.ambiguous:
                        raise ValueError('Cannot read saved package')
                    if self.changes_after_inspection:
                        copy.write_bytes(b'changed after inspection')
                    raise workflow.InvalidCopy('Wrong saved package')

                def verify_retry_base(self, base):
                    if self.damaged_base:
                        raise ValueError('Pinned base failed complete package validation')

            old, retry = InvalidDesktop(), FixtureDesktop()
            old.evidence_class = retry.evidence_class = 'native-desktop'
            with self.assertRaises(TimeoutError):
                start(state, job, 57, inputs, copy, old, single_writer=True)
            with self.assertRaisesRegex(ValueError, 'pinned identity'):
                workflow.recover(state, job, 57, VerifiedInput(PLAN.source_sha, b'wrong', PLAN.input_version, base),
                                 lambda _: old, self.fail, single_writer=True)
            old.ambiguous = True
            with self.assertRaisesRegex(ValueError, 'Cannot read'):
                workflow.recover(state, job, 57, inputs, lambda _: old, self.fail, single_writer=True)
            old.ambiguous = False
            with self.assertRaisesRegex(ValueError, 'explicit retry'):
                workflow.recover(state, job, 57, inputs, lambda _: old, None, single_writer=True)
            old.damaged_base = True
            with self.assertRaisesRegex(ValueError, 'base failed'):
                workflow.recover(state, job, 57, inputs, lambda _: old, self.fail, single_writer=True)
            old.damaged_base = False
            old.changes_after_inspection = True
            with self.assertRaisesRegex(ValueError, 'changed after inspection'):
                workflow.recover(state, job, 57, inputs, lambda _: old, self.fail, single_writer=True)
            old.changes_after_inspection = False
            copy.write_bytes(b'incomplete')
            report = workflow.recover(state, job, 57, inputs, lambda _: old, lambda: (fresh, retry),
                                      single_writer=True)
            self.assertEqual(report['output_sha256'], digest(b'saved'))
            self.assertEqual(report['proposal_sha256'], digest(b'proposal'))
            self.assertEqual(report['procedure_qualification'], 'synthetic retry evidence')
            self.assertEqual((old.saves, old.reopens, retry.saves), (1, 0, 1))
            self.assertEqual(copy.read_bytes(), b'incomplete')
            self.assertEqual(base.read_bytes(), b'base')
            with self.assertRaisesRegex(ValueError, 'only publish'):
                workflow.recover(state, job, 57, inputs, self.fail, self.fail, single_writer=True)

    def test_recover_requires_positive_proof_and_reuses_the_saved_copy(self):
        with TemporaryDirectory() as directory:
            state = Path(directory).resolve()
            base, copy = state / 'base.xlsx', state / 'copy.xlsx'
            base.write_bytes(b'base')
            inputs = VerifiedInput(PLAN.source_sha, b'proposal', PLAN.input_version, base)
            job = register(state, MERGE, IntegrationPlan(57, PLAN.source_sha, digest(b'proposal'),
                           PLAN.input_version, digest(b'base')), {'maintainer'})
            assert job is not None

            class InterruptedDesktop(FixtureDesktop):
                stopped = False
                inspected = 0

                def save(self, copy, input_sha256):
                    super().save(copy, input_sha256)
                    raise UnresolvedDesktop('Lost the save result')

                def confirm_stopped(self, copy):
                    return 'save-session' if self.stopped else None

                def verify_package(self, base, result, folder):
                    self.inspected += 1
                    return super().verify_package(base, result, folder)

            desktop = InterruptedDesktop()
            with self.assertRaises(UnresolvedDesktop):
                start(state, job, 57, inputs, copy, desktop, single_writer=True)
            desktop.evidence_class = 'native-desktop'
            with (patch.object(native, 'JOB_PROCEDURE_QUALIFICATION', None),
                  patch.object(workflow, 'workbook_bytes', side_effect=AssertionError('opened workbook')),
                  self.assertRaisesRegex(ValueError, 'No pinned qualification for this job procedure')):
                workflow.recover(state, job, 57, inputs, lambda _: desktop, self.fail, single_writer=True)
            desktop.evidence_class = 'portable-simulation'
            with (patch.object(workflow, 'workbook_bytes', wraps=workflow.workbook_bytes) as read,
                  self.assertRaisesRegex(ValueError, 'operator')):
                workflow.recover(state, job, 57, inputs, lambda _: desktop, self.fail, single_writer=True)
            read.assert_called_once_with(base)
            with self.assertRaisesRegex(ValueError, 'already started'):
                start(state, job, 57, inputs, state / 'other.xlsx', desktop, single_writer=True)
            self.assertEqual((desktop.saves, desktop.inspected, desktop.reopens), (1, 0, 0))
            desktop.stopped = True
            report = workflow.recover(state, job, 57, inputs, lambda _: desktop, self.fail, single_writer=True)
            self.assertEqual(report['output_sha256'], digest(b'saved'))
            self.assertEqual(report, publish(state, job, lambda record: record))
            self.assertEqual((desktop.saves, desktop.inspected, desktop.reopens), (1, 1, 1))
            self.assertEqual(copy.read_bytes(), b'saved')

    def test_failed_readback_cannot_turn_a_missing_copy_into_retry_permission(self):
        with TemporaryDirectory() as directory:
            state = Path(directory).resolve()
            base, copy = state / 'base.xlsx', state / 'copy.xlsx'
            base.write_bytes(b'base')
            inputs = VerifiedInput(PLAN.source_sha, b'proposal', PLAN.input_version, base)
            job = register(state, MERGE, IntegrationPlan(57, PLAN.source_sha, digest(b'proposal'),
                           PLAN.input_version, digest(b'base')), {'maintainer'})
            assert job is not None

            class InterruptedReadback(FixtureDesktop):
                def reopen(self, copy, saved_sha256):
                    copy.unlink()
                    raise UnresolvedDesktop('Interrupted readback')

                def confirm_stopped(self, copy):
                    return 'save-session'

            desktop = InterruptedReadback()
            with self.assertRaises(UnresolvedDesktop):
                start(state, job, 57, inputs, copy, desktop, single_writer=True)
            with self.assertRaisesRegex(ValueError, 'changed after an unresolved readback'):
                workflow.recover(state, job, 57, inputs, lambda _: desktop, self.fail, single_writer=True)
            self.assertEqual(desktop.saves, 1)

    def test_concurrent_start_awards_exactly_one_save(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            state, first, second = (root / name for name in ('state', 'checkout-a', 'checkout-b'))
            for path in (state, first):
                path.mkdir()
            workflow.git(first, 'init', '--initial-branch=main')
            (first / 'fixture.txt').write_text('synthetic', encoding='utf-8')
            workflow.git(first, 'add', '--', 'fixture.txt')
            workflow.git(first, '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                         '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=ignored-hooks', 'commit', '-m', 'Fixture')
            workflow.git(first, 'worktree', 'add', '-b', 'contender', str(second))
            base = state / 'input.xlsx'
            base.write_bytes(b'base')
            inputs = VerifiedInput(PLAN.source_sha, b'proposal', PLAN.input_version, base)
            job = register(state, MERGE, IntegrationPlan(57, PLAN.source_sha, digest(b'proposal'),
                           PLAN.input_version, digest(b'base')), {'maintainer'})
            assert job is not None
            context = multiprocessing.get_context('spawn')
            saving, release, result = context.Event(), context.Event(), context.Queue()
            winner = context.Process(target=save_in_other_checkout,
                                     args=(first, state, job, inputs, saving, release, result))
            loser_result = context.Queue()
            contender = context.Process(target=compete_in_checkout,
                                        args=(second, state, job, inputs, loser_result))
            winner.start()
            try:
                self.assertTrue(saving.wait(10))
                contender.start()
                contender.join(5)
                if contender.is_alive():
                    contender.terminate()
                    contender.join(5)
                self.assertEqual(contender.exitcode, 0)
                message, saves = loser_result.get(timeout=2)
                self.assertIn('in progress', message)
                self.assertEqual(saves, 0)
            finally:
                release.set()
                winner.join(10)
                if winner.is_alive():
                    winner.terminate()
                    winner.join(5)
            self.assertEqual(winner.exitcode, 0)
            self.assertEqual(result.get(timeout=2), (digest(b'saved'), 1))
            result.close()
            loser_result.close()
            self.assertFalse((second / 'second.xlsx').exists())

    @unittest.skipUnless(os.name == 'nt', 'Windows process identity check')
    def test_native_exit_gate_observes_a_neutral_windows_process(self) -> None:
        # The child stays alive until we send EOF; no Excel or COM is involved.
        api = import_module('win32api')
        with subprocess.Popen([sys.executable, '-S', '-c', 'import sys; sys.stdin.buffer.read()'],
                              stdin=subprocess.PIPE) as child:
            try:
                handle = api.OpenProcess(native.QUERY_AND_WAIT, False, child.pid)
                try:
                    birth = native.process_birth(handle)
                    self.assertIs(native.exited(child.pid, birth), False)
                    child.communicate(timeout=10)
                    self.assertEqual(child.returncode, 0)
                    self.assertIs(native.exited(child.pid, birth), True)
                finally:
                    handle.Close()
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait(timeout=10)

    def test_native_exit_gate_rejects_missing_malformed_and_live_process_evidence(self):
        with TemporaryDirectory() as directory:
            work = Path(directory).resolve()
            copy = work / 'copy.xlsx'
            pilot = workflow.onboarding()
            desktop = workflow.PilotDesktop(pilot, work, PLAN, 'fixture-only')
            intent = work / ('save-' + 'b' * 32 + '.invoked')
            request = {'invocation': intent.name, 'action': 'save', 'copy': str(copy), 'sha256': PLAN.input_sha256}
            intent.write_text(json.dumps(request), encoding='utf-8')
            proof = intent.with_suffix('.process')
            birth = '2026-11-30T16:00:00+00:00'
            row = {'host': 'fixture', 'session': 'a' * 32, 'worker': [41, birth], 'excel': [42, birth],
                   'request': request}
            with (patch.object(workflow, 'import_module', return_value=SimpleNamespace(GetComputerName=lambda: 'fixture')),
                  patch.object(workflow, 'exited', side_effect=lambda pid, _: pid != 42) as exited,
                  patch.object(pilot, 'require_private') as acl):
                self.assertIsNone(desktop.confirm_stopped(copy))
                proof.write_text('{', encoding='utf-8')
                self.assertIsNone(desktop.confirm_stopped(copy))
                exited.assert_not_called()
                for foreign in ({**row, 'request': dict(request, invocation='save-' + 'c' * 32 + '.invoked')},
                                {**row, 'request': dict(request, copy=str(copy.with_name('other.xlsx')))},
                                {**row, 'excel': row['worker']}):
                    proof.write_text(json.dumps(foreign), encoding='utf-8')
                    self.assertIsNone(desktop.confirm_stopped(copy))
                    exited.assert_not_called()
                proof.write_text(json.dumps(row), encoding='utf-8')
                self.assertIsNone(desktop.confirm_stopped(copy))
                exited.assert_any_call(42, birth)
                self.assertNotIn(copy, [path for call in acl.call_args_list for path in call.args])
                exited.side_effect = None
                exited.return_value = True
                self.assertEqual(desktop.confirm_stopped(copy), 'a' * 32)
                acl.assert_called_with(copy, work / 'plan.json', work / 'report.json')
                pending = intent.with_suffix('.cleanup-start')
                pending.write_text(json.dumps({'request': request}), encoding='utf-8')
                self.assertIsNone(desktop.confirm_stopped(copy))
                copy.write_bytes(b'saved')
                finished = intent.with_suffix('.cleanup')
                finished.write_text(json.dumps({'request': request, 'sha256': digest(b'saved')}), encoding='utf-8')
                self.assertEqual(desktop.confirm_stopped(copy), 'a' * 32)
                copy.write_bytes(b'changed')
                self.assertIsNone(desktop.confirm_stopped(copy))
                pending.unlink()
                finished.unlink()
                saved = work / 'save.json'
                saved.write_text(json.dumps({'sha256': digest(b'saved')}), encoding='utf-8')
                self.assertIsNone(desktop.confirm_stopped(copy))
                copy.unlink()
                self.assertIsNone(desktop.confirm_stopped(copy))
                copy.write_bytes(b'saved')
                self.assertEqual(desktop.confirm_stopped(copy), 'a' * 32)

    def test_native_save_attests_only_after_the_exact_process_exits(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            work = root / 'kilo' / ('pq-pilot-' + '1' * 32)
            copy = work / 'private' / 'candidates' / native.LABEL / 'workbook.xlsx'
            copy.parent.mkdir(parents=True)
            copy.write_bytes(b'base')
            sha256 = digest(b'base')
            invoke = work / ('save-' + 'b' * 32 + '.invoked')
            request = {'invocation': invoke.name, 'action': 'save', 'copy': str(copy), 'sha256': sha256}
            invoke.write_text(json.dumps(request), encoding='utf-8')
            (work / 'report.json').write_text(json.dumps({'phases': {'plan': {
                'approved': True, 'afterM': native.EDITED_M, 'plan': {'baseSha256': sha256, 'planSha256': 'test'},
            }}}), encoding='utf-8')
            copy.with_name('plan.json').write_text('{"planSha256":"test"}', encoding='utf-8')
            app = MagicMock(Version='16.0', Build='20527.0', Ready=True, EnableEvents=True, AutomationSecurity=2)
            book = app.Workbooks.Open.return_value
            book.ReadOnly = book.AutoSaveOn = False

            def open_copy(*args, **kwargs):
                self.assertEqual(app.AutomationSecurity, 3)
                self.assertFalse(app.EnableEvents)
                self.assertEqual(kwargs['UpdateLinks'], 0)
                return book

            def save_copy():
                self.assertEqual(app.AutomationSecurity, 2)
                self.assertFalse(app.EnableEvents)
                copy.write_bytes(b'saved')

            app.Workbooks.Open.side_effect = open_copy
            book.Save.side_effect = save_copy
            process, job, api = MagicMock(), MagicMock(), MagicMock()
            api.OpenProcess.return_value = process
            api.GetComputerName.return_value = 'fixture'
            wait = MagicMock(WAIT_OBJECT_0=0, WAIT_TIMEOUT=258)
            def wait_before_cleanup(*args):
                job.Close.assert_not_called()
                app.Quit.assert_called_once()
                return 0

            wait.WaitForSingleObject.side_effect = wait_before_cleanup
            jobs = MagicMock()
            jobs.CreateJobObject.return_value = job
            exit_code = MagicMock(return_value=0)
            image = MagicMock(return_value='EXCEL.EXE')
            modules = {'win32com.client': SimpleNamespace(DispatchEx=lambda _: app), 'win32api': api,
                       'win32job': jobs, 'win32event': wait, 'win32service': MagicMock(),
                       'win32process': SimpleNamespace(EnumProcesses=lambda: [],
                                                        GetWindowThreadProcessId=lambda _: (1, 42),
                                                        GetProcessId=lambda _: 42, GetModuleFileNameEx=image,
                                                        GetExitCodeProcess=exit_code)}
            with (patch.object(native.tempfile, 'gettempdir', return_value=directory),
                  patch.object(native, 'import_module', side_effect=modules.__getitem__),
                  patch.object(native, 'require_job_procedure', return_value='portable-fixture'),
                   patch.object(native, 'process_birth', return_value='2026-11-30T16:00:00+00:00'),
                   patch.object(native, 'version', return_value='312'), redirect_stderr(StringIO())):
                image.return_value = 'other.exe'
                with self.assertRaisesRegex(RuntimeError, 'identity could not be verified'):
                    native.run('save', copy, sha256, workflow.RUNTIME, invoke)
                app.Quit.assert_not_called()
                app.Workbooks.Open.assert_not_called()
                self.assertFalse(invoke.with_suffix('.process').exists())
                image.return_value = 'EXCEL.EXE'
                report = native.run('save', copy, sha256, workflow.RUNTIME, invoke)
                jobs.SetInformationJobObject.assert_not_called()
                receipt = json.loads(invoke.with_suffix('.process').read_bytes())
                self.assertEqual(app.AutomationSecurity, 2)
                self.assertTrue(app.EnableEvents)
                copy.write_bytes(b'base')
                invoke.with_suffix('.process').unlink()

                def failed_open(*args, **kwargs):
                    open_copy(*args, **kwargs)
                    raise RuntimeError('fixture Open failure')

                def quit_app():
                    self.assertEqual(app.AutomationSecurity, 2)
                    self.assertTrue(app.EnableEvents)

                app.Workbooks.Open.side_effect = failed_open
                app.Quit.side_effect = quit_app
                job.Close.reset_mock()
                app.Quit.reset_mock()
                with self.assertRaisesRegex(RuntimeError, 'fixture Open failure'):
                    native.run('save', copy, sha256, workflow.RUNTIME, invoke)
                self.assertEqual(copy.read_bytes(), b'base')
                book.Save.assert_called_once()
                invoke.with_suffix('.process').unlink()
                app.Workbooks.Open.side_effect = open_copy
                job.Close.reset_mock()
                app.Quit.reset_mock()
                exit_code.return_value = 1
                with self.assertRaisesRegex(RuntimeError, 'nonzero exit code'):
                    native.run('save', copy, sha256, workflow.RUNTIME, invoke)
                self.assertEqual(copy.read_bytes(), b'saved')
                self.assertTrue(invoke.with_suffix('.process').exists())
                job.Close.assert_not_called()
                exit_code.return_value = 0
                for outcome in ('not-authorized', 'different-image', 'changed-bytes', 'confirmed'):
                    invoke.with_suffix('.process').unlink()
                    copy.write_bytes(b'base')
                    job.Close.reset_mock()
                    app.Quit.reset_mock()
                    api.TerminateProcess.reset_mock()
                    image.side_effect = ('EXCEL.EXE', 'other.exe' if outcome == 'different-image' else 'EXCEL.EXE')
                    wait.WaitForSingleObject.side_effect = (258, 0)
                    api.TerminateProcess.side_effect = (lambda *_: copy.write_bytes(b'changed')) if outcome == 'changed-bytes' else None
                    if outcome == 'confirmed':
                        forced = native.run('save', copy, sha256, workflow.RUNTIME, invoke, allow_forced_cleanup=True)
                        self.assertEqual(forced['processExit'], 'forced-cleanup')
                        self.assertEqual(forced['sha256'], digest(b'saved'))
                        self.assertTrue(invoke.with_suffix('.cleanup').exists())
                    else:
                        expected = {'different-image': 'identity changed', 'changed-bytes': 'bytes changed',
                                    'not-authorized': 'forced cleanup was not authorized'}[outcome]
                        with self.assertRaisesRegex(RuntimeError, expected):
                            native.run('save', copy, sha256, workflow.RUNTIME, invoke,
                                       allow_forced_cleanup=outcome != 'not-authorized')
                        self.assertFalse(invoke.with_suffix('.cleanup').exists())
                    if outcome in ('different-image', 'not-authorized'):
                        api.TerminateProcess.assert_not_called()
                    else:
                        api.TerminateProcess.assert_called_once_with(process, 1)
                        wait.WaitForSingleObject.assert_called_with(process, 2000)
                    self.assertEqual(invoke.with_suffix('.cleanup-start').exists(), outcome != 'not-authorized')
                    invoke.with_suffix('.cleanup-start').unlink(missing_ok=True)
                image.side_effect = None
                copy.write_bytes(b'base')
                job.Close.reset_mock()
                app.Quit.reset_mock()
                invoke_r1 = work / 'r1-save.invoked'
                invoke_r1.write_text(json.dumps({'action': 'save', 'sha256': sha256}), encoding='utf-8')
                manifest = 'a' * 64
                saved_noop = work / 'noop' / 'workbook.xlsx'
                saved_noop.parent.mkdir()
                saved_noop.write_bytes(b'base')
                base = work / 'fixture' / 'base.xlsx'
                base.parent.mkdir()
                base.write_bytes(b'base')
                (work / 'r1-noop.verified').write_text(json.dumps({'manifest_sha256': manifest,
                                                                   'input_sha256': sha256, 'sha256': sha256}),
                                                       encoding='utf-8')
                phase = {'manifest_sha256': manifest, 'input_sha256': sha256, 'phase': 'reopen',
                         'session': 'a' * 32}
                birth = '2026-11-30T16:00:00+00:00'
                (work / 'r1-reopen.exit').write_text(json.dumps({**phase, 'sha256': sha256}), encoding='utf-8')
                (work / 'r1-reopen.process').write_text(json.dumps({**phase, 'host': 'fixture',
                                                                   'worker': [21, birth], 'excel': [22, birth]}),
                                                       encoding='utf-8')

                def timeout_before_cleanup(*args):
                    wait_before_cleanup(*args)
                    return 258

                wait.WaitForSingleObject.side_effect = timeout_before_cleanup
                with (patch.object(native, 'R1_INPUT_SHA256', sha256),
                      patch.object(native, 'require_r1_launcher'), patch.object(native, 'r1_workspace'),
                      patch.object(native, 'r1_require_private'), patch.object(native, 'exited', return_value=True)):
                    with self.assertRaisesRegex(native.R1Failure, '^exit_wait_timeout$'):
                        native.run('save', copy, sha256, workflow.RUNTIME, invoke_r1, r1_manifest=manifest)
                    job.Close.assert_not_called()
                    self.assertTrue(invoke_r1.with_suffix('.saved').is_file())
                    self.assertFalse(invoke_r1.with_suffix('.exit').exists())
                    for suffix in ('.accepted', '.process', '.saved'):
                        invoke_r1.with_suffix(suffix).unlink()
                    copy.write_bytes(b'base')
                    job.Close.reset_mock()
                    app.Quit.reset_mock()
                    wait.WaitForSingleObject.side_effect = wait_before_cleanup
                    contract = {'phase': 'save', 'invocation': str(invoke_r1), 'manifest_sha256': manifest}
                    stdout = StringIO()
                    with (patch.object(sys, 'argv', ['worker', 'qualify-r1', str(copy), sha256]),
                          patch.object(sys, 'stdin', TextIOWrapper(BytesIO(json.dumps(contract).encode()))),
                          redirect_stdout(stdout)):
                        native.main()
                    self.assertEqual(stdout.getvalue(), '')
                    self.assertEqual(invoke_r1.with_suffix('.saved').read_bytes(), invoke_r1.with_suffix('.exit').read_bytes())

                copy.write_bytes(b'base')
                invoke.with_suffix('.process').unlink(missing_ok=True)
                job.Close.reset_mock()
                app.Quit.reset_mock()
                book.Save.reset_mock()
                loaded = SimpleNamespace(Name=native.LOADED, Formula=native.EDITED_M)
                neighbor = SimpleNamespace(Name=native.NEIGHBOR, Formula=native.NEIGHBOR_M)
                book.Queries.side_effect = {loaded.Name: loaded, neighbor.Name: neighbor}.__getitem__
                book.Queries.__iter__.return_value = [loaded, neighbor]
                pins = {**native.STAGE_B_PINS, 'input_sha256': sha256}
                approval = {'baseSha256': sha256, 'integration': pins}
                approval['planSha256'] = digest(json.dumps(approval, sort_keys=True).encode())
                (work / 'report.json').write_text(json.dumps({'phases': {'plan': {
                    'approved': True, 'afterM': native.STAGE_B_EDIT, 'plan': approval,
                }}}), encoding='utf-8')
                copy.with_name('plan.json').write_text(json.dumps({'planSha256': approval['planSha256']}),
                                                       encoding='utf-8')
                with patch.object(native, 'STAGE_B_PINS', pins):
                    with self.assertRaisesRegex(ValueError, 'exact stage B qualification scope'):
                        native.run('save', copy, sha256, workflow.RUNTIME, invoke, allow_forced_cleanup=True)
                    with (patch.object(workflow, 'canonical_job_store', return_value=root),
                          self.assertRaisesRegex(ValueError, 'canonical claim')):
                        native.run('save', copy, sha256, workflow.RUNTIME, invoke)
                    book.Save.assert_not_called()
                    with patch.object(native, 'authorize_stage_b_phase') as authorized:
                        native.run('save', copy, sha256, workflow.RUNTIME, invoke)
                    authorized.assert_called_once_with('save', copy, sha256)
                book.Save.assert_called_once()
                self.assertEqual(loaded.Formula, '#table(type table [N = number], {{2}})')
                self.assertEqual(neighbor.Formula, '#table(type table [N = number], {{10}})')
            self.assertEqual(wait.WaitForSingleObject.call_count, 12)
            wait.WaitForSingleObject.assert_called_with(process, 10000)
            self.assertEqual(report['sha256'], digest(b'saved'))
            self.assertEqual(report['processExit'], 'normal')
            self.assertEqual(receipt['excel'][0], 42)
            self.assertEqual(receipt['request'], request)
            self.assertEqual(receipt['session'], report['session'])

    def test_notification_resolves_github_and_pinned_git_objects(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            repo = root / 'project'
            repo.mkdir()
            state = root / 'state'
            state.mkdir()

            def git(*args):
                return workflow.git(repo, *args).decode().strip()

            def commit(message):
                git('add', '--all')
                git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                    '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=ignored-hooks', 'commit', '-m', message)
                return git('rev-parse', 'HEAD')

            git('init', '--initial-branch=main')
            proposal = repo / workflow.PROPOSAL
            proposal.parent.mkdir()
            proposal.write_bytes(b'proposal pinned by commit')
            source = commit('Normal M merge')
            manifest = repo / workflow.MANIFEST.format(pr=12)
            manifest.parent.mkdir()
            manifest.write_text(json.dumps({'issue': 57, 'source_sha': source, 'input_version': 'fixture-v1',
                                            'input_sha256': PLAN.input_sha256,
                                            'proposal_sha256': digest(proposal.read_bytes())}), encoding='utf-8')
            dedicated = commit('Dedicated request')
            proposal.write_bytes(b'unrelated new proposal at current HEAD')
            normal = commit('Ordinary follow-up with inherited marker')
            actual = workflow.command
            receipt = {'number': 13, 'state': 'MERGED', 'mergedBy': {'login': 'maintainer', 'is_bot': False},
                       'mergeCommit': {'oid': normal}, 'baseRefName': 'main'}
            mixed_pr = False

            def transport(*args, **kwargs):
                if args[:2] == ('gh', 'api'):
                    files = [{'filename': manifest.relative_to(repo).as_posix(), 'status': 'added'}]
                    if receipt['number'] == 13:
                        files = [{'filename': workflow.PROPOSAL, 'status': 'modified'}]
                    elif mixed_pr:
                        files.append({'filename': workflow.PROPOSAL, 'status': 'modified'})
                    return json.dumps([files]).encode()
                if args[0] == 'gh':
                    return json.dumps(receipt).encode()
                return actual(*args, **kwargs)

            with patch.object(workflow, 'command', side_effect=transport):
                self.assertIsNone(intake(state, repo, 'owner/repo', 13, {'maintainer'}))
                merger: dict[str, str | bool] = {'login': 'maintainer', 'is_bot': True}
                receipt.update(number=12, mergeCommit={'oid': dedicated}, mergedBy=merger)
                self.assertIsNone(intake(state, repo, 'owner/repo', 12, {'maintainer'}))
                merger['is_bot'] = False
                self.assertIsNone(intake(state, repo, 'owner/repo', 12, {'different-user'}))
                mixed_pr = True
                self.assertIsNone(intake(state, repo, 'owner/repo', 12, {'maintainer'}))
                mixed_pr = False
                original = intake(state, repo, 'owner/repo', 12, {'maintainer'})
                self.assertIsNotNone(original)
                self.assertEqual(intake(state, repo, 'owner/repo', 12, {'maintainer'}), original)

    def test_job_accepts_only_the_matching_route_from_the_pinned_router(self):
        self.assertEqual(select_qualification('312'), 'https://github.com/ciahciach/skills/pull/58')
        with self.assertRaisesRegex(ValueError, 'did not select'):
            select_qualification('313')

    def test_pilot_blocks_out_of_profile_packages_before_any_native_call(self):
        snapshot = SimpleNamespace(workbook_part='xl/workbook.xml', queries={workflow.LOADED: workflow.BASE_M,
                                   workflow.NEIGHBOR: workflow.NEIGHBOR_M}, wiring={
            'connections': [{'id': '1', 'query': workflow.LOADED}, {'id': '2', 'query': workflow.NEIGHBOR}],
            'worksheetLoads': [{'sheet': 'Odbior', 'range': 'B5:B6', 'table': 'PilotTable', 'connectionId': '1'},
                               {'sheet': 'Odbior', 'range': 'E5:E6', 'table': 'PilotNeighborTable', 'connectionId': '2'}],
        }, load_parts={('Odbior', 'PilotTable'): ('xl/worksheets/sheet1.xml', 'xl/tables/table1.xml'),
                       ('Odbior', 'PilotNeighborTable'): ('xl/worksheets/sheet1.xml', 'xl/tables/table2.xml')})
        pilot = SimpleNamespace(checked_query_snapshot=lambda base: snapshot, MAX_XML=32768,
                                workbook_artifacts=lambda base, ext: ([], {'sheets': [
                                    {'sheet': 'Odbior', 'excludedFormulaRecords': 0, 'tables': 2,
                                     'calculatedColumnTemplates': 0}]}, None),
                                M_SOURCE='editable-power-query-m', unique_json_object=dict)
        desktop = workflow.PilotDesktop(pilot, Path('.'), PLAN, 'fixture-only')
        proposal = json.dumps({'kind': pilot.M_SOURCE, 'queries': workflow.EXPECTED}).encode()
        first_name = '<definedName name="ExternalData_1" localSheetId="0" hidden="1">Odbior!$B$5:$B$6</definedName>'
        second_name = '<definedName name="ExternalData_2" localSheetId="0" hidden="1">Odbior!$E$5:$E$6</definedName>'
        cases = {
            'extra-part': ((), ValueError), 'wrong-part': ((), ValueError), 'wrong-name': ((), ValueError),
            'wrong-cache': ((), ValueError), 'duplicate-cache': ((), ValueError),
            'malformed-identity': ((), UnresolvedDesktop), 'no-defined-names': ((), None),
            'qualified-defined-names': ((first_name, second_name), None),
            'swapped-query-table-names': ((first_name, second_name), ValueError),
            'foreign-element-with-pair': ((first_name, second_name, '<foreign/>'), ValueError),
            'foreign-namespace-only': (('<definedName xmlns="urn:foreign">test</definedName>',), ValueError),
            'arbitrary-defined-name': ((first_name.replace('ExternalData_1', 'Other'), second_name), ValueError),
            'global-defined-name': ((first_name.replace(' localSheetId="0"', ''), second_name), ValueError),
            'wrong-local-sheet': ((first_name.replace('localSheetId="0"', 'localSheetId="1"'), second_name), ValueError),
            'visible-defined-name': ((first_name.replace('hidden="1"', 'hidden="0"'), second_name), ValueError),
            'wrong-defined-name-range': ((first_name.replace('$B$6', '$B$7'), second_name), ValueError),
            'extra-defined-name': ((first_name, second_name, first_name.replace('ExternalData_1', 'ExternalData_3')),
                                   ValueError),
            'duplicate-defined-name': ((first_name, second_name, first_name), ValueError),
            'missing-defined-name': ((first_name,), ValueError),
        }
        for case, (names, error) in cases.items():
            with self.subTest(case=case):
                package = BytesIO()
                with ZipFile(package, 'w') as book:
                    book.writestr('xl/workbook.xml', '<workbook '
                                  'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                                  f'<definedNames>{"".join(names)}</definedNames></workbook>')
                    for table, query_part in ((1, 2), (2, 1)):
                        query_name = query_part if case == 'swapped-query-table-names' else table
                        book.writestr(f'xl/tables/_rels/table{table}.xml.rels', '<Relationships '
                                      'xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                                      '<Relationship Id="rId1" '
                                      'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/queryTable" '
                                      f'Target="../queryTables/queryTable{query_part}.xml"/></Relationships>')
                        book.writestr(f'xl/queryTables/queryTable{query_part}.xml', '<queryTable '
                                      'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                                      f'name="ExternalData_{query_name}" connectionId="{table}"/>')
                    target = 'different.xml' if case == 'wrong-part' else 'connections.xml'
                    book.writestr('xl/_rels/workbook.xml.rels', f'<Relationships><Relationship '
                                  f'Type="namespace/connections" Target="{target}"/></Relationships>')
                    first = 'other' if case == 'wrong-name' else 'Connection'
                    book.writestr('xl/connections.xml', '<connections '
                                  'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                                  f'<connection id="1" name="{first}"/>'
                                  '<connection id="2" name="Connection1"/></connections>')
                    if case == 'extra-part':
                        book.writestr('xl/pivotCache/pivotCacheDefinition1.xml', '<cache/>')
                    value = '10' if case == 'wrong-cache' else '9'
                    duplicate = '<c r="B6"><v>2</v></c>' if case == 'duplicate-cache' else ''
                    book.writestr('xl/worksheets/sheet1.xml', '<worksheet '
                                  'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                                  f'<sheetData><row>{duplicate}<c r="B6"><v>1</v></c>'
                                  f'<c r="E6"><v>{value}</v></c></row></sheetData></worksheet>')
                result = {} if case == 'malformed-identity' else {'runtime': workflow.RUNTIME, 'processExit': 'normal'}
                with (patch.object(workflow, 'require_job_procedure', return_value='portable-fixture'),
                      patch.object(workflow, 'command', return_value=json.dumps(result).encode()) as runner):
                    if error is not None:
                        with self.assertRaises(error):
                            desktop.preflight(package.getvalue(), proposal)
                        if error is ValueError:
                            runner.assert_not_called()
                    else:
                        self.assertEqual(desktop.preflight(package.getvalue(), proposal)[0], workflow.EXPECTED)
                        runner.assert_called_once()

    def test_only_an_authorized_dedicated_merge_creates_one_immutable_job(self):
        with TemporaryDirectory() as directory:
            state = Path(directory)
            self.assertIsNone(register(state, MERGE, None, {'maintainer'}))
            self.assertIsNone(register(state, MERGE, PLAN, {'someone-else'}))
            self.assertEqual(list(state.iterdir()), [])
            job = register(state, MERGE, PLAN, {'maintainer'})
            self.assertIsNotNone(job)
            self.assertEqual(register(state, MERGE, PLAN, {'maintainer'}), job)
            with self.assertRaisesRegex(ValueError, 'conflicting'):
                register(state, MERGE, IntegrationPlan(58, '1' * 40, '2' * 64, 'fixture-v1', '3' * 64),
                         {'maintainer'})
            self.assertEqual(len(list(state.iterdir())), 1)

    def test_manual_start_checks_pins_and_publishes_verified_copy_without_resaving(self):
        with TemporaryDirectory() as directory:
            state = Path(directory).resolve()
            base = state / 'input.xlsx'
            base.write_bytes(b'base')
            sync = state / 'sync.json'
            sync.write_bytes(b'sync')
            copy = state / 'copy.xlsx'
            inputs = VerifiedInput(PLAN.source_sha, b'proposal', PLAN.input_version, base, sync, digest(b'sync'))
            plan = IntegrationPlan(57, PLAN.source_sha, digest(b'proposal'), PLAN.input_version, digest(b'base'))
            job = register(state, MERGE, plan, {'maintainer'})
            assert job is not None
            desktop = FixtureDesktop()
            with self.assertRaisesRegex(ValueError, 'Issue'):
                start(state, job, 56, inputs, copy, desktop, single_writer=True)
            with self.assertRaisesRegex(ValueError, 'one writer'):
                start(state, job, 57, inputs, copy, desktop, single_writer=False)
            for bad in (VerifiedInput('0' * 40, b'proposal', PLAN.input_version, base),
                        VerifiedInput(PLAN.source_sha, b'wrong', PLAN.input_version, base),
                        VerifiedInput(PLAN.source_sha, b'proposal', 'fixture-v2', base),
                        VerifiedInput(PLAN.source_sha, b'proposal', PLAN.input_version, state / 'missing.xlsx')):
                with self.subTest(bad=bad), self.assertRaises((ValueError, OSError)):
                    start(state, job, 57, bad, copy, desktop, single_writer=True)
            self.assertFalse(copy.exists())
            self.assertEqual(desktop.saves, 0)
            sync.write_bytes(b'changed sync')
            with self.assertRaisesRegex(ValueError, 'synchronization point changed'):
                start(state, job, 57, inputs, copy, desktop, single_writer=True)
            sync.write_bytes(b'sync')
            report = start(state, job, 57, inputs, copy, desktop, single_writer=True)
            self.assertEqual(report['output_sha256'], digest(b'saved'))
            self.assertEqual(report['acceptance'], 'not-accepted')
            self.assertEqual(base.read_bytes(), b'base')
            self.assertEqual(sync.read_bytes(), b'sync')
            self.assertEqual(report['sync_sha256'], digest(b'sync'))
            self.assertNotIn('Neighbor', str(report))
            self.assertNotIn(str(state), str(report))

            def offline(record):
                raise ConnectionError('Issue unavailable')

            with self.assertRaises(ConnectionError):
                publish(state, job, offline)
            self.assertEqual(publish(state, job, lambda record: record), report)
            rendered = publish(state, job, markdown)
            self.assertIn(f'`{digest(b"saved")}`', rendered)
            self.assertIn('not-accepted', rendered)
            self.assertIn('portable-simulation', rendered)
            self.assertIn('portable simulation only', rendered)
            legacy = {key: value for key, value in report.items()
                      if key not in {'procedure_qualification', 'verified_markdown'}}
            self.assertIn('| Matching qualification | fixture-only |', markdown(legacy))
            self.assertNotIn('Procedure qualification', markdown(legacy))
            self.assertIn('changed Excel save metadata fields: workbookView.xWindow', rendered)
            self.assertNotIn('read-only desktop attestation', rendered)
            self.assertNotIn(str(state), rendered)
            with self.assertRaisesRegex(ValueError, 'already started'):
                start(state, job, 57, inputs, state / 'other.xlsx', desktop, single_writer=True)
            self.assertEqual(desktop.saves, 1)

    def test_unqualified_or_bad_readback_never_yields_publishable_evidence(self):
        for problem in ('unqualified', 'bad-package', 'same-session', 'wrong-m', 'wrong-wiring', 'base-changed'):
            with self.subTest(problem=problem), TemporaryDirectory() as directory:
                state = Path(directory)
                base = state / 'input.xlsx'
                base.write_bytes(b'base')
                plan = IntegrationPlan(57, PLAN.source_sha, digest(b'proposal'), PLAN.input_version, digest(b'base'))
                job = register(state, MERGE, plan, {'maintainer'})
                assert job is not None

                class BadDesktop(FixtureDesktop):
                    qualification = '' if problem == 'unqualified' else 'fixture-only'

                    def verify_package(self, base, result, folder):
                        if problem == 'bad-package':
                            raise ValueError('Passive preservation failed')
                        return super().verify_package(base, result, folder)

                    def reopen(self, copy, saved_sha256):
                        self.reopens += 1
                        if problem == 'base-changed':
                            base.write_bytes(b'changed elsewhere')
                        return Observation('save-session' if problem == 'same-session' else 'other-session',
                                           saved_sha256, False, False, False, True,
                                           {} if problem == 'wrong-m' else self.formulas,
                                           () if problem == 'wrong-wiring' else self.wiring)

                desktop = BadDesktop()
                copy = state / 'copy.xlsx'
                with self.assertRaises(ValueError):
                    start(state, job, 57, VerifiedInput(PLAN.source_sha, b'proposal', PLAN.input_version, base),
                          copy, desktop, single_writer=True)
                with self.assertRaises(FileNotFoundError):
                    publish(state, job, self.fail)
                self.assertEqual(desktop.saves, 0 if problem == 'unqualified' else 1)
                self.assertEqual(desktop.reopens, 0 if problem in ('unqualified', 'bad-package') else 1)

    def test_clean_preflight_block_can_wait_but_uncertain_probe_blocks_future_starts(self):
        for outcome in ('mismatch', 'unresolved', 'interrupted'):
            with self.subTest(outcome=outcome), TemporaryDirectory() as directory:
                state = Path(directory)
                base = state / 'input.xlsx'
                base.write_bytes(b'base')
                plan = IntegrationPlan(57, PLAN.source_sha, digest(b'proposal'), PLAN.input_version, digest(b'base'))
                job = register(state, MERGE, plan, {'maintainer'})
                assert job is not None
                inputs = VerifiedInput(PLAN.source_sha, b'proposal', PLAN.input_version, base)
                copy = state / 'copy.xlsx'

                class BlockedDesktop(FixtureDesktop):
                    def preflight(self, base, proposal):
                        if outcome == 'unresolved':
                            raise UnresolvedDesktop()
                        if outcome == 'interrupted':
                            raise KeyboardInterrupt()
                        raise ValueError('clean version mismatch')

                with self.assertRaises((KeyboardInterrupt, ValueError)):
                    start(state, job, 57, inputs, copy, BlockedDesktop(), single_writer=True)
                self.assertFalse(copy.exists())
                desktop = FixtureDesktop()
                if outcome != 'mismatch':
                    with self.assertRaisesRegex(ValueError, 'unresolved effects'):
                        start(state, job, 57, inputs, copy, desktop, single_writer=True)
                    self.assertEqual(desktop.saves, 0)
                else:
                    self.assertEqual(start(state, job, 57, inputs, copy, desktop, single_writer=True)['verification'],
                                     'simulated')


if __name__ == '__main__':
    unittest.main()
