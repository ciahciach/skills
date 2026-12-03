"""Run fast Excel tooling checks, or the bounded full Windows suite."""

import argparse
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
FULL_TIMEOUT = 30 * 60
QUICK_TIMEOUT = 120


def run_stage(name: str, args: list[str], timeout: int, *, cwd: Path = ROOT) -> int:
    print(f'Running {name} (limit: {timeout}s)', flush=True)
    with subprocess.Popen([sys.executable, '-B', '-X', 'utf8', *args], cwd=cwd) as child:
        try:
            status = child.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            print(f'TIMEOUT: {name} ({timeout}s)', file=sys.stderr, flush=True)
            try:
                if os.name == 'nt':
                    # Kill the test runners' children before the parent PID disappears.
                    subprocess.run(['taskkill.exe', '/PID', str(child.pid), '/T', '/F'],
                                   timeout=10, check=True)
            except (OSError, subprocess.SubprocessError) as error:
                print(f'Could not terminate the process tree: {error}', file=sys.stderr)
            finally:
                child.kill()
            return 124
    if status:
        print(f'FAIL: {name} (exit {status})', file=sys.stderr)
        return 1
    print(f'PASS: {name}', flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--full', action='store_true', help='run the full Windows suite instead')
    parser.add_argument('--timeout-seconds', type=int,
                        help='shorten the full-suite limit (default: 1800 seconds)')
    args = parser.parse_args()
    if args.full:
        if os.name != 'nt':
            parser.error('--full requires Windows for the ACL tests')
        timeout = FULL_TIMEOUT if args.timeout_seconds is None else args.timeout_seconds
        if not 1 <= timeout <= FULL_TIMEOUT:
            parser.error(f'--timeout-seconds must be between 1 and {FULL_TIMEOUT}')
        return run_stage('full Windows suite', ['-m', 'unittest', 'discover', '-s', 'scripts', '-v'], timeout)
    if args.timeout_seconds is not None:
        parser.error('--timeout-seconds requires --full')

    status = run_stage('passive tests', ['-m', 'unittest', 'discover', '-s', 'scripts',
                                         '-p', 'test_excel_passive_*.py', '-v'], QUICK_TIMEOUT)
    if status:
        return status
    if os.name == 'nt':
        status = run_stage('Power Query synthetic geometry regression', [
            '-m', 'unittest', '-v', 'test_excel_onboarding.OnboardingTest.'
            'test_only_synthetic_job_verifier_accepts_existing_window_geometry_changes',
        ], QUICK_TIMEOUT, cwd=ROOT / 'scripts')
        if status:
            return status
    # These standalone desktop pilots require Office-specific dependencies and stubs.
    desktop_pilot_exclude = r'(^|/)(qualify-excel-com|userform_abc)\.py$'
    return run_stage('typecheck', ['-m', 'mypy', '--check-untyped-defs', '--exclude', desktop_pilot_exclude,
                                   'scripts', 'skills/in-progress/excel-router'], QUICK_TIMEOUT)


if __name__ == '__main__':
    sys.exit(main())
