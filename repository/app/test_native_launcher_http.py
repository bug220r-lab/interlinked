"""Authenticated native-session routes and shared inference ownership."""
import http.client
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import interlinked_gui as gui


class LauncherHttpTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.controller = gui.Controller(gui.demo_runtime(Path(self.temp.name) / 'state'))
        self.server = gui.Server(self.controller)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown(); self.thread.join(); self.server.server_close()
        self.controller.close(); self.temp.cleanup()

    def request(self, path, body=None, *, token=True, origin=None, host=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        headers = {'Origin': origin or self.server.origin}
        if host:
            headers['Host'] = host
        if token:
            headers['X-INTERLINKED-Token'] = self.server.token
        if body is not None:
            headers['Content-Type'] = 'application/json'
        connection.request('GET' if body is None else 'POST', path,
                           None if body is None else json.dumps(body), headers)
        response = connection.getresponse(); result = response.status, json.loads(response.read())
        connection.close(); return result

    def test_state_is_authenticated_and_read_only(self):
        with mock.patch.object(self.server.launcher.runner, 'start') as start:
            self.assertEqual(self.request('/api/launcher/state', token=False)[0], 403)
            self.assertEqual(self.request('/api/launcher/state', origin='http://elsewhere.invalid')[0], 403)
            self.assertEqual(self.request('/api/launcher/state', host='localhost')[0], 403)
            code, value = self.request('/api/launcher/state')
            self.assertEqual(code, 200); self.assertTrue(value['demo'])
            self.assertEqual([r['id'] for r in value['profiles']], ['v5', 'violet'])
            self.assertNotIn(self.server.token, json.dumps(value)); start.assert_not_called()

    def test_mutations_retain_same_origin_and_capability_gates(self):
        with mock.patch.object(self.server.launcher, 'request', return_value={'safe': True}) as request:
            for action in ('select', 'start', 'stop', 'dismiss', 'credential'):
                route = '/api/launcher/' + action
                self.assertEqual(self.request(route, {}, token=False)[0], 409)
                self.assertEqual(self.request(route, {}, origin='http://elsewhere.invalid')[0], 409)
            request.assert_not_called()
            self.assertEqual(self.request('/api/launcher/select', {})[0], 200)
            request.assert_called_once_with('select', {})

    def test_demo_never_starts_or_saves_credentials(self):
        with mock.patch.object(self.server.launcher.runner, 'start') as start:
            for action, body in [('start', {}), ('credential', {'value': 'secret-canary', 'remember': True}),
                                 ('select', {'command': 'unregistered executable'}), ('stop', {}), ('dismiss', {})]:
                code, result = self.request('/api/launcher/' + action, body)
                self.assertEqual(code, 409)
                self.assertNotIn('secret-canary', json.dumps(result))
            start.assert_not_called()
            self.assertFalse((self.server.launcher.root / 'github-credential.json').exists())

    def test_browser_cannot_register_commands_or_unknown_actions(self):
        with mock.patch.object(self.server.launcher, 'request') as request:
            self.assertEqual(self.request('/api/launcher/register', {'script': 'arbitrary.py'})[0], 409)
            self.assertEqual(self.request('/api/launcher/run', {'argv': ['anything']})[0], 409)
            request.assert_not_called()

    def test_quit_is_blocked_by_owned_runtime_and_reports_consistently(self):
        with mock.patch.object(self.server.launcher, 'blocks_quit', return_value=True), \
                mock.patch.object(self.server, 'shutdown') as shutdown:
            self.assertFalse(self.request('/api/state')[1]['canQuit'])
            self.assertEqual(self.request('/api/quit', {})[0], 409)
            with self.assertRaises(ValueError):
                self.controller.request_quit()
            shutdown.assert_not_called()

    def test_native_reservation_is_same_slot_used_by_ai_service(self):
        slot = self.controller.r.native_inference_slot
        self.assertIs(self.server.ai.slots['local'], slot)
        self.server.launcher._reserve_local_slot()
        self.assertFalse(slot.acquire(blocking=False))
        self.server.launcher._release_local_slot()
        self.assertTrue(slot.acquire(blocking=False)); slot.release()


if __name__ == '__main__':
    unittest.main()
