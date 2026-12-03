"""Isolated telemetry failure, recovery and incremental rollout fixtures."""
import datetime as dt
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import interlinked_ai as ai
import interlinked_ai_node as node
from interlinked_local_ai_collector import LocalAiCollector, _parse_iso


class CoolerResourcePollingTests(unittest.TestCase):
    def test_timeout_retains_field_timestamp_until_expiry_then_resets_cadence(self):
        now = [1_800_000_000.0]
        peer = Mock()
        service = SimpleNamespace(node_module=node, nodes={'msi': peer}, lock=threading.Lock(),
                                  closed=Mock(), _cooler_resources={})
        packet = lambda: {'cpuTemperature': node.telemetry_metric(
            64, 'reviewed-sensor-publisher', dt.datetime.fromtimestamp(now[0], dt.timezone.utc).isoformat())}
        sequence = iter(('ok', 'timeout', 'timeout', 'timeout', 'timeout', 'timeout',
                         'ok', 'timeout', 'explicit unavailable', 'ok', 'invalid pin', 'ok', 're-pair'))
        def read():
            outcome = next(sequence)
            if outcome == 'timeout':
                now[0] += 2
                raise node.NodeTimeout('fixture')
            if outcome == 'invalid pin':
                raise ValueError('AI node certificate differs from the paired fingerprint.')
            if outcome == 're-pair':
                service.nodes['msi'] = Mock()
                service._cooler_resources.pop('msi')
                return packet()  # old in-flight response cannot write into new peer's cache
            return {} if outcome == 'explicit unavailable' else packet()
        peer.telemetry.side_effect = read
        samples = []
        def wait(delay):
            sample = ai.AIService.cooler_resources(service)[1]['cpuTemperature']
            samples.append((delay, sample['value'], sample['observedAt']))
            now[0] += delay
            return len(samples) == 13
        service.closed.is_set.return_value = False
        service.closed.wait.side_effect = wait
        with patch.object(ai.time, 'time', side_effect=lambda: now[0]), \
             patch.object(ai.time, 'monotonic', side_effect=lambda: now[0]):
            ai.AIService._poll_cooler_resources(service, 'msi')
        self.assertEqual([row[0] for row in samples], [2, 2, 4, 8, 16, 16, 2, 2, 2, 2, 2, 2, 2])
        self.assertEqual([row[1] for row in samples], [64, 64, None, None, None, None, 64, 64, None, 64, None, 64, None])
        self.assertEqual(samples[0][2], samples[1][2])

    def test_tls_failure_and_explicit_errors_remain_distinct_from_timeout(self):
        args = ('https://MSI:47443', 'a'*64, '/node/v1/rpc')
        for cause, result in [(TimeoutError(), node.NodeTimeout), (ConnectionRefusedError(), node.NodeUnavailable),
                             (ConnectionResetError(), node.NodeUnavailable),
                             (node.socket.gaierror(node.socket.EAI_AGAIN, 'retry'), node.NodeUnavailable),
                             (node.ssl.SSLError('TLS failed'), ValueError), (ValueError('pin mismatch'), ValueError)]:
            with self.subTest(cause=cause), patch.object(node, 'TRANSPORT', None), \
                 patch.object(node, 'PinnedConnection') as connection:
                connection.return_value.connect.side_effect = cause
                with self.assertRaises(result) as captured:
                    node.remote_request(*args)
                self.assertIs(type(captured.exception), result)

    def test_transport_child_preserves_timeout_type(self):
        payload = dict(endpoint='https://MSI:47443', fingerprint='a'*64, path='/node/v1/rpc')
        for error in (node.NodeTimeout('timeout'), node.NodeUnavailable('unavailable'), ValueError('pin mismatch')):
            stdin, stdout = io.BytesIO(json.dumps(payload).encode()), io.BytesIO()
            with self.subTest(error=error), patch.object(sys, 'argv', ['fixture', '--transport-once']), \
                 patch.object(sys, 'stdin', SimpleNamespace(buffer=stdin)), \
                 patch.object(sys, 'stdout', SimpleNamespace(buffer=stdout)), \
                 patch.object(node, 'remote_request', side_effect=error):
                node.main()
            result = json.loads(stdout.getvalue())
            self.assertFalse(result['ok'])
            self.assertEqual(result.get('timeout', False), isinstance(error, node.NodeTimeout))
            self.assertEqual(result.get('connectionUnavailable', False), isinstance(error, node.NodeUnavailable))

    def test_repair_clears_fresh_previous_identity_during_network_backoff(self):
        old_peer, new_peer = Mock(), Mock()
        field = node.telemetry_metric(48, 'reviewed-sensor-publisher', node.utc())
        old_peer.telemetry.side_effect = node.NodeUnavailable('network unreachable')
        service = SimpleNamespace(node_module=node, nodes={'msi': old_peer}, lock=threading.Lock(),
                                  closed=Mock(), _cooler_resources={'msi': {'cpuTemperature': field}},
                                  runtime=SimpleNamespace(demo=False), root=Path('fixture'), refresh=Mock())
        service.closed.is_set.return_value = False
        def replace_pairing(delay):
            self.assertEqual(delay, 2)
            self.assertEqual(ai.AIService.cooler_resources(service)[1]['cpuTemperature'], field)
            with patch.object(node, 'pair_remote', return_value={}), patch.object(node, 'save_credentials'), \
                 patch.object(node, 'RemoteNode', return_value=new_peer):
                ai.AIService.pair(service, dict(endpoint='fixture', fingerprint='fixture', code='fixture'))
            self.assertIs(service.nodes['msi'], new_peer)
            self.assertIsNone(ai.AIService.cooler_resources(service)[1]['cpuTemperature']['value'])
            return True
        service.closed.wait.side_effect = replace_pairing
        ai.AIService._poll_cooler_resources(service, 'msi')


class LocalAiPollingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.now = 1_800_000_000
        self.collector = LocalAiCollector(self.temp.name, clock=lambda: self.now)
        self.collector._http_get_json = Mock(return_value={'models': []})
        self.thread_id = '01912345-abcd-4345-8abc-0123456789ab'
        day = Path(self.temp.name) / 'sessions/2026/11/28'
        day.mkdir(parents=True)
        self.log = day / ('rollout-2026-11-28T14-45-01-' + self.thread_id + '.jsonl')

    def append(self, record):
        with self.log.open('ab') as stream:
            stream.write(json.dumps(record).encode() + b'\n')

    def tick(self):
        self.now += 2
        self.collector.poll()
        return self.collector.snapshot()

    def usage(self, value, observed_at):
        return dict(type='event_msg', timestamp=observed_at, payload=dict(type='token_count',
                    info=dict(last_token_usage={'input_tokens': value}, model_context_window=1024)))

    def test_filename_cursor_and_original_utc_timestamp(self):
        self.append({'type': 'session_meta', 'payload': {'model': 'test:7b', 'model_provider': 'ollama'}})
        stamp = dt.datetime.fromtimestamp(self.now, dt.timezone.utc).isoformat().replace('+00:00','Z')
        self.append(self.usage(31, stamp))
        first = self.tick()
        self.assertEqual(first['session']['id'], self.thread_id)
        self.assertEqual(first['lastUsage'], dict(usedTokens=31, metricBasis='client-context-gauge',
                                                observedAt=stamp, ageSeconds=2))
        self.assertEqual(_parse_iso(stamp), self.now-2)
        for count in (55, 86):
            self.append(self.usage(count, stamp))
            self.assertEqual(self.tick()['lastUsage']['usedTokens'], count)
            self.assertEqual(self.collector._sessions[self.thread_id]['_line_offset'], self.log.stat().st_size)
        self.now += 125
        self.collector._http_get_json.reset_mock()
        self.assertEqual(self.tick()['status'], 'stale')
        self.collector._http_get_json.assert_not_called()

    def test_partial_utf8_and_oversized_lines_do_not_lose_following_usage(self):
        self.append({'type': 'session_meta', 'payload': {'model': 'test:7b', 'model_provider': 'ollama'}})
        self.tick()
        baseline = self.log.stat().st_size
        with self.log.open('ab') as stream:
            stream.write(b'{"note":"\xe2')
        self.tick()
        self.assertEqual(self.collector._sessions[self.thread_id]['_line_offset'], baseline)
        with self.log.open('ab') as stream:
            stream.write(b'\x82\xac"}\n')
            stream.write(b'x' * (self.collector.MAX_READ + 100) + b'\n')
        self.append(self.usage(44, dt.datetime.fromtimestamp(self.now, dt.timezone.utc).isoformat()))
        self.tick()
        self.assertEqual(self.tick()['lastUsage']['usedTokens'], 44)

    def test_no_session_or_usage_skips_runtime(self):
        self.assertEqual(self.tick()['status'], 'no-session')
        self.append({'type': 'event_msg', 'payload': {'type': 'thread_settings_applied',
                    'thread_settings': {'model': 'remote:cloud', 'model_provider_id': 'ollama'}}})
        self.assertEqual(self.tick()['status'], 'no-session')
        self.collector._http_get_json.assert_not_called()

    def test_non_ollama_usage_does_not_trigger_ollama(self):
        self.append({'type': 'session_meta', 'payload': {'model': 'test', 'model_provider': 'openai'}})
        self.append(self.usage(17, dt.datetime.fromtimestamp(self.now, dt.timezone.utc).isoformat()))
        self.assertEqual(self.tick()['status'], 'no-session')
        self.collector._http_get_json.assert_not_called()


if __name__ == '__main__':
    unittest.main()
