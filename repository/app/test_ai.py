"""Isolated coordinator tests; no installed models, projects or network calls."""
import copy
import ctypes
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import interlinked_ai as ai


class FakeNode:
    def __init__(self, root):
        self.digest = 'a' * 64
        self.calls = []
    def inventory(self):
        return dict(runtime={'version':'fixture-1'}, inferencePolicySha256=None, models=[dict(name='fixture', digest=self.digest, size=1, capabilities=['completion', 'tools'])], loaded=[], resources={})
    def chat(self, model, messages, tools=None, **kwargs):
        self.calls.append(messages)
        prompt = messages[-1]['content']
        if tools:
            return dict(message=dict(content='', tool_calls=[dict(function=dict(name='lookup_project', arguments=dict(project_id=prompt.split('set to ')[1].split('.')[0])))]))
        for marker, answer in [('latest_failed','{"latest_failed":2}'), ('owner is unknown','{"owner":null}'), ('def f(xs)', '[4,16]'), ('IndexError','{"fixed":"range(len(xs))"}')]:
            if marker in prompt: return dict(message=dict(content=answer))
        return dict(message=dict(content='[1,3,5]' if 'range(' in prompt else '{"project":"Lantern","pending":7}' if 'exactly 7' in prompt else 'Answer from fixture.'))


class CoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.runtime = SimpleNamespace(state=self.root, kit=self.root, demo=True)
        self.service = ai.AIService(self.runtime, node_factory=FakeNode)
    def tearDown(self):
        self.service.close()
        self.temp.cleanup()
    def calibrate(self):
        self.service.refresh()
        for cap in ('text', 'coding', 'tools'):
            self.assertTrue(self.service.calibrate(dict(host='local', model='fixture', capability=cap))['passed'])
    def test_unvalidated_model_cannot_route(self):
        self.service.refresh()
        with self.assertRaisesRegex(ValueError, 'capability tests'):
            self.service.route({'text'})
    def test_calibration_routes_and_changed_digest_revokes(self):
        self.calibrate()
        model = self.service.route({'text', 'coding', 'tools'})
        self.service.nodes['local'].digest = 'b' * 64
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.service.infer(model, [dict(role='user', content='Hello')])
        self.service.refresh()
        with self.assertRaises(ValueError): self.service.route({'text'})
    def test_chat_persisted_and_no_unrequested_tools(self):
        self.calibrate()
        row = self.service.chat(dict(text='Hello'))
        deadline = time.monotonic() + 5
        while self.service.conversations[row['id']]['status'] in ('running','queued') and time.monotonic() < deadline:
            time.sleep(.01)
        row = self.service.conversations[row['id']]
        self.assertEqual(row['status'], 'completed', row)
        self.assertEqual(row['messages'][-1]['role'], 'assistant')
        self.assertTrue((self.root / 'ai/conversations' / (row['id'] + '.json')).exists())
    def test_settings_revision_and_disabled_model(self):
        self.calibrate()
        current = self.service.settings_value()
        value = copy.deepcopy(current['value']); value['disabledModels'] = ['local:fixture']
        self.service.post('settings', dict(settingsRevision=current['revision'],value=value))
        with self.assertRaises(ValueError): self.service.route({'text'})
        with self.assertRaises(ValueError): self.service.post('settings', dict(settingsRevision=current['revision'], value=value))
    def test_bad_attachment_and_path_identity_rejected(self):
        with self.assertRaises(ValueError): self.service.attach(dict(name='file.wav',mime='audio/wav',data='YWJj'))
        with self.assertRaises(ValueError): self.service.with_attachments(dict(role='user',content='x'), ['../owner'])
    def test_cancelled_inference_and_stale_inventory(self):
        self.calibrate()
        model = self.service.route({'text'})
        event = threading.Event(); event.set()
        with self.assertRaisesRegex(ValueError, 'cancelled'): self.service.infer(model, [], cancel_event=event)
        self.service.hosts['local']['refreshed'] = 0
        with self.assertRaises(ValueError): self.service.route({'text'})
    def test_demo_has_no_model_connections(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = ai.AIService(SimpleNamespace(state=Path(tmp),kit=Path(tmp),demo=True))
            self.assertFalse(service.nodes)
            service.close()


@unittest.skipUnless(os.name == 'nt', 'Windows path attribute contract')
class StartupPathTests(unittest.TestCase):
    def startup(self, target_name, native_attributes):
        """Real coordinator initialization with fixture-only paths and no workers."""
        node = ai.companion('interlinked_ai_node')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runtime = SimpleNamespace(state=root/'state', kit=root/'kit', demo=False)
            state = runtime.state/'ai'; state.mkdir(parents=True)
            (state/'owner.json').write_text(json.dumps(dict(format='interlinked-ai-owner-v1',
                kit=str(runtime.kit), demo=False)))
            interpreter = root/'transport.exe'; interpreter.write_bytes(b'fixture interpreter; never executed')
            identity = dict(computer='FIXTURE', sid='fixture')
            transport = state/'transport-runtime.json'
            transport.write_text(json.dumps(dict(format='interlinked-ai-transport-v1',
                identity=identity, python=str(interpreter), sha256=hashlib.sha256(interpreter.read_bytes()).hexdigest())))
            target = dict(transport=transport, interpreter=interpreter, ancestor=state)[target_name]
            original_lstat = os.lstat
            original_dll = ctypes.WinDLL
            native = original_dll('kernel32', use_last_error=True)
            real_query = native.GetFileAttributesW
            real_query.argtypes = [ctypes.c_wchar_p]; real_query.restype = ctypes.c_uint32

            def matches(path):
                return os.path.normcase(str(path).removeprefix('\\\\?\\')) == os.path.normcase(str(target))
            def lstat(path):
                value = original_lstat(path)
                if matches(path):
                    return SimpleNamespace(st_mode=value.st_mode, st_nlink=value.st_nlink,
                        st_file_attributes=value.st_file_attributes | 0x40000)
                return value
            class Query:
                def __call__(self, path):
                    if matches(path) and native_attributes == 0xffffffff:
                        ctypes.set_last_error(5)
                    return native_attributes if matches(path) else real_query(path)
            query = Query()
            class Kernel:
                GetFileAttributesW = query
                def __getattr__(self, name): return getattr(native, name)
            def dll(name, *args, **kwargs):
                return Kernel() if name.lower() == 'kernel32' else original_dll(name, *args, **kwargs)

            with mock.patch.object(node, 'current_identity', return_value=identity), \
                 mock.patch.object(node, 'LocalNode', FakeNode), \
                 mock.patch.object(node, 'TRANSPORT', None), \
                 mock.patch.object(ai.threading, 'Thread'), \
                 mock.patch.object(ctypes, 'WinDLL', side_effect=dll), \
                 mock.patch.object(os, 'lstat', side_effect=lstat), \
                 mock.patch.object(Path, 'lstat', new=lstat):
                service = ai.safe_service(runtime, None, None)
                try:
                    return service.observation_summary(), service.get('state', {}), service.cooler_resources(), str(target)
                finally:
                    service.close()

    def test_ordinary_ea_transport_interpreter_and_ancestor_allow_ai_startup(self):
        for name, attributes in [('transport', 0x20), ('interpreter', 0x20), ('ancestor', 0x10)]:
            with self.subTest(path=name):
                observation, state, resources, target = self.startup(name, attributes)
                self.assertTrue(observation['available'], state.get('error'))
                self.assertTrue(state['available'])
                self.assertEqual([r['id'] for r in resources], ['local', 'msi'])
                self.assertTrue(all(r['gpuLoad']['value'] is None for r in resources))

    def test_real_unsafe_attributes_fail_closed_with_exact_path_diagnostic(self):
        for attributes in (0x420, 0x1020, 0x40020, 0x400020):
            with self.subTest(attributes=hex(attributes)):
                observation, state, resources, target = self.startup('transport', attributes)
                self.assertFalse(observation['available'])
                self.assertEqual(resources, [])
                self.assertIn('Linked or offline node paths are refused', state['error'])
                self.assertIn(target, state['error'])
                self.assertNotIn(target, json.dumps(observation))

    def test_failed_attribute_query_is_unavailable_with_exact_path_diagnostic(self):
        observation, state, resources, target = self.startup('transport', 0xffffffff)
        self.assertFalse(observation['available'])
        self.assertEqual(resources, [])
        self.assertIn(target, state['error'])
        self.assertNotIn(target, json.dumps(observation))


if __name__ == '__main__': unittest.main()
