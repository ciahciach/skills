"""One controlled, manually started Power Query integration job."""

import argparse
import ctypes
from dataclasses import asdict, dataclass
from functools import cache
import hashlib
from importlib import import_module
from importlib.metadata import version
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
import json
import os
from pathlib import Path
import posixpath
import re
import sqlite3
from string import Template
import subprocess
import sys
import tempfile
from typing import Any, Callable, Protocol, TypeVar
from uuid import uuid4
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from excel_pq_desktop import (BASE_M, EDITED_M, LABEL, LOADED, NEIGHBOR, NEIGHBOR_M, STAGE_B_EDIT, STAGE_B_PINS, R1, R1_CODE,
                              R1_FAILURE_CODES, R1_INPUT_SHA256, R1_NOOP_D01, R1Failure, exited, job_invocation, r1_paths,
                              r1_read_receipt, r1_save_evidence, r1_trial_scope, require_job_procedure,
                              valid_process_identities)


TOOLS = Path(__file__).resolve().parent
ROUTER = 'skills/in-progress/excel-router/route.py'
# Exact route.py blob at 45ed737f330a9b4dfd4a9ad6f43fa631bdf6313e.
ROUTER_BLOB = '1f01a9e7c1654ad61b67b0ce2691a74ded5d7546'
MANIFEST = 'excel/integration-jobs/{pr}.json'
PROPOSAL = 'excel/power-query.json'
PUBLISHED_EVIDENCE = 'excel/integration-evidence/{job}.md'
MAX_PACKAGE = 64 * 1024 * 1024
WORKER_TIMEOUT = 180
QUALIFICATION = 'https://github.com/ciahciach/skills/pull/58'
NATIVE_RETRY_QUALIFICATION: str | None = 'https://github.com/ciahciach/skills/issues/125#issuecomment-7353270108'
RUNTIME = {'excel': '16.0 build 20527.0', 'pywin32': '312'}
LOADS = (('PilotTable', 'Odbior!B5:B6', 'Connection'), ('PilotNeighborTable', 'Odbior!E5:E6', 'Connection1'))
WIRING = tuple(value for load in LOADS for value in load)
EXPECTED = {LOADED: EDITED_M, NEIGHBOR: NEIGHBOR_M}
STAGE_B_JOB = '3ba9faf7b4c0d1ecfdfa2ff6150e9716870af71aee8886f7f77f15c3fdc3ea28'
STAGE_B_SYNC = '43d05a7e6ea1ac3e7c1cfc85ad41fe9498e0e6089d45c874179387563f06dab8'
STAGE_B_TRIAL = 'Exact synthetic stage B qualification attempt for #126; not a routine write qualification'


@dataclass(frozen=True)
class IntegrationPlan:
    issue: int
    source_sha: str
    proposal_sha256: str
    input_version: str
    input_sha256: str
    predecessor_job: str | None = None


@dataclass(frozen=True)
class MergeReceipt:
    """Authoritative merged-PR metadata, not an Issue status or notification body."""

    repository: str
    pr: int
    merge_sha: str
    merged_by: str
    base: str


def write_once(path: Path, record: dict[str, Any]) -> None:
    onboarding().write_once(path, json.dumps(record, sort_keys=True).encode('utf-8'), writable=True)


def register(state: Path, merge: MergeReceipt, plan: IntegrationPlan | None,
             authorized_mergers: set[str]) -> str | None:
    """Record the plan found in the dedicated merge, supplied by a trusted intake."""
    if plan is None or merge.base != 'main' or merge.merged_by not in authorized_mergers:
        return None
    if (not re.fullmatch(r'[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+', merge.repository)
            or type(merge.pr) is not int or merge.pr < 1 or type(plan.issue) is not int or plan.issue < 1
            or not all(re.fullmatch(r'[0-9a-f]{40}', value) for value in (merge.merge_sha, plan.source_sha))
            or not all(re.fullmatch(r'[0-9a-f]{64}', value) for value in (plan.proposal_sha256, plan.input_sha256))
            or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}', plan.input_version)):
        raise ValueError('Invalid merge or pinned integration plan.')
    job = hashlib.sha256(f'{merge.repository.lower()}@{merge.merge_sha}'.encode()).hexdigest()
    if plan.predecessor_job is not None and (
            not re.fullmatch(r'[0-9a-f]{64}', plan.predecessor_job) or plan.predecessor_job == job):
        raise ValueError('Invalid predecessor job identifier.')
    path = state / f'{job}.json'
    pins = asdict(plan)
    if plan.predecessor_job is None:
        del pins['predecessor_job']
    record = {'merge': {**asdict(merge), 'repository': merge.repository.lower()}, 'plan': pins}
    try:
        write_once(path, record)
    except FileExistsError:
        if json.loads(path.read_bytes()) != record:
            raise ValueError('The merge has a conflicting integration plan.') from None
    return job


@dataclass(frozen=True)
class VerifiedInput:
    source_sha: str
    proposal: bytes
    version: str
    workbook: Path
    sync_path: Path | None = None
    sync_sha256: str | None = None
    original: Path | None = None
    trial_repo: Path | None = None
    executor_revision: str | None = None


@dataclass(frozen=True)
class Observation:
    session: str
    sha256: str
    refresh: bool
    macros: bool
    links: bool
    read_only: bool = False
    formulas: dict[str, str] | None = None
    wiring: tuple[str, ...] = ()
    process_exit: str | None = None


class Desktop(Protocol):
    @property
    def qualification(self) -> str: ...

    @property
    def environment(self) -> str: ...

    @property
    def evidence_class(self) -> str: ...

    def preflight(self, base: bytes, proposal: bytes) -> tuple[dict[str, str], tuple[str, ...]]: ...
    def save(self, copy: Path, input_sha256: str) -> Observation: ...
    def reopen(self, copy: Path, saved_sha256: str) -> Observation: ...
    def verify_package(self, base: bytes, result: bytes, folder: Path) -> list[str]: ...
    def verify_retry_base(self, base: bytes) -> None: ...
    def confirm_stopped(self, copy: Path) -> str | None: ...
    def recover_readback(self, copy: Path, saved_sha256: str) -> Observation: ...


class UnresolvedDesktop(Exception):
    """A desktop probe did not return a clean process result."""


class DesktopWorkerFailure(ValueError):
    """Redacted diagnostics built from the allowlisted worker stages."""


def require_native_input(version: str, sha256: str = R1_INPUT_SHA256) -> None:
    require_job_procedure()
    if (version, sha256) != (R1_INPUT_SHA256, R1_INPUT_SHA256):
        raise ValueError('The job is outside the exact synthetic input qualified for native start and recovery.')


class InvalidCopy(ValueError):
    """The passive verifier definitively rejected the persisted package."""


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# Portable admission only. No CLI or desktop adapter calls these boundaries.


def stage_r1_workspace(repo: Path, revision: str, base: Path, parent: Path, *, trial: str = R1) -> tuple[Path, Path, Path]:
    r1_trial_scope(trial, 'noop')
    if not re.fullmatch(r'[0-9a-f]{40}', revision):
        raise ValueError('Supply the exact reviewed revision tree.')
    code = {name: git(repo, 'show', f'{revision}:scripts/{name}') for name in R1_CODE}
    # Git blobs supply the executed bytes, not mutable worktree paths.
    if any((TOOLS / name).read_bytes().replace(b'\r\n', b'\n') != content for name, content in code.items()):
        raise ValueError('The local code does not match the reviewed revision.')
    if parent != Path(tempfile.gettempdir()).resolve() / 'kilo' or not parent.is_dir():
        raise ValueError('Use the existing temporary qualification directory.')
    pilot = onboarding()
    if base != base.resolve(strict=True):
        raise ValueError('Use the canonical synthetic workbook path.')
    pilot.require_private(base.parent, base)
    data = workbook_bytes(base)
    if digest(data) != R1_INPUT_SHA256:
        raise ValueError('Workbook does not match the pinned synthetic input.')
    pilot.require_private(parent)
    work, fixture, store = pilot.create_pilot_workspace(parent)
    tools = work / 'runner'
    tools.mkdir()
    pilot.require_private(work, fixture, store, tools)
    for name, content in code.items():
        pilot.write_once(tools / name, content)
    staged_base = fixture / 'base.xlsx'
    pilot.write_once(staged_base, data)
    pilot.require_private(staged_base, *(tools / name for name in code))
    write_once(work / 'qualification-input.json', {'trial': trial, 'revision': revision, 'input_sha256': digest(data),
                                                     'code': {name: digest(content) for name, content in code.items()}})
    manifest_sha = digest((work / 'qualification-input.json').read_bytes())
    claim = {'trial': trial, 'workspace': work.name, 'manifest_sha256': manifest_sha}
    try:
        write_once(parent / f'{trial}.claim.json', claim)
    except FileExistsError:
        raise ValueError('Qualification is already claimed; operator intervention is required.') from None
    write_once(work / f'{trial}.claim.json', claim)
    return work, staged_base, tools


