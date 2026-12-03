"""Run the PQ supervisor and worker in fresh processes without loading real COM."""

from importlib import import_module
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import Any
import unittest


HERE = Path(__file__).resolve()
PRIVATE = 'PRIVATE-workbook-and-query'
R1_CODE = ('excel_pq_job.py', 'excel_pq_desktop.py', 'excel-onboarding.py', 'excel_power_query.py')

# This module owns every desktop boundary the real worker imports. No call delegates to Windows or Office.
COM_FIXTURE = '''
from datetime import datetime, timezone
import os
from pathlib import Path
import sys
import time

scenario = os.environ['PQ_FAILURE_SCENARIO']
work = Path(os.environ['PQ_FAILURE_WORK'])
secret = 'PRIVATE-workbook-and-query'

class App:
    Hwnd = 1
    Build = '20527.0'
    Ready = True
    EnableEvents = True
    AutomationSecurity = 1

    @property
    def Version(self):
        if scenario in ('detach', 'interrupt', 'timeout'):
            if scenario == 'timeout':
                print(secret, flush=True)
            print(secret, file=sys.stderr, flush=True)
            (work / 'reading').touch()
            deadline = time.monotonic() + (30 if scenario == 'timeout' else 12)
            while not (work / 'release').exists() and time.monotonic() < deadline:
                time.sleep(0.02)
        if scenario in ('read-error', 'cleanup', 'interrupt', 'timeout'):
            raise RuntimeError(secret + '\\nExcel Quit returned\\nverified normal Excel process exit')
        return '16.0' if scenario.startswith('r1-') else 'wrong-' + secret

    def Quit(self):
        if scenario in ('r1-exit', 'r1-denied'):
            raise RuntimeError(secret)

    class Workbooks:
        @staticmethod
        def Open(*args, **kwargs):
            return Book()

class Book:
    ReadOnly = False
    AutoSaveOn = False

    def Save(self):
        if scenario == 'r1-save':
            raise RuntimeError(secret)

    def Close(self, **kwargs):
        pass

def DispatchEx(name):
    assert name == 'Excel.Application'
    return App()

class Handle:
    def Close(self):
        pass

    def CloseDesktop(self):
        pass

def GetProcessTimes(handle):
    return {'CreationTime': datetime(2026, 1, 1, tzinfo=timezone.utc)}

def GetComputerName():
    return 'synthetic-host'

EnumProcesses = lambda: []
GetWindowThreadProcessId = lambda hwnd: (1, 42)
OpenProcess = lambda *args: Handle()
OpenInputDesktop = lambda *args: Handle()
GetModuleFileNameEx = lambda *args: 'EXCEL.EXE'
GetProcessId = lambda handle: 42
GetCurrentProcess = lambda: Handle()
GetExitCodeProcess = lambda handle: 0
WAIT_OBJECT_0, WAIT_TIMEOUT = 0, 258
terminated = False

def TerminateProcess(handle, exit_code):
    global terminated
    assert scenario in ('cleanup', 'cleanup-rejected') and exit_code == 1
    terminated = True

def WaitForSingleObject(handle, timeout):
    return WAIT_TIMEOUT if scenario in ('cleanup', 'cleanup-rejected', 'unconfirmed') and not terminated else WAIT_OBJECT_0
'''


