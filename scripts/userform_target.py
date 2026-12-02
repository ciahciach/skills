"""Plan one native UserForm for a separate target XLSM fixture, without opening Excel."""

import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import stat
from struct import unpack
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile
from zlib import MAX_WBITS, crc32, decompressobj, error as ZipDecompressionError

from userform_abc_model import LAYOUTS


def reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate plan field')
        result[key] = value
    return result


def pinned_path(directory, pin, role, filename_pattern):
    if not isinstance(pin, dict) or set(pin) != {'name', 'version', 'sha256'}:
        raise ValueError(f'{role}: expected name, version and SHA-256')
    if (not isinstance(pin['name'], str) or not filename_pattern.fullmatch(pin['name'])
            or not isinstance(pin['version'], str) or not pin['version'].strip()
            or not isinstance(pin['sha256'], str) or not re.fullmatch(r'[0-9a-f]{64}', pin['sha256'])):
        raise ValueError(f'{role}: invalid artifact pin')
    path = directory / pin['name']
    if not path.is_file():
        raise ValueError(f'{role}: missing pinned file')
    return path


def check_digest(actual_sha, expected_sha, role):
    if actual_sha != expected_sha:
        raise ValueError(f'{role}: SHA-256 mismatch')


def check_xlsm_package(source):
    # This recognizes the package envelope only, not safe opening or VBA identity.
    try:
        with ZipFile(source) as package:
            xml_limit = 1024 * 1024

            def read_entry(entry, limit):
                if max(entry.file_size, entry.compress_size) > limit:
                    raise BadZipFile('XLSM entry exceeds its size limit')
                if entry.compress_type not in {ZIP_STORED, ZIP_DEFLATED}:
                    raise BadZipFile('unsupported XLSM entry compression')
                # ZipFile validates the local header and member bounds. Its normal
                # reader can nevertheless accept a prefix or an unfinished stream.
                with package.open(entry):
                    source.seek(entry.header_offset)
                    header = source.read(30)
                    if len(header) != 30 or header[:4] != b'PK\x03\x04':
                        raise BadZipFile('invalid XLSM local header')
                    flags, method = unpack('<HH', header[6:10])
                    if (flags, method) != (entry.flag_bits, entry.compress_type):
                        raise BadZipFile('inconsistent XLSM local header')
                    local = unpack('<III', header[14:26])
                    expected = (entry.CRC, entry.compress_size, entry.file_size)
                    has_descriptor = bool(flags & 0x08)
                    if local != expected and not (has_descriptor and local == (0, 0, 0)):
                        raise BadZipFile('inconsistent XLSM local CRC or sizes')
                    name_size, extra_size = unpack('<HH', header[26:30])
                    source.seek(name_size + extra_size, 1)
                    compressed = source.read(entry.compress_size)
                    if len(compressed) != entry.compress_size:
                        raise BadZipFile('truncated XLSM entry')
                    if has_descriptor:
                        descriptor = source.read(12)
                        if (len(descriptor) == 12 and unpack('<III', descriptor) != expected
                                and descriptor[:4] == b'PK\x07\x08'):
                            descriptor = descriptor[4:] + source.read(4)
                        if len(descriptor) != 12 or unpack('<III', descriptor) != expected:
                            raise BadZipFile('inconsistent XLSM data descriptor')
                if entry.compress_type == ZIP_DEFLATED:
                    inflater = decompressobj(-MAX_WBITS)
                    raw = inflater.decompress(compressed, entry.file_size + 1)
                    if not inflater.eof or inflater.unused_data or inflater.unconsumed_tail:
                        raise BadZipFile('incomplete or oversized XLSM DEFLATE stream')
                else:
                    raw = compressed
                if len(raw) != entry.file_size or crc32(raw) != entry.CRC:
                    raise BadZipFile('XLSM entry length or CRC mismatch')
                return raw

            def xml(name, expected_tag):
                raw = read_entry(package.getinfo(name), xml_limit)
                text = raw.decode('utf-8-sig')
                if len(raw) > xml_limit or '<!' in text or '\0' in text:
                    raise BadZipFile('unsupported XLSM XML')
                root = ET.fromstring(text)
                if root.tag != expected_tag:
                    raise BadZipFile('unexpected XLSM XML root')
                return root

            def expects_relationship(name, kind, targets):
                namespace = '{http://schemas.openxmlformats.org/package/2006/relationships}'
                nodes = xml(name, f'{namespace}Relationships').findall(f'{namespace}Relationship')
                ids = [node.attrib['Id'] for node in nodes if 'Id' in node.attrib]
                if len(ids) != len(set(ids)):
                    raise ValueError('base: duplicate XLSM relationship Id')
                relations = [node for node in nodes if node.get('Type') == kind]
                return (len(relations) == 1 and bool(relations[0].get('Id'))
                        and relations[0].get('TargetMode', 'Internal') == 'Internal'
                        and relations[0].get('Target') in targets)

            workbook = 'xl/workbook.xml'
            vba = 'xl/vbaProject.bin'
            vba_entry = package.getinfo(vba)
            vba_limit = 16 * 1024 * 1024
            names = package.namelist()
            if len(names) != len(set(names)) or not vba_entry.file_size:
                raise BadZipFile('duplicate XLSM parts or empty VBA part')
            if max(vba_entry.file_size, vba_entry.compress_size) > vba_limit:
                raise ValueError('base: VBA ZIP entry exceeds the 16 MiB limit')
            namespace = '{http://schemas.openxmlformats.org/package/2006/content-types}'
            types = xml('[Content_Types].xml', f'{namespace}Types')
            overrides = types.findall(f'{namespace}Override')
            workbook_types = [node.get('ContentType') for node in overrides if node.get('PartName') == f'/{workbook}']
            vba_types = [node.get('ContentType') for node in overrides if node.get('PartName') == f'/{vba}']
            if not vba_types:
                vba_types = [node.get('ContentType') for node in types.findall(f'{namespace}Default')
                             if node.get('Extension', '').lower() == 'bin']
            if (workbook_types == ['application/vnd.ms-excel.sheet.macroEnabled.main+xml']
                    and vba_types == ['application/vnd.ms-office.vbaProject']
                    and expects_relationship('_rels/.rels', 'http://schemas.openxmlformats.org/officeDocument/2006/'
                                             'relationships/officeDocument', {workbook, f'/{workbook}'})
                    and expects_relationship('xl/_rels/workbook.xml.rels', 'http://schemas.microsoft.com/office/2006/'
                                             'relationships/vbaProject', {'vbaProject.bin', f'/{vba}'})):
                xml(workbook, '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}workbook')
                read_entry(vba_entry, vba_limit)
                return
    except (BadZipFile, KeyError, RuntimeError, UnicodeError, ET.ParseError, ZipDecompressionError):
        pass
    raise ValueError('base: expected a macro-enabled workbook package with a VBA project')