def r1_phase(work: Path, action: str, copy: Path, expected_sha: str, *, repo: Path, revision: str,
             trial: str = R1) -> dict[str, Any]:
    r1_trial_scope(trial, action)
    target, invocation = r1_paths(work, action)
    if copy != target:
        raise ValueError('Qualification phase does not match the pinned workspace.')
    pilot = onboarding()
    manifest = work / 'qualification-input.json'
    claim = work / f'{trial}.claim.json'
    worker = work / 'runner' / 'excel_pq_desktop.py'
    anchor = work.parent / f'{trial}.claim.json'
    pilot.require_private(work.parent, work, copy.parent, copy, manifest, claim, anchor, worker.parent,
                          work / 'report.json', work / 'fixture', work / 'fixture' / 'base.xlsx',
                          *(worker.parent / name for name in R1_CODE))
    if action in ('save', 'recover-reopen'):
        pilot.require_private(copy.with_name('plan.json'))
    raw = manifest.read_bytes()
    manifest_sha = digest(raw)
    if (not re.fullmatch(r'[0-9a-f]{40}', revision) or json.loads(raw)['revision'] != revision
            or json.loads(claim.read_bytes()) != {'trial': trial, 'workspace': work.name, 'manifest_sha256': manifest_sha}
            or claim.read_bytes() != anchor.read_bytes()
            or any((worker.parent / name).resolve() != worker.parent / name
                   or (worker.parent / name).read_bytes() != git(repo, 'show', f'{revision}:scripts/{name}')
                   for name in R1_CODE)
            or digest(workbook_bytes(copy)) != expected_sha):
        raise ValueError('Qualification phase does not match the pinned workspace.')
    write_once(invocation, {'action': action, 'sha256': expected_sha})
    contract = {'parent_pid': os.getpid(), 'repo': str(repo), 'revision': revision, 'phase': action, 'trial': trial,
                'path': str(copy), 'sha256': expected_sha, 'invocation': str(invocation),
                'manifest_sha256': manifest_sha}
    try:
        response = command(sys.executable, '-I', '-B', '-X', 'utf8', str(worker), 'qualify-r1',
                           str(copy), expected_sha, data=json.dumps(contract).encode('utf-8'), r1_diagnostics=True,
                           private_log=invocation.with_suffix('.log'))
    except DesktopWorkerFailure as error:
        if action in ('noop', 'save'):
            try:
                r1_evidence(pilot, work, manifest_sha, action=action)
            except R1Failure as evidence:
                raise ValueError(f'{error}; qualification evidence: {evidence}.') from None
        raise
    # Only a clean child exit reaches this point. A save response is not recovery evidence.
    return {} if action == 'save' else worker_record(response, 'R1 phase response could not be read.')


def r1_verify_noop(work: Path, copy: Path, launch: Callable[[Path, str, Path, str], dict[str, Any]]) -> None:
    base_path = work / 'fixture' / 'base.xlsx'
    target, _ = r1_paths(work, 'noop')
    if copy != target or base_path.resolve() != base_path:
        raise ValueError('Qualification no-op is outside its canonical workspace.')
    pilot = onboarding()
    pilot.require_private(work, copy.parent, copy, base_path.parent, base_path)
    base = workbook_bytes(base_path)
    saved = launch(work, 'noop', copy, R1_INPUT_SHA256)
    result = workbook_bytes(copy)
    sha256 = digest(result)
    snapshot = pilot.checked_query_snapshot(base)
    if digest(base) != R1_INPUT_SHA256 or saved['sha256'] != sha256:
        raise ValueError('Qualification no-op has no matching saved copy.')
    pilot.verify_query_copy(base, snapshot, result, snapshot.queries, copy.parent)
    readback = launch(work, 'reopen', copy, sha256)
    if (readback['sha256'] != sha256 or saved['session'] == readback['session']
            or readback['readOnly'] is not True or readback['queries'] != snapshot.queries
            or tuple(readback['wiring']) != WIRING):
        raise ValueError('Qualification no-op readback did not preserve the workbook.')
    write_once(work / 'r1-noop.verified', {'manifest_sha256': digest((work / 'qualification-input.json').read_bytes()),
                                          'input_sha256': R1_INPUT_SHA256, 'sha256': sha256})


def r1_evidence(pilot: Any, work: Path, manifest_sha: str, *, action: str = 'save') -> tuple[str, str]:
    return r1_save_evidence(work, manifest_sha, lambda path: r1_read_receipt(path, pilot.require_private),
                            lambda: import_module('win32api').GetComputerName(),
                            lambda pid, birth: exited(pid, birth, classify_read_error=True), action=action)


def r1_recover_saved(work: Path, copy: Path, launch: Callable[[Path, str, Path, str], dict[str, Any]]) -> dict[str, Any]:
    base_path = work / 'fixture' / 'base.xlsx'
    manifest = work / 'qualification-input.json'
    target, _ = r1_paths(work, 'recover-reopen')
    if copy != target or any(path.resolve() != path for path in (base_path, manifest)):
        raise ValueError('Qualification result is outside its canonical workspace.')
    pilot = onboarding()
    pilot.require_private(work, copy.parent, copy, base_path.parent, base_path, manifest)

    try:
        sha256, session = r1_evidence(pilot, work, digest(manifest.read_bytes()))
    except R1Failure as error:
        raise ValueError(f'Qualification result is unresolved ({error}); operator intervention is required.') from None
    except (KeyError, OSError, TypeError, ValueError, pilot.Blocked):
        raise ValueError('Qualification result is unresolved; operator intervention is required.') from None
    base = workbook_bytes(base_path)
    result = workbook_bytes(copy)
    if digest(base) != R1_INPUT_SHA256 or digest(result) != sha256:
        raise ValueError('Qualification result does not match the saved copy.')
    pilot.verify_query_copy(base, pilot.checked_query_snapshot(base), result, EXPECTED, copy.parent,
                            synthetic_pq_job_geometry=True)
    report = launch(work, 'recover-reopen', copy, sha256)
    if (report['sha256'] != sha256 or report['session'] == session or report['queries'] != EXPECTED
            or report['readOnly'] is not True or tuple(report['wiring']) != WIRING):
        raise ValueError('Qualification readback does not match the approved M and load wiring.')
    return report


def coordinate_r1(repo: Path, reviewed_revision: str, workbook: Path) -> dict[str, Any]:
    """One synthetic run for response loss after a confirmed close, not forced termination."""
    return _coordinate_trial(repo, reviewed_revision, workbook, R1)


def coordinate_r1_noop_d01(repo: Path, reviewed_revision: str, workbook: Path) -> dict[str, Any]:
    """One diagnostic save without edits, then read-only verification. Never recover or retry."""
    return _coordinate_trial(repo, reviewed_revision, workbook, R1_NOOP_D01)


def _coordinate_trial(repo: Path, reviewed_revision: str, workbook: Path, trial: str) -> dict[str, Any]:
    repo = repo.resolve(strict=True)
    parent = Path(tempfile.gettempdir()).resolve() / 'kilo'
    scope = {} if trial == R1 else {'trial': trial}
    work, base, _ = stage_r1_workspace(repo, reviewed_revision, workbook, parent, **scope)
    pilot = onboarding()
    data = workbook_bytes(base)

    def launch(folder: Path, action: str, copy: Path, sha256: str) -> dict[str, Any]:
        return r1_phase(folder, action, copy, sha256, repo=repo, revision=reviewed_revision, **scope)

    plan = {'baseSha256': R1_INPUT_SHA256, 'integration': {'trial': trial, 'revision': reviewed_revision}}
    plan['planSha256'] = digest(json.dumps(plan, sort_keys=True).encode())
    write_once(work / 'report.json', {'phases': {'plan': {'plan': plan, 'approved': True, 'afterM': EDITED_M}}})
    noop = work / 'noop' / 'workbook.xlsx'
    noop.parent.mkdir()
    pilot.require_private(noop.parent)
    pilot.write_once(noop, data, writable=True)
    r1_verify_noop(work, noop, launch)
    if trial == R1_NOOP_D01:
        return {'trial': trial, 'revision': reviewed_revision, 'no_op': 'verified'}
    copy = work / 'private' / 'candidates' / LABEL / 'workbook.xlsx'
    copy.parent.mkdir(parents=True)
    pilot.require_private(copy.parent)
    pilot.write_once(copy, data, writable=True)
    write_once(copy.with_name('plan.json'), {'planSha256': plan['planSha256']})
    # Do not use the save response for recovery, and never rerun the save.
    launch(work, 'save', copy, R1_INPUT_SHA256)
    return r1_recover_saved(work, copy, launch)


@dataclass(frozen=True)
class QualificationIdentity:
    worker_pid: int
    worker_birth: str
    excel_pid: int
    excel_birth: str

    def is_valid(self) -> bool:
        return (all(type(pid) is int and 0 < pid < 2**32 for pid in (self.worker_pid, self.excel_pid))
                and self.worker_pid != self.excel_pid
                and all(type(birth) is str and bool(birth.strip()) for birth in (self.worker_birth, self.excel_birth)))


def qualification_claim(state: Path, base: bytes, action: str,
                        activate: Callable[[], QualificationIdentity | None]) -> QualificationIdentity | None:
    if action not in ('no-op', 'save', 'interrupt'):
        raise ValueError('Operation is outside qualification scope.')
    if digest(base) != R1_INPUT_SHA256:
        raise ValueError('Workbook does not match the pinned synthetic input.')
    try:
        write_once(state / f'{R1}.claim.json', {'action': action, 'input_sha256': R1_INPUT_SHA256})
    except FileExistsError:
        raise ValueError('Qualification is already claimed; operator intervention is required.') from None
    identity = activate()
    if identity is not None:
        if not isinstance(identity, QualificationIdentity) or not identity.is_valid():
            raise ValueError('Incomplete instance identity; operator intervention is required.')
        write_once(state / f'{R1}.owned.json', asdict(identity))
    return identity


