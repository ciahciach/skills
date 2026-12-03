import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).with_name('excel_probe_evidence.py').resolve()
ORIGINAL = b'raise SystemExit("private probe must not run")\r\n'
PIN = hashlib.sha256(ORIGINAL).hexdigest()


class ProbeEvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.store = self.root / 'private-store'
        self.store.mkdir(mode=0o700)
        self.source = self.root / 'private-probe.py'
        self.source.write_bytes(ORIGINAL)
        self.receipt = self.store / 'probe-synthetic-1' / 'evidence.json'
        self.artifact = self.receipt.with_name('probe.bin')

    def cli(self, action, *args, pin=PIN, cwd=None):
        return subprocess.run(
            [sys.executable, '-I', '-B', str(CLI), action, '--sha256', pin, *map(str, args)],
            cwd=cwd or self.root, capture_output=True, text=True, timeout=20,
        )

    def retain(self, *, producer='fixture-maker.v1', pin=PIN):
        return self.cli('retain', self.source, '--private-store', self.store,
                        '--evidence-id', 'synthetic-1', '--producer', producer, pin=pin)

    def test_successor_verifies_original_bytes_after_working_copy_changes(self):
        result = self.retain()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), PIN)
        self.assertEqual(json.loads(self.receipt.read_bytes()), {
            'id': 'synthetic-1', 'sha256': PIN, 'producer': 'fixture-maker.v1', 'artifact': 'probe.bin',
        })
        self.assertEqual(self.artifact.read_bytes(), ORIGINAL)

        self.source.write_bytes(b'edited working copy')
        successor = self.root / 'successor'
        successor.mkdir()
        handoff = {'receipt': self.receipt, 'pin': result.stdout.strip()}
        result = self.cli('verify', '--receipt', handoff['receipt'], pin=handoff['pin'], cwd=successor)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), PIN)
        self.assertEqual(result.stderr, '')

    def test_missing_or_changed_artifact_stops_without_rebuilding_or_repinning(self):
        result = self.retain()
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = self.receipt.read_bytes()
        edited = b'changed private probe contents'
        self.source.write_bytes(edited)
        self.artifact.write_bytes(edited)

        changed = self.cli('verify', '--receipt', self.receipt)
        self.assertEqual(changed.returncode, 1)
        self.assertEqual(changed.stdout, '')
        self.assertEqual(changed.stderr.strip(), 'STOP: Retained probe SHA-256 does not match the pin.')
        self.assertEqual(self.artifact.read_bytes(), edited)

        self.artifact.unlink()
        missing = self.cli('verify', '--receipt', self.receipt)
        self.assertEqual(missing.returncode, 1)
        self.assertEqual(missing.stdout, '')
        self.assertEqual(missing.stderr.strip(), 'STOP: Probe, receipt, or private store is missing.')

        replacement = self.retain(producer='fixture-maker.v2', pin=hashlib.sha256(edited).hexdigest())
        self.assertEqual(replacement.returncode, 1)
        self.assertEqual(replacement.stderr.strip(), 'STOP: Trial is already pinned; verify the existing evidence.')
        self.assertEqual(self.receipt.read_bytes(), receipt)
        self.assertFalse(self.artifact.exists())

    def test_wrong_input_pin_does_not_create_evidence(self):
        result = self.retain(pin='0' * 64)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, '')
        self.assertEqual(result.stderr.strip(), 'STOP: Working probe SHA-256 does not match the pin.')
        self.assertFalse(any(self.store.iterdir()))

    def test_store_inside_git_is_rejected(self):
        subprocess.run(['git', 'init', '--bare', str(self.store)],
                       check=True, capture_output=True, timeout=10)
        result = self.retain()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr.strip(), 'STOP: Use an existing canonical private store outside Git.')
        self.assertFalse(self.receipt.parent.exists())


if __name__ == '__main__':
    unittest.main()
