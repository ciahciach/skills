"""Process-isolated Excel worker for the synthetic pq-pilot command only."""

import hashlib
from contextlib import contextmanager
from datetime import datetime, timezone
from importlib import import_module
from importlib.metadata import version
from io import TextIOWrapper
import json
import os
import re
import subprocess
from pathlib import Path
import sys
import tempfile
import time
from typing import Any
from uuid import uuid4


LOADED = 'PilotLoaded'
NEIGHBOR = 'PilotNeighbor'
LABEL = 'formula-only'
BASE_M = '#table(type table [N = number], {{1}})'
EDITED_M = '#table(type table [N = number], {{2}})'
NEIGHBOR_M = '#table(type table [N = number], {{9}})'
STAGE_B_EDIT = '#table(type table [N = number], {{10}})'
STAGE_B_PINS = {
    'issue': 10,
    'source_sha': 'e0f2f41a7910eaf6ed667359715ed66526b35664',
    'proposal_sha256': '04905d01af922917509dfb05d8c371d22ba125b6cefd9cf5fd0670e411147351',
    'input_version': 'pq-eaa243144a8a49e7b0ce9d9989460790',
    'input_sha256': 'dcc4934b1532f594d8261d15f290c3e8f155782a052154f2e8ccfaeebbb0c091',
    'predecessor_job': 'a65ffd796cda0d461b750e4806161d09c0e88887eff8b807f5c7b4a472e9d0f2',
}
QUERY_AND_WAIT = 0x100400  # SYNCHRONIZE | PROCESS_QUERY_INFORMATION
# A3 covers standard start and read-only recovery on the exact #52 fixture.
# It does not qualify a retry write, forced cleanup, or customer workbooks.
JOB_PROCEDURE_QUALIFICATION: str | None = 'https://github.com/ciahciach/skills/issues/125#issuecomment-7351715598'
R1_INPUT_SHA256 = '605f50f718fdb53c70c5d2b9ca33b08f466924fbd9e13c075bf8f5c1d3a28607'
R1 = 'e24-125-a1-r1'
R1_NOOP_D01 = 'e24-125-a1-r1-noop-d01'
R1_CODE = ('excel_pq_job.py', 'excel_pq_desktop.py', 'excel-onboarding.py', 'excel_power_query.py')
R1_RUNTIME = {'excel': '16.0 build 20527.0', 'pywin32': '312'}
R1_FAILURE_CODES = frozenset({'close_failed', 'restore_events_failed', 'quit_failed', 'exit_wait_failed', 'exit_wait_timeout',
                              'cleanup_failed', 'final_hash_or_lock_failed', 'exit_receipt_failed', 'unclassified',
                              'save_evidence_missing', 'normal_exit_evidence_missing', 'process_identity_missing',
                              'evidence_read_denied', 'evidence_rejected'})


class R1Failure(RuntimeError):
    pass


@contextmanager
def r1_diagnostic(active: bool, code: str):
    try:
        yield
    except R1Failure:
        raise
    except Exception:
        if active:
            raise R1Failure(code) from None
        raise


def r1_paths(work: Path, action: str) -> tuple[Path, Path]:
    if action not in ('noop', 'save', 'reopen', 'recover-reopen'):
        raise ValueError('Operation is outside qualification scope.')
    target = (work / 'noop' / 'workbook.xlsx' if action in ('noop', 'reopen') else
              work / 'private' / 'candidates' / LABEL / 'workbook.xlsx')
    invocation = work / f'r1-{action}.invoked'
    if (work.parent != Path(tempfile.gettempdir()).resolve() / 'kilo'
            or not re.fullmatch(r'pq-pilot-[0-9a-f]{32}', work.name)
            or any(path.resolve() != path for path in (work, target, invocation))):
        raise ValueError('Operation does not match the pinned qualification trial.')
    return target, invocation


def r1_trial_scope(trial: str, action: str) -> None:
    if trial not in (R1, R1_NOOP_D01) or (trial == R1_NOOP_D01 and action not in ('noop', 'reopen')):
        raise ValueError('Operation is outside qualification scope.')


def r1_workspace(work: Path, manifest_sha: str, trial: str) -> None:
    manifest = work / 'qualification-input.json'
    runner = work / 'runner'
    payload = manifest.read_bytes()
    record = json.loads(payload)
    claim = json.loads((work / f'{trial}.claim.json').read_bytes())
    if (hashlib.sha256(payload).hexdigest() != manifest_sha
            or claim != {'trial': trial, 'workspace': work.name, 'manifest_sha256': manifest_sha}
            or claim != json.loads((work.parent / f'{trial}.claim.json').read_bytes())
            or record.get('trial') != trial or record.get('input_sha256') != R1_INPUT_SHA256
            or not re.fullmatch(r'[0-9a-f]{40}', record.get('revision', ''))
            or set(record.get('code', {})) != set(R1_CODE)):
        raise ValueError('Qualification claim does not match the pinned manifest.')
    for name in R1_CODE:
        path = runner / name
        if path.resolve() != path or hashlib.sha256(path.read_bytes()).hexdigest() != record['code'][name]:
            raise ValueError('Qualification code changed after staging.')
    base = work / 'fixture' / 'base.xlsx'
    if base.resolve() != base or base.stat().st_nlink != 1:
        raise ValueError('Qualification base is not private to this attempt.')
    with base.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != R1_INPUT_SHA256:
            raise ValueError('Qualification base changed after staging.')