def qualification_interrupt(state: Path, identity: QualificationIdentity | None,
                            owns_live_instance: Callable[[QualificationIdentity], bool],
                            interrupt: Callable[[QualificationIdentity], None]) -> None:
    try:
        claim = json.loads((state / f'{R1}.claim.json').read_bytes())
        receipt = json.loads((state / f'{R1}.owned.json').read_bytes())
        if (claim != {'action': 'interrupt', 'input_sha256': R1_INPUT_SHA256}
                or not isinstance(identity, QualificationIdentity) or not identity.is_valid()
                or type(receipt) is not dict or not QualificationIdentity(**receipt).is_valid()
                or receipt != asdict(identity) or owns_live_instance(identity) is not True):
            raise ValueError('Unconfirmed ownership.')
        write_once(state / f'{R1}.interrupt.json', receipt)
    except (OSError, TypeError, ValueError):
        raise ValueError('Cannot authorize interruption; operator intervention is required.') from None
    interrupt(identity)


def qualification_run(state: Path, job: str, issue: int, inputs: VerifiedInput, noop: Path, edited: Path,
                      desktop: Desktop, verify_noop: Callable[[Path], bool]) -> dict[str, Any]:
    # Exercise orchestration with simulated adapters; this is not a native entry point.
    if desktop.evidence_class != 'portable-simulation':
        raise ValueError('Qualification orchestration is portable-only.')
    if (any(path != path.resolve() or not path.is_relative_to(state.resolve()) or path == inputs.workbook.resolve()
            for path in (noop, edited)) or noop.parent == edited.parent):
        raise ValueError('Use separate staging directories for qualification copies.')
    base = checked_job(state, job, issue, inputs, True).base

    def validate_noop() -> None:
        with noop.open('xb') as stream:
            stream.write(base)
        if verify_noop(noop) is not True:
            raise ValueError('Qualification no-op did not pass; edit not started.')
        write_once(state / f'{R1}.noop.json', {'job': job, 'input_sha256': digest(base)})

    qualification_claim(state, base, 'no-op', validate_noop)
    return start(state, job, issue, inputs, edited, desktop, single_writer=True)


def workbook_bytes(path: Path) -> bytes:
    if path.stat().st_nlink != 1 or path.with_name('~$' + path.name).exists():
        raise ValueError('The workbook has a hard link or an Excel lock.')
    with path.open('rb') as stream:
        data = stream.read(MAX_PACKAGE + 1)
    if len(data) > MAX_PACKAGE:
        raise ValueError('The workbook is larger than the pilot limit.')
    return data


def job_path(state: Path, job: str, phase: str = '') -> Path:
    if not re.fullmatch(r'[0-9a-f]{64}', job):
        raise ValueError('Invalid job identifier.')
    return state / f'{job}{phase}.json'


def start(state: Path, job: str, issue: int, inputs: VerifiedInput, copy: Path,
          desktop: Desktop, *, single_writer: bool) -> dict[str, Any]:
    if desktop.evidence_class == 'native-desktop':
        require_native_input(inputs.version)
    return exclusively(state, job, lambda: start_attempt(state, job, issue, inputs, copy, desktop,
                                                        single_writer=single_writer))


T = TypeVar('T')


def exclusively(state: Path, job: str, action: Callable[[], T]) -> T:
    # This lock serializes live callers; its release never clears the durable write claim.
    connection = sqlite3.connect(job_path(state, job, '.lock').with_suffix('.sqlite3'), timeout=0)
    try:
        try:
            connection.execute('BEGIN IMMEDIATE')
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode == sqlite3.SQLITE_BUSY:
                raise ValueError('Another operation is in progress for this job.') from None
            raise
        return action()
    finally:
        connection.close()


def start_attempt(state: Path, job: str, issue: int, inputs: VerifiedInput, copy: Path,
                  desktop: Desktop, *, single_writer: bool, stage_b_trial: bool = False) -> dict[str, Any]:
    attempt_path = job_path(state, job, '.started')
    if attempt_path.exists():
        raise ValueError('This job already started; use recover or publish, not start.')
    if stage_b_trial:
        if inputs.trial_repo is None or inputs.executor_revision is None or job != STAGE_B_JOB:
            raise ValueError('B requires the exact stage B job and a reviewed executor.')
        check_handoff(state, job, issue, inputs.trial_repo, inputs.workbook)
        check_stage_b_host(state)
    run = checked_job(state, job, issue, inputs, single_writer, stage_b_trial=stage_b_trial)
    return run_attempt(state, job, inputs, copy, desktop, run, attempt_path,
                       procedure_qualification=STAGE_B_TRIAL if stage_b_trial else None)


def check_sync(inputs: VerifiedInput) -> None:
    if (inputs.sync_path is None) != (inputs.sync_sha256 is None):
        raise ValueError('Provide both the approved synchronization point and its SHA-256.')
    if inputs.sync_path is not None and digest(onboarding().read_bounded(
            inputs.sync_path, onboarding().MAX_XML)) != inputs.sync_sha256:
        raise ValueError('The approved synchronization point changed.')
    if inputs.original is not None and digest(workbook_bytes(inputs.original)) != R1_INPUT_SHA256:
        raise ValueError('The original synthetic workbook changed.')


@dataclass(frozen=True)
class JobRun:
    plan: IntegrationPlan
    merge: MergeReceipt
    base: bytes


def checked_job(state: Path, job: str, issue: int, inputs: VerifiedInput, single_writer: bool, *,
                stage_b_trial: bool = False) -> JobRun:
    inspection_hold = job_path(state, job, '.inspection-blocked')
    if inspection_hold.exists():
        raise ValueError('Desktop preflight has unresolved effects; operator intervention is required.')
    record = json.loads(job_path(state, job).read_bytes())
    plan = IntegrationPlan(**record['plan'])
    if stage_b_trial:
        if (job != STAGE_B_JOB or asdict(plan) != STAGE_B_PINS or inputs.original is None
                or inputs.sync_sha256 != STAGE_B_SYNC):
            raise ValueError('Trial inputs do not match the pinned stage B job and original synchronization point.')
    else:
        require_standalone_job(plan)
    if type(issue) is not int or issue != plan.issue:
        raise ValueError('Start manually from the Issue assigned to this job.')
    if single_writer is not True:
        raise ValueError('The controlled session must guarantee one writer.')
    base = workbook_bytes(inputs.workbook)
    if (inputs.source_sha != plan.source_sha or digest(inputs.proposal) != plan.proposal_sha256
            or inputs.version != plan.input_version or digest(base) != plan.input_sha256):
        raise ValueError('The input does not match its pinned identity.')
    check_sync(inputs)
    return JobRun(plan, MergeReceipt(**record['merge']), base)


@dataclass(frozen=True)
class Attempt:
    attempt: str
    copy: str
    sync_sha256: str | None
    formulas: dict[str, str]
    wiring: tuple[str, ...]


def run_attempt(state: Path, job: str, inputs: VerifiedInput, copy: Path, desktop: Desktop,
                run: JobRun, attempt_path: Path, *, procedure_qualification: str | None = None) -> dict[str, Any]:
    plan, base = run.plan, run.base
    if desktop.evidence_class == 'native-desktop' and plan.predecessor_job is None:
        require_native_input(plan.input_version, plan.input_sha256)
    if not desktop.qualification:
        raise ValueError('No matching desktop qualification.')
    copy = copy.absolute()
    if copy.resolve() == inputs.workbook.resolve() or copy.exists():
        raise ValueError('Use a separate, new workbook copy.')
    inspection_hold = job_path(state, job, '.inspection-blocked')
    try:
        write_once(inspection_hold, {'phase': 'preflight'})
    except FileExistsError:
        raise ValueError('Desktop preflight is in progress or has unresolved effects.') from None
    if attempt_path.exists():
        inspection_hold.unlink()
        raise ValueError('This job already started; no second writer is allowed.')
    try:
        expected_formulas, expected_wiring = desktop.preflight(base, inputs.proposal)
    except UnresolvedDesktop as error:
        detail = f' {error.__cause__}' if isinstance(error.__cause__, DesktopWorkerFailure) else ''
        raise ValueError(f'Desktop preflight has unresolved effects; operator intervention is required.{detail}') from None
    except Exception:
        inspection_hold.unlink()
        raise

    attempt = Attempt(uuid4().hex, str(copy), inputs.sync_sha256, expected_formulas, expected_wiring)
    try:
        write_once(attempt_path, asdict(attempt))
    except FileExistsError:
        raise ValueError('This job already started; no second writer is allowed.') from None
    inspection_hold.unlink()
    if workbook_bytes(inputs.workbook) != base:
        raise ValueError('The input changed before staging.')
    check_sync(inputs)
    if procedure_qualification == STAGE_B_TRIAL:
        write_once(job_path(state, job, '.stage-b-permit'), {
            'attempt': attempt.attempt, 'copy': attempt.copy, 'host': import_module('win32api').GetComputerName(),
            'input_sha256': plan.input_sha256,
        })
    with copy.open('xb') as stream:
        stream.write(base)
    saved = desktop.save(copy, plan.input_sha256)
    if (saved.refresh, saved.macros, saved.links, saved.read_only) != (False, False, False, False):
        raise ValueError('Unexpected save effects.')
    result = workbook_bytes(copy)
    if not saved.session or saved.sha256 == plan.input_sha256 or digest(result) != saved.sha256:
        raise ValueError('The save did not produce the reported changed copy.')
    # Passive checks must pass before opening the saved file, including refresh-on-open settings.
    save_metadata = desktop.verify_package(base, result, copy.parent)
    return verify_and_record(state, job, inputs, run, attempt, desktop, saved.sha256, saved.session, save_metadata,
                             save_exit=saved.process_exit, procedure_qualification=procedure_qualification)


