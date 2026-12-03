"""Isolated model telemetry fixtures. Never contact an installed model server."""
import concurrent.futures
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock


SOURCE = Path(__file__).resolve().parents[1] / 'desktop-app/interlinked_ai_node.py'
spec = importlib.util.spec_from_file_location('model_observation_candidate', SOURCE)
node = importlib.util.module_from_spec(spec)
spec.loader.exec_module(node)
IDENTITY = dict(computer='FIXTURE', sid='S-1-5-21-1-2-3-1001')
MODEL = dict(name='fixture:latest', digest='a' * 64)
EMBED = dict(name='embeddinggemma:300m', digest='b' * 64)
MESSAGES = [dict(role='user', content='private fixture prompt')]


class NodeObservationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.local = node.LocalNode(self.root, IDENTITY)
        self.addCleanup(self.local.close)

    def test_residency_replaces_old_list_and_rejects_partial_rows(self):
        for payload, expected in [({'models': [dict(MODEL, size_vram=10, secret='omit')]}, [MODEL]),
                                  ({'models': []}, [])]:
            with mock.patch.object(self.local, '_request', return_value=payload) as request:
                self.assertEqual(self.local.model_observation(), dict(
                    loaded=expected, requests=[], coverage='interlinked-node'))
                request.assert_called_once_with('GET', '/api/ps', timeout=1.5)
        for invalid in [{}, {'models': None}, {'models': [MODEL, {}]},
                        {'models': [dict(MODEL, digest='wrong')]}, {'models': [MODEL] * 1025}]:
            with self.subTest(invalid=type(invalid)), mock.patch.object(self.local, '_request', return_value=invalid):
                with self.assertRaises(ValueError): self.local.model_observation()

    def test_paired_read_is_bound_unjournaled_and_allowlisted(self):
        service = node.NodeService(self.local, self.root/'rpc', lambda data, decrypt=False: data[::-1])
        peer = node.RemoteNode('https://fixture', '0'*64, IDENTITY, 'token')
        before = list(service.requests.iterdir())
        def rpc(endpoint, pin, path, body, token, timeout, cancel):
            self.assertEqual((pin, path, token, body['action'], body['payload']),
                             ('0'*64, '/node/v1/rpc', 'token', 'model_observation', {}))
            self.assertLessEqual(timeout, 2)
            return service.rpc(body)
        with mock.patch.object(node, 'remote_request', side_effect=rpc), mock.patch.object(
                self.local, '_request', return_value={'models': [MODEL]}):
            self.assertEqual(peer.model_observation()['loaded'], [MODEL])
            with self.assertRaisesRegex(ValueError, 'no caller options'):
                service.rpc(dict(protocol=node.PROTOCOL, identity=IDENTITY, requestId='f'*32,
                                 action='model_observation', payload={'path': '/api/chat'}))
        self.assertEqual(before, list(service.requests.iterdir()))
        with mock.patch.object(node, 'remote_request', return_value={'protocol': node.PROTOCOL, 'identity': {}}):
            with self.assertRaisesRegex(ValueError, 'identity differs'): peer.model_observation()
        with mock.patch.object(node, 'remote_request', side_effect=ValueError('Unsupported RPC operation.')):
            with self.assertRaisesRegex(ValueError, 'Unsupported RPC'): peer.model_observation()

    def test_stream_malformed_oversized_and_single_terminal(self):
        finish = dict(message={'content': 'done'}, done=True, eval_count=3)
        encode = lambda obj: (json.dumps(obj)+'\n').encode()
        progress = mock.Mock()
        self.assertEqual(node.read_chat_progress(io.BytesIO(encode(finish)), progress), finish)
        progress.assert_not_called()
        for stream in [b'', b'{}\n', encode(dict(message={'content': ''}, done=False)),
                       encode(dict(message={'content': 42}, done=False)), b'{"error":"failed"}\n']:
            with self.assertRaises(ValueError): node.read_chat_progress(io.BytesIO(stream), progress)
        with mock.patch.object(node, 'MAX_BODY', 10), self.assertRaisesRegex(ValueError, 'exceeds its limit'):
            node.read_chat_progress(io.BytesIO(encode(finish)), progress)

    def test_running_requires_streamed_output_and_cleanup_covers_cancellation(self):
        accepted, allow_token, allow_finish = (threading.Event() for _ in range(3))
        posted = []
        resident = [MODEL]
        class Runtime(BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def json(self, value):
                data = json.dumps(value).encode()
                self.send_response(200)
                self.send_header('Content-Type','application/json')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            def do_GET(self):
                if self.path == '/api/tags': self.json({'models': [MODEL, EMBED]})
                elif self.path == '/api/ps': self.json({'models': resident})
                else: self.send_error(404)
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                posted.append((self.path, body))
                if self.path != '/api/chat':
                    self.send_error(400)
                    return
                self.send_response(200)
                self.send_header('Content-Type', 'application/x-ndjson')
                self.end_headers()
                def send(message, done=False, **fields):
                    self.wfile.write((json.dumps(dict(message=message, done=done, **fields))+'\n').encode())
                    self.wfile.flush()
                send({'role':'assistant', 'content':''})
                accepted.set()
                if not allow_token.wait(5): return
                send({'role':'assistant', 'thinking':'thought'})
                if not allow_finish.wait(5): return
                send({'role':'assistant', 'content':'hel'})
                send({'role':'assistant', 'content':'lo'}, done=True, total_duration=99, eval_count=2)
        server = ThreadingHTTPServer(('127.0.0.1', 0), Runtime)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        self.local.address = server.server_address
        def phases():
            return sorted((r['modelId'], r['phase']) for r in self.local.model_observation()['requests'])
        def await_phases(wanted):
            deadline = time.monotonic()+3
            while time.monotonic()<deadline:
                if phases()==sorted(wanted): return
                time.sleep(.01)
            self.assertEqual(phases(), sorted(wanted))
        cancel = threading.Event()
        with concurrent.futures.ThreadPoolExecutor() as pool:
            try:
                chat = pool.submit(self.local.chat, MODEL['name'], MESSAGES)
                self.assertTrue(accepted.wait(3))
                await_phases([(MODEL['name'], 'in_flight')])
                embedding = pool.submit(self.local.embed, EMBED['name'], ['private sample'], EMBED['digest'], cancel, True)
                await_phases([(MODEL['name'], 'in_flight'), (EMBED['name'], 'queued')])
                cancel.set()
                with self.assertRaisesRegex(ValueError, 'cancelled'): embedding.result(2)
                allow_token.set()
                await_phases([(MODEL['name'], 'running')])
                with mock.patch.object(node, 'MODEL_PROGRESS_TTL', 0):
                    await_phases([(MODEL['name'], 'in_flight')])
                allow_finish.set()
                result = chat.result(3)
                self.assertEqual(result, dict(message=dict(role='assistant', content='hello', thinking='thought'),
                                              done=True, total_duration=99, eval_count=2))
                self.assertEqual(self.local.model_observation(),
                                 dict(loaded=[MODEL], requests=[], coverage='interlinked-node'))
                resident.clear()
                self.assertEqual(self.local.model_observation()['loaded'], [])
                self.assertEqual(len(posted), 1)
                self.assertIs(posted[0][1]['stream'], True)
            finally:
                allow_token.set()
                allow_finish.set()
                cancel.set()

    def test_accepted_embedding_never_claims_running_and_failure_releases_request(self):
        observed = []
        def runtime(method, path, *args, **kwargs):
            if path == '/api/tags': return {'models':[EMBED]}
            if path == '/api/ps': return {'models':[EMBED]}
            self.assertEqual(path, '/api/embed')
            observed.extend(self.local.model_observation()['requests'])
            raise ValueError('fixture runtime error')
        with mock.patch.object(self.local, '_request', side_effect=runtime):
            with self.assertRaisesRegex(ValueError, 'runtime error'):
                self.local.embed(EMBED['name'], ['private sample'], EMBED['digest'])
            self.assertEqual(self.local.model_observation()['requests'], [])
        self.assertEqual(observed, [dict(modelId=EMBED['name'], digest=EMBED['digest'], phase='in_flight')])


if __name__ == '__main__':
    unittest.main()