def r1_write_receipt(path: Path, record: dict[str, Any]) -> None:
    with path.open('x', encoding='utf-8') as stream:
        json.dump(record, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())


def r1_read_receipt(path: Path, require_private: Any) -> Any:
    path.stat()
    try:
        require_private(path)
    except Exception:
        raise PermissionError('Qualification receipt access was denied.') from None
    with path.open('rb') as stream:
        raw = stream.read(16385)
    if len(raw) > 16384:
        raise ValueError('Oversized qualification receipt.')
    return json.loads(raw)


def valid_process_identities(row: dict[str, Any]) -> bool:
    try:
        worker, excel = row['worker'], row['excel']
        if not re.fullmatch(r'[0-9a-f]{32}', row['session']):
            return False
        for pid, birth in (worker, excel):
            if (type(pid) is not int or not 0 < pid < 2**32 or type(birth) is not str
                    or datetime.fromisoformat(birth).tzinfo != timezone.utc):
                return False
        return bool(worker[0] != excel[0])
    except (KeyError, TypeError, ValueError):
        return False


def r1_save_evidence(work: Path, manifest_sha: str, read: Any, current_host: Any, stopped: Any, *,
                     action: str = 'save') -> tuple[str, str]:
    if action not in ('noop', 'save'):
        raise ValueError('Unsupported qualification write phase.')
    def receipt(suffix: str, missing: str) -> dict[str, Any]:
        try:
            row = read(work / f'r1-{action}.{suffix}')
        except FileNotFoundError:
            raise R1Failure(missing) from None
        except (ValueError, RecursionError):
            raise R1Failure('evidence_rejected') from None
        except Exception:
            raise R1Failure('evidence_read_denied') from None
        if not isinstance(row, dict):
            raise R1Failure('evidence_rejected')
        return row

    processes = receipt('process', 'process_identity_missing')
    saved = receipt('saved', 'save_evidence_missing')
    phase = {'phase': action, 'manifest_sha256': manifest_sha, 'input_sha256': R1_INPUT_SHA256,
             'session': processes.get('session')}
    sha256 = saved.get('sha256')
    if (not isinstance(sha256, str) or not re.fullmatch(r'[0-9a-f]{64}', sha256)
            or any(processes.get(key) != value for key, value in phase.items())
            or saved != {**phase, 'sha256': sha256} or not valid_process_identities(processes)):
        raise R1Failure('evidence_rejected')
    end = receipt('exit', 'normal_exit_evidence_missing')
    if end != saved:
        raise R1Failure('evidence_rejected')
    with r1_diagnostic(True, 'evidence_read_denied'):
        if processes.get('host') != current_host() or not all(
                stopped(*processes[key]) is True for key in ('worker', 'excel')):
            raise R1Failure('normal_exit_evidence_missing')
    return sha256, processes['session']


def require_job_procedure() -> str:
    if JOB_PROCEDURE_QUALIFICATION is None:
        raise ValueError('No pinned qualification for this job procedure; desktop start and recovery are disabled.')
    return JOB_PROCEDURE_QUALIFICATION


def r1_require_private(*paths: Path) -> None:
    if any(path.resolve(strict=True) != path for path in paths):
        raise ValueError('R1 requires existing canonical private paths.')
    if os.name != 'nt':
        raise ValueError('R1 requires verified Windows ACLs.')
    api, security = (import_module(name) for name in ('win32api', 'win32security'))
    token = security.OpenProcessToken(api.GetCurrentProcess(), security.TOKEN_QUERY)
    try:
        operator = security.ConvertSidToStringSid(security.GetTokenInformation(token, security.TokenUser)[0])
    finally:
        token.Close()
    allowed = {operator, 'S-1-5-18', 'S-1-5-32-544'}
    for path in paths:
        descriptor = security.GetNamedSecurityInfo(str(path), security.SE_FILE_OBJECT,
                                                   security.OWNER_SECURITY_INFORMATION | security.DACL_SECURITY_INFORMATION)
        dacl = descriptor.GetSecurityDescriptorDacl()
        if dacl is None or security.ConvertSidToStringSid(descriptor.GetSecurityDescriptorOwner()) not in allowed:
            raise ValueError('R1 ACL does not establish private storage.')
        for index in range(dacl.GetAceCount()):
            (kind, _), _, sid = dacl.GetAce(index)
            if (kind not in (security.ACCESS_ALLOWED_ACE_TYPE, security.ACCESS_DENIED_ACE_TYPE)
                    or (kind == security.ACCESS_ALLOWED_ACE_TYPE
                        and security.ConvertSidToStringSid(sid) not in allowed | {'S-1-3-4'})):
                raise ValueError('R1 ACL does not establish private storage.')