def recover(state: Path, job: str, issue: int, inputs: VerifiedInput, desktop_for: Callable[[Path], Desktop],
            new_attempt: Callable[[], tuple[Path, Desktop]] | None, *, single_writer: bool) -> dict[str, Any]:
    def recover_attempt() -> dict[str, Any]:
        if job_path(state, job, '.verified').exists():
            raise ValueError('The result is already verified; retry only publish.')
        path = job_path(state, job, '.started')
        if not path.exists():
            raise ValueError('No started attempt to recover; use start.')
        attempts = 1
        while True:
            row = json.loads(path.read_bytes())
            if not re.fullmatch(r'[0-9a-f]{32}', row['attempt']) or 'copy' not in row:
                raise ValueError('Attempt has no recovery evidence; operator intervention is required.')
            path = job_path(state, job, f'.retry-{row["attempt"]}')
            if not path.exists():
                break
            attempts += 1
            if attempts > 3:
                raise ValueError('Attempt limit exceeded; operator intervention is required.')
        attempt = Attempt(**row)
        copy = Path(attempt.copy)
        desktop = desktop_for(copy)
        native = desktop.evidence_class == 'native-desktop'
        if native:
            require_native_input(inputs.version)
        retry_qualification = require_native_retry() if native and (attempts > 1 or new_attempt is not None) else None
        if inputs.workbook.resolve() == copy:
            raise ValueError('Recovery requires the pinned base, not the interrupted copy.')
        run = checked_job(state, job, issue, inputs, single_writer)
        if native:
            require_native_input(run.plan.input_version, run.plan.input_sha256)
        if attempt.sync_sha256 != inputs.sync_sha256:
            raise ValueError('The approved synchronization point differs from the started attempt.')
        if not desktop.qualification:
            raise ValueError('No matching desktop qualification.')
        saved_session = desktop.confirm_stopped(copy)
        if not saved_session:
            raise ValueError('Cannot prove the prior Excel and worker processes stopped: process identity or exit '
                             'evidence is missing, unreadable or unconfirmed; operator intervention is required.')
        if copy.resolve() != copy or copy.with_name('~$' + copy.name).exists():
            raise ValueError('The prior copy is aliased or still locked; operator intervention is required.')
        try:
            result = workbook_bytes(copy)
        except FileNotFoundError:
            result = None
        sha256 = digest(result) if result is not None else None
        readback = job_path(state, job, f'.readback-{attempt.attempt}')
        if readback.exists() and json.loads(readback.read_bytes()) != {'sha256': sha256}:
            raise ValueError('The copy changed after an unresolved readback; operator intervention is required.')
        if sha256 is not None and sha256 != run.plan.input_sha256:
            assert result is not None
            try:
                save_metadata = desktop.verify_package(run.base, result, copy.parent)
            except InvalidCopy:
                pass
            else:
                return verify_and_record(state, job, inputs, run, attempt, desktop, sha256, saved_session,
                                         save_metadata, recovered=True,
                                         procedure_qualification=retry_qualification if attempts > 1 else None)
        if readback.exists():
            raise ValueError('A prior readback is unresolved; operator intervention is required before a new save.')
        desktop.verify_retry_base(run.base)
        try:
            current = workbook_bytes(copy)
        except FileNotFoundError:
            current = None
        if current != result or copy.resolve() != copy or copy.with_name('~$' + copy.name).exists():
            raise ValueError('The copy changed after inspection; operator intervention is required.')
        if new_attempt is None:
            raise ValueError('No valid copy was left; use an explicit retry to write a fresh copy from the same inputs.')
        if attempts == 3:
            raise ValueError('Attempt limit reached; operator intervention is required.')
        retry_copy, retry_desktop = new_attempt()
        if retry_desktop.evidence_class != desktop.evidence_class:
            raise ValueError('Retry requires the same evidence class as the interrupted attempt.')
        if retry_copy.resolve() == copy.resolve():
            raise ValueError('Retry requires a fresh copy, not the interrupted destination.')
        return run_attempt(state, job, inputs, retry_copy, retry_desktop, run, path,
                           procedure_qualification=retry_qualification)

    return exclusively(state, job, recover_attempt)


def verify_and_record(state: Path, job: str, inputs: VerifiedInput, run: JobRun, attempt: Attempt,
                      desktop: Desktop, sha256: str, saved_session: str, save_metadata: list[str], *,
                      recovered: bool = False, save_exit: str | None = None,
                      procedure_qualification: str | None = None) -> dict[str, Any]:
    plan, merge = run.plan, run.merge
    copy = Path(attempt.copy)
    if digest(workbook_bytes(copy)) != sha256:
        raise ValueError('The copy changed after its passive verification; operator intervention is required.')
    readback = job_path(state, job, f'.readback-{attempt.attempt}')
    if not readback.exists():
        write_once(readback, {'sha256': sha256})
    reopened = (desktop.recover_readback if recovered else desktop.reopen)(copy, sha256)
    if (not reopened.session or reopened.session == saved_session
            or (reopened.refresh, reopened.macros, reopened.links, reopened.read_only) != (False, False, False, True)
            or reopened.sha256 != sha256 or digest(workbook_bytes(copy)) != sha256
            or reopened.formulas != attempt.formulas or reopened.wiring != tuple(attempt.wiring)):
        raise ValueError('Independent readback did not match the approved M and original load wiring.')
    if workbook_bytes(inputs.workbook) != run.base:
        raise ValueError('The input changed during the integration.')
    check_sync(inputs)
    native = desktop.evidence_class == 'native-desktop'
    package_evidence = 'passive M, load wiring and adjacent parts comparison' if native else 'simulated'
    if save_metadata:
        package_evidence += '; changed Excel save metadata fields: ' + ', '.join(save_metadata)
    report = {**{name: value for name, value in asdict(plan).items() if value is not None},
              'repository': merge.repository, 'pr': merge.pr, 'merge_sha': merge.merge_sha,
              'job': job, 'attempt': attempt.attempt, 'mode': 'synthetic', 'environment': desktop.environment,
              'evidence_class': desktop.evidence_class,
              'qualification': desktop.qualification,
              'procedure_qualification': (procedure_qualification or require_job_procedure())
              if native else 'portable simulation only',
              'output_version': f'pq-{attempt.attempt}',
              'output_sha256': sha256, 'verification': 'verified' if native else 'simulated',
              'acceptance': 'not-accepted',
              'eligibility': ('pinned inputs and qualified procedure checked'
                              if native else 'simulated; no native eligibility established'),
              'save_evidence': ('recovered existing copy after confirmed process exit; no new save' if recovered else
                                'copy save attestation and output SHA-256') if native else 'simulated',
              'package_evidence': package_evidence,
              'reopen_evidence': 'independent read-only desktop attestation and byte comparison' if native else 'simulated',
              'save_process_exit': (save_exit or 'stopped; exit mode unverified') if native else 'simulated',
              'readback_process_exit': reopened.process_exit if native else 'simulated',
              'sync_sha256': inputs.sync_sha256 or 'not applicable to this fixture',
              'load_destinations': '; '.join(reopened.wiring),
              'connection_queries': '; '.join(f'{load[2]} -> {query}' for load, query in
                                              zip(LOADS, (LOADED, NEIGHBOR), strict=True)) if native else 'simulated',
              'data_model_present': 'no' if native else 'simulated',
              'checks': {'copy_only': True, 'independent_readback': True, 'm_matches': True,
                         'load_wiring_preserved': True, 'base_unchanged': True, 'refresh': False,
                          'macros': False, 'links_updated': False}}
    if inputs.executor_revision is not None:
        report['executor_revision'] = inputs.executor_revision
    report['verified_markdown'] = markdown(report)
    write_once(job_path(state, job, '.verified'), report)
    return report


def publish(state: Path, job: str, send: Callable[[dict[str, Any]], T]) -> T:
    """Publication uses only the persisted, redacted result; it has no desktop dependency."""
    return send(json.loads(job_path(state, job, '.verified').read_bytes()))


