"""Export one verified library observation for StarNet without model shell access.

The host runs the existing, exact-hash catalog helper. StarNet receives data,
never a general command tool. No project fetch, save, release or AI call occurs.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import time

_spec = importlib.util.spec_from_file_location('starnet_components', Path(__file__).with_name('load_components.py'))
_components = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_components)
_paths = _components.load('interlinked_configuration')

HELPER_SHA256 = 'b2424638c2a48e2d1c0e182f8f59ed8116e21c55e46b16e933147dd97dea4f30'
PYTHON_SHA256 = '5640e9be2fd33d05a1a9ae1228e2354609a69ab831605995ec4e2bd6da8fff5e'
CLIENT_SEAL_SHA256 = '362517385124df2ad6d55363fc0b39d072b4378c11e3f468b1bfebf8bc21f3fc'
LIBRARY = r'\\MSI\ProjectLibrary'
CATALOG_ID = 'msi-project-library-v1'
MAX_REPORT = 64 * 1024
MAX_CATALOG = 16 * 1024 * 1024
CLIENT_ROOT = Path(r'C:\Users\Jude\Documents\MSI-Project-Library\Project-Library-Client')
CANONICAL_PYTHON = CLIENT_ROOT / 'Runtime/python.exe'
CANONICAL_HELPER = Path(r'C:\Users\Jude\AppData\Local\STARNET-INTERLINKED\Tools\Verify-Interlinked-Catalog.py')
CANONICAL_EVIDENCE = CANONICAL_HELPER.parent.parent / 'CatalogChecks'


def need(value, message):
    if not value:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def object_pairs(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, 'Duplicate JSON key.')
        result[key] = value
    return result


def parse(raw):
    return json.loads(raw.decode('utf-8-sig'), object_pairs_hook=object_pairs)


def read(path, maximum=MAX_REPORT):
    path = _paths.ordinary(Path(path))
    need(path.is_file() and path.stat().st_size <= maximum, 'Expected a bounded ordinary file.')
    raw = path.read_bytes()
    need(len(raw) <= maximum, 'File grew beyond its bound.')
    return raw


def write_new(path, raw):
    path = _paths.ordinary(Path(path), missing=True)
    with path.open('xb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    need(read(path, max(len(raw), 1)) == raw, 'Output readback differs.')


def verify_config(config):
    need(set(config) == {'format', 'helper', 'python', 'evidenceRoot', 'packetRoot'}, 'Unexpected catalog configuration fields.')
    need(config['format'] == 'interlinked-starnet-catalog-config-v1', 'Unknown catalog configuration.')
    need(Path(config['python']) == CANONICAL_PYTHON and Path(config['helper']) == CANONICAL_HELPER
         and Path(config['evidenceRoot']) == CANONICAL_EVIDENCE, 'Use the canonical reviewed installation paths.')
    # These are exact reviewed programs, not user-defined executable authority.
    need(sha(read(config['helper'], 1024 * 1024)) == HELPER_SHA256, 'Catalog helper differs from the reviewed bytes.')
    need(sha(read(config['python'], 256 * 1024 * 1024)) == PYTHON_SHA256, 'Catalog Python differs from the reviewed runtime.')
    # Verify the runtime dependencies BEFORE launching Python, not just in its helper.
    seal_bytes = read(CLIENT_ROOT / 'HELPER-CHECKSUMS.json', 1024 * 1024)
    need(sha(seal_bytes) == CLIENT_SEAL_SHA256, 'Original client seal changed.')
    seal = parse(seal_bytes)
    need(seal.get('format') == 'project-library-client-checksums-v1' and len(seal.get('files', [])) == 52,
         'Expected the original 52-file client seal.')
    seen = set()
    for row in seal['files']:
        relative = row['path']
        need(isinstance(relative, str) and relative and '\\' not in relative and ':' not in relative
             and all(p not in ('', '.', '..') for p in relative.split('/')), 'Unsafe sealed path.')
        need(relative.casefold() not in seen, 'Duplicate sealed path.')
        seen.add(relative.casefold())
        data = read(CLIENT_ROOT.joinpath(*relative.split('/')), 256 * 1024 * 1024)
        need(len(data) == row['bytes'] and sha(data) == row['sha256'], 'Sealed dependency changed: ' + relative)
    need({'runtime/python.exe', 'project_library.py'}.issubset(seen), 'Required client files are not sealed.')
    evidence = _paths.ordinary(Path(config['evidenceRoot']))
    need(evidence.is_dir(), 'Existing catalog evidence root required.')
    need(_paths.ordinary(Path(config['packetRoot'])).is_dir(), 'Existing packet store required.')
    return evidence


def validate_observation(report, raw_catalog, report_path, evidence_root, started_at):
    """Validate independently before making a small model-readable data packet."""
    need(isinstance(report, dict) and report.get('Format') == 'interlinked-native-catalog-observation-v1', 'Unexpected helper report.')
    need(report.get('Status') == 'OK' and report.get('CatalogCommandExitCode') == 0,
         'Catalog observation did not succeed: ' + str(report.get('Failure'))[:400])
    need(report.get('Computer') == 'THIS-MACHINE' and report.get('WindowsUser') == 'Jude'
         and report.get('Elevated') is False, 'Unexpected catalog operator.')
    need(report.get('SourceUNC') == LIBRARY and report.get('CatalogId') == CATALOG_ID, 'Unexpected library identity.')
    need(report.get('Failure') is None and report.get('CaptureFailure') is None
         and report.get('TimedOut') is False and report.get('OutputLimitExceeded') is False
         and report.get('ChildStillRunning') is False, 'Incomplete catalog evidence.')
    preflight = report.get('Preflight') or {}
    need(preflight.get('VerifiedFileCount') == 52 and preflight.get('ClientSealSha256') == CLIENT_SEAL_SHA256,
         'Original client seal verification is missing.')
    report_path, evidence_root = Path(report_path), Path(evidence_root)
    need(report_path.parent.parent == evidence_root and report_path.name == 'report.json', 'Unexpected report location.')
    need(Path(report.get('EvidenceDirectory', '')) == report_path.parent
         and Path(report.get('ReportPath', '')) == report_path
         and Path(report.get('RawCatalogPath', '')) == report_path.with_name('raw-catalog.json'), 'Report paths disagree.')
    stamps = [dt.datetime.fromisoformat(report[key].replace('Z', '+00:00')) for key in
              ('CommandStartedUtc', 'CommandExitedObservedUtc', 'ReportGeneratedUtc')]
    need(all(s.tzinfo is not None for s in stamps), 'Catalog timestamps need time zones.')
    need(started_at <= stamps[0] <= stamps[1] <= stamps[2] <= dt.datetime.now(dt.timezone.utc), 'Catalog receipt is stale or unordered.')
    need(len(raw_catalog) <= MAX_CATALOG and sha(raw_catalog) == report.get('RawCatalogSha256'), 'Catalog bytes do not match the report.')
    catalog = parse(raw_catalog)
    need(isinstance(catalog, dict) and catalog.get('catalogId') == CATALOG_ID, 'Invalid raw catalog identity.')
    projects = catalog.get('projects')
    need(isinstance(projects, list) and len(projects) <= 2000, 'Invalid catalog project array.')
    rows, seen = [], set()
    for project in projects:
        need(isinstance(project, dict), 'Invalid catalog project.')
        identity, name = project.get('id'), project.get('name')
        need(isinstance(identity, str) and identity and isinstance(name, str)
             and len(identity) <= 500 and len(name) <= 2000, 'Invalid catalog project identity/name.')
        need(identity.casefold() not in seen, 'Duplicate project identity.')
        seen.add(identity.casefold())
        rows.append(dict(id=identity, name=name))
    need(type(report.get('TotalProjects')) is int and report['TotalProjects'] == len(rows), 'Count differs from the captured catalog.')
    need(report.get('SampleProjects') == rows[:5], 'Sample differs from the captured catalog.')
    return dict(format='interlinked-starnet-catalog-data-v1', catalogId=CATALOG_ID,
                sourceUNC=LIBRARY, observedAt=report['CommandExitedObservedUtc'],
                totalProjects=len(rows), projects=rows, rawCatalogSha256=sha(raw_catalog),
                scope='Published catalog IDs and names only; no live session, media integrity or project approval claim.')


def export_catalog(config, output, operation_id, *, wait_seconds=90):
    need(re.fullmatch('[0-9a-f]{32}', operation_id or ''), 'Use one random 32-character hexadecimal operation ID.')
    evidence_root = verify_config(config)
    output = _paths.ordinary(Path(output), missing=True)
    need(output.parent == Path(config['packetRoot']) and output.name == operation_id,
         'The output must be packetRoot/operationId; reuse the same store and ID for an uncertain request.')
    need(output.is_absolute() and output.parent.is_dir() and not output.exists(), 'Choose a new output directory under an existing parent.')
    output.mkdir()
    started = dt.datetime.now(dt.timezone.utc)
    receipt = dict(format='interlinked-starnet-catalog-receipt-v1', operationId=operation_id,
                   status='STARTED', startedAt=started.isoformat(), completed=False, exitCode=None,
                   helperSha256=HELPER_SHA256, pythonSha256=PYTHON_SHA256,
                   exporterSha256=sha(read(Path(__file__).absolute(), 1024 * 1024)),
                   loaderSha256=sha(read(Path(__file__).with_name('load_components.py').absolute(), 1024 * 1024)),
                   clientSealSha256=CLIENT_SEAL_SHA256, configSha256=sha(encoded(config)))
    write_new(output / 'STARTED.json', encoded(receipt))
    child = None
    confirmed_exit = False
    try:
        argv = [config['python'], '-I', '-B', '-X', 'utf8', config['helper']]
        with (output / 'helper.stdout.json').open('xb') as stdout, (output / 'helper.stderr.txt').open('xb') as stderr:
            child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                                     shell=False, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            receipt['processId'] = child.pid
            write_new(output / 'PROCESS.json', encoded(dict(operationId=operation_id, processId=child.pid,
                      startedAt=receipt['startedAt'], argv=argv, status='EXIT_UNCONFIRMED')))
            until = time.monotonic() + wait_seconds
            while child.poll() is None and time.monotonic() < until:
                time.sleep(.1)
            receipt['exitCode'] = child.poll()
            confirmed_exit = receipt['exitCode'] is not None
            if receipt['exitCode'] is None:
                receipt['status'] = 'RECOVERY_REQUIRED'
                raise RuntimeError('Helper exit is unconfirmed; retain the process ID and do not retry automatically.')
        need(receipt['exitCode'] == 0, 'Catalog helper failed; inspect retained stdout and stderr.')
        report = parse(read(output / 'helper.stdout.json'))
        report_path = Path(report.get('ReportPath', ''))
        need(report_path.is_absolute() and report_path.parent.parent == evidence_root
             and report_path.name == 'report.json', 'Unexpected report path.')
        report_bytes = read(report_path)
        need(parse(report_bytes) == report, 'Saved helper report differs from stdout.')
        raw_catalog = read(report_path.with_name('raw-catalog.json'), MAX_CATALOG)
        data = encoded(validate_observation(report, raw_catalog, report_path, evidence_root, started))
        verify_config(config)
        write_new(output / 'catalog.json', data)
        receipt.update(status='COMPLETED', completed=True, count=report['TotalProjects'],
                       catalogSha256=sha(data), catalogBytes=len(data), reportSha256=sha(report_bytes),
                       sourceReport=str(report_path), sourceRawCatalogSha256=sha(raw_catalog),
                       observedAt=report['CommandExitedObservedUtc'])
    except BaseException as exc:
        receipt.setdefault('error', str(exc)[:1000])
        if child is not None and not confirmed_exit:
            receipt['status'] = 'RECOVERY_REQUIRED'
        elif receipt['status'] != 'RECOVERY_REQUIRED':
            receipt['status'] = 'FAILED'
    receipt['generatedAt'] = utc()
    write_new(output / 'receipt.json', encoded(receipt))
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--config-sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--operation-id', required=True)
    args = parser.parse_args()
    raw = read(args.config)
    need(sha(raw) == args.config_sha256, 'Reviewed configuration changed.')
    receipt = export_catalog(parse(raw), args.output, args.operation_id)
    print(json.dumps(receipt, ensure_ascii=False))
    return 0 if receipt['completed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