def require_r1_launcher(contract: dict[str, Any] | None, action: str, path: Path, sha256: str,
                        invocation: Path, manifest_sha: str, trial: str) -> Any:
    if (type(contract) is not dict or type(contract.get('parent_pid')) is not int
            or contract['parent_pid'] != os.getppid() or contract.get('phase') != action
            or contract.get('path') != str(path) or contract.get('sha256') != sha256
            or contract.get('invocation') != str(invocation) or contract.get('manifest_sha256') != manifest_sha):
        raise ValueError('R1 requires a matching contract from its independently pinned reviewed launcher.')
    revision = contract.get('revision')
    repo = contract.get('repo')
    if (not isinstance(revision, str) or not re.fullmatch(r'[0-9a-f]{40}', revision)
            or not isinstance(repo, str) or not Path(repo).is_absolute() or Path(repo).resolve() != Path(repo)):
        raise ValueError('R1 contract has no canonical reviewed revision.')
    runner = Path(__file__).resolve().parent
    work = invocation.parent
    if runner != work / 'runner':
        raise ValueError('R1 contract is outside its private workspace.')
    r1_require_private(work.parent, work, runner, *(runner / name for name in R1_CODE), path.parent, path,
                       invocation, work / 'qualification-input.json', work / f'{trial}.claim.json',
                       work.parent / f'{trial}.claim.json', work / 'fixture', work / 'fixture' / 'base.xlsx',
                       work / 'report.json')
    if action in ('save', 'recover-reopen'):
        r1_require_private(path.with_name('plan.json'))
    for name in R1_CODE:
        module = runner / name
        blob = subprocess.run(['git', '--no-replace-objects', 'show', f'{revision}:scripts/{name}'],
                              cwd=repo, capture_output=True, check=True, timeout=15).stdout
        if module.resolve() != module or module.read_bytes() != blob:
            raise ValueError('R1 code does not match the reviewed Git blobs.')
    sys.path.insert(0, str(runner))
    try:
        pilot = import_module('excel_pq_job').onboarding()
    finally:
        sys.path.pop(0)
    if json.loads((work / 'qualification-input.json').read_bytes())['revision'] != revision:
        raise ValueError('R1 manifest does not name the independently supplied revision.')
    return pilot


def process_birth(handle: Any) -> str:
    times = import_module('win32process').GetProcessTimes(handle)
    return str(times['CreationTime'].astimezone(timezone.utc).isoformat())


def exited(pid: int, birth: str, *, classify_read_error: bool = False) -> bool:
    api = import_module('win32api')
    events = import_module('win32event')
    if type(pid) is not int or not 0 < pid < 2**32 or not isinstance(birth, str):
        return False
    try:
        recorded = datetime.fromisoformat(birth)
    except ValueError:
        return False
    if recorded.tzinfo != timezone.utc:
        return False
    try:
        handle = api.OpenProcess(QUERY_AND_WAIT, False, pid)
    except import_module('pywintypes').error as error:
        # A recorded PID no longer exists. Access denied does not establish exit.
        if error.winerror == 87:  # ERROR_INVALID_PARAMETER
            return True
        if classify_read_error:
            raise
        return False
    try:
        current = datetime.fromisoformat(process_birth(handle))
        return current > recorded or (current == recorded
                                      and events.WaitForSingleObject(handle, 0) == events.WAIT_OBJECT_0)
    finally:
        handle.Close()


def job_invocation(action: str, path: Path, sha256: str, invocation: Path) -> dict[str, str]:
    if (action not in ('save', 'reopen', 'recover-reopen')
            or not re.fullmatch(rf'{action}-[0-9a-f]{{32}}\.invoked', invocation.name)
            or not re.fullmatch(r'[0-9a-f]{64}', sha256)):
        raise ValueError('Invalid job invocation identity.')
    return {'invocation': invocation.name, 'action': action, 'copy': str(path), 'sha256': sha256}