def command(*args: str, cwd: Path | None = None, data: bytes | None = None, r1_diagnostics: bool = False,
            desktop_diagnostics: bool = False, private_log: Path | None = None, start_only: bool = False) -> bytes:
    def diagnostics(stderr: bytes | None) -> bytes:
        if private_log is None:
            return stderr or b''
        try:
            with private_log.open('rb') as stream:
                if stream.seek(0, os.SEEK_END) <= 65536:
                    stream.seek(0)
                    return stream.read(65536)
                stream.seek(0)
                head = stream.read(32768).rpartition(b'\n')[0]
                stream.seek(-32768, os.SEEK_END)
                return head + b'\n' + stream.read(32768).partition(b'\n')[2]
        except OSError:
            return b''

    try:
        if private_log is None:
            proc = subprocess.run(args, cwd=cwd, input=data, capture_output=True, timeout=WORKER_TIMEOUT)
        else:
            # The child writes directly to private storage, never to a live log viewer.
            with private_log.open('xb', buffering=0) as log:
                proc = subprocess.run(args, cwd=cwd, input=data, stdout=subprocess.PIPE, stderr=log,
                                      timeout=WORKER_TIMEOUT)
    except subprocess.TimeoutExpired as error:
        if desktop_diagnostics:
            raise DesktopWorkerFailure(desktop_failure(diagnostics(error.stderr), 'timeout', start_only)) from None
        if r1_diagnostics:
            raise DesktopWorkerFailure('R1 worker timed out; worker exit and workbook effects are not established') from None
        raise ValueError('A subprocess timed out; process exit and workbook effects are not established') from None
    except OSError:
        if desktop_diagnostics:
            raise DesktopWorkerFailure(desktop_failure(b'', 'launch or log failure', start_only)) from None
        if r1_diagnostics:
            raise DesktopWorkerFailure('R1 worker launch or private log failed') from None
        raise
    if proc.returncode:
        if r1_diagnostics:
            codes = {f'R1_FAILURE={code}'.encode('ascii'): code for code in R1_FAILURE_CODES}
            lines = diagnostics(proc.stderr).splitlines()
            code = codes.get(lines[-1], 'unclassified') if lines else 'unclassified'
            raise DesktopWorkerFailure(f'R1 worker failed: {code} (exit {proc.returncode})')
        if desktop_diagnostics:
            raise DesktopWorkerFailure(desktop_failure(diagnostics(proc.stderr), f'exit {proc.returncode}', start_only))
        raise ValueError(f'{Path(args[0]).name} failed; reconcile local inputs or external state before continuing.')
    return proc.stdout


def worker_record(stdout: bytes, failure: str) -> dict[str, Any]:
    try:
        row = json.loads(stdout)
    except (UnicodeError, ValueError, RecursionError):
        raise DesktopWorkerFailure(failure) from None
    if not isinstance(row, dict):
        raise DesktopWorkerFailure(failure)
    return row


def desktop_failure(stderr: bytes, status: str, start_only: bool = False) -> str:
    stages = (b'check desktop runtime', b'start dedicated Excel', b'verify dedicated Excel process', b'attach Excel to timeout job',
              b'configure Excel opening effects', b'read start-only runtime state', b'start-only runtime state read',
              b'start-only runtime matched policy', b'start-only runtime rejected by policy',
              b'open disposable copy', b'save disposable copy',
              b'save returned', b'read saved formulas and load destination', b'close without saving again',
              b'workbook close returned', b'quit dedicated Excel', b'Excel Quit returned',
              b'released local Excel references', b'forced cleanup of the verified Excel process',
              b'verified normal Excel process exit')
    seen = dict.fromkeys(line for line in stderr.splitlines() if line in stages)
    summary = ', '.join(line.decode('ascii') for line in seen) or 'no recognized stage'
    excel_exit = ('forced cleanup' if b'forced cleanup of the verified Excel process' in seen else
                  'confirmed normal' if b'verified normal Excel process exit' in seen and b'Excel Quit returned' in seen
                  else 'unconfirmed')
    state = ''
    if start_only:
        if b'start-only runtime rejected by policy' in seen:
            state = ' Start-only state was read and rejected by the runtime policy.'
        elif b'start-only runtime matched policy' in seen:
            state = ' Start-only state was read and matched the runtime policy.'
        elif b'start-only runtime state read' in seen:
            state = ' Start-only state was read; no runtime policy verdict was reached.'
        else:
            state = ' Start-only state read did not produce a usable result.'
    return f'Desktop worker failed ({status}); Excel exit: {excel_exit}; observed stages: {summary}.{state}'


def git(repo: Path, *args: str) -> bytes:
    return command('git', '--no-replace-objects', *args, cwd=repo)


def require_standalone_job(plan: IntegrationPlan) -> None:
    if plan.predecessor_job is not None:
        raise ValueError('Chained desktop writes are not qualified; check-handoff is read-only.')


def check_handoff(state: Path, job: str, issue: int, repo: Path, copy: Path) -> tuple[str, str]:
    """Check A's published evidence before examining the candidate B input. Never stage a copy."""
    b = json.loads(job_path(state, job).read_bytes())
    plan = IntegrationPlan(**b['plan'])
    merge = MergeReceipt(**b['merge'])
    predecessor = plan.predecessor_job
    if predecessor is None or predecessor == job or issue != plan.issue:
        raise ValueError('Use the chained job and its assigned execution Issue.')
    a = json.loads(job_path(state, predecessor).read_bytes())
    earlier = MergeReceipt(**a['merge'])
    evidence_path = job_path(state, predecessor, '.verified')
    if not evidence_path.is_file():
        raise ValueError('The predecessor has no verified local report.')
    report = json.loads(evidence_path.read_bytes())
    if (earlier.repository != merge.repository or earlier.pr == merge.pr or earlier.merge_sha == merge.merge_sha
            or earlier.base != 'main' or merge.base != 'main'
            or (report['repository'], report['job'], report['pr'], report['issue'], report['merge_sha'])
            != (earlier.repository, predecessor, earlier.pr, a['plan']['issue'], earlier.merge_sha)
            or (report['mode'], report['evidence_class'], report['verification'])
            != ('synthetic', 'native-desktop', 'verified')):
        raise ValueError('The predecessor report is not verified desktop evidence for this sequence.')
    if (report['output_version'], report['output_sha256']) != (plan.input_version, plan.input_sha256):
        raise ValueError('The pinned input version or SHA-256 does not match the predecessor report.')
    expected = report.get('verified_markdown')
    if not expected:
        raise ValueError('The predecessor has no immutable verified Markdown for handoff.')

    main = command('gh', 'api', f'repos/{merge.repository}/git/ref/heads/main', '--jq', '.object.sha').decode().strip()
    if not re.fullmatch(r'[0-9a-f]{40}', main):
        raise ValueError('GitHub did not return the exact main commit.')
    proof = PUBLISHED_EVIDENCE.format(job=predecessor)
    try:
        history = git(repo, 'rev-list', '--first-parent', f'{earlier.merge_sha}^1..{main}').decode().splitlines()
        if history.index(merge.merge_sha) >= history.index(earlier.merge_sha):
            raise ValueError('Invalid merge order.')
        parent = f'{merge.merge_sha}^1'
        published = git(repo, 'show', f'{parent}:{proof}')
        current = git(repo, 'show', f'{main}:{proof}')
    except ValueError:
        raise ValueError('The predecessor proof must be published on main before the dedicated B merge and still present.') from None
    if any(blob.decode('utf-8').replace('\r\n', '\n') != expected for blob in (published, current)):
        raise ValueError('The proof on main differs from the verified predecessor report.')

    if not copy.is_file():
        raise ValueError('The local predecessor copy is missing.')
    if copy.resolve() != copy or not copy.is_relative_to(repo) or copy.suffix.lower() != '.xlsx':
        raise ValueError('Use the unaliased local XLSX in the project repository.')
    require_ignored_workbook(repo, copy)
    if digest(workbook_bytes(copy)) != plan.input_sha256:
        raise ValueError('The local predecessor copy does not match the pinned SHA-256.')
    return plan.input_version, plan.input_sha256


def require_ignored_workbook(repo: Path, workbook: Path) -> None:
    name = workbook.relative_to(repo).as_posix()
    if git(repo, 'ls-files', '--', f':(literal){name}'):
        raise ValueError('The synthetic workbook must be ignored and untracked.')
    try:
        git(repo, 'check-ignore', '--', name)
    except ValueError:
        raise ValueError('The synthetic workbook must be ignored and untracked.') from None


def check_stage_b_host(state: Path) -> None:
    pilot = onboarding()
    predecessor = str(STAGE_B_PINS['predecessor_job'])
    claim = job_path(state, predecessor, '.started')
    pilot.require_private(claim)
    saved_copy = Path(json.loads(claim.read_bytes())['copy'])
    work = saved_copy.parents[3]
    receipts = list(work.glob('reopen-*.process'))
    if len(receipts) != 1:
        raise ValueError('No unique desktop receipt for the verified A reopen.')
    receipt = receipts[0]
    pilot.require_private(work, receipt)
    row = json.loads(receipt.read_bytes())
    if (row.get('host') != import_module('win32api').GetComputerName()
            or row.get('request') != job_invocation('reopen', saved_copy, str(STAGE_B_PINS['input_sha256']),
                                                    receipt.with_suffix('.invoked'))
            or not valid_process_identities(row)):
        raise ValueError('Stage B must run on the same desktop as the verified A reopen.')


