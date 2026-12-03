import hashlib
import json
import os
import struct
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZIP_DEFLATED, ZIP_LZMA, ZIP_STORED, ZipFile
from zlib import crc32


class UserFormPlanTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        # Minimal package shape only, not an Excel or VBA qualification fixture.
        self.base = self.root / 'target.xlsm'
        self.form = self.root / 'SampleFormB.frm'
        self.companion = self.form.with_suffix('.frx')
        self.package: dict[str, str | bytes] = {
            '[Content_Types].xml': (
                '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                '<Override PartName="/xl/workbook.xml" '
                'ContentType="application/vnd.ms-excel.sheet.macroEnabled.main+xml"/>'
                '<Default Extension="bin" ContentType="application/vnd.ms-office.vbaProject"/></Types>'),
            '_rels/.rels': (
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                'relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>'),
            'xl/_rels/workbook.xml.rels': (
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.microsoft.com/office/2006/'
                'relationships/vbaProject" Target="vbaProject.bin"/></Relationships>'),
            'xl/workbook.xml': '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"/>',
            'xl/vbaProject.bin': 'project stand-in',
        }
        self.write_package()
        self.form.write_bytes(
            b'VERSION 5.00\r\nBegin {C62A69F0-16DC-11CE-9E98-00AA00574A4F} SampleFormB \r\n'
            b'   OleObjectBlob = "SampleFormB.frx":0000\r\nEnd\r\n'
            b'Attribute VB_Name = "SampleFormB"\r\nAttribute VB_PredeclaredId = True\r\n'
        )
        self.companion.write_bytes(b'designer fixture')
        self.plan = {
            'base': self.pin(self.base), 'form': self.pin(self.form), 'companion': self.pin(self.companion),
            'variant': 'B', 'selection': 'comparison-receipt',
            'bindings': {'UserForm_Initialize': 'ExistingModule.FillStatuses',
                         'CheckSample_Click': 'ExistingModule.CheckOrder',
                         'ResetSample_Click': 'ExistingModule.ResetOrder'},
        }

    def pin(self, path):
        return {'name': path.name, 'version': 'r1', 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}

    def write_package(self, metadata_compression=ZIP_STORED, vba_compression=ZIP_STORED):
        with ZipFile(self.base, 'w') as archive:
            for name, value in self.package.items():
                compression = {'[Content_Types].xml': metadata_compression, 'xl/vbaProject.bin': vba_compression}
                archive.writestr(name, value, compress_type=compression.get(name, ZIP_STORED))

    def run_plan(self):
        manifest = self.root / 'plan.json'
        manifest.write_bytes((json.dumps(self.plan, indent=2) + '\n').encode('utf-8'))
        before = {p.name: p.read_bytes() for p in self.root.iterdir()}
        process = subprocess.run(
            [sys.executable, '-B', str(Path(__file__).with_name('userform_target.py').resolve()), str(manifest)],
            cwd=self.root, capture_output=True, text=True, check=False,
        )
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.iterdir()})
        return process.returncode, json.loads(process.stdout)

    def test_exact_artifact_unit_produces_a_plan_but_never_authorizes_a_write(self):
        code, report = self.run_plan()
        self.assertEqual(code, 0)
        self.assertEqual(report['preflight'], 'PASS')
        self.assertEqual(report['targetWrite'], 'BLOCKED')
        self.assertEqual(report['variant'], 'B')
        self.assertEqual(report['bindings'], self.plan['bindings'])
        self.assertEqual(report['planSha256'], self.pin(self.root / 'plan.json')['sha256'])

    def assert_blocked(self, reason):
        code, report = self.run_plan()
        self.assertEqual(code, 1)
        self.assertEqual(report['preflight'], 'BLOCKED')
        self.assertEqual(report['targetWrite'], 'BLOCKED')
        self.assertIn(reason, report['reason'])

    def test_report_keeps_desktop_blockers_and_unrun_checks_distinct(self):
        _, report = self.run_plan()
        evidence = report['evidence']
        self.assertEqual(evidence['save']['status'], 'BLOCKED')
        self.assertIn('authorization', evidence['save']['reason'])
        self.assertEqual(evidence['readback']['status'], 'BLOCKED')
        self.assertIn('no saved candidate', evidence['readback']['reason'])
        for check in ('compile', 'scenarios', 'humanReview'):
            self.assertEqual(evidence[check]['status'], 'NOT_RUN')
            self.assertEqual(evidence[check]['reason'], 'not performed by the passive artifact checker')

    def test_missing_companion(self):
        self.companion.unlink()
        self.assert_blocked('companion: missing pinned file')

    def test_removing_blob_reference_does_not_make_companion_optional(self):
        self.form.write_bytes(self.form.read_bytes().replace(b'   OleObjectBlob = "SampleFormB.frx":0000\r\n', b''))
        self.plan['form'] = self.pin(self.form)
        self.plan['companion'] = None
        self.companion.unlink()
        self.assert_blocked('companion: selected layout requires an OleObjectBlob reference')

    def test_changed_companion_bytes(self):
        self.companion.write_bytes(b'different designer')
        self.assert_blocked('companion: SHA-256 mismatch')

    def test_wrong_companion_version_even_if_bytes_match(self):
        self.plan['companion']['version'] = 'r2'
        self.assert_blocked('companion: version differs')

    def test_companion_blob_offset_must_point_into_the_pinned_file(self):
        self.form.write_bytes(self.form.read_bytes().replace(b':0000', b':FFFF'))
        self.plan['form'] = self.pin(self.form)
        self.assert_blocked('companion: OleObjectBlob offset outside pinned file')

    def test_wrong_base_bytes(self):
        self.base.write_bytes(b'other closed workbook')
        self.assert_blocked('base: SHA-256 mismatch')

    def test_base_filename_can_contain_spaces_and_non_ascii(self):
        self.base = self.base.rename(self.root / 'Target \u0142 fixture.xlsm')
        self.plan['base'] = self.pin(self.base)
        code, report = self.run_plan()
        self.assertEqual(code, 0)
        self.assertEqual(report['base']['name'], self.base.name)

    def test_excel_lock_file_blocks_plan(self):
        (self.root / f'~${self.base.name[2:]}').touch()
        self.assert_blocked('base: Excel lock file present')

    def test_base_hard_link_blocks_even_without_a_lock_marker_under_that_name(self):
        alias = self.root / 'alias.xlsm'
        os.link(self.base, alias)
        self.plan['base'] = self.pin(alias)
        self.assert_blocked('base: linked artifact is not supported')

    def test_pinned_text_does_not_pass_as_xlsm(self):
        self.base.write_bytes(b'not an Excel workbook')
        self.plan['base'] = self.pin(self.base)
        self.assert_blocked('base: expected a macro-enabled workbook package with a VBA project')

    def test_xlsm_with_missing_or_inconsistent_relationships_is_blocked(self):
        for name, replacement in (('_rels/.rels', None),
                                  ('xl/_rels/workbook.xml.rels', 'otherProject.bin'),
                                  ('xl/vbaProject.bin', ''), ('xl/workbook.xml', '')):
            with self.subTest(part=name):
                previous = self.package[name]
                if replacement is None:
                    del self.package[name]
                else:
                    self.package[name] = str(previous).replace('vbaProject.bin', replacement) if replacement else ''
                self.write_package()
                self.plan['base'] = self.pin(self.base)
                self.assert_blocked('base: expected a macro-enabled workbook package with a VBA project')
                self.package[name] = previous

    def test_lzma_metadata_compression_is_not_supported(self):
        self.write_package(ZIP_LZMA)
        self.plan['base'] = self.pin(self.base)
        self.assert_blocked('base: expected a macro-enabled workbook package with a VBA project')

    def test_duplicate_relationship_ids_are_blocked_even_for_different_types(self):
        for name in ('_rels/.rels', 'xl/_rels/workbook.xml.rels'):
            with self.subTest(part=name):
                previous = self.package[name]
                self.package[name] = str(previous).replace(
                    '</Relationships>',
                    '<Relationship Id="rId1" Type="urn:other" Target="other.xml"/></Relationships>',
                )
                self.write_package()
                self.plan['base'] = self.pin(self.base)
                self.assert_blocked('base: duplicate XLSM relationship Id')
                self.package[name] = previous

    def test_vba_entry_with_wrong_crc_is_blocked_even_when_package_hash_matches(self):
        raw = self.base.read_bytes()
        self.assertEqual(raw.count(b'project stand-in'), 1)
        self.base.write_bytes(raw.replace(b'project stand-in', b'project stand-ix'))
        self.plan['base'] = self.pin(self.base)
        self.assert_blocked('base: expected a macro-enabled workbook package with a VBA project')

    def test_oversized_vba_entry_is_blocked_before_crc_check(self):
        self.package['xl/vbaProject.bin'] = 'a' * (16 * 1024 * 1024 + 1)
        self.write_package()
        raw = self.base.read_bytes()
        self.base.write_bytes(raw.replace(b'aaaaaaaa', b'baaaaaaa', 1))
        self.plan['base'] = self.pin(self.base)
        self.assert_blocked('base: VBA ZIP entry exceeds the 16 MiB limit')

    def test_vba_crc_of_only_the_declared_prefix_is_not_enough(self):
        for compression in (ZIP_STORED, ZIP_DEFLATED):
            with self.subTest(compression=compression):
                self.write_package(vba_compression=compression)
                raw = bytearray(self.base.read_bytes())
                central_entry = raw.rindex(b'PK\x01\x02')  # VBA is the last entry.
                prefix = b'project'
                struct.pack_into('<I', raw, central_entry + 16, crc32(prefix))
                struct.pack_into('<I', raw, central_entry + 24, len(prefix))
                local_entry = raw.rindex(b'PK\x03\x04')
                struct.pack_into('<I', raw, local_entry + 14, crc32(prefix))
                struct.pack_into('<I', raw, local_entry + 22, len(prefix))
                self.base.write_bytes(raw)
                self.plan['base'] = self.pin(self.base)
                self.assert_blocked('base: expected a macro-enabled workbook package with a VBA project')

    def test_vba_central_directory_prefix_must_match_local_header(self):
        raw = bytearray(self.base.read_bytes())
        central_entry = raw.rindex(b'PK\x01\x02')
        prefix = b'project'
        struct.pack_into('<III', raw, central_entry + 16, crc32(prefix), len(prefix), len(prefix))
        self.base.write_bytes(raw)
        self.plan['base'] = self.pin(self.base)
        self.assert_blocked('base: expected a macro-enabled workbook package with a VBA project')

    def test_readable_deflated_vba_entry_passes_only_the_passive_check(self):
        self.write_package(vba_compression=ZIP_DEFLATED)
        self.plan['base'] = self.pin(self.base)
        code, report = self.run_plan()
        self.assertEqual(code, 0)
        self.assertEqual(report['preflight'], 'PASS')
        self.assertEqual(report['targetWrite'], 'BLOCKED')

    def test_unsigned_descriptor_crc_can_equal_the_optional_signature(self):
        self.package['xl/vbaProject.bin'] = bytes.fromhex('ac0a7ad5')
        self.write_package()
        raw = bytearray(self.base.read_bytes())
        local_entry = raw.rindex(b'PK\x03\x04')
        central_entry = raw.rindex(b'PK\x01\x02')
        directory_start = raw.index(b'PK\x01\x02')
        end_record = raw.rindex(b'PK\x05\x06')
        struct.pack_into('<H', raw, local_entry + 6, 8)
        struct.pack_into('<III', raw, local_entry + 14, 0, 0, 0)
        struct.pack_into('<H', raw, central_entry + 8, 8)
        struct.pack_into('<I', raw, end_record + 16, directory_start + 12)
        raw[directory_start:directory_start] = struct.pack('<III', 0x08074b50, 4, 4)
        self.base.write_bytes(raw)
        self.plan['base'] = self.pin(self.base)
        code, report = self.run_plan()
        self.assertEqual(code, 0)
        self.assertEqual(report['preflight'], 'PASS')
        self.assertEqual(report['targetWrite'], 'BLOCKED')

    def test_vba_deflate_without_end_marker_is_blocked(self):
        self.write_package(vba_compression=ZIP_DEFLATED)
        raw = bytearray(self.base.read_bytes())
        central_entry = raw.rindex(b'PK\x01\x02')
        compressed_size = struct.unpack_from('<I', raw, central_entry + 20)[0]
        struct.pack_into('<I', raw, central_entry + 20, compressed_size - 1)
        local_entry = raw.rindex(b'PK\x03\x04')
        struct.pack_into('<I', raw, local_entry + 18, compressed_size - 1)
        self.base.write_bytes(raw)
        self.plan['base'] = self.pin(self.base)
        self.assert_blocked('base: expected a macro-enabled workbook package with a VBA project')

    def test_xml_crc_of_only_the_declared_prefix_is_not_enough(self):
        name = '[Content_Types].xml'
        prefix = str(self.package[name]).encode('utf-8')
        self.package[name] = prefix + b'trailing data'
        self.write_package()
        raw = bytearray(self.base.read_bytes())
        central_entry = raw.index(b'PK\x01\x02')
        struct.pack_into('<I', raw, central_entry + 16, crc32(prefix))
        struct.pack_into('<I', raw, central_entry + 24, len(prefix))
        struct.pack_into('<I', raw, 14, crc32(prefix))
        struct.pack_into('<I', raw, 22, len(prefix))
        self.base.write_bytes(raw)
        self.plan['base'] = self.pin(self.base)
        self.assert_blocked('base: expected a macro-enabled workbook package with a VBA project')

    def test_no_default_variant(self):
        self.plan['variant'] = None
        self.assert_blocked('explicit A/B/C variant')

    def test_selection_cannot_reuse_another_variant_artifact(self):
        self.plan['variant'] = 'A'
        self.assert_blocked('form: invalid artifact pin')

    def test_no_implicit_button_binding(self):
        del self.plan['bindings']['ResetSample_Click']
        self.assert_blocked('explicit Module.Procedure binding')

    def test_explicit_no_binding_is_visible_and_never_implies_approval(self):
        self.plan['bindings']['ResetSample_Click'] = None
        code, report = self.run_plan()
        self.assertEqual(code, 0)
        self.assertIsNone(report['bindings']['ResetSample_Click'])
        self.assertEqual(report['targetWrite'], 'BLOCKED')

    def test_fixture_code_rejected_even_when_pinned(self):
        self.form.write_bytes(self.form.read_bytes() + b'Public Sub RunFixture()\r\nEnd Sub\r\n')
        self.plan['form'] = self.pin(self.form)
        self.assert_blocked('design-only export')


if __name__ == '__main__':
    unittest.main()