def run(action: str, path: Path, approved_sha: str,
        expected_runtime: dict[str, str] | None = None, invocation: Path | None = None, *,
        r1_manifest: str | None = None, r1_contract: dict[str, Any] | None = None,
        allow_forced_cleanup: bool = False) -> dict[str, Any]:
    r1_phase = action
    if allow_forced_cleanup and ((invocation is None and action != 'identity') or r1_manifest is not None):
        raise ValueError('Forced cleanup is limited to a native job invocation.')
    if action == 'identity' and allow_forced_cleanup:
        require_job_procedure()
        if expected_runtime != R1_RUNTIME:
            raise ValueError('Forced cleanup requires the pinned desktop runtime guard.')
    if r1_manifest is not None:
        if invocation is None:
            raise ValueError('Operation is outside qualification scope.')
        work = invocation.parent
        target, expected_invocation = r1_paths(work, action)
        if (expected_runtime != R1_RUNTIME or invocation != expected_invocation or path != target
                or (action in ('noop', 'save') and approved_sha != R1_INPUT_SHA256)):
            raise ValueError('Operation does not match the pinned qualification trial.')
        trial = r1_contract.get('trial', R1) if type(r1_contract) is dict else R1
        r1_trial_scope(trial, action)
        pilot = require_r1_launcher(r1_contract, action, path, approved_sha, invocation, r1_manifest, trial)
        r1_workspace(work, r1_manifest, trial)
        def read_receipt(p: Path) -> Any:
            return r1_read_receipt(p, r1_require_private)

        base = (work / 'fixture' / 'base.xlsx').read_bytes()
        if action == 'reopen':
            saved_sha, _ = r1_save_evidence(work, r1_manifest, read_receipt,
                                            lambda: import_module('win32api').GetComputerName(),
                                            lambda pid, birth: exited(pid, birth, classify_read_error=True), action='noop')
            if saved_sha != approved_sha:
                raise ValueError('Qualification no-op has no matching save and process exit.')
        if action in ('save', 'recover-reopen'):
            snapshot = pilot.checked_query_snapshot(base)
        if action == 'save':
            noop_copy = work / 'noop' / 'workbook.xlsx'
            r1_require_private(noop_copy.parent, noop_copy)
            data = noop_copy.read_bytes()
            marker = read_receipt(work / 'r1-noop.verified')
            sha256 = hashlib.sha256(data).hexdigest()
            close = read_receipt(work / 'r1-reopen.exit')
            reopen = read_receipt(work / 'r1-reopen.process')
            expected = {'manifest_sha256': r1_manifest, 'input_sha256': sha256, 'phase': 'reopen',
                        'session': reopen['session']}
            if (marker != {'manifest_sha256': r1_manifest, 'input_sha256': approved_sha, 'sha256': sha256}
                    or close != {**expected, 'sha256': sha256}
                    or any(reopen.get(key) != value for key, value in expected.items())
                    or not valid_process_identities(reopen)
                    or reopen['host'] != import_module('win32api').GetComputerName()
                    or not all(exited(*reopen[key]) is True for key in ('worker', 'excel'))):
                raise ValueError('Qualification no-op is not verified.')
            pilot.verify_query_copy(base, snapshot, data, snapshot.queries, noop_copy.parent)
        if action == 'recover-reopen':
            saved_sha, _ = r1_save_evidence(work, r1_manifest, read_receipt,
                                            lambda: import_module('win32api').GetComputerName(),
                                            lambda pid, birth: exited(pid, birth, classify_read_error=True))
            if saved_sha != approved_sha:
                raise ValueError('Qualification recovery has no matching save and process exit.')
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != saved_sha:
                raise ValueError('Qualification copy no longer matches the save result.')
            pilot.verify_query_copy(base, snapshot, data, {LOADED: EDITED_M, NEIGHBOR: NEIGHBOR_M}, path.parent,
                                    synthetic_pq_job_geometry=True)
        r1_write_receipt(invocation.with_suffix('.accepted'), {'manifest_sha256': r1_manifest})
    elif invocation is not None:
        require_job_procedure()
    recovering = action == 'recover-reopen'
    if recovering:
        action = 'reopen'
    candidate = ('private', 'candidates', LABEL, 'workbook.xlsx')
    noop = ('noop', 'workbook.xlsx')
    layouts: dict[str, set[tuple[str, ...]]] = {'create': {('fixture', 'base.xlsx')}, 'noop': {noop},
                                                'save': {candidate}, 'reopen': {noop, candidate}}
    prefix = Path(tempfile.gettempdir()).resolve() / 'kilo'
    probe = action == 'identity'
    if not probe:
        relative = path.relative_to(prefix).parts
        if (len(relative) < 2 or not relative[0].startswith('pq-pilot-') or path.resolve() != path
                or relative[1:] not in layouts[action]):
            raise ValueError('Expected a fresh synthetic pilot path.')
    def digest() -> str:
        if path.stat().st_nlink != 1:
            raise RuntimeError('Expected a disposable workbook without hard links.')
        with path.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest()

    def step(message: str) -> None:
        print(message, file=sys.stderr, flush=True)

    request: dict[str, str] = {}
    stage_b = False
    if not probe and action != 'create':
        attempt = prefix / relative[0]
        if invocation is not None:
            request = ({'action': r1_phase, 'sha256': approved_sha} if r1_manifest is not None else
                       job_invocation(r1_phase, path, approved_sha, invocation))
            if (invocation.parent != attempt or invocation.suffix != '.invoked'
                    or json.loads(invocation.read_bytes()) != request):
                raise RuntimeError('Missing matching private invocation record.')
        elif recovering:
            raise RuntimeError('Recovery requires a private invocation record.')
        phases = json.loads((attempt / 'report.json').read_bytes())['phases']
        approval = phases['plan']
        plan = approval['plan']
        if 'integration' in plan and invocation is None:
            raise ValueError('Integration job copies require a qualified procedure and a private invocation record.')
        integration = plan.get('integration', {})
        if integration.get('predecessor_job') is not None:
            unsigned = {key: value for key, value in plan.items() if key != 'planSha256'}
            stage_b = (integration == STAGE_B_PINS and invocation is not None and r1_manifest is None
                       and r1_phase in ('save', 'reopen') and expected_runtime == R1_RUNTIME
                       and not allow_forced_cleanup and relative[1:] == candidate
                       and plan['baseSha256'] == STAGE_B_PINS['input_sha256']
                       and plan['planSha256'] == hashlib.sha256(json.dumps(unsigned, sort_keys=True).encode()).hexdigest())
            if not stage_b:
                raise ValueError('The worker is outside the exact stage B qualification scope.')
        if not approval['approved'] or approval['afterM'] != (STAGE_B_EDIT if stage_b else EDITED_M):
            raise RuntimeError('The synthetic plan was not approved.')
        if action in ('noop', 'save') and plan['baseSha256'] != approved_sha:
            raise RuntimeError('The copy does not match the approved base SHA-256.')
        if action == 'save' or recovering:
            receipt = json.loads(path.with_name('plan.json').read_bytes())
            if receipt != {'planSha256': plan['planSha256']}:
                raise RuntimeError('The copy has no matching pq-prepare receipt.')
        if action == 'reopen' and not recovering:
            if r1_manifest is not None:
                save = json.loads((attempt / 'r1-noop.saved').read_bytes())
            elif invocation is not None:
                save = json.loads((attempt / 'save.json').read_bytes())
            else:
                save = phases['noop']['save'] if relative[1:] == noop else phases['save']
            if save['sha256'] != approved_sha:
                raise RuntimeError('The reopen does not match the reported save SHA-256.')

    lock = path.with_name('~$' + path.name)
    if not probe and (lock.exists() or (action == 'create' and path.exists())):
        raise RuntimeError('Workbook is locked or already exists.')
    if action not in ('create', 'identity') and digest() != approved_sha:
        raise RuntimeError('Workbook no longer matches the supplied SHA-256.')
    if stage_b:
        authorize_stage_b_phase(action, path, approved_sha)

    step('check desktop runtime')
    backend = version('pywin32')
    if not probe and expected_runtime is not None and expected_runtime['pywin32'] != backend:
        raise RuntimeError('The installed pywin32 does not match the qualified runtime.')
    client = import_module('win32com.client')
    api = import_module('win32api')
    jobs = import_module('win32job')
    wait = import_module('win32event')
    processes = import_module('win32process')
    desktop = import_module('win32service').OpenInputDesktop(0, False, 1)  # DESKTOP_READOBJECTS
    desktop.CloseDesktop()

    existing = set(processes.EnumProcesses())
    step('start dedicated Excel')
    app = client.DispatchEx('Excel.Application')
    _, pid = processes.GetWindowThreadProcessId(app.Hwnd)
    if not pid or pid in existing:
        raise RuntimeError('Excel did not start in a dedicated process.')

    job = None
    process = None
    owned_identity = None
    receipt_phase: dict[str, Any] | None = None
    quit_returned = False
    probe_result: dict[str, Any] = {}
    try:
        step('verify dedicated Excel process')
        process = api.OpenProcess(QUERY_AND_WAIT | 0x101, False, pid)
        image = processes.GetModuleFileNameEx(process, 0)
        if (processes.GetProcessId(process) != pid or Path(image).name.lower() != 'excel.exe'
                or processes.GetWindowThreadProcessId(app.Hwnd)[1] != pid):
            raise RuntimeError('The dedicated Excel process identity could not be verified.')
        owned_identity = (pid, process_birth(process), image)
        if invocation is None and not probe:
            step('attach Excel to timeout job')
            job = jobs.CreateJobObject(None, f'Local\\pq-pilot-{uuid4()}')
            # Only the historical pilot uses job-close containment.
            policy = jobs.QueryInformationJobObject(job, jobs.JobObjectExtendedLimitInformation)
            policy['BasicLimitInformation']['LimitFlags'] |= jobs.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            jobs.SetInformationJobObject(job, jobs.JobObjectExtendedLimitInformation, policy)
            jobs.AssignProcessToJobObject(job, process)
            step('Excel attached to timeout job')

        step('configure Excel opening effects')
        if probe:
            step('read start-only runtime state')
        runtime = {'excel': f'{app.Version} build {app.Build}', 'pywin32': backend}
        if probe:
            step('start-only runtime state read')
            if expected_runtime is not None:
                step('start-only runtime matched policy' if runtime == expected_runtime else
                     'start-only runtime rejected by policy')
            probe_result['runtime'] = runtime
            return probe_result
        if expected_runtime is not None and runtime != expected_runtime:
            raise RuntimeError('Excel does not match the qualified runtime; no workbook was opened.')
        observed: dict[str, Any] = {'runtime': runtime}
        if expected_runtime is not None:
            observed['session'] = uuid4().hex
        receipt_phase = ({'phase': r1_phase, 'manifest_sha256': r1_manifest, 'input_sha256': approved_sha,
                          'session': observed['session']} if r1_manifest is not None else {'request': request})
        if invocation is not None:
            assert owned_identity is not None
            # Publish identities before any workbook open, including when the caller later disappears.
            with invocation.with_suffix('.process').open('x', encoding='utf-8') as stream:
                json.dump({**receipt_phase, 'host': api.GetComputerName(), 'session': observed['session'],
                           'excel': [pid, owned_identity[1]],
                           'worker': [os.getpid(), process_birth(api.GetCurrentProcess())]}, stream)
                stream.flush()
                os.fsync(stream.fileno())
        app.Visible = False
        app.DisplayAlerts = False
        app.ScreenUpdating = False
        events = app.EnableEvents
        app.EnableEvents = False
        book = None
        try:
            if lock.exists() or (action != 'create' and digest() != approved_sha):
                raise RuntimeError('Workbook was locked or changed before Open.')
            if action == 'create':
                step('create synthetic queries and worksheet table')
                book = app.Workbooks.Add(-4167)  # xlWBATWorksheet
                sheet = book.Worksheets(1)
                sheet.Name = 'Odbior'
                book.Queries.Add(LOADED, BASE_M)
                book.Queries.Add(NEIGHBOR, NEIGHBOR_M)
                # Load both literal queries once so Excel initializes their save metadata symmetrically.
                for query, name, column, value in ((LOADED, 'PilotTable', 'B', 1),
                                                   (NEIGHBOR, 'PilotNeighborTable', 'E', 9)):
                    connection = (f'OLEDB;Provider=Microsoft.Mashup.OleDb.1;Data Source=$Workbook$;'
                                  f'Location={query};Extended Properties=""')
                    table = sheet.ListObjects.Add(SourceType=0, Source=connection,
                                                  Destination=sheet.Range(f'{column}5'))
                    table.Name = name
                    query_table = table.QueryTable
                    query_table.CommandType = 2  # xlCmdSql
                    query_table.CommandText = f'SELECT * FROM [{query}]'
                    query_table.RefreshOnFileOpen = False
                    query_table.RefreshPeriod = 0
                    oledb = query_table.WorkbookConnection.OLEDBConnection
                    oledb.RefreshOnFileOpen = False
                    oledb.RefreshPeriod = 0
                    step(f'populate fixture from literal M: {query}')
                    if not query_table.Refresh(False) or sheet.Range(f'{column}6').Value2 != value:
                        raise RuntimeError(f'Could not initialize synthetic {column}6 to {value}.')
                step('save synthetic fixture')
                book.SaveAs(str(path), 51, AddToMru=False)  # xlOpenXMLWorkbook (.xlsx)
                observed['fixtureOnlyRefresh'] = True
            else:
                read_only = action == 'reopen'
                step('open disposable copy')
                security = app.AutomationSecurity
                try:
                    app.AutomationSecurity = 3  # msoAutomationSecurityForceDisable
                    book = app.Workbooks.Open(str(path), UpdateLinks=0, ReadOnly=read_only,
                                              IgnoreReadOnlyRecommended=True, AddToMru=False)
                finally:
                    app.AutomationSecurity = security
                for _ in range(20):
                    if app.Ready:
                        break
                    time.sleep(1)
                else:
                    raise RuntimeError('Excel did not become ready within 20 seconds.')
                if bool(book.ReadOnly) != read_only:
                    raise RuntimeError('Workbook opened in an unexpected access mode.')
                if read_only:
                    step('read saved formulas and load destination')
                    sheet = book.Worksheets('Odbior')
                    table = sheet.ListObjects('PilotTable')
                    value = sheet.Range('B6').Value2
                    if value != 1 or table.Range.Address != '$B$5:$B$6':
                        raise RuntimeError('Native reopen did not preserve the loaded range and B6 = 1.')
                    observed.update(readOnly=True, b6=value, loadRange='Odbior!B5:B6',
                                    connection=table.QueryTable.WorkbookConnection.Name,
                                    queries={query.Name: query.Formula.strip() for query in book.Queries})
                    if expected_runtime is not None:
                        neighbor = sheet.ListObjects('PilotNeighborTable')
                        if sheet.Range('E6').Value2 != 9 or len(book.Connections) != 2:
                            raise RuntimeError('Native reopen did not preserve the neighboring worksheet load.')
                        observed['wiring'] = [item for load in (table, neighbor) for item in
                                              (load.Name, f'{sheet.Name}!{load.Range.Address.replace("$", "")}',
                                               load.QueryTable.WorkbookConnection.Name)]
                else:
                    step('save disposable copy')
                    if book.AutoSaveOn:
                        raise RuntimeError('AutoSave must be off before native save.')
                    if action == 'save':
                        if stage_b:
                            before = {query.Name: query.Formula.strip() for query in book.Queries}
                            if before != {LOADED: EDITED_M, NEIGHBOR: NEIGHBOR_M}:
                                raise RuntimeError('The opened copy does not contain the exact stage A expressions.')
                            book.Queries(NEIGHBOR).Formula = STAGE_B_EDIT
                        else:
                            book.Queries(LOADED).Formula = EDITED_M
                    else:
                        book.Saved = False  # Force a physical save without changing workbook content.
                    book.Save()
                    step('save returned')
                    if r1_manifest is not None and invocation is not None:
                        r1_write_receipt(invocation.with_suffix('.saved'), {**receipt_phase, 'sha256': digest()})
                observed.update(refresh=False, macros=False, linksUpdated=False)
        finally:
            try:
                with r1_diagnostic(r1_manifest is not None, 'close_failed'):
                    if book is not None:
                        step('close without saving again')
                        book.Close(SaveChanges=False)
                        step('workbook close returned')
            finally:
                with r1_diagnostic(r1_manifest is not None, 'restore_events_failed'):
                    app.EnableEvents = events
    finally:
        cleanup_sha = None
        try:
            if owned_identity is not None:
                with r1_diagnostic(r1_manifest is not None, 'quit_failed'):
                    step('quit dedicated Excel')
                    app.Quit()
                    quit_returned = True
                    step('Excel Quit returned')
        finally:
            app = book = sheet = table = neighbor = query_table = oledb = None
            step('released local Excel references')
            try:
                with r1_diagnostic(r1_manifest is not None, 'exit_wait_failed'):
                    if owned_identity is not None and (invocation is not None or probe):
                        outcome = wait.WaitForSingleObject(process, 10000)
                        if outcome == wait.WAIT_TIMEOUT:
                            if r1_manifest is not None:
                                raise R1Failure('exit_wait_timeout')
                            if not allow_forced_cleanup:
                                raise RuntimeError('Excel did not exit; forced cleanup was not authorized.')
                            if invocation is not None and receipt_phase is not None:
                                r1_write_receipt(invocation.with_suffix('.cleanup-start'), receipt_phase)
                            current = (processes.GetProcessId(process), process_birth(process),
                                       processes.GetModuleFileNameEx(process, 0))
                            if current != owned_identity:
                                raise RuntimeError('Refusing cleanup: Excel process identity changed.')
                            try:
                                if invocation is not None and receipt_phase is not None:
                                    cleanup_sha = digest()
                            finally:
                                api.TerminateProcess(process, 1)
                                if wait.WaitForSingleObject(process, 2000) != wait.WAIT_OBJECT_0:
                                    raise RuntimeError('The dedicated Excel process did not confirm exit after cleanup.')
                            step('forced cleanup of the verified Excel process')
                            probe_result['processExit'] = 'forced-cleanup'
                        elif outcome != wait.WAIT_OBJECT_0:
                            raise RuntimeError('The dedicated Excel process did not confirm exit.')
                        elif processes.GetExitCodeProcess(process) != 0:
                            raise RuntimeError('The dedicated Excel process returned a nonzero exit code.')
                        elif quit_returned:
                            step('verified normal Excel process exit')
                            probe_result['processExit'] = 'normal'
            finally:
                with r1_diagnostic(r1_manifest is not None, 'cleanup_failed'):
                    try:
                        if job is not None:
                            job.Close()
                    finally:
                        if process is not None:
                            process.Close()

    with r1_diagnostic(r1_manifest is not None, 'final_hash_or_lock_failed'):
        observed['sha256'] = digest()
        if lock.exists() or (action == 'reopen' and observed['sha256'] != approved_sha):
            raise RuntimeError('Closing Excel left a lock or the read-only workbook bytes changed.')
        if cleanup_sha is not None:
            if observed['sha256'] != cleanup_sha:
                raise RuntimeError('The workbook bytes changed during forced Excel cleanup.')
            if invocation is not None:
                assert receipt_phase is not None
                r1_write_receipt(invocation.with_suffix('.cleanup'), {**receipt_phase, 'sha256': cleanup_sha})
            observed['processExit'] = 'forced-cleanup'
        elif invocation is not None:
            observed['processExit'] = 'normal'
    if r1_manifest is not None and invocation is not None:
        assert receipt_phase is not None
        with r1_diagnostic(True, 'exit_receipt_failed'):
            r1_write_receipt(invocation.with_suffix('.exit'), {**receipt_phase, 'sha256': observed['sha256']})
    return observed