def intake(state: Path, repo: Path, repository: str, pr: int, authorized_mergers: set[str]) -> str | None:
    """Resolve a notification against GitHub and read the plan from the immutable merge tree."""
    if type(pr) is not int or pr < 1 or not re.fullmatch(r'[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+', repository):
        raise ValueError('Expected an owner/repo and a positive PR number.')
    row = json.loads(command('gh', 'pr', 'view', str(pr), '--repo', repository, '--json',
                             'number,state,mergedBy,mergeCommit,baseRefName'))
    if row['state'] != 'MERGED' or row['baseRefName'] != 'main' or row['number'] != pr:
        return None
    actor = row['mergedBy'] or {}
    if actor.get('is_bot') is not False or actor.get('login') not in authorized_mergers:
        return None
    merge_sha = row['mergeCommit']['oid']
    if not re.fullmatch(r'[0-9a-f]{40}', merge_sha):
        raise ValueError('GitHub did not return a full merge SHA.')
    manifest = MANIFEST.format(pr=pr)
    # The entire merged PR must add the marker, including when GitHub rebases multiple commits.
    pages = json.loads(command('gh', 'api', '--paginate', '--slurp', f'repos/{repository}/pulls/{pr}/files'))
    if [(row['filename'], row['status']) for page in pages for row in page] != [(manifest, 'added')]:
        return None
    plan = IntegrationPlan(**json.loads(git(repo, 'show', f'{merge_sha}:{manifest}')))
    if not re.fullmatch(r'[0-9a-f]{40}', plan.source_sha):
        raise ValueError('The dedicated integration plan needs a full source SHA.')
    git(repo, 'merge-base', '--is-ancestor', plan.source_sha, merge_sha + '^1')
    if digest(git(repo, 'show', f'{plan.source_sha}:{PROPOSAL}')) != plan.proposal_sha256:
        raise ValueError('The proposal blob at the pinned source does not match the plan.')
    return register(state, MergeReceipt(repository, pr, merge_sha, actor['login'], 'main'), plan, authorized_mergers)


def select_qualification(backend: str) -> str:
    router = git(TOOLS.parent, 'show', f'HEAD:{ROUTER}')
    if hashlib.sha1(f'blob {len(router)}\0'.encode() + router).hexdigest() != ROUTER_BLOB:
        raise ValueError('The pinned router implementation does not match.')
    scope = {'class': 'save', 'operation': 'power-query-existing-formula', 'profile': 'application',
             'target_kind': 'synthetic', 'environment': 'logged-in Windows / Excel ' + RUNTIME['excel'],
             'boundary': '#52 two worksheet loads, one literal M edit', 'effects': ['save-copy'],
             'controls': ['copy-only', 'no-refresh-macros-links', 'independent-readback', 'preserve-wiring']}
    method = 'pq-pilot formula-only'
    decision = json.loads(command(sys.executable, '-I', '-c', router.decode('utf-8'), data=json.dumps({
        'scope': scope, 'candidates': [{'interface': 'direct COM', 'version': backend, 'methods': [method]}],
        'evidence': [{'scope': scope, 'interface': 'direct COM', 'version': RUNTIME['pywin32'],
                      'method': method, 'outcome': 'verified', 'reference': QUALIFICATION}],
    }).encode()))
    if decision.get('decision') != 'selected' or decision.get('qualification') != QUALIFICATION:
        raise ValueError('The pinned router did not select the qualified Power Query method.')
    return QUALIFICATION