def supervise(root: Path, operation: str) -> None:
    work = Path(os.environ['PQ_FAILURE_WORK'])
    sys.path.insert(0, str((work if operation == 'r1' else root) / 'runner'))
    job: Any = import_module('excel_pq_job')
    scenario = os.environ['PQ_FAILURE_SCENARIO']
    if scenario == 'timeout':
        job.WORKER_TIMEOUT = 10
    base = root / 'base.xlsx'
    if operation == 'r1':
        copy = work / 'noop/workbook.xlsx'
        job.R1_INPUT_SHA256 = job.digest(base.read_bytes())
        native: Any = import_module('excel_pq_desktop')
        native.R1_INPUT_SHA256 = job.R1_INPUT_SHA256
        pilot = job.onboarding()

        def synthetic_acl(*paths):
            if any(not path.is_relative_to(root) for path in paths):
                raise PermissionError('Outside synthetic root')
            if scenario == 'r1-denied' and any(path.suffix == '.saved' for path in paths):
                raise PermissionError(PRIVATE)

        pilot.require_private = synthetic_acl
        launch = job.command

        def isolated_worker(*args, **kwargs):
            # -I ignores environment search paths; insert the explicit fixture only in this test interpreter.
            if kwargs.get('r1_diagnostics'):
                args = (*args[:5], str(HERE), '--r1-worker', *args[5:])
            return launch(*args, **kwargs)

        job.command = isolated_worker
        repo = root / 'repo'
        revision = job.git(repo, 'rev-parse', 'HEAD').decode().strip()
        job.r1_phase(work, 'noop', copy, job.R1_INPUT_SHA256, repo=repo, revision=revision, trial=job.R1_NOOP_D01)
        return
    proposal = b'synthetic proposal'
    plan = job.IntegrationPlan(143, 'a' * 40, job.digest(proposal), 'fixture', job.digest(base.read_bytes()))

    class SyntheticDesktop(job.PilotDesktop):
        evidence_class = 'fixture-only'

        def preflight(self, base, proposal):
            # The input is only synthetic bytes; exercise the real write and recovery orchestration.
            return job.EXPECTED, job.WIRING

    pilot = job.onboarding()
    desktop = SyntheticDesktop(pilot, work, plan, 'fixture-only',
                               allow_forced_cleanup=scenario in ('cleanup', 'cleanup-rejected'))
    if operation == 'probe':
        desktop.start_only()
        return
    state = root / 'state'
    registered = job.register(state, job.MergeReceipt('fixture/pq', 1, 'b' * 40, 'operator', 'main'),
                              plan, {'operator'})
    inputs = job.VerifiedInput(plan.source_sha, proposal, plan.input_version, base)
    copy = work / 'private' / 'candidates' / job.LABEL / 'workbook.xlsx'
    if operation == 'start':
        job.start(state, registered, plan.issue, inputs, copy, desktop, single_writer=True)
    else:
        def forbidden_retry():
            raise AssertionError('Retry unexpectedly admitted')

        job.recover(state, registered, plan.issue, inputs, lambda _: desktop, forbidden_retry, single_writer=True)


def r1_worker(worker: Path) -> None:
    from hashlib import sha256

    sys.path.insert(0, str(worker.parent))
    native: Any = import_module('excel_pq_desktop')
    root = worker.parents[3]
    native.R1_INPUT_SHA256 = sha256((root / 'base.xlsx').read_bytes()).hexdigest()

    def synthetic_acl(*paths):
        assert all(path.is_relative_to(root) and path.resolve(strict=True) == path for path in paths)

    native.r1_require_private = synthetic_acl
    sys.argv = sys.argv[2:]
    native.main()


class FailureFixture(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.work = self.root / 'kilo' / ('pq-pilot-' + 'f' * 32)
        (self.work / 'private/candidates/formula-only').mkdir(parents=True, mode=0o700)
        (self.root / 'state').mkdir()
        (self.root / 'base.xlsx').write_bytes(b'synthetic bytes, not an Excel file')
        runner = self.root / 'runner'
        runner.mkdir()
        for name in R1_CODE:
            (runner / name).write_bytes((HERE.parent / name).read_bytes())
        (runner / 'fake_excel.py').write_text(COM_FIXTURE, encoding='utf-8')
        (runner / 'win32com').mkdir()
        (runner / 'win32com/__init__.py').touch()
        (runner / 'win32com/client.py').write_text('from fake_excel import DispatchEx\n', encoding='ascii')
        for name in ('win32api', 'win32event', 'win32process', 'win32job', 'win32service'):
            (runner / f'{name}.py').write_text('from fake_excel import *\n', encoding='ascii')
        metadata = runner / 'pywin32-312.dist-info'
        metadata.mkdir()
        (metadata / 'METADATA').write_text('Name: pywin32\nVersion: 312\n', encoding='ascii')

    def invocation(self, scenario, operation='probe'):
        env = {**os.environ, 'PYTHONPATH': '', 'PYTHONNOUSERSITE': '1', 'TEMP': str(self.root),
               'TMP': str(self.root), 'TMPDIR': str(self.root), 'PQ_FAILURE_SCENARIO': scenario,
               'PQ_FAILURE_WORK': str(self.work)}
        return [sys.executable, '-I', '-B', '-X', 'utf8', str(HERE), '--supervise', str(self.root), operation], env


if __name__ == '__main__':
    if sys.argv[1:2] == ['--supervise']:
        supervise(Path(sys.argv[2]), sys.argv[3])
    elif sys.argv[1:2] == ['--r1-worker']:
        r1_worker(Path(sys.argv[2]))