def authorize_stage_b_phase(action: str, path: Path, sha256: str) -> None:
    from excel_pq_job import STAGE_B_JOB, canonical_job_store, job_path, onboarding, write_once

    if action not in ('save', 'reopen') or (action == 'save' and sha256 != STAGE_B_PINS['input_sha256']):
        raise ValueError('The stage B phase does not match the pinned input.')
    state = canonical_job_store()
    claim = job_path(state, STAGE_B_JOB, '.started')
    permit = job_path(state, STAGE_B_JOB, '.stage-b-permit')
    if not claim.is_file() or not permit.is_file():
        raise ValueError('B requires a canonical claim and a verified handoff permit.')
    onboarding().require_private(state, claim, permit)
    started = json.loads(claim.read_bytes())
    if json.loads(permit.read_bytes()) != {
            'attempt': started['attempt'], 'copy': str(path), 'host': import_module('win32api').GetComputerName(),
            'input_sha256': STAGE_B_PINS['input_sha256'],
    } or started['copy'] != str(path):
        raise ValueError('The stage B permission does not match the canonical attempt.')
    if action == 'reopen':
        save = job_path(state, STAGE_B_JOB, '.stage-b-save')
        onboarding().require_private(save)
        if json.loads(save.read_bytes()) != {'attempt': started['attempt'], 'sha256': STAGE_B_PINS['input_sha256']}:
            raise ValueError('The stage B reopen requires the matching prior save claim.')
    write_once(job_path(state, STAGE_B_JOB, f'.stage-b-{action}'), {'attempt': started['attempt'], 'sha256': sha256})