@cache
def onboarding() -> Any:
    spec = spec_from_file_location('excel_onboarding', TOOLS / 'excel-onboarding.py')
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class PilotDesktop:
    environment = f"Windows desktop / Excel {RUNTIME['excel']} / pywin32 {RUNTIME['pywin32']}"
    evidence_class = 'native-desktop'

    def __init__(self, pilot: Any, work: Path, plan: IntegrationPlan, qualification: str, *,
                 allow_forced_cleanup: bool = False):
        self.pilot = pilot
        self.allow_forced_cleanup = allow_forced_cleanup
        self.work = work
        self.plan = plan
        self.qualification = qualification
        self.stage_b = asdict(plan) == STAGE_B_PINS
        self.expected = {**EXPECTED, NEIGHBOR: STAGE_B_EDIT} if self.stage_b else EXPECTED

    def preflight(self, base: bytes, proposal: bytes) -> tuple[dict[str, str], tuple[str, ...]]:
        snapshot = self.pilot.checked_query_snapshot(base)
        cells, inventory, _ = self.pilot.workbook_artifacts(base, '.xlsx')
        wiring = snapshot.wiring
        connections = {row['id']: row['query'] for row in wiring['connections']}
        with ZipFile(BytesIO(base)) as book:
            allowed = (r'xl/(?:workbook\.xml|_rels/workbook\.xml\.rels|styles\.xml|sharedStrings\.xml|'
                       r'theme/theme1\.xml|worksheets/(?:sheet1\.xml|_rels/sheet1\.xml\.rels)|'
                       r'connections\.xml|tables/(?:table[12]\.xml|_rels/table[12]\.xml\.rels)|'
                       r'queryTables/queryTable[12]\.xml)')
            if (snapshot.workbook_part != 'xl/workbook.xml'
                    or any(name.startswith('xl/') and not re.fullmatch(allowed, name) for name in book.namelist())):
                raise ValueError('Unexpected parts outside the synthetic worksheet-load profile.')
            def xml(name: str) -> ET.Element:
                part = book.getinfo(name)
                if part.file_size > self.pilot.MAX_XML:
                    raise ValueError('Unexpected synthetic XML part size.')
                return ET.fromstring(book.read(part))

            relations = xml('xl/_rels/workbook.xml.rels')
            targets = [row.get('Target') for row in relations if (row.get('Type') or '').endswith('/connections')]
            if targets not in (['connections.xml'], ['/xl/connections.xml']):
                raise ValueError('The qualified profile requires the canonical workbook connections part.')
            root = xml('xl/connections.xml')
            sheet_ns = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
            containers = xml('xl/workbook.xml').findall(f'{sheet_ns}definedNames')
            names = [node for container in containers for node in container]
            if (len(containers) > 1 or any(container.attrib or (container.text or '').strip()
                                          for container in containers)
                    or any(node.tag != f'{sheet_ns}definedName' or len(node) or (node.tail or '').strip()
                           for node in names)):
                raise ValueError('Unsupported defined names in the synthetic workbook.')
            if names:
                expected_names = [('ExternalData_1', 'Odbior!$B$5:$B$6'), ('ExternalData_2', 'Odbior!$E$5:$E$6')]
                if [(node.attrib, node.text) for node in sorted(names, key=lambda node: node.get('name', ''))] != [
                        ({'name': name, 'localSheetId': '0', 'hidden': '1'}, target)
                        for name, target in expected_names]:
                    raise ValueError('Only the qualified #52 worksheet load names are supported.')

                # MS-OI29500 2.1.826: the related queryTable name, with spaces replaced by underscores,
                # identifies the defined name for the same range as its table.
                query_type = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/queryTable'
                relation_tag = '{http://schemas.openxmlformats.org/package/2006/relationships}Relationship'
                for (table, _, _), (name, _) in zip(LOADS, expected_names, strict=True):
                    parts = snapshot.load_parts.get(('Odbior', table))
                    if parts is None:
                        raise ValueError('Missing qualified worksheet load for a defined name.')
                    _, table_part = parts
                    folder, filename = posixpath.split(table_part)
                    links = xml(posixpath.join(folder, '_rels', filename + '.rels'))
                    link, = (row for row in links.findall(relation_tag) if row.get('Type') == query_type)
                    # The checked snapshot already validated this relationship and its internal target.
                    target = link.attrib['Target']
                    query_part = posixpath.normpath(target[1:] if target.startswith('/')
                                                    else posixpath.join(folder, target))
                    if xml(query_part).get('name', '').replace(' ', '_') != name:
                        raise ValueError('A defined name does not match its qualified query table.')
            sheet = xml('xl/worksheets/sheet1.xml')
            cached = []
            for cell in sheet.findall(f'{sheet_ns}sheetData/{sheet_ns}row/{sheet_ns}c'):
                address = cell.get('r')
                if address in ('B6', 'E6'):
                    cached.append((address, cell.get('t', 'n'),
                                   [value.text for value in cell.findall(f'{sheet_ns}v')]))
        connection_names = {connections[row.attrib['id']]: row.get('name') for row in root.findall(
            '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}connection')}
        sheets = inventory['sheets']
        if (cells or len(sheets) != 1 or sheets[0]['sheet'] != 'Odbior'
                or sheets[0].get('excludedFormulaRecords') != 0 or sheets[0].get('tables') != 2
                or sheets[0].get('calculatedColumnTemplates') != 0
                or sorted(cached, key=lambda cell: cell[0] or '') != [('B6', 'n', ['1']), ('E6', 'n', ['9'])]
                or snapshot.queries != (EXPECTED if self.stage_b else {LOADED: BASE_M, NEIGHBOR: NEIGHBOR_M})
                or connection_names != {query: load[2] for query, load in zip((LOADED, NEIGHBOR), LOADS, strict=True)}
                or len(connections) != 2 or {(row['sheet'], row['range'], row['table'],
                                             connections[row['connectionId']]) for row in wiring['worksheetLoads']}
                    != {(sheet, address, table, query)
                        for (table, location, _), query in zip(LOADS, (LOADED, NEIGHBOR), strict=True)
                        for sheet, address in (location.split('!'),)}
                or json.loads(proposal, object_pairs_hook=self.pilot.unique_json_object)
                    != {'kind': self.pilot.M_SOURCE, 'queries': self.expected}):
            raise ValueError('Workbook or proposal is outside the qualified #52 synthetic worksheet-load profile.')
        self.start_only()
        return self.expected.copy(), WIRING

    def start_only(self) -> None:
        require_job_procedure()
        failure = 'Start-only state read failed; Excel exit is unconfirmed.'
        try:
            observed = worker_record(command(
                sys.executable, '-B', '-X', 'utf8', str(TOOLS / 'excel_pq_desktop.py'),
                'identity', '-', '', json.dumps(RUNTIME),
                *(['--allow-forced-cleanup'] if self.allow_forced_cleanup else []),
                desktop_diagnostics=True, private_log=self.work / 'identity.log', start_only=True), failure)
        except DesktopWorkerFailure as error:
            raise UnresolvedDesktop(str(error)) from error
        runtime = observed.get('runtime')
        process_exit = observed.get('processExit')
        if (not isinstance(runtime, dict) or runtime.keys() != RUNTIME.keys()
                or any(not isinstance(item, str) or not item.strip() for item in runtime.values())):
            raise UnresolvedDesktop(failure) from DesktopWorkerFailure(failure)
        rejected = runtime != RUNTIME
        if process_exit != 'normal':
            exit_status = 'forced cleanup' if process_exit == 'forced-cleanup' else 'unconfirmed'
            verdict = 'rejected' if rejected else 'accepted'
            message = (f'Start-only state was read and {verdict} by the runtime policy; Excel exit: {exit_status}. '
                       'A normal exit is required.')
            raise UnresolvedDesktop(message) from DesktopWorkerFailure(message)
        if rejected:
            raise ValueError('Start-only state was read and rejected by the runtime policy; Excel exit: confirmed '
                             'normal. No workbook was opened.')

    def native(self, action: str, copy: Path, sha256: str) -> Observation:
        require_job_procedure()
        invocation = self.work / f'{action}-{uuid4().hex}.invoked'
        write_once(invocation, job_invocation(action, copy, sha256, invocation))
        row = worker_record(command(sys.executable, '-B', '-X', 'utf8', str(TOOLS / 'excel_pq_desktop.py'),
                                   action, str(copy), sha256, json.dumps(RUNTIME), str(invocation),
                                   *(['--allow-forced-cleanup'] if self.allow_forced_cleanup else []),
                                   desktop_diagnostics=True, private_log=invocation.with_suffix('.log')),
                            'Desktop worker response could not be read; process exit is unconfirmed.')
        if row.get('processExit') not in ('normal', 'forced-cleanup'):
            raise ValueError('The worker did not report how the dedicated Excel process exited.')
        return Observation(row['session'], row['sha256'], row['refresh'], row['macros'], row['linksUpdated'],
                           row.get('readOnly', False), row.get('queries'), tuple(row.get('wiring', ())),
                           row['processExit'])

    def save(self, copy: Path, input_sha256: str) -> Observation:
        require_job_procedure()
        approval = {'baseSha256': input_sha256, 'integration': asdict(self.plan)}
        approval['planSha256'] = digest(json.dumps(approval, sort_keys=True).encode())
        write_once(copy.with_name('plan.json'), {'planSha256': approval['planSha256']})
        write_once(self.work / 'report.json', {'phases': {'plan': {'plan': approval, 'approved': True,
                                                                   'afterM': STAGE_B_EDIT if self.stage_b else EDITED_M}}})
        saved = self.native('save', copy, input_sha256)
        write_once(self.work / 'save.json', {'sha256': saved.sha256})
        return saved

    def reopen(self, copy: Path, saved_sha256: str) -> Observation:
        return self.native('reopen', copy, saved_sha256)

    def recover_readback(self, copy: Path, saved_sha256: str) -> Observation:
        return self.native('recover-reopen', copy, saved_sha256)

    def confirm_stopped(self, copy: Path) -> str | None:
        invokes = list(self.work.glob('*.invoked'))
        saves = [path for path in invokes if path.name.startswith('save-')]
        if len(saves) != 1:
            return None
        receipts = [path.with_suffix('.process') for path in invokes]
        saved_session = None
        cleanup_digests = set()
        try:
            if any(not receipt.is_file() for receipt in receipts):
                return None
            self.pilot.require_private(*invokes, *receipts)
            host = import_module('win32api').GetComputerName()
            for invocation, receipt in zip(invokes, receipts, strict=True):
                request = json.loads(self.pilot.read_bounded(invocation, self.pilot.MAX_XML))
                row = json.loads(self.pilot.read_bounded(receipt, self.pilot.MAX_XML))
                action, sha256 = request['action'], request['sha256']
                if (request != job_invocation(action, copy, sha256, invocation)
                        or (action == 'save' and sha256 != self.plan.input_sha256)
                        or row['request'] != request or row['host'] != host or not valid_process_identities(row)
                        or not all(exited(*row[name]) is True for name in ('worker', 'excel'))):
                    return None
                if invocation == saves[0]:
                    saved_session = row['session']
                pending = invocation.with_suffix('.cleanup-start')
                complete = invocation.with_suffix('.cleanup')
                if pending.exists() or complete.exists():
                    self.pilot.require_private(pending, complete)
                    cleanup = json.loads(self.pilot.read_bounded(complete, self.pilot.MAX_XML))
                    if (json.loads(self.pilot.read_bounded(pending, self.pilot.MAX_XML)) != {'request': request}
                            or cleanup != {'request': request, 'sha256': cleanup['sha256']}
                            or not re.fullmatch(r'[0-9a-f]{64}', cleanup['sha256'])):
                        return None
                    cleanup_digests.add(cleanup['sha256'])
            self.pilot.require_private(copy, copy.with_name('plan.json'), self.work / 'report.json')
            saved = self.work / 'save.json'
            if os.path.lexists(saved):
                self.pilot.require_private(saved)
                receipt = json.loads(self.pilot.read_bounded(saved, self.pilot.MAX_XML))
                if receipt != {'sha256': digest(workbook_bytes(copy))}:
                    return None
            if cleanup_digests and cleanup_digests != {digest(workbook_bytes(copy))}:
                return None
        except (KeyError, TypeError, ValueError, OSError, self.pilot.Blocked):
            return None
        return saved_session

    def verify_retry_base(self, base: bytes) -> None:
        self.pilot.preserved_parts(base, None)

    def verify_package(self, base: bytes, result: bytes, folder: Path) -> list[str]:
        snapshot = self.pilot.checked_query_snapshot(base)
        try:
            changes: list[str] = self.pilot.verify_query_copy(
                base, snapshot, result, self.expected, folder, synthetic_pq_job_geometry=True,
            )
        except self.pilot.QueryCopyMismatch as error:
            raise InvalidCopy(str(error)) from None
        return changes


def require_native_retry() -> str:
    if NATIVE_RETRY_QUALIFICATION is None:
        raise ValueError('Native retry after an invalid save is not qualified.')
    return NATIVE_RETRY_QUALIFICATION


