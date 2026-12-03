"""Exercise the release coordinator using only synthetic, in-memory hosts."""
import copy
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'desktop-app'))
import interlinked_ai as ai
import interlinked_ai_node as node_module

DIGEST = 'd' * 64


def packet(loaded=(), requests=()):
    return dict(coverage='interlinked-node', loaded=list(loaded), requests=list(requests))


class CoordinatorModelTests(unittest.TestCase):
    def setUp(self):
        self.service = object.__new__(ai.AIService)
        self.service.runtime = SimpleNamespace(demo=False)
        self.service.lock = threading.RLock()
        self.service.nodes = {}
        self.service.node_module = node_module
        self.service._model_samples = {}
        self.service.observations = ai.AIObservations()
        self.service.closed = Mock()
        self.service.closed.is_set.return_value = False
        self.service.closed.wait.return_value = True
        self.clock = [100.0]
        self.timer = patch.object(ai.time, 'monotonic', side_effect=lambda: self.clock[0])
        self.timer.start()
        self.addCleanup(self.timer.stop)

    def sample(self, host, data):
        node = Mock()
        node.model_observation.return_value = copy.deepcopy(data)
        self.service.nodes[host] = node
        self.service._poll_cooler_models(host)
        node.model_observation.assert_called_once_with()
        node.inventory.assert_not_called()

    def hosts(self):
        return {r['id']: r for r in self.service.observation_summary()['hosts']}

    def test_separate_hosts_and_residency_transitions_without_refresh(self):
        m = dict(name='same:4b', digest='a' * 64)
        self.assertEqual(self.hosts()['msi']['residencyStatus'], 'unavailable')
        self.sample('local', packet([m]))
        self.sample('msi', packet([m], [dict(modelId=m['name'], digest=m['digest'], phase='in_flight')]))
        local, msi = self.hosts().values()
        self.assertEqual(local['loadedModels'], msi['loadedModels'])
        self.assertEqual(local['modelRequests'], [])
        self.assertEqual(msi['modelRequests'][0]['phase'], 'in_flight')
        self.assertIsNone(msi['runningCount'])
        self.sample('local', packet())
        local, msi = self.hosts().values()
        self.assertEqual((local['residencyStatus'], local['loadedModels'], local['additionalLoadedCount']), ('fresh', [], 0))
        self.assertEqual(len(msi['loadedModels']), 1)
        self.assertEqual((msi['requestStatus'], msi['requestCoverage']), ('observed', 'interlinked-node'))

    def test_queued_and_confirmed_requests_distinct_from_coordinator_sent(self):
        node_request = dict(modelId='fixture', digest=DIGEST, phase='queued', secret='PRIVATE')
        self.sample('local', packet([], [node_request]))
        call = self.service.observations.call_start(None, dict(host='local', id='fixture', digest=DIGEST))
        self.service.observations.request(call)
        host = self.hosts()['local']
        self.assertTrue(self.service.observation_summary()['activeCalls'])
        self.assertEqual((host['queuedCount'], host['runningCount']), (1, 0))
        self.assertNotIn('activeModel', host)
        self.assertNotIn('secret', host['modelRequests'][0])
        node_request['phase'] = 'running'
        self.sample('local', packet([], [node_request]))
        host = self.hosts()['local']
        self.assertEqual((host['queuedCount'], host['runningCount']), (0, 1))
        self.assertEqual(host['activeModel'], dict(id='fixture', digest=DIGEST))
        self.assertEqual(host['loadedModels'], [])

    def test_failures_and_malformed_results_never_confirm_empty_or_hold_old_models(self):
        m = dict(name='prior', digest=DIGEST)
        for bad_result in (None, {}, dict(coverage='interlinked-node', requests=[]),
                           packet([None]), packet([dict(name='', digest=DIGEST)]),
                           packet([], [dict(modelId='x', digest=DIGEST, phase='finished')])):
            with self.subTest(bad_result=bad_result):
                self.sample('local', packet([m]))
                self.sample('local', bad_result)
                host = self.hosts()['local']
                self.assertEqual((host['available'], host['residencyStatus'], host['requestStatus']),
                                 (False, 'unavailable', 'unavailable'))
                self.assertEqual(host['loadedModels'], [])
        self.sample('local', packet([m]))
        self.service.nodes['local'].model_observation.side_effect = TimeoutError()
        self.service._poll_cooler_models('local')
        self.assertIsNone(self.hosts()['local']['runningCount'])
        self.sample('local', packet([m]))
        self.assertEqual(self.hosts()['local']['residencyStatus'], 'fresh')

    def test_age_measured_from_before_rpc_and_expires_without_another_poll(self):
        def read():
            self.clock[0] += 3
            return packet([dict(name='prior', digest=DIGEST)])
        self.service.nodes['local'] = SimpleNamespace(model_observation=read)
        self.service._poll_cooler_models('local')
        self.assertEqual(self.hosts()['local']['residencyStatus'], 'fresh')
        self.clock[0] += 2.01
        host = self.hosts()['local']
        self.assertEqual(host['residencyStatus'], 'unavailable')
        self.assertEqual(host['modelRequests'], [])
        self.assertEqual(host['loadedModels'], [])
        self.assertIsNotNone(host['observedAt'])
        def delayed_read():
            self.clock[0] += 6
            return packet()
        self.service.nodes['local'] = SimpleNamespace(model_observation=delayed_read)
        self.service._poll_cooler_models('local')
        self.assertEqual(self.hosts()['local']['residencyStatus'], 'unavailable')

    def test_repair_rejects_late_peer_response_and_old_peer_fails_closed(self):
        self.service._cooler_resources = {}
        self.service.root = Path('unused')
        new_peer = SimpleNamespace()
        self.service.node_module = SimpleNamespace(clean_model_observation=node_module.clean_model_observation,
                                                   pair_remote=Mock(return_value={}), save_credentials=Mock(),
                                                   RemoteNode=Mock(return_value=new_peer))
        self.service.refresh = Mock()
        self.sample('msi', packet([dict(name='prior', digest=DIGEST)]))
        def replace_peer():
            self.service.pair(dict(endpoint='fixture', fingerprint='fixture', code='fixture'))
            return packet([dict(name='late', digest='a' * 64)])
        self.service.nodes['msi'].model_observation.side_effect = replace_peer
        self.service._poll_cooler_models('msi')
        self.assertIs(self.service.nodes['msi'], new_peer)
        self.assertEqual(self.hosts()['msi']['loadedModels'], [])
        self.service._poll_cooler_models('msi')
        host = self.hosts()['msi']
        self.assertEqual((host['residencyStatus'], host['requestStatus']), ('unavailable', 'unavailable'))

    def test_inventory_overflow_cannot_imply_absence_in_rendered_subset(self):
        self.sample('local', packet([dict(name=f'model-{i}', digest=f'{i:064x}') for i in range(40)]))
        host = self.hosts()['local']
        self.assertEqual((len(host['loadedModels']), host['additionalLoadedCount']), (32, 8))

    def test_authenticated_legacy_inventory_requests_unknown_and_no_remote_clock_dependency(self):
        peer = Mock()
        peer.model_observation.side_effect = ValueError('Unsupported RPC operation.')
        self.service.nodes['msi'] = peer
        # Installed legacy node has no loadedObservedAt and a host-wide busy flag.
        peer.inventory.return_value = dict(loaded=[dict(name='legacy', digest=DIGEST)], busy=True)
        self.service._poll_cooler_models('msi')
        peer.inventory.assert_called_once_with(timeout=3)
        host = self.hosts()['msi']
        self.assertEqual(host['loadedModels'], [dict(id='legacy', digest=DIGEST)])
        self.assertEqual((host['residencyStatus'], host['requestStatus'], host['runningCount']),
                         ('fresh', 'unavailable', None))
        self.assertNotIn('lastLoadedModels', host)
        self.clock[0] += 5.1
        host = self.hosts()['msi']
        self.assertEqual((host['residencyStatus'], host['loadedModels']), ('unavailable', []))
        self.assertEqual(host['lastLoadedModels'], [dict(id='legacy', digest=DIGEST)])
        self.assertEqual(host['lastResidencyAt'], host['observedAt'])
        self.assertEqual(host['lastAdditionalLoadedCount'], 0)
        peer.inventory.return_value = dict(loaded=[], busy=False)
        self.service._poll_cooler_models('msi')
        self.assertEqual(self.hosts()['msi']['residencyStatus'], 'fresh')
        self.assertEqual(self.hosts()['msi']['requestStatus'], 'unavailable')
        self.clock[0] += 10
        self.assertEqual(self.hosts()['msi']['lastLoadedModels'], [])
        self.clock[0] += 20.1
        self.assertNotIn('lastLoadedModels', self.hosts()['msi'])

    def test_failure_immediately_clears_historical_legacy_evidence(self):
        peer = Mock()
        peer.model_observation.side_effect = ValueError('Unsupported RPC operation.')
        peer.inventory.return_value = dict(loaded=[dict(name='prior', digest=DIGEST)])
        self.service.nodes['msi'] = peer
        self.service._poll_cooler_models('msi')
        self.clock[0] += 6
        self.assertIn('lastLoadedModels', self.hosts()['msi'])
        peer.inventory.side_effect = TimeoutError()
        self.service._poll_cooler_models('msi')
        self.assertNotIn('lastLoadedModels', self.hosts()['msi'])

    def test_legacy_inventory_only_on_exact_compatibility_signal_and_quick_complete_result(self):
        peer = Mock()
        self.service.nodes['msi'] = peer
        for problem in (TimeoutError(), ValueError('AI node certificate differs from the paired fingerprint.')):
            peer.model_observation.side_effect = problem
            self.service._poll_cooler_models('msi')
            peer.inventory.assert_not_called()
            self.assertEqual(self.hosts()['msi']['residencyStatus'], 'unavailable')
        peer.model_observation.side_effect = ValueError('Unsupported RPC operation.')
        for invalid in (dict(models=[]), dict(loaded=None), dict(loaded=[dict(name='bad', digest='bad')])):
            peer.inventory.return_value = invalid
            self.service._poll_cooler_models('msi')
            self.assertEqual(self.hosts()['msi']['residencyStatus'], 'unavailable')
        def delayed_legacy(**kwargs):
            self.clock[0] += 6
            return dict(loaded=[])
        peer.inventory.side_effect = delayed_legacy
        self.service._poll_cooler_models('msi')
        self.assertEqual(self.hosts()['msi']['residencyStatus'], 'unavailable')

    def test_legacy_backoff_reprobes_after_upgrade(self):
        peer = Mock()
        peer.model_observation.side_effect = [ValueError('Unsupported RPC operation.'), packet()]
        peer.inventory.return_value = dict(loaded=[])
        self.service.nodes['msi'] = peer
        observations = []
        def wait(seconds):
            observations.append((seconds, self.hosts()['msi']['requestStatus']))
            self.clock[0] += seconds
            return len(observations) >= 5
        self.service.closed.wait.side_effect = wait
        self.service._poll_cooler_models('msi')
        self.assertEqual(peer.inventory.call_count, 4)
        self.assertEqual(peer.model_observation.call_count, 2)
        self.assertEqual(observations, [(15, 'unavailable')] * 4 + [(2, 'observed')])

    def test_demo_never_requires_host_pollers(self):
        self.service.runtime.demo = True
        self.service.hosts = {'local': dict(available=True, refreshed=time.time(),
            inventory=dict(loaded=[dict(name='fixture', digest='abc')]))}
        host = self.hosts()['local']
        self.assertEqual(host['loadedModels'], [dict(id='fixture', digest='abc')])
        self.assertNotIn('modelObservationVersion', host)


if __name__ == '__main__':
    unittest.main()
