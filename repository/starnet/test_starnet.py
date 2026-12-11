"""Synthetic packet/CLI checks: no installed state writes or model inference."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import interlinked_starnet as S
import load_components as L


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(S.encoded(value))


class PacketTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source, self.state, self.store = self.root / 'source', self.root / 'state', self.root / 'packets'
        self.source.mkdir()
        (self.source / 'module.py').write_bytes(b'\xef\xbb\xbf# source\r\nanswer = 42\r\n')
        (self.source / 'notes.md').write_text('Unicode: café 🙂\n', encoding='utf-8')
        self.master, self.ws = self.state / 'master', self.state / 'ai' / 'workspaces'
        write(self.master / 'OWNER.json', dict(format='interlinked-master-owner-v1', kind='application',
              path=str(self.master), user=os.environ.get('USERNAME') or os.environ.get('USER') or ''))
        write(self.ws / 'OWNER.json', dict(format='interlinked-ai-workspaces-v1', root=str(self.ws)))
        write(self.master / 'settings.json', dict(format='interlinked-configuration-v2', namespace='master', revision='abc',
              value=dict(settings=dict(projects=[dict(id='example', root=str(self.source), label='Example')]))))
        self.state_doc = dict(approvals={'example': {'root': str(self.source)}}, profiles={}, tasks={}, imported={})
        write(self.ws / 'workspaces.json', self.state_doc)
        self.id = 'a' * 32
        self.station = self.root / 'station'
        self.agent = dict(agentId='reviewer', provider='ollama', model='example:4b',
                          executionProfile='trusted-project', approvalMode='ask')
        write(self.station / 'agent.roster.json', dict(agents=[self.agent]))
        self.cli = self.root / 'fake-cli'
        self.cli.mkdir()
        self.instance = dict(ownerSha256='a' * 64, pid=123, processStartedAt=1000,
                             executable=str(self.cli / 'node.exe'), stationRoot=str(self.station), port=9911)
        instance_patch = patch.object(S, 'station_instance', return_value=self.instance)
        instance_patch.start()
        self.addCleanup(instance_patch.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def export(self):
        S.export_project(self.state, 'example', self.store, self.id, 'Review this module; do not apply changes.')
        return self.store / self.id

    def trust(self, root, granted=True):
        write(self.station / 'projects.json', dict(projects=[dict(root=str(root), grantedAt=1)]))
        write(self.station / 'permissions.allow.json', dict(allow=['path:' + str(root)] if granted else []))

    def review(self, packet):
        self.trust(packet / 'work')
        with patch.object(S, 'cli_hashes', return_value={'node': 'pin', 'code': {}}):
            review = S.preflight(packet, self.cli, self.station, 'reviewer')
        review.update(reviewed=True, existingGrantsReviewed=True,
                      stationPort=9911,
                      endpoint=dict(scheme='http', host='127.0.0.1', port=11434),
                      endpointEvidence='Synthetic test endpoint')
        path = self.root / 'review.json'
        write(path, review)
        return path

    def live(self):
        return dict(reachable=True, processExitCode=0, workspace=str(self.station), agents=[self.agent], baseUrl='http://127.0.0.1:9911')

    def test_export_preserves_original_bytes_and_excludes_private_material(self):
        (self.source / '.env').write_text('SECRET=private', encoding='utf-8')
        (self.source / 'passwords.txt').write_text('do not export', encoding='utf-8')
        (self.source / '.handoff').mkdir()
        (self.source / '.handoff' / 'private.md').write_text('private', encoding='utf-8')
        before = (self.ws / 'workspaces.json').read_bytes()
        packet = self.export()
        _, plan, _ = S.read_packet(packet, pristine=True)
        self.assertEqual(set(plan['sourceManifest']), {'module.py', 'notes.md'})
        self.assertEqual((packet / 'work' / 'module.py').read_bytes(), (self.source / 'module.py').read_bytes())
        self.assertEqual((self.ws / 'workspaces.json').read_bytes(), before)
        self.assertEqual(plan['excluded'], 3)

    def test_approval_and_owner_are_required(self):
        self.state_doc['approvals'] = {}
        write(self.ws / 'workspaces.json', self.state_doc)
        with self.assertRaisesRegex(ValueError, 'Approve'):
            self.export()
        self.state_doc['approvals'] = {'example': {'root': str(self.source)}}
        write(self.ws / 'workspaces.json', self.state_doc)
        write(self.master / 'OWNER.json', {})
        with self.assertRaisesRegex(ValueError, 'ownership'):
            self.export()

    def test_path_overlap_id_collision_and_unowned_store_refused(self):
        with self.assertRaisesRegex(ValueError, 'separate'):
            S.export_project(self.state, 'example', self.source / 'out', self.id, 'Task')
        packet = self.export()
        with self.assertRaisesRegex(ValueError, 'already exists'):
            self.export()
        with self.assertRaisesRegex(ValueError, 'operation ID'):
            S.export_project(self.state, 'example', self.store, '../escape', 'Task')
        other = self.root / 'unknown'
        other.mkdir()
        (other / 'existing.txt').write_text('preserve')
        with self.assertRaisesRegex(ValueError, 'empty or owned'):
            S.store_root(other)
        self.assertTrue((packet / 'export-receipt.json').exists())

    def test_baseline_and_work_changes_are_detected(self):
        packet = self.export()
        (packet / 'work' / 'module.py').write_text('different')
        with self.assertRaisesRegex(ValueError, 'Working copy changed'):
            S.read_packet(packet, pristine=True)
        (packet / 'baseline' / 'notes.md').write_text('tampered')
        with self.assertRaisesRegex(ValueError, 'Baseline changed'):
            S.read_packet(packet)

    def test_source_change_during_export_leaves_incomplete_packet(self):
        actual = S.W.scan
        calls = 0
        def mutate(root):
            nonlocal calls
            calls += 1
            if calls == 2:
                (root / 'new.md').write_text('concurrent edit')
            return actual(root)
        with patch.object(S.W, 'scan', side_effect=mutate):
            with self.assertRaisesRegex(ValueError, 'Source changed'):
                self.export()
        self.assertFalse((self.store / self.id / 'export-receipt.json').exists())
        with self.assertRaisesRegex(ValueError, 'already exists'):
            self.export()

    def test_hardlinked_packet_file_is_refused(self):
        packet = self.export()
        target = packet / 'work' / 'notes.md'
        target.unlink()
        try:
            os.link(self.source / 'notes.md', target)
        except PermissionError:
            self.skipTest('Windows sandbox denies creating hardlinks; rerun this fixture with normal permissions.')
        with self.assertRaises(ValueError):
            S.read_packet(packet, pristine=True)

    def test_trust_is_joined_with_standing_grant_not_project_metadata(self):
        packet = self.export()
        with patch.object(S, 'cli_hashes', return_value={}):
            self.trust(packet / 'work', granted=False)
            self.assertFalse(S.preflight(packet, self.cli, self.station, 'reviewer')['exactCopyTrusted'])
            self.trust(packet.parent)
            proposed = S.preflight(packet, self.cli, self.station, 'reviewer')
            self.assertFalse(proposed['exactCopyTrusted'])
            self.assertEqual(proposed['resolvedProjectRoot'], str(packet.parent))
            self.trust(packet / 'work')
            self.assertTrue(S.preflight(packet, self.cli, self.station, 'reviewer')['exactCopyTrusted'])

    def test_review_drift_or_full_consent_refused_before_dispatch(self):
        packet = self.export()
        review_path = self.review(packet)
        self.agent['approvalMode'] = 'full'
        write(self.station / 'agent.roster.json', dict(agents=[self.agent]))
        with patch.object(S, 'cli_hashes', return_value={'node': 'pin', 'code': {}}), patch.object(S, 'invoke') as invoke:
            with self.assertRaisesRegex(ValueError, 'Run review changed'):
                S.run(packet, self.cli, self.station, review_path)
            invoke.assert_not_called()
        self.assertFalse((packet / 'run-intent.json').exists())

    def test_model_completion_is_not_test_pass_and_never_replayed(self):
        packet = self.export()
        review_path = self.review(packet)
        value = dict(ok=True, proven=True, outcome='succeeded', reason='done', runId='run-123',
                     agentId='reviewer', provider='ollama', model='example:4b',
                     station=dict(workspace=str(self.station), baseUrl='http://127.0.0.1:9911'))
        result = dict(processExitCode=0, result=value, timedOut=False, outputTruncated=False,
                      stdout=S.encoded(value), stderr=b'')
        with patch.object(S, 'cli_hashes', return_value={'node': 'pin', 'code': {}}), \
             patch.object(S, 'status', return_value=self.live()), patch.object(S, 'invoke', return_value=result) as invoke:
            receipt = S.run(packet, self.cli, self.station, review_path)
            self.assertEqual(receipt['status'], 'MODEL_COMPLETED')
            self.assertIsNone(receipt['testsPassed'])
            self.assertFalse(receipt['sourceApplied'])
            self.assertIn('--cwd', invoke.call_args.args[1])
            self.assertEqual(invoke.call_args.args[1][:2], ['-p', '-'])
            with self.assertRaises(FileExistsError):
                S.run(packet, self.cli, self.station, review_path)
            self.assertEqual(invoke.call_count, 1)

    def test_missing_terminal_proof_is_uncertain(self):
        packet = self.export()
        review_path = self.review(packet)
        result = dict(processExitCode=0, result=dict(ok=True, proven=False, outcome='succeeded'),
                      timedOut=False, outputTruncated=False, stdout=b'{}', stderr=b'')
        with patch.object(S, 'cli_hashes', return_value={'node': 'pin', 'code': {}}), \
             patch.object(S, 'status', return_value=self.live()), patch.object(S, 'invoke', return_value=result):
            self.assertEqual(S.run(packet, self.cli, self.station, review_path)['status'], 'UNCERTAIN')

    def test_other_run_identity_is_uncertain_not_terminal_failure(self):
        packet = self.export()
        review_path = self.review(packet)
        value = dict(ok=True, proven=True, outcome='succeeded', runId='another-run', agentId='other-agent',
                     provider='ollama', model='example:4b',
                     station=dict(workspace=str(self.station), baseUrl='http://127.0.0.1:9911'))
        result = dict(processExitCode=0, result=value, timedOut=False, outputTruncated=False,
                      stdout=S.encoded(value), stderr=b'')
        with patch.object(S, 'cli_hashes', return_value={'node': 'pin', 'code': {}}), \
             patch.object(S, 'status', return_value=self.live()), patch.object(S, 'invoke', return_value=result):
            receipt = S.run(packet, self.cli, self.station, review_path)
        self.assertEqual(receipt['status'], 'UNCERTAIN')
        self.assertFalse(receipt['proven'])
        self.assertTrue(receipt['cliProven'])
        self.assertFalse(receipt['identityMatched'])

    def terminal(self, workspace):
        value = dict(ok=True, proven=True, outcome='succeeded', runId='terminal-run', agentId='reviewer',
                     provider='ollama', model='example:4b',
                     station=dict(workspace=workspace, baseUrl='http://127.0.0.1:9911'))
        return dict(processExitCode=0, result=value, timedOut=False, outputTruncated=False,
                    stdout=S.encoded(value), stderr=b'')

    def test_explicit_port_null_workspace_requires_same_observed_process(self):
        packet = self.export()
        review = self.review(packet)
        with patch.object(S, 'cli_hashes', return_value={'node': 'pin', 'code': {}}), \
             patch.object(S, 'status', return_value=self.live()), patch.object(S, 'invoke', return_value=self.terminal(None)) as invoke:
            receipt = S.run(packet, self.cli, self.station, review)
        self.assertEqual(receipt['status'], 'MODEL_COMPLETED')
        self.assertEqual(receipt['workspaceEvidence'], 'fresh_status_same_process')
        self.assertTrue(receipt['stationInstanceMatched'])
        self.assertEqual(json.loads((packet / 'run-intent.json').read_bytes())['proposal']['stationInstance'], self.instance)
        self.assertEqual(invoke.call_count, 1)

    def test_conflicting_or_missing_terminal_workspace_never_uses_fallback(self):
        for kind in ('conflict', 'missing'):
            with self.subTest(kind=kind):
                self.id = ('b' if kind == 'conflict' else 'c') * 32
                packet = self.export()
                review = self.review(packet)
                result = self.terminal('different-workspace')
                if kind == 'missing': del result['result']['station']['workspace']
                with patch.object(S, 'cli_hashes', return_value={'node': 'pin', 'code': {}}), \
                     patch.object(S, 'status', return_value=self.live()), patch.object(S, 'invoke', return_value=result):
                    receipt = S.run(packet, self.cli, self.station, review)
                self.assertEqual(receipt['status'], 'UNCERTAIN')
                self.assertFalse(receipt['identityMatched'])
                self.assertTrue(receipt['cliProven'])

    def test_station_swap_before_dispatch_or_after_terminal_cannot_be_accepted(self):
        for position in ('status', 'before', 'after', 'during_after_status'):
            with self.subTest(position=position):
                self.id = {'status':'b', 'before':'c', 'after':'d', 'during_after_status':'e'}[position] * 32
                packet = self.export()
                review = self.review(packet)
                a, b = self.instance, dict(self.instance, ownerSha256='b' * 64, processStartedAt=2000)
                sequence = {'status':[a,b], 'before':[a,a,b], 'after':[a,a,a,b,b], 'during_after_status':[a,a,a,a,b]}[position]
                with patch.object(S, 'cli_hashes', return_value={'node': 'pin', 'code': {}}), \
                     patch.object(S, 'station_instance', side_effect=sequence), patch.object(S, 'status', return_value=self.live()), \
                     patch.object(S, 'invoke', return_value=self.terminal(None)) as invoke:
                    if position == 'status':
                        with self.assertRaisesRegex(ValueError, 'Station process changed'):
                            S.run(packet, self.cli, self.station, review)
                        self.assertFalse((packet / 'run-intent.json').exists())
                    else:
                        receipt = S.run(packet, self.cli, self.station, review)
                        self.assertEqual(receipt['status'], 'UNCERTAIN')
                        self.assertFalse(receipt['proven'])
                self.assertEqual(invoke.call_count, 0 if position in ('status','before') else 1)

    def test_post_run_workspace_or_status_failure_retains_uncertain_terminal(self):
        for kind in ('workspace', 'agent', 'timeout'):
            with self.subTest(kind=kind):
                self.id = {'workspace':'b','agent':'c','timeout':'d'}[kind] * 32
                packet = self.export()
                review = self.review(packet)
                bad = self.live()
                if kind == 'workspace': bad['workspace'] = 'different-workspace'
                elif kind == 'agent': bad['agents'] = [dict(self.agent, model='other')]
                else: bad['timedOut'] = True
                with patch.object(S, 'cli_hashes', return_value={'node': 'pin', 'code': {}}), \
                     patch.object(S, 'status', side_effect=[self.live(), bad]), patch.object(S, 'invoke', return_value=self.terminal(None)):
                    receipt = S.run(packet, self.cli, self.station, review)
                self.assertEqual(receipt['status'], 'UNCERTAIN')
                self.assertTrue(receipt['cliProven'])
                self.assertEqual(receipt['runId'], 'terminal-run')
                self.assertIsNotNone(receipt['identityObservationError'])

    def test_catalog_requires_complete_hash_bound_observation(self):
        source = self.root / ('b' * 32)
        source.mkdir()
        data = dict(format='interlinked-starnet-catalog-data-v1', catalogId='msi-project-library-v1',
                    sourceUNC=r'\\MSI\ProjectLibrary', observedAt='2026-11-20T00:00:00Z',
                    totalProjects=1, projects=[dict(id='demo', name='Demo')])
        raw = S.encoded(data)
        (source / 'catalog.json').write_bytes(raw)
        receipt = dict(format='interlinked-starnet-catalog-receipt-v1', operationId=source.name,
                       completed=False, status='STARTED', exitCode=None, catalogSha256=S.sha(raw),
                       catalogBytes=len(raw), count=1, observedAt=data['observedAt'])
        write(source / 'receipt.json', receipt)
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            S.export_catalog_packet(source, self.store, self.id)
        receipt.update(completed=True, status='COMPLETED', exitCode=0)
        write(source / 'receipt.json', receipt)
        S.export_catalog_packet(source, self.store, self.id)
        _, plan, _ = S.read_packet(self.store / self.id, pristine=True)
        self.assertEqual(plan['recipe'], 'INTERLINKED — Read library catalog')
        (source / 'catalog.json').write_bytes(raw + b' ')
        with self.assertRaisesRegex(ValueError, 'hash/size'):
            S.export_catalog_packet(source, self.store, 'c' * 32)


class StationIdentityTests(unittest.TestCase):
    @unittest.skipUnless(os.name == 'nt', 'Exact Windows process metadata required')
    def test_official_metadata_is_bound_to_owner_listener_and_process_lifetime(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cli, station = root / 'cli', root / 'station'
            (cli / 'bin').mkdir(parents=True)
            node = cli / 'node.exe'
            node.write_bytes(b'fixture-node')
            (cli / 'bin/starnet.js').write_text('// fixture')
            owner_path = station / '.starnet-workspace-owner.json'
            write(owner_path, dict(version=1, pid=123, nonce='fixture-owner', startedAt=2000))
            owner_raw = owner_path.read_bytes()
            observed = dict(ownerSha256=S.sha(owner_raw), ownerPid=123, ownerAlive=True, port=9911, listenerSource='os',
                            verdict='same-process', process=dict(ok=True, startedAt=1000, executable=str(node)))
            def result(value): return SimpleNamespace(returncode=0, stdout=S.encoded(value), stderr=b'')
            with patch.object(S.subprocess, 'run', return_value=result(observed)) as run:
                value = S.station_instance(cli, station, 9911)
                self.assertEqual(value['ownerSha256'], S.sha(owner_raw))
                self.assertEqual(value['processStartedAt'], 1000)
                self.assertEqual(run.call_args.kwargs['timeout'], 30)
                self.assertFalse(run.call_args.kwargs['shell'])
                self.assertIn('discoverDesktop', run.call_args.args[0][2])
                self.assertNotIn('resolveStation', run.call_args.args[0][2])
            for kind in ('port', 'pid', 'reused', 'cim', 'image', 'time', 'owner', 'startup_log'):
                with self.subTest(kind=kind):
                    bad = json.loads(json.dumps(observed))
                    if kind == 'port': bad['port'] = 9912
                    elif kind == 'pid': bad['ownerPid'] = 124
                    elif kind == 'reused': bad['verdict'] = 'reused'
                    elif kind == 'cim': bad['process'].update(source='cim', toleranceMs=7200000)
                    elif kind == 'image': bad['process']['executable'] = str(root / 'other.exe')
                    elif kind == 'time': bad['process']['startedAt'] = None
                    elif kind == 'startup_log': bad['listenerSource'] = 'startup.log'
                    else: bad['ownerSha256'] = 'b' * 64
                    with patch.object(S.subprocess, 'run', return_value=result(bad)), self.assertRaises(ValueError):
                        S.station_instance(cli, station, 9911)
            def changed(*args, **kwargs):
                write(owner_path, dict(version=1, pid=123, nonce='new-owner'))
                return result(observed)
            with patch.object(S.subprocess, 'run', side_effect=changed), self.assertRaisesRegex(ValueError, 'ownership changed'):
                S.station_instance(cli, station, 9911)


class FakeCliTests(unittest.TestCase):
    def fake(self, source, *, prompt='', timeout=3):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / 'fake.py'
            script.write_text(source, encoding='utf-8')
            with patch.object(S, 'cli_paths', return_value=(Path(sys.executable), script)):
                return S.invoke(Path(tmp), ['-p', '-'], prompt=prompt, timeout=timeout)

    def test_direct_cli_stdin_no_spawn_and_json(self):
        result = self.fake('import json,sys\nprint(json.dumps({"args":sys.argv[1:],"prompt":sys.stdin.buffer.read().decode("utf-8")}))',
                           prompt='Unicode café 🙂')
        self.assertEqual(result['result']['prompt'], 'Unicode café 🙂')
        self.assertIn('--no-spawn', result['result']['args'])
        self.assertNotIn('--yes', result['result']['args'])
        self.assertEqual(result['processExitCode'], 0)

    def test_child_that_never_reads_stdin_is_bounded(self):
        started = time.monotonic()
        result = self.fake('import time\ntime.sleep(30)', prompt='x' * (512 * 1024), timeout=1)
        self.assertTrue(result['timedOut'])
        self.assertLess(time.monotonic() - started, 8)

    def test_output_overflow_is_not_accepted_json(self):
        result = self.fake('import sys\nsys.stdout.write("x" * (2 * 1024 * 1024))\nsys.stdout.flush()')
        self.assertTrue(result['outputTruncated'])
        self.assertLessEqual(len(result['stdout']), S.LIMIT)
        self.assertIsNone(result['result'])


class ComponentLoaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.app, self.package = self.root / 'INTERLINKED-App', self.root / 'INTERLINKED-StarNet'
        audit = b'{"synthetic":true}'
        (self.root / 'MAGIX-Media-Audit.json').write_bytes(audit)
        hashes = {}
        for name in L.MEMBERS:
            p = self.app / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b'# synthetic member\n')
            hashes[name] = S.sha(p.read_bytes())
        write(self.app / 'GUI-CHECKSUMS.json', dict(format='interlinked-gui-checksums-v11', files=hashes, auditSha256=S.sha(audit)))
        hashes = {}
        self.package.mkdir()
        for name in L.CONNECTOR_MEMBERS:
            (self.package / name).write_bytes(b'# synthetic connector\n')
            hashes[name] = S.sha((self.package / name).read_bytes())
        write(self.package / 'STARNET-CHECKSUMS.json', dict(format='interlinked-starnet-checksums-v1', files=hashes))

    def tearDown(self):
        self.tmp.cleanup()

    def test_installed_loader_checks_all_members_and_audit(self):
        self.assertEqual(L.component_root(self.package), self.app)
        (self.app / 'web/style.css').write_text('tampered unrelated GUI member')
        with self.assertRaisesRegex(ValueError, 'GUI seal mismatch'):
            L.component_root(self.package)

    def test_audit_and_connector_drift_refused(self):
        (self.root / 'MAGIX-Media-Audit.json').write_bytes(b'tampered audit')
        with self.assertRaisesRegex(ValueError, 'audit differs'):
            L.component_root(self.package)
        (self.package / 'README.md').write_bytes(b'tampered connector')
        with self.assertRaisesRegex(ValueError, 'Connector seal mismatch'):
            L.component_root(self.package)

    def upgrade_v12(self):
        manifest = S.load(self.app / 'GUI-CHECKSUMS.json')
        manifest['format'] = 'interlinked-gui-checksums-v12'
        for name in L.MEMBERS_V12 - L.MEMBERS:
            path = self.app / name
            path.write_bytes(b'# synthetic native launcher member\n')
            manifest['files'][name] = S.sha(path.read_bytes())
        write(self.app / 'GUI-CHECKSUMS.json', manifest)
        return manifest

    def test_installed_v12_loader_checks_all_thirty_members(self):
        manifest = self.upgrade_v12()
        self.assertEqual(len(manifest['files']), 30)
        self.assertEqual(L.component_root(self.package), self.app)
        (self.app / 'native_launcher_worker.py').write_bytes(b'tampered helper')
        with self.assertRaisesRegex(ValueError, 'GUI seal mismatch'):
            L.component_root(self.package)

    def test_v12_cannot_omit_either_native_helper(self):
        for name in sorted(L.MEMBERS_V12 - L.MEMBERS):
            with self.subTest(name=name):
                manifest = self.upgrade_v12()
                del manifest['files'][name]
                write(self.app / 'GUI-CHECKSUMS.json', manifest)
                with self.assertRaisesRegex(ValueError, '30 exact'):
                    L.verify_app(self.app)

    def test_v12_cannot_add_unreviewed_member(self):
        manifest = self.upgrade_v12()
        manifest['files']['unreviewed.py'] = '0' * 64
        write(self.app / 'GUI-CHECKSUMS.json', manifest)
        with self.assertRaisesRegex(ValueError, '30 exact'):
            L.verify_app(self.app)

    def test_v11_cannot_grow_with_v12_member(self):
        manifest = S.load(self.app / 'GUI-CHECKSUMS.json')
        manifest['files']['native_launcher_worker.py'] = '0' * 64
        write(self.app / 'GUI-CHECKSUMS.json', manifest)
        with self.assertRaisesRegex(ValueError, '28 exact'):
            L.verify_app(self.app)

    def test_unknown_gui_schema_refused(self):
        manifest = self.upgrade_v12()
        manifest['format'] = 'interlinked-gui-checksums-v13'
        write(self.app / 'GUI-CHECKSUMS.json', manifest)
        with self.assertRaisesRegex(ValueError, 'v11 or v12 seal required'):
            L.verify_app(self.app)

    def test_extra_or_traversing_seal_member_refused(self):
        manifest = S.load(self.app / 'GUI-CHECKSUMS.json')
        manifest['files']['../escape.py'] = '0' * 64
        write(self.app / 'GUI-CHECKSUMS.json', manifest)
        with self.assertRaisesRegex(ValueError, '28 exact'):
            L.verify_app(self.app)


if __name__ == '__main__':
    unittest.main()