def run_desktop(state: Path, job: str, issue: int, repo: Path, base: Path, sync_store: Path,
                baseline: str, single_writer: bool, *, recovering: bool = False,
                retry_invalid: bool = False, allow_forced_cleanup: bool = False,
                qualify_stage_b: bool = False) -> dict[str, Any]:
    require_job_procedure()
    if qualify_stage_b and (job != STAGE_B_JOB or issue != STAGE_B_PINS['issue']
                            or recovering or retry_invalid or allow_forced_cleanup):
        raise ValueError('Qualification requires the pinned stage B job and disallows recovery and forced cleanup.')
    if retry_invalid:
        if not recovering:
            raise ValueError('Retry requires recover, not start.')
        require_native_retry()
    if not single_writer or os.name != 'nt':
        raise ValueError('Requires a controlled, logged-in Windows session guaranteed to have one writer.')
    plan = IntegrationPlan(**json.loads(job_path(state, job).read_bytes())['plan'])
    if qualify_stage_b:
        if asdict(plan) != STAGE_B_PINS:
            raise ValueError('Qualification requires the pinned stage B job and plan.')
        revision = git(TOOLS.parent, 'rev-parse', 'HEAD').decode().strip()
        evidence = 'skills/in-progress/setup-excel-repo/pq-integration-evidence.md'
        for path in (*[f'scripts/{name}' for name in R1_CODE], evidence):
            if git(TOOLS.parent, 'show', f'{revision}:{path}').replace(b'\r\n', b'\n') != (
                    TOOLS.parent / path).read_bytes().replace(b'\r\n', b'\n'):
                raise ValueError('Run stage B from the clean reviewed executor revision.')
    else:
        revision = None
        require_standalone_job(plan)
        require_native_input(plan.input_version, plan.input_sha256)
    if not base.is_file() or not base.is_relative_to(repo) or base.suffix.lower() != '.xlsx':
        raise ValueError('Provide the pinned local synthetic XLSX in the project repository.')
    name = base.relative_to(repo).as_posix()
    require_ignored_workbook(repo, base)
    source = git(repo, 'rev-parse', '--verify', f'{plan.source_sha}^{{commit}}').decode().strip()
    pilot = onboarding()
    pilot.require_private(state, base)
    sync_store = pilot.storage_path(repo, sync_store)
    sync_path = sync_store / 'sync.json'
    pilot.require_private(sync_store, sync_path)
    sync_bytes = pilot.read_bounded(sync_path, pilot.MAX_XML)
    sync = json.loads(sync_bytes)
    metadata, artifacts = pilot.verified_export(repo, sync_store, pilot.repo_path(repo, baseline),
                                                sync['manifestSha256'])
    original = repo / 'base.xlsx' if qualify_stage_b else base
    if qualify_stage_b:
        if digest(sync_bytes) != STAGE_B_SYNC or original.resolve() != original:
            raise ValueError('The original synchronization point is not the exact stage B qualification input.')
        require_ignored_workbook(repo, original)
        pilot.require_private(original)
    version_sha = digest(workbook_bytes(original))
    name = original.relative_to(repo).as_posix()
    if (version_sha != sync['versionSha256'] or 'power-query.json' not in artifacts
            or sync['schema'] != metadata['schema'] or sync['versionSha256'] != metadata['versionSha256']
            or sync['workbook'] != name or metadata['workbook'] != name):
        raise ValueError('The input does not match the approved Power Query synchronization point.')
    inputs = VerifiedInput(source, git(repo, 'show', f'{source}:{PROPOSAL}'),
                           plan.input_version if qualify_stage_b else version_sha, base, sync_path, digest(sync_bytes),
                           original if qualify_stage_b else None, repo if qualify_stage_b else None, revision)
    qualification = select_qualification(version('pywin32'))
    parent = Path(tempfile.gettempdir()).resolve() / 'kilo'
    candidate: Path | None = None

    def fresh() -> tuple[Path, Desktop]:
        nonlocal candidate
        parent.mkdir(exist_ok=True)
        work, _, store = pilot.create_pilot_workspace(parent)
        copy = store / 'candidates' / LABEL / 'workbook.xlsx'
        copy.parent.mkdir(parents=True)
        candidate = copy
        return copy, PilotDesktop(pilot, work, plan, qualification, allow_forced_cleanup=allow_forced_cleanup)

    def previous(copy: Path) -> Desktop:
        nonlocal candidate
        if (not copy.is_relative_to(parent) or len(copy.relative_to(parent).parts) != 5
                or not copy.relative_to(parent).parts[0].startswith('pq-pilot-')
                or copy.relative_to(parent).parts[1:] != ('private', 'candidates', LABEL, 'workbook.xlsx')):
            raise ValueError('The previous private attempt is unavailable here; operator intervention is required.')
        candidate = copy
        work = copy.parents[3]
        pilot.require_private(work, copy.parent)
        return PilotDesktop(pilot, work, plan, qualification, allow_forced_cleanup=allow_forced_cleanup)

    if qualify_stage_b:
        def trial() -> dict[str, Any]:
            copy, desktop = fresh()
            return start_attempt(state, job, issue, inputs, copy, desktop,
                                 single_writer=single_writer, stage_b_trial=True)

        report = exclusively(state, job, trial)
    elif recovering:
        report = recover(state, job, issue, inputs, previous, fresh if retry_invalid else None,
                         single_writer=single_writer)
    else:
        copy, desktop = fresh()
        report = start(state, job, issue, inputs, copy, desktop, single_writer=single_writer)
    assert candidate is not None
    print(f'Private verified copy ({report["output_version"]}): {candidate}', file=sys.stderr)
    return report


def markdown(record: dict[str, Any]) -> str:
    if 'verified_markdown' in record:
        return record['verified_markdown']
    path = TOOLS.parent / 'skills/in-progress/setup-excel-repo/pq-integration-evidence.md'
    template = path.read_text(encoding='utf-8')
    if 'procedure_qualification' not in record:
        # Publication retries for persisted #123 reports should reproduce their original Markdown.
        template = template.replace('| Baseline profile reference |', '| Matching qualification |').replace(
            '| Procedure qualification (separate from this attempt\'s verification) | $procedure_qualification |\n', '')
    if 'save_process_exit' not in record:
        template = template.replace('| Excel process after save | $save_process_exit |\n', '').replace(
            '| Excel process after readback | $readback_process_exit |\n', '')
    if record.get('predecessor_job'):
        template = template.replace('| Input version / SHA-256 |',
                                    '| Executor revision | `$executor_revision` |\n'
                                    '| Predecessor job | `$predecessor_job` |\n| Input version / SHA-256 |')
        template = template.replace('| Input preserved by SHA-256 | $base_unchanged |',
                                    '| A input, original workbook and approved sync preserved by SHA-256 | $base_unchanged |')
    return Template(template).substitute(**record, **record['checks'],
                                         claim_limit='Single synthetic #52 worksheet-load profile only.')


def canonical_job_store() -> Path:
    if sys.platform != 'win32':
        raise ValueError('The canonical job store requires Windows.')
    # Ask Windows for Local AppData rather than trusting a session's environment.
    local = ctypes.create_unicode_buffer(260)
    shell = ctypes.WinDLL('shell32', use_last_error=True)
    if shell.SHGetFolderPathW(None, 28, None, 0, local) != 0:  # CSIDL_LOCAL_APPDATA
        raise ValueError('Windows could not locate the canonical job store.')
    store = Path(local.value) / 'ciahciach' / 'pq-integration-jobs'
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    if not store.is_absolute() or kernel.GetDriveTypeW(store.anchor) != 3 or store.resolve() != store:
        raise ValueError('The canonical job store must be on a fixed local drive without path aliases.')
    return store


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--state', type=Path, required=True,
                     help='Existing private job store. Only the canonical Windows store can admit or execute jobs.')
    commands = cli.add_subparsers(dest='action', required=True)
    incoming = commands.add_parser('intake')
    incoming.add_argument('--repo', type=Path, required=True)
    incoming.add_argument('--repository', required=True)
    incoming.add_argument('--pr', type=int, help='Reconcile a PR explicitly; otherwise read a closed-PR event on stdin.')
    incoming.add_argument('--authorized-merger', action='append', required=True)
    for action in ('start', 'recover', 'check-handoff'):
        manual = commands.add_parser(action)
        manual.add_argument('--job', required=True)
        manual.add_argument('--issue', type=int, required=True)
        manual.add_argument('--repo', type=Path, required=True)
        manual.add_argument('--input', type=Path, required=True)
        if action == 'check-handoff':
            continue
        manual.add_argument('--sync-store', type=Path, required=True, help='Private store of approved onboarding state.')
        manual.add_argument('--baseline', required=True, help='Reviewed Power Query export relative to the project root.')
        manual.add_argument('--controlled-one-writer', action='store_true')
        if action == 'recover':
            manual.add_argument('--retry-invalid', action='store_true',
                                help='Allow a fresh save only after proving the prior attempt stopped without a valid result.')
        if action == 'start':
            manual.add_argument('--qualify-stage-b', action='store_true',
                                help='Explicitly run the single #126 sandbox B qualification; not routine mode.')
        manual.add_argument('--allow-forced-cleanup', action='store_true',
                            help='Confirm the project and task authorize terminating only the verified owned Excel process.')
    evidence = commands.add_parser('publish', help='Emit the persisted Markdown only; never open or save a workbook.')
    evidence.add_argument('--job', required=True)
    args = cli.parse_args()
    try:
        if args.action in ('start', 'recover'):
            require_job_procedure()
        if args.action != 'publish' and args.state != canonical_job_store():
            raise ValueError('Use the canonical job store in Windows Local AppData.')
        state = args.state.resolve(strict=True)
        pilot = onboarding()
        pilot.storage_path(TOOLS.parent, state)
        pilot.require_private(state)
        if args.action == 'publish':
            print(publish(state, args.job, markdown), end='')
            return
        repo = Path(git(args.repo.resolve(strict=True), 'rev-parse', '--show-toplevel').decode().strip()).resolve()
        pilot.storage_path(repo, state)
        if args.action == 'intake':
            pr = args.pr
            if pr is None:
                event = json.load(sys.stdin)
                if (event.get('action') != 'closed' or event.get('pull_request', {}).get('merged') is not True
                        or event.get('repository', {}).get('full_name', '').lower() != args.repository.lower()):
                    print('no integration job')
                    return
                pr = event['number']
            print(intake(state, repo, args.repository, pr, set(args.authorized_merger)) or 'no integration job')
        elif args.action == 'check-handoff':
            output_version, sha256 = check_handoff(state, args.job, args.issue, repo, args.input.absolute())
            print(f'Handoff checks passed: {output_version} / {sha256}. Read-only; no B write is qualified.')
        else:
            input_path = (args.input.absolute() if getattr(args, 'qualify_stage_b', False)
                          else args.input.resolve(strict=True))
            record = run_desktop(state, args.job, args.issue, repo, input_path,
                                 args.sync_store.resolve(strict=True), args.baseline, args.controlled_one_writer,
                                 recovering=args.action == 'recover', retry_invalid=getattr(args, 'retry_invalid', False),
                                 allow_forced_cleanup=args.allow_forced_cleanup,
                                 qualify_stage_b=getattr(args, 'qualify_stage_b', False))
            print(markdown(record), end='')
    except Exception as error:
        if type(error) is ValueError or isinstance(error, DesktopWorkerFailure):
            cli.exit(1, f'Blocked: {error}. Do not retry a started write.\n')
        cli.exit(1, f'Blocked ({type(error).__name__}). Inspect private state; do not retry a started write.\n')


if __name__ == '__main__':
    main()
