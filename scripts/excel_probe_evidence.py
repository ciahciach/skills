"""Retain probe bytes in an operator-approved private store and verify them passively."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile


LABEL = re.compile(r'[a-z0-9][a-z0-9-]{0,63}')
PRODUCER = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.+-]{0,127}')
SHA256 = re.compile(r'[a-f0-9]{64}')
MAX_PROBE = 16 * 1024 * 1024
ARTIFACT = 'probe.bin'
RECEIPT = 'evidence.json'
PREFIX = 'probe-'


class Stop(Exception):
    pass


def read_file(path: Path, limit: int) -> bytes:
    if path.resolve(strict=True) != path or not path.is_file():
        raise Stop('Expected a regular file without path aliases.')
    with path.open('rb') as file:
        data = file.read(limit + 1)
    if len(data) > limit:
        raise Stop('Probe or receipt exceeds the supported size.')
    return data


def evidence(evidence_id: str, pin: str, producer: str) -> dict[str, str]:
    return {'id': evidence_id, 'sha256': pin, 'producer': producer, 'artifact': ARTIFACT}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--sha256', required=True, help='Independently supplied SHA-256 pin.')
    commands = parser.add_subparsers(dest='action', required=True)
    retain = commands.add_parser('retain', parents=[common])
    retain.add_argument('probe', type=Path)
    retain.add_argument('--private-store', type=Path, required=True,
                        help='Existing access-controlled directory outside Git, approved for successor access.')
    retain.add_argument('--evidence-id', required=True, help='Unique private ID for one probe in one trial.')
    retain.add_argument('--producer', required=True, help='Producer ID or full source revision.')
    verify = commands.add_parser('verify', parents=[common])
    verify.add_argument('--receipt', type=Path, required=True, help='Private evidence.json locator from the handoff.')
    args = parser.parse_args()

    try:
        if not SHA256.fullmatch(args.sha256):
            raise Stop('Invalid SHA-256 pin.')
        if args.action == 'retain':
            if not LABEL.fullmatch(args.evidence_id):
                raise Stop('Invalid probe evidence ID.')
            store = args.private_store.absolute()
            if (store.resolve(strict=True) != store or not store.is_dir()
                    or any((parent / '.git').exists() for parent in (store, *store.parents))
                    or subprocess.run(['git', '-C', str(store), 'rev-parse', '--git-dir'],
                                      capture_output=True, timeout=10).returncode == 0):
                raise Stop('Use an existing canonical private store outside Git.')
            trial = store / (PREFIX + args.evidence_id)
            if trial.exists() or trial.is_symlink():
                raise Stop('Trial is already pinned; verify the existing evidence.')
            if not PRODUCER.fullmatch(args.producer):
                raise Stop('Provide a producer ID or source revision.')
            data = read_file(args.probe.absolute(), MAX_PROBE)
            if hashlib.sha256(data).hexdigest() != args.sha256:
                raise Stop('Working probe SHA-256 does not match the pin.')
            with tempfile.TemporaryDirectory(prefix='.pending-', dir=store) as temp:
                pending = Path(temp) / 'trial'
                pending.mkdir()
                (pending / ARTIFACT).write_bytes(data)
                record = evidence(args.evidence_id, args.sha256, args.producer)
                (pending / RECEIPT).write_text(json.dumps(record) + '\n', encoding='utf-8')
                # Publish both files at once. Rename cannot replace a populated trial directory.
                pending.rename(trial)
        else:
            receipt = args.receipt.absolute()
            folder = receipt.parent.name
            label = folder.removeprefix(PREFIX)
            if receipt.name != RECEIPT or not folder.startswith(PREFIX) or not LABEL.fullmatch(label):
                raise Stop('Invalid private receipt locator.')
            raw = json.loads(read_file(receipt, 4096))
            producer = raw.get('producer') if isinstance(raw, dict) else None
            if not isinstance(producer, str) or not PRODUCER.fullmatch(producer):
                raise Stop('Invalid private trial receipt.')
            if raw != evidence(label, args.sha256, producer):
                raise Stop('Private trial receipt does not match the pin.')
            if hashlib.sha256(read_file(receipt.with_name(ARTIFACT), MAX_PROBE)).hexdigest() != args.sha256:
                raise Stop('Retained probe SHA-256 does not match the pin.')
    except Stop as exc:
        print(f'STOP: {exc}', file=sys.stderr)
        return 1
    except FileNotFoundError:
        print('STOP: Probe, receipt, or private store is missing.', file=sys.stderr)
        return 1
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
        print('STOP: Could not read or retain private probe evidence.', file=sys.stderr)
        return 1

    print(args.sha256)
    return 0


if __name__ == '__main__':
    sys.exit(main())
