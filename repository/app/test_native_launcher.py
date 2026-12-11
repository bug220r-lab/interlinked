"""Independent native-session lifecycle fixtures; no models, network or live hosts.

Processes, resource observations and credential protection are injected. Source
identity pins use only this temporary fixture and the current test interpreter.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import interlinked_gui as g
import interlinked_native_launcher as native

SECRET = 'SYNTHETIC_CREDENTIAL_CANARY_01'


def until(predicate, limit=5):
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(.01)
    raise AssertionError('Synthetic session did not reach the expected stage.')


def fixture_protector(raw, decrypt=False):
    # Deterministic injection only. This is deliberately not encryption or DPAPI.
    prefix = b'fixture:'
    if decrypt:
        if not raw.startswith(prefix):
            raise ValueError('Invalid fixture envelope')
        raw = raw[len(prefix):]
    value = bytes(x ^ 0xa7 for x in raw)
    return value if decrypt else prefix + value


class FakeHandle:
    def __init__(self, role, pid, directory, session_id, code=None, write_exit=True):
        self.role, self.pid = role, pid
        self.directory, self.session_id = directory, session_id
        self.directory.mkdir()
        self.stop_count, self.write_exit = 0, write_exit
        self.code = code

    @property
    def code(self):
        return self._code

    @code.setter
    def code(self, value):
        self._code = value
        if value is not None and self.write_exit:
            g.write_json(self.directory / 'status.json', dict(
                sessionId=self.session_id, role=self.role, pid=self.pid,
                state='exited', exitCode=value))

    def poll(self):
        return self.code

    def stop(self):
        self.stop_count += 1
        self.code = 130

    def confirmed_exit(self):
        # Exercise the real receipt check while keeping the process fully inert.
        return native.OwnedWorker(self, self.directory, self.session_id, self.role,
                                  'fixture-only-stop-token').confirmed_exit()


class FakeRunner:
    def __init__(self):
        self.calls, self.handles = [], {}
        self.external = False
        self.hold_client = False
        self.hold_verify = False
        self.verify_code = 0
        self.protocol_code = 0
        self.ready_changes = {}
        self.retained_protocol = None
        self.protocol_changes = {}
        self.missing_exit_roles = set()
        self.preserve_registry = False
        self.instance = 'fixture-instance'
        self.native_pid = 70001

    def free(self, endpoint):
        server = self.handles.get('server')
        return not self.external and not (server and server.poll() is None)

    def exists(self, pid):
        if pid == self.native_pid:
            return bool(self.handles.get('server') and self.handles['server'].poll() is None)
        return any(h.pid == pid and h.poll() is None for h in self.handles.values())

    def protocol(self, profile, active):
        value = dict(status='passed', instance_id=self.instance,
                     server_pid=self.native_pid,
                     candidate_receipt_sha256=profile['candidateReceiptSha256'],
                     synthetic_only=True, real_tool_executed=False)
        value.update(self.protocol_changes)
        target = Path(active['runtime_receipt']).parent / 'protocol-check.json'
        g.write_json(target, value)

    def start(self, profile, workspace, role, directory, session_id, secret=None):
        self.calls.append(dict(role=role, workspace=copy.deepcopy(workspace), secret=secret))
        code = (None if self.hold_verify else self.verify_code) if role == 'verify' else (
            self.protocol_code if role == 'protocol' else (None if self.hold_client else 0) if role == 'client' else None)
        handle = FakeHandle(role, 71000 + len(self.calls), directory, session_id,
                            code, role not in self.missing_exit_roles)
        self.handles[role] = handle
        if role == 'server':
            if self.preserve_registry:
                return handle
            self.instance = 'fixture-instance-' + session_id
            registry = Path(profile['registryPath'])
            instance = registry.parent / 'sessions' / self.instance
            instance.mkdir(parents=True, exist_ok=True)
            receipt = instance / 'runtime.json'
            g.write_json(receipt, {'fixture': True})
            active = dict(status='ready', launcher_pid=handle.pid,
                          package_id=profile['packageId'],
                          candidate_build_receipt_sha256=profile['candidateReceiptSha256'],
                          endpoint=profile['endpoint'], vision_smoke_passed=True,
                          server_pid=self.native_pid, instance_id=self.instance,
                          runtime_receipt=str(receipt))
            active.update(self.ready_changes)
            g.write_json(registry, active)
            if self.retained_protocol is not None:
                self.protocol(profile, active)
                report = g.read_json(instance / 'protocol-check.json')
                report.update(self.retained_protocol)
                g.write_json(instance / 'protocol-check.json', report)
        if role == 'protocol':
            self.protocol(profile, g.read_json(Path(profile['registryPath'])))
        return handle


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='interlinked-native-fixture-')
        self.root = Path(self.temp.name)
        self.kit, self.state = self.root / 'kit', self.root / 'state'
        self.kit.mkdir(); self.state.mkdir()
        self.scripts = self.root / 'scripts'; self.scripts.mkdir()
        self.project = self.root / 'project'; self.project.mkdir()
        for name in ('server.py', 'client.py', 'monitor.py'):
            (self.scripts / name).write_text('# Synthetic fixture. Never executed.\n', encoding='utf-8')
        python = Path(sys.executable).resolve()
        pins = [{'path': str(p), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
                for p in (python, self.scripts / 'server.py', self.scripts / 'client.py', self.scripts / 'monitor.py')]
        command = lambda script, args: dict(script=str(self.scripts / script), args=args, cwd=str(self.scripts))
        self.profile = dict(format=native.PROFILE_FORMAT, id='synthetic-v5', label='Synthetic V5',
                            description='Isolated fixture only', kind='v5', qualification='exploratory',
                            python=str(python), endpoint='http://127.0.0.1:18084',
                            registryPath=str(self.root / 'runtime' / 'active.json'),
                            packageId='fixture-package', candidateReceiptSha256='a' * 64,
                            pins=pins, commands={
                                'verify': command('server.py', ['verify']),
                                'server': command('server.py', ['serve']),
                                'protocol': command('server.py', ['protocol-check']),
                                'client': command('client.py', ['codex', '--project', '{project}', '--workspace', '{workspace}']),
                                'monitor': command('monitor.py', ['monitor'])},
                            workspaces=[dict(id='development', label='Development fixture', project=str(self.project), workspace='development'),
                                        dict(id='blender', label='Local fixture', project=str(self.project), workspace='blender')],
                            timeouts=dict(verify=1, ready=1, protocol=1, stop=1))
        self.runner = FakeRunner()
        self.ai = SimpleNamespace(slots={'local': threading.Lock()})
        self.controller = SimpleNamespace(busy=lambda: False)
        self.runtime = SimpleNamespace(state=self.state, kit=self.kit, demo=False)
        credentials_root = self.state / 'native-launcher'
        self.credentials = native.Credentials(credentials_root, environment={}, user_reader=lambda: None,
                                              protector=fixture_protector)
        self.service = native.NativeLauncherService(self.runtime, self.controller, self.ai, runner=self.runner,
                                                    free_probe=self.runner.free, pid_probe=self.runner.exists,
                                                    credentials=self.credentials)
        self.credentials.set(SECRET, False)
        g.write_json(self.service.root / 'profiles.json', dict(format='interlinked-native-profiles-v1', profiles=[self.profile]))

    def tearDown(self):
        for h in self.runner.handles.values():
            h.code = 0
        if self.service.thread:
            self.service.thread.join(timeout=5)
        self.service.close()
        # A failed assertion in a recovery case must not leak the synthetic OS
        # lock. This test teardown models process exit, never application cleanup.
        self.service.lease.close()
        self.temp.cleanup()

    def request(self, **patch):
        return dict(profileId=self.profile['id'], workspaceId='development', monitor=False,
                    requestId=uuid.uuid4().hex, **patch)

    def finish(self):
        self.service.thread.join(timeout=5)
        self.assertFalse(self.service.thread.is_alive(), 'Synthetic controller did not finish')
        return self.service.state()

    def test_profile_identity_and_client_placeholders(self):
        self.assertEqual(native.validate_profile(self.profile, check_files=True)['id'], self.profile['id'])
        bad = copy.deepcopy(self.profile); bad['commands']['client']['args'][-1] = '{unregistered}'
        with self.assertRaises(ValueError): native.validate_profile(bad)
        bad = copy.deepcopy(self.profile); bad['pins'][0]['sha256'] = 'b' * 64
        with self.assertRaises(ValueError): native.validate_profile(bad, check_files=True)
        bad = copy.deepcopy(self.profile); bad['commands']['client']['args'][2] = 'unbound-project'
        with self.assertRaises(ValueError): native.validate_profile(bad)

    def test_profile_refuses_nonlocal_endpoint_and_unregistered_commands(self):
        for endpoint in ('http://example.invalid:18084', 'https://127.0.0.1:18084', 'http://user:password@127.0.0.1:18084', 'http://127.0.0.1:18084/path'):
            bad = copy.deepcopy(self.profile); bad['endpoint'] = endpoint
            with self.assertRaises(ValueError): native.validate_profile(bad)
        bad = copy.deepcopy(self.profile); bad['commands']['unknown'] = bad['commands']['verify']
        with self.assertRaises(ValueError): native.validate_profile(bad)

    def test_state_reads_do_not_start_and_omit_secrets_paths_and_commands(self):
        state = self.service.state()
        self.assertEqual(self.runner.calls, [])
        self.assertTrue(state['credential']['available'])
        raw = json.dumps(state)
        for private in (SECRET, str(self.project), str(self.scripts), 'commands', 'pins'):
            self.assertNotIn(private, raw)
        self.assertEqual(state['profiles'][0]['workspaces'][0]['requiresGithub'], True)

    def test_missing_credential_prevents_any_launch(self):
        self.credentials.secret = None
        with self.assertRaisesRegex(ValueError, 'GitHub'):
            self.service.start(self.request())
        self.assertEqual(self.runner.calls, [])
        self.assertIsNone(self.service.session)

    def test_unneeded_credential_allows_local_workspace(self):
        self.credentials.secret = None
        body = self.request(); body['workspaceId'] = 'blender'
        self.service.start(body)
        state = self.finish()
        self.assertEqual(state['session']['phase'], 'COMPLETED')
        self.assertIsNone(next(c for c in self.runner.calls if c['role'] == 'client')['secret'])

    def test_external_server_prevents_start_without_termination(self):
        self.runner.external = True
        with self.assertRaisesRegex(ValueError, 'server already owns'):
            self.service.start(self.request())
        self.assertEqual(self.runner.calls, [])
        self.assertIsNone(self.service.session)
        self.assertFalse(self.ai.slots['local'].locked())

    def test_existing_ai_slot_blocks_native_launch(self):
        self.ai.slots['local'].acquire()
        try:
            with self.assertRaisesRegex(ValueError, 'inference request'):
                self.service.start(self.request())
            self.assertEqual(self.runner.calls, [])
            self.assertIsNone(self.service.session)
        finally:
            self.ai.slots['local'].release()

    def test_verify_failure_holds_all_dependent_stages(self):
        self.runner.verify_code = 2
        self.service.start(self.request())
        state = self.finish()
        self.assertEqual([c['role'] for c in self.runner.calls], ['verify'])
        self.assertEqual(state['session']['phase'], 'FAILED')
        self.assertTrue(state['session']['canDismiss'])
        self.assertFalse(self.service.blocks_quit())
        self.assertFalse(self.ai.slots['local'].locked())

    def test_registry_candidate_mismatch_prevents_protocol_and_client(self):
        self.runner.ready_changes = {'candidate_build_receipt_sha256': 'b' * 64}
        self.service.start(self.request())
        state = self.finish()
        self.assertEqual([c['role'] for c in self.runner.calls], ['verify', 'server'])
        self.assertEqual(state['session']['phase'], 'FAILED')
        self.assertEqual(self.runner.handles['server'].stop_count, 1)

    def test_registry_launcher_pid_mismatch_never_adopts_server(self):
        self.runner.ready_changes = {'launcher_pid': 99999}
        self.service.start(self.request())
        state = self.finish()
        self.assertEqual([c['role'] for c in self.runner.calls], ['verify', 'server'])
        self.assertEqual(state['session']['phase'], 'FAILED')
        self.assertNotIn('instanceId', self.service.session)

    def test_stale_registry_with_recycled_launcher_pid_never_satisfies_fresh_start(self):
        registry = Path(self.profile['registryPath'])
        instance = registry.parent / 'sessions' / self.runner.instance
        instance.mkdir(parents=True)
        receipt = instance / 'runtime.json'
        g.write_json(receipt, {'fixture': 'prior-runtime'})
        active = dict(status='ready', launcher_pid=71002,
                      package_id=self.profile['packageId'],
                      candidate_build_receipt_sha256=self.profile['candidateReceiptSha256'],
                      endpoint=self.profile['endpoint'], vision_smoke_passed=True,
                      server_pid=self.runner.native_pid, instance_id=self.runner.instance,
                      runtime_receipt=str(receipt))
        g.write_json(registry, active)
        self.runner.protocol(self.profile, active)
        retained_registry = registry.read_bytes()
        self.runner.preserve_registry = True
        self.service.start(self.request())
        state = self.finish()
        self.assertEqual(self.runner.handles['server'].pid, active['launcher_pid'])
        self.assertEqual([c['role'] for c in self.runner.calls], ['verify', 'server'])
        self.assertEqual(state['session']['phase'], 'FAILED')
        self.assertNotIn('instanceId', self.service.session)
        self.assertEqual(self.runner.handles['server'].stop_count, 1)
        self.assertEqual(registry.read_bytes(), retained_registry)

    def test_existing_failed_protocol_is_preserved_without_retry(self):
        self.runner.retained_protocol = {'status': 'failed'}
        self.service.start(self.request())
        state = self.finish()
        self.assertEqual([c['role'] for c in self.runner.calls], ['verify', 'server'])
        self.assertEqual(state['session']['phase'], 'FAILED')
        report = self.root / 'runtime' / 'sessions' / self.runner.instance / 'protocol-check.json'
        self.assertEqual(g.read_json(report)['status'], 'failed')

    def test_new_protocol_must_match_owned_server_identity(self):
        self.runner.protocol_changes = {'server_pid': 89999}
        self.service.start(self.request())
        state = self.finish()
        self.assertEqual([c['role'] for c in self.runner.calls], ['verify', 'server', 'protocol'])
        self.assertEqual(state['session']['phase'], 'FAILED')

    def test_sequential_pipeline_client_exit_cleans_owned_server_and_monitor(self):
        body = self.request(); body['monitor'] = True
        self.service.start(body)
        state = self.finish()
        self.assertEqual([c['role'] for c in self.runner.calls], ['verify', 'server', 'protocol', 'monitor', 'client'])
        self.assertEqual(state['session']['phase'], 'COMPLETED')
        self.assertEqual(self.runner.handles['server'].stop_count, 1)
        self.assertEqual(self.runner.handles['monitor'].stop_count, 1)
        self.assertTrue(self.service.session['cleanupConfirmed'])
        self.assertFalse(self.ai.slots['local'].locked())
        self.assertEqual([c['role'] for c in self.runner.calls if c['secret']], ['client'])
        for item in self.service.root.rglob('*.json'):
            self.assertNotIn(SECRET, item.read_text(encoding='utf-8'))

    def test_matching_protocol_can_be_reused_without_a_second_request(self):
        self.runner.retained_protocol = {}
        self.service.start(self.request())
        self.assertEqual(self.finish()['session']['phase'], 'COMPLETED')
        self.assertEqual([c['role'] for c in self.runner.calls], ['verify', 'server', 'client'])

    def test_duplicate_request_is_idempotent_and_slot_remains_reserved(self):
        self.runner.hold_client = True
        body = self.request(); first = self.service.start(body)
        until(lambda: 'client' in self.runner.handles)
        second = self.service.start(body)
        self.assertEqual(first['session']['id'], second['session']['id'])
        self.assertEqual([c['role'] for c in self.runner.calls].count('server'), 1)
        self.assertTrue(self.ai.slots['local'].locked())
        self.runner.handles['client'].code = 0
        self.finish()
        self.assertFalse(self.ai.slots['local'].locked())

    def test_stop_rejects_stale_identity_and_active_interactive_client(self):
        self.runner.hold_client = True
        self.service.start(self.request())
        until(lambda: 'client' in self.runner.handles)
        with self.assertRaisesRegex(ValueError, 'stale'):
            self.service.stop({'sessionId': 'old-session'})
        with self.assertRaisesRegex(ValueError, 'Exit Codex normally'):
            self.service.stop({'sessionId': self.service.session['id']})
        self.assertEqual(self.runner.handles['client'].stop_count, 0)
        self.assertEqual(self.runner.handles['server'].stop_count, 0)
        self.assertFalse(self.service.state()['session']['canStop'])
        self.runner.handles['client'].code = 0
        self.finish()

    def test_cancel_during_startup_stops_only_owned_stage(self):
        self.runner.hold_verify = True
        self.service.start(self.request())
        until(lambda: 'verify' in self.runner.handles)
        self.service.stop({'sessionId': self.service.session['id']})
        state = self.finish()
        self.assertEqual([c['role'] for c in self.runner.calls], ['verify'])
        self.assertEqual(self.runner.handles['verify'].stop_count, 1)
        self.assertEqual(state['session']['phase'], 'CANCELLED')

    def test_restart_keeps_unknown_processes_unadopted_and_recovery_explicit(self):
        session_id = uuid.uuid4().hex
        journal = dict(format=native.SESSION_FORMAT, id=session_id, profileId=self.profile['id'],
                       label='Interrupted fixture', phase='RUNNING', message='Interrupted',
                       startedUtc=native.utc(), cleanupConfirmed=False, endpoint=self.profile['endpoint'],
                       processes={'server': 12345}, nativePid=54321, events=[], steps=[])
        g.write_json(self.service.root / 'session.json', journal)
        self.service.close()
        alive = {12345, 54321}
        recovered = native.NativeLauncherService(self.runtime, self.controller, self.ai, runner=self.runner,
                                                  free_probe=self.runner.free, pid_probe=lambda pid: pid in alive,
                                                  credentials=self.credentials)
        try:
            self.assertEqual(recovered.state()['session']['phase'], 'RECOVERY_REQUIRED')
            self.assertEqual(recovered.handles, {})
            self.assertEqual(self.runner.calls, [])
            self.assertTrue(recovered.blocks_quit())
            with self.assertRaisesRegex(ValueError, 'retained process'):
                recovered.dismiss({'sessionId': session_id})
            alive.clear()
            with self.assertRaises(OSError):
                recovered.dismiss({'sessionId': session_id})
            self.assertEqual(recovered.state()['session']['phase'], 'RECOVERY_REQUIRED')
            self.assertTrue(recovered.blocks_quit())
            self.assertTrue(self.ai.slots['local'].locked())
            status = recovered.root / 'runs' / session_id / 'server' / 'status.json'
            status.parent.mkdir(parents=True)
            record = dict(sessionId=session_id, role='server', pid=12345, state='exited', exitCode=0)
            g.write_json(status, dict(record, pid=99999))
            with self.assertRaisesRegex(ValueError, 'exit is not evidenced'):
                recovered.dismiss({'sessionId': session_id})
            g.write_json(status, record)
            self.runner.external = True
            with self.assertRaisesRegex(ValueError, 'endpoint'):
                recovered.dismiss({'sessionId': session_id})
            self.runner.external = False
            result = recovered.dismiss({'sessionId': session_id})
            self.assertIsNone(result['session'])
            archived = g.read_json(recovered.root / 'completed' / (session_id + '.json'))
            self.assertEqual(archived['phase'], 'CANCELLED')
            self.assertTrue(archived['cleanupConfirmed'])
            self.assertFalse(self.ai.slots['local'].locked())
        finally:
            recovered.close()
            recovered.lease.close()

    def test_process_exit_without_worker_evidence_requires_explicit_recovery(self):
        self.runner.missing_exit_roles = {'client'}
        self.service.start(self.request())
        state = self.finish()
        self.assertEqual(state['session']['phase'], 'RECOVERY_REQUIRED')
        self.assertTrue(state['session']['canDismiss'])
        self.assertFalse(self.service.session['cleanupConfirmed'])
        self.assertTrue(self.service.blocks_quit())
        self.assertTrue(self.ai.slots['local'].locked())
        identity = self.service.session['id']
        with self.assertRaises(OSError):
            self.service.dismiss({'sessionId': identity})
        self.assertIsNotNone(self.service.session)
        # A matching normal-exit receipt permits explicit reconciliation only.
        client = self.runner.handles['client']
        client.write_exit = True; client.code = 0
        self.assertEqual(self.service.state()['session']['phase'], 'RECOVERY_REQUIRED')
        self.service.dismiss({'sessionId': identity})
        self.assertFalse(self.ai.slots['local'].locked())
        self.assertIsNone(self.service.session)

    def test_worker_exit_receipt_binds_session_role_pid_and_exit_code(self):
        directory = self.root / 'receipt-fixture'
        handle = FakeHandle('verify', 98765, directory, uuid.uuid4().hex, 0)
        self.assertTrue(handle.confirmed_exit())
        valid = g.read_json(directory / 'status.json')
        for change in ({'sessionId': 'different'}, {'role': 'client'}, {'pid': 87654},
                       {'state': 'running'}, {'exitCode': 1}):
            with self.subTest(change=change):
                g.write_json(directory / 'status.json', dict(valid, **change))
                self.assertFalse(handle.confirmed_exit())
        (directory / 'status.json').unlink()
        self.assertFalse(handle.confirmed_exit())

    def test_controller_lease_excludes_second_service_and_registration(self):
        before = (self.service.root / 'profiles.json').read_bytes()
        with self.assertRaisesRegex(ValueError, 'Another INTERLINKED native controller'):
            native.NativeLauncherService(self.runtime, self.controller, self.ai,
                                         runner=self.runner, free_probe=self.runner.free,
                                         pid_probe=self.runner.exists, credentials=self.credentials)
        second_profile = copy.deepcopy(self.profile); second_profile['id'] = 'synthetic-second'
        with self.assertRaisesRegex(ValueError, 'Another INTERLINKED native controller'):
            native.register(self.state, self.kit, second_profile)
        self.assertEqual((self.service.root / 'profiles.json').read_bytes(), before)
        self.assertEqual(self.runner.calls, [])
        self.assertFalse(self.ai.slots['local'].locked())
        self.service.close()
        receipt = native.register(self.state, self.kit, second_profile)
        self.assertEqual(receipt, dict(status='REGISTERED', profileId='synthetic-second', runtimeStarted=False))
        self.service = native.NativeLauncherService(self.runtime, self.controller, self.ai,
                                                     runner=self.runner, free_probe=self.runner.free,
                                                     pid_probe=self.runner.exists, credentials=self.credentials)
        self.assertEqual(len(self.service.profiles()), 2)
        self.assertEqual(self.runner.calls, [])

    def test_retained_cleanup_flag_requires_exact_boolean_without_adoption_or_release(self):
        self.service.close()
        journal = dict(format=native.SESSION_FORMAT, id=uuid.uuid4().hex,
                       profileId=self.profile['id'], phase='COMPLETED',
                       cleanupConfirmed='false', endpoint=self.profile['endpoint'],
                       processes={'server': 12345}, events=[], steps=[])
        path = self.service.root / 'session.json'
        g.write_json(path, journal); before = path.read_bytes()
        observed_pids = []
        self.ai.slots['local'].acquire()
        try:
            with self.assertRaisesRegex(ValueError, 'malformed native session journal'):
                native.NativeLauncherService(self.runtime, self.controller, self.ai,
                                             runner=self.runner, free_probe=self.runner.free,
                                             pid_probe=lambda pid: observed_pids.append(pid),
                                             credentials=self.credentials)
            self.assertTrue(self.ai.slots['local'].locked())
            self.assertEqual(observed_pids, [])
            self.assertEqual(self.runner.calls, [])
            self.assertEqual(path.read_bytes(), before)
        finally:
            self.ai.slots['local'].release()

    def test_unavailable_recovery_reserves_runtime_slot_before_ai_initialization(self):
        self.service.close()
        self.runtime.native_inference_slot = threading.Lock()
        g.write_json(self.service.root / 'session.json', {'cleanupConfirmed': 'false'})
        with mock.patch.object(native.WorkerRunner, 'start', side_effect=AssertionError('No worker may start')) as start:
            unavailable = native.safe_service(self.runtime, self.controller)
            try:
                self.assertIsInstance(unavailable, native.UnavailableLauncher)
                self.assertFalse(unavailable.state()['available'])
                self.assertTrue(unavailable.state()['busy'])
                self.assertIs(unavailable.slot, self.runtime.native_inference_slot)
                self.assertFalse(self.runtime.native_inference_slot.acquire(blocking=False))
                with self.assertRaisesRegex(ValueError, 'needs local review'):
                    unavailable.request('start', self.request())
                start.assert_not_called()
            finally:
                unavailable.close()
        self.assertFalse(self.runtime.native_inference_slot.locked())

    def test_cleanup_receipt_write_failure_recovers_and_allows_a_new_session(self):
        self.runner.hold_client = True
        body = self.request(); body['monitor'] = True
        self.service.start(body)
        until(lambda: self.service.session['phase'] == 'RUNNING')
        with mock.patch.object(self.service, '_save', side_effect=OSError('Synthetic receipt write failure')):
            self.runner.handles['client'].code = 0
            state = self.finish()
        self.assertEqual(self.runner.handles['server'].stop_count, 1)
        self.assertEqual(self.runner.handles['monitor'].stop_count, 1)
        self.assertEqual(state['session']['phase'], 'RECOVERY_REQUIRED')
        self.assertFalse(self.service.session['cleanupConfirmed'])
        self.assertTrue(self.service.reporting_failed)
        self.assertTrue(self.service.blocks_quit())
        self.assertTrue(self.ai.slots['local'].locked())
        retained = g.read_json(self.service.root / 'session.json')
        self.assertFalse(retained['cleanupConfirmed'])
        self.assertNotEqual(retained['phase'], 'COMPLETED')
        self.service.dismiss({'sessionId': self.service.session['id']})
        self.assertFalse(self.ai.slots['local'].locked())
        self.runner.hold_client = False
        self.service.start(self.request())
        restarted = self.finish()
        self.assertEqual(restarted['session']['phase'], 'COMPLETED')
        self.assertFalse(self.service.reporting_failed)
        self.assertTrue(self.service.session['cleanupConfirmed'])
        self.assertFalse(self.service.blocks_quit())
        self.assertFalse(self.ai.slots['local'].locked())

    def test_dismiss_binds_exact_terminal_session_and_archives_receipt(self):
        self.service.start(self.request()); self.finish()
        identity = self.service.session['id']
        with self.assertRaises(ValueError): self.service.dismiss({'sessionId': 'stale'})
        result = self.service.dismiss({'sessionId': identity})
        self.assertIsNone(result['session'])
        self.assertEqual(g.read_json(self.service.root / 'completed' / (identity + '.json'))['phase'], 'COMPLETED')

    def test_credentials_process_only_and_protected_store_roundtrip(self):
        root = self.root / 'credential-fixture'; root.mkdir()
        c = native.Credentials(root, environment={}, user_reader=lambda: None, protector=fixture_protector)
        c.set(SECRET, False)
        self.assertFalse(c.path.exists())
        self.assertEqual(c.resolve(), (SECRET, 'process'))
        self.assertNotIn(SECRET, json.dumps(c.view()))
        c.set(SECRET, True)
        self.assertNotIn(SECRET, c.path.read_text())
        other = native.Credentials(root, environment={}, user_reader=lambda: None, protector=fixture_protector)
        self.assertEqual(other.resolve(), (SECRET, 'protected-store'))
        self.assertEqual(other.view()['source'], 'protected-store')

    def test_credential_environment_precedence_and_failure_redaction(self):
        c = native.Credentials(self.service.root, environment={native.SECRET_NAME: SECRET},
                               user_reader=lambda: 'USER_FIXTURE_TOKEN')
        self.assertEqual(c.resolve(), (SECRET, 'process'))
        self.assertNotIn(SECRET, json.dumps(c.view()))
        self.credentials.protector = lambda *a, **kw: (_ for _ in ()).throw(ValueError(SECRET))
        with self.assertRaises(ValueError) as captured:
            self.service.request('credential', dict(value=SECRET, remember=True))
        self.assertNotIn(SECRET, str(captured.exception))
        self.assertFalse(self.credentials.path.exists())

    def test_valid_process_credential_never_reads_unavailable_windows_user_store(self):
        for source in ('memory', 'environment'):
            with self.subTest(source=source):
                reader = mock.Mock(side_effect=OSError('Synthetic Windows user registry failure'))
                credential = native.Credentials(self.service.root,
                                                environment={native.SECRET_NAME: SECRET} if source == 'environment' else {},
                                                user_reader=reader)
                if source == 'memory':
                    credential.set(SECRET, False)
                self.assertEqual(credential.resolve(), (SECRET, 'process'))
                self.assertEqual(credential.view()['source'], 'process')
                self.assertTrue(credential.view()['available'])
                reader.assert_not_called()

    def test_invalid_http_action_fields_do_not_execute(self):
        with self.assertRaises(ValueError):
            self.service.request('start', dict(self.request(), command='unregistered'))
        with self.assertRaises(ValueError):
            self.service.request('unknown', {})
        with self.assertRaises(ValueError):
            self.service.request('select', dict(profileId='unknown', workspaceId='development', monitor=False))
        self.assertEqual(self.runner.calls, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