def designer_blob_offset(source, form_name):
    # Only accept the flat MSForms export envelope used by the shared comparison.
    lines = source.decode('latin-1').splitlines()
    header = rf'Begin \{{C62A69F0-16DC-11CE-9E98-00AA00574A4F\}} {form_name}'
    if (len(lines) < 4 or lines[0] != 'VERSION 5.00' or not re.fullmatch(header, lines[1].rstrip(' \t'), re.I)
            or 'End' not in lines[2:]):
        raise ValueError('form: unsupported MSForms export envelope')
    end = lines.index('End', 2)
    blob_references = []
    for line in lines[2:end]:
        if not line.strip():
            continue
        match = re.fullmatch(r'\s+([A-Za-z][A-Za-z0-9_]*)\s*=\s*(.*)', line)
        if not match:
            raise ValueError('form: unsupported designer property')
        if match[1].casefold() == 'oleobjectblob':
            blob_references.append(match[2])
        elif not re.fullmatch(r'"(?:[^"\x00-\x1f]|"")*"|-?\d+(?:\s+\'.*)?|&H[0-9A-Fa-f]+&?', match[2]):
            raise ValueError('form: unsupported designer property value')
    attributes = [line.strip() for line in lines[end + 1:] if line.strip()]
    names = [line for line in attributes if line.lower().startswith('attribute vb_name')]
    if names != [f'Attribute VB_Name = "{form_name}"'] or any(
        not re.fullmatch(r'Attribute VB_(?:Name = "[A-Za-z0-9_]+"|'
                         r'(?:GlobalNameSpace|Creatable|PredeclaredId|Exposed|TemplateDerived|Customizable) = (?:True|False))', line)
        and line != 'Option Explicit' for line in attributes
    ):
        raise ValueError('form: expected design-only export without code or demo handlers')

    if not blob_references:
        raise ValueError('companion: selected layout requires an OleObjectBlob reference')
    match = re.fullmatch(rf'"{form_name}\.frx":([0-9A-Fa-f]{{4,8}})', blob_references[0])
    if len(blob_references) != 1 or match is None:
        raise ValueError('companion: unexpected OleObjectBlob reference')
    return int(match[1], 16)


