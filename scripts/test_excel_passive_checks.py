import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


RUNNER = Path(__file__).with_name('check-excel.py')


class ExcelChecksTest(unittest.TestCase):
    def run_cli(self, test_name: str, test_body: str, *args: str) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as tmp:
            scripts = Path(tmp) / 'scripts'
            scripts.mkdir()
            entry = scripts / RUNNER.name
            shutil.copyfile(RUNNER, entry)
            (scripts / test_name).write_text(
                'import subprocess\nimport sys\nimport time\nimport unittest\n\n'
                'class SampleTest(unittest.TestCase):\n'
                f'    def test_sample(self):\n        {test_body}\n',
                encoding='utf-8',
            )
            return subprocess.run(
                [sys.executable, '-B', '-X', 'utf8', str(entry), *args],
                cwd=tmp, capture_output=True, encoding='utf-8', timeout=20,
            )

    def test_new_passive_test_fails_the_quick_command(self):
        result = self.run_cli('test_excel_passive_new.py', 'self.fail("synthetic regression")')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('synthetic regression', result.stderr)
        self.assertIn('FAIL: passive tests', result.stderr)

    @unittest.skipUnless(os.name == 'nt', 'Full suite is a Windows check')
    def test_full_suite_reports_timeout_instead_of_pass(self):
        body = ('subprocess.Popen([sys.executable, "-u", "-c", '
                '"import time; print(\'child started\'); time.sleep(60)"])\n        time.sleep(60)')
        result = self.run_cli('test_slow.py', body, '--full', '--timeout-seconds', '6')
        self.assertEqual(result.returncode, 124, result.stdout + result.stderr)
        self.assertIn('child started', result.stdout)
        self.assertIn('TIMEOUT: full Windows suite (6s)', result.stderr)
        self.assertNotIn('PASS:', result.stdout)