def main() -> None:
    if isinstance(sys.stdout, TextIOWrapper):
        sys.stdout.reconfigure(encoding='utf-8')
    qualification = sys.argv[1:2] == ['qualify-r1']
    try:
        action, filename, expected_sha, *guard = sys.argv[1:]
        if action == 'qualify-r1':
            if guard:
                raise ValueError('R1 phase contracts must arrive on standard input.')
            raw = sys.stdin.buffer.read(16385)
            if not raw or len(raw) > 16384:
                raise ValueError('Missing bounded R1 parent contract.')
            contract = json.loads(raw)
            phase = contract['phase']
            result = run(phase, Path(filename), expected_sha, R1_RUNTIME, Path(contract['invocation']),
                         r1_manifest=contract['manifest_sha256'], r1_contract=contract)
            if phase != 'save':
                print(json.dumps(result))
            return
        cleanup_guard_size = 2 if action == 'identity' else 3
        allow_forced_cleanup = len(guard) == cleanup_guard_size and guard[-1] == '--allow-forced-cleanup'
        if allow_forced_cleanup:
            guard.pop()
        if ((guard and (len(guard) > 2 or action not in ('identity', 'save', 'reopen', 'recover-reopen')))
                or (action == 'identity' and len(guard) != 1)
                or (action == 'recover-reopen' and len(guard) != 2)
                or (len(guard) == 2 and action not in ('save', 'reopen', 'recover-reopen'))):
            raise ValueError('Expected the runtime guard for identity, formula save or independent reopen.')
        print(json.dumps(run(action, Path(filename), expected_sha, json.loads(guard[0]) if guard else None,
                             Path(guard[1]) if len(guard) == 2 else None,
                             allow_forced_cleanup=allow_forced_cleanup)))
    except Exception as error:
        if qualification:
            code = str(error) if isinstance(error, R1Failure) else 'unclassified'
            print(f'R1_FAILURE={code if code in R1_FAILURE_CODES else "unclassified"}', file=sys.stderr)
        else:
            # Exception text must not inject lines that the supervisor recognizes as stage evidence.
            print(f'{type(error).__name__}: {str(error)!r}', file=sys.stderr)
        raise SystemExit(1)


if __name__ == '__main__':
    main()