def check_target_artifacts(manifest):
    raw = manifest.read_bytes()
    request = json.loads(raw.decode('utf-8'), object_pairs_hook=reject_duplicate_keys)
    if not isinstance(request, dict) or set(request) != {'base', 'form', 'companion', 'variant', 'selection', 'bindings'}:
        raise ValueError('expected base, form, companion, explicit variant, selection and bindings')
    layout = next((item for item in LAYOUTS if item.key == request['variant']), None)
    if layout is None or not isinstance(request['selection'], str) or not request['selection'].strip():
        raise ValueError('explicit A/B/C variant and selection receipt required')
    bindings = request['bindings']
    events = {'UserForm_Initialize'} | {f'{control.name}_Click' for control in layout.controls
                                      if control.kind == 'CommandButton'}
    procedure = re.compile(r'[A-Za-z][A-Za-z0-9_]*\.[A-Za-z][A-Za-z0-9_]*')
    if (not isinstance(bindings, dict) or set(bindings) != events
            or not any(value is not None for value in bindings.values())
            or any(value is not None and (not isinstance(value, str) or not procedure.fullmatch(value))
                   for value in bindings.values())):
        raise ValueError('list every event, with at least one explicit Module.Procedure binding; null is a deviation')

    directory = manifest.parent
    base = pinned_path(directory, request['base'], 'base', re.compile(r'[^<>:"/\\|?*\x00-\x1f]+\.xlsm', re.I))
    metadata = base.lstat()
    if (not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1
            or getattr(metadata, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError('base: linked artifact is not supported')
    directory = base.resolve(strict=True).parent
    if any((directory / name).exists() for name in (f'~${base.name}', f'~${base.name[2:]}')):
        raise ValueError('base: Excel lock file present')
    with base.open('rb') as workbook:
        check_digest(file_digest(workbook, 'sha256').hexdigest(), request['base']['sha256'], 'base')
        check_xlsm_package(workbook)
    form = pinned_path(directory, request['form'], 'form', re.compile(rf'{layout.form_name}\.frm'))
    source = form.read_bytes()
    check_digest(sha256(source).hexdigest(), request['form']['sha256'], 'form')
    offset = designer_blob_offset(source, layout.form_name)
    companion = pinned_path(directory, request['companion'], 'companion', re.compile(rf'{layout.form_name}\.frx'))
    if request['companion']['version'] != request['form']['version']:
        raise ValueError('companion: version differs from form')
    with companion.open('rb') as designer:
        check_digest(file_digest(designer, 'sha256').hexdigest(), request['companion']['sha256'], 'companion')
        if offset >= designer.seek(0, 2):
            raise ValueError('companion: OleObjectBlob offset outside pinned file')

    return {
        'preflight': 'PASS', 'targetWrite': 'BLOCKED', 'planSha256': sha256(raw).hexdigest(),
        'base': request['base'], 'form': request['form'], 'companion': request['companion'],
        'variant': layout.key, 'bindings': bindings,
        'requiredBeforeWrite': ['verified human selection and deviation approvals', 'separate target write authorization',
                                 'qualified route for native target import and verified preservation of in-scope workbook content',
                                'verified existing binding targets and rechecked pins',
                                'verified approved sync and exclusive structural write lock'],
        'evidence': {
            'save': {'status': 'BLOCKED', 'reason': 'requires verified target authorization and route qualification'},
            'readback': {'status': 'BLOCKED', 'reason': 'no saved candidate from this check'},
            **{check: {'status': 'NOT_RUN', 'reason': 'not performed by the passive artifact checker'}
               for check in ('compile', 'scenarios', 'humanReview')},
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path, help='Private UTF-8 plan beside the pinned artifacts')
    args = parser.parse_args()
    try:
        report = check_target_artifacts(args.manifest)
    except (OSError, UnicodeError, json.JSONDecodeError):
        report = {'preflight': 'BLOCKED', 'targetWrite': 'BLOCKED', 'reason': 'unreadable plan or artifact'}
    except ValueError as exc:
        report = {'preflight': 'BLOCKED', 'targetWrite': 'BLOCKED', 'reason': str(exc)}
    print(json.dumps(report, indent=2))
    return int(report['preflight'] != 'PASS')


if __name__ == '__main__':
    raise SystemExit(main())
