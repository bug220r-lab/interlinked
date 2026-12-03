from __future__ import annotations

import copy
import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import catalog_packet as c


class CatalogPacketTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.addCleanup(self.folder.cleanup)
        self.evidence = self.root / 'evidence'
        self.evidence.mkdir()
        self.observation = self.evidence / 'fresh-observation'
        self.observation.mkdir()
        self.report_path = self.observation / 'report.json'
        self.raw = c.encoded(dict(catalogId=c.CATALOG_ID, projects=[
            dict(id='a', name='Alpha', privatePayload='not copied'), dict(id='b', name='Beta')]))
        self.started = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=2)
        stamp = (self.started + dt.timedelta(seconds=1)).isoformat()
        self.report = dict(Format='interlinked-native-catalog-observation-v1', Status='OK',
            CatalogCommandExitCode=0, Computer='THIS-MACHINE', WindowsUser='Jude', Elevated=False,
            SourceUNC=c.LIBRARY, CatalogId=c.CATALOG_ID, Failure=None, CaptureFailure=None,
            TimedOut=False, OutputLimitExceeded=False, ChildStillRunning=False,
            Preflight=dict(VerifiedFileCount=52, ClientSealSha256=c.CLIENT_SEAL_SHA256),
            EvidenceDirectory=str(self.observation), ReportPath=str(self.report_path),
            RawCatalogPath=str(self.observation / 'raw-catalog.json'), CommandStartedUtc=stamp,
            CommandExitedObservedUtc=stamp, ReportGeneratedUtc=stamp, RawCatalogSha256=c.sha(self.raw),
            TotalProjects=2, SampleProjects=[dict(id='a', name='Alpha'), dict(id='b', name='Beta')])

    def validate(self, report=None, raw=None, started=None):
        return c.validate_observation(report or self.report, raw or self.raw,
                                      self.report_path, self.evidence, started or self.started)

    def test_packet_counts_actual_rows_and_drops_private_payload(self):
        packet = self.validate()
        self.assertEqual(packet['totalProjects'], 2)
        self.assertEqual(packet['projects'], self.report['SampleProjects'])
        self.assertNotIn('privatePayload', c.encoded(packet).decode())

    def test_integrity_identity_and_incomplete_evidence_refused(self):
        for key, value in [('TotalProjects', 3), ('CatalogCommandExitCode', 1),
                           ('ChildStillRunning', True), ('TimedOut', True), ('Elevated', True),
                           ('RawCatalogSha256', '0'*64), ('Computer', 'OTHER'),
                           ('SourceUNC', r'\\192.0.2.1\ProjectLibrary'), ('Status', 'INCOMPLETE')]:
            with self.subTest(field=key):
                report = copy.deepcopy(self.report)
                report[key] = value
                with self.assertRaises(ValueError): self.validate(report)

    def test_stale_future_and_out_of_order_receipts_refused(self):
        with self.assertRaises(ValueError):
            self.validate(started=dt.datetime.now(dt.timezone.utc))
        for key in ('CommandStartedUtc', 'CommandExitedObservedUtc', 'ReportGeneratedUtc'):
            report = copy.deepcopy(self.report)
            report[key] = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1)).isoformat()
            with self.subTest(key=key), self.assertRaises(ValueError): self.validate(report)

    def test_duplicate_ids_and_json_keys_refused(self):
        raw = c.encoded(dict(catalogId=c.CATALOG_ID, projects=[dict(id='a', name='One'), dict(id='A', name='Two')]))
        report = dict(self.report, RawCatalogSha256=c.sha(raw))
        with self.assertRaisesRegex(ValueError, 'Duplicate project'): self.validate(report, raw)
        with self.assertRaisesRegex(ValueError, 'Duplicate JSON'): c.parse(b'{"count":1,"count":2}')

    def test_report_cannot_redirect_to_another_directory(self):
        report = dict(self.report, RawCatalogPath=str(self.root / 'raw-catalog.json'))
        with self.assertRaisesRegex(ValueError, 'paths disagree'): self.validate(report)
        with self.assertRaisesRegex(ValueError, 'location'):
            c.validate_observation(self.report, self.raw, self.report_path, self.root, self.started)

    def test_helper_must_match_reviewed_hash_before_any_process(self):
        helper, runtime = self.root / 'helper.py', self.root / 'python.exe'
        helper.write_text('unreviewed')
        runtime.write_bytes(b'not python')
        config = dict(format='interlinked-starnet-catalog-config-v1', helper=str(helper),
                      python=str(runtime), evidenceRoot=str(self.evidence), packetRoot=str(self.root))
        with mock.patch.object(c.subprocess, 'Popen') as launch:
            with self.assertRaisesRegex(ValueError, 'canonical reviewed'):
                c.export_catalog(config, self.root/'packet', 'a'*32)
        launch.assert_not_called()
        self.assertFalse((self.root/'packet').exists())

    def test_unconfirmed_exit_is_retained_without_kill_or_retry(self):
        config = dict(helper='fixed-helper', python='fixed-python', packetRoot=str(self.root))
        process = mock.Mock(pid=123)
        process.poll.return_value = None
        output = self.root/('b'*32)
        with mock.patch.object(c, 'verify_config', return_value=self.evidence), \
             mock.patch.object(c.subprocess, 'Popen', return_value=process) as launch:
            receipt = c.export_catalog(config, output, 'b'*32, wait_seconds=0)
            with self.assertRaises(ValueError): c.export_catalog(config, output, 'b'*32, wait_seconds=0)
        self.assertEqual(receipt['status'], 'RECOVERY_REQUIRED')
        self.assertFalse(receipt['completed'])
        self.assertIsNone(receipt['exitCode'])
        self.assertEqual(launch.call_count, 1)
        process.kill.assert_not_called()
        self.assertTrue((output/'STARTED.json').is_file())
        self.assertEqual(json.loads((output/'PROCESS.json').read_text())['processId'], 123)
        self.assertEqual(json.loads((output/'receipt.json').read_text())['processId'], 123)
        self.assertFalse((output/'catalog.json').exists())

    def test_same_operation_cannot_be_relocated_and_reexecuted(self):
        with mock.patch.object(c, 'verify_config', return_value=self.evidence), \
             mock.patch.object(c.subprocess, 'Popen') as launch:
            with self.assertRaisesRegex(ValueError, 'packetRoot/operationId'):
                c.export_catalog(dict(packetRoot=str(self.root)), self.root/'another-name', 'c'*32)
        launch.assert_not_called()

    def test_interrupt_retains_process_identity_and_uncertainty(self):
        process = mock.Mock(pid=456)
        process.poll.side_effect = KeyboardInterrupt()
        output = self.root/('d'*32)
        config = dict(helper='fixed-helper', python='fixed-python', packetRoot=str(self.root))
        with mock.patch.object(c, 'verify_config', return_value=self.evidence), \
             mock.patch.object(c.subprocess, 'Popen', return_value=process):
            receipt = c.export_catalog(config, output, 'd'*32)
        self.assertEqual(receipt['status'], 'RECOVERY_REQUIRED')
        self.assertEqual(json.loads((output/'PROCESS.json').read_text())['processId'], 456)
        self.assertFalse(receipt['completed'])


if __name__ == '__main__':
    unittest.main()
