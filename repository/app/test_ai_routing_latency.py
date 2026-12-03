"""Sequence timing regressions with synthetic nodes; no model/runtime calls."""
import copy
import datetime as dt
import math
import threading
import time
import unittest
from unittest import mock
import interlinked_ai as ai
import test_ai_routing as routing_tests


class LatencyTests(unittest.TestCase):
    def setUp(self):
        self.fixture = routing_tests.RoutingTests('test_modes_choose_distinct_measured_models')
        self.fixture.setUp()
        self.service = self.fixture.service
        self.node = self.service.nodes['local']
        self.inventory = copy.deepcopy(self.service.hosts['local']['inventory'])
        self.inventory['runtime']['session'] = '101:fixture'
        self.inventory['loadedObservedAt'] = ai.utc()
        self.inventory['loaded'] = [dict(name=name, digest=char*64, context_length=8192)
            for name, char in [('quality','a'),('balanced','b'),('fast','c'),('classifier','d')]]
        self.service.hosts['local']['inventory'] = copy.deepcopy(self.inventory)
        for profile in self.fixture.evidence['profiles']:
            seconds = {'a':6, 'b':4, 'c':1}[profile['modelDigest'][0]]
            profile['timing'] = dict(version='runtime-components-v1', samples=4, fixedSeconds=0,
                inputSecondsPerByte=0, outputSecondsPerToken=seconds/100, outputTokens=100,
                loadSeconds={'a':0,'b':20,'c':30}[profile['modelDigest'][0]])
        self.fixture.save()

    def tearDown(self):
        self.fixture.tearDown()

    def model(self, name='fast'):
        return next(row for row in self.service.models() if row['id'] == name)

    def test_input_and_output_costs_are_separate(self):
        model = self.model()
        profile = copy.deepcopy(self.fixture.evidence['profiles'][2])
        profile['timing'].update(fixedSeconds=2, inputSecondsPerByte=.01, outputSecondsPerToken=.05)
        first = self.service._routing_timing(model, profile, 100, self.fixture.settings)
        second = self.service._routing_timing(model, profile, 200, self.fixture.settings)
        self.assertEqual(second['remainingSeconds']-first['remainingSeconds'], 1)
        self.assertEqual(second['outputSeconds'], first['outputSeconds'])
        self.assertEqual(first['expectedOutputTokens'], 100)
        self.assertNotEqual(first['expectedOutputTokens'], first['outputBudgetTokens'])
        profile['timing']['outputTokens'] = 100000
        capped = self.service._routing_timing(model, profile, 100, self.fixture.settings)
        self.assertEqual(capped['expectedOutputTokens'], model['contextProfile']['responseTokens'])

    def test_queue_uses_captured_settings_and_counts_waiters(self):
        model = self.model()
        with self.service.observations.lock:
            self.service.observations.calls['fixture-1'] = dict(host='local')
            self.service.observations.calls['fixture-2'] = dict(host='local')
        with mock.patch.object(self.service, 'settings_value', side_effect=AssertionError('live settings read')):
            estimate = self.service._routing_timing(model, self.fixture.evidence['profiles'][2], 10, self.fixture.settings)
        self.assertEqual(estimate['queueSeconds'], self.fixture.settings['value']['requestSeconds']*2)
        self.service.observations.calls.clear()

    def test_finite_measurements_cannot_overflow_persisted_estimates(self):
        model = self.model()
        profile = copy.deepcopy(self.fixture.evidence['profiles'][2])
        profile['timing']['inputSecondsPerByte'] = 1e308
        estimate = self.service._routing_timing(model, profile, 100, self.fixture.settings)
        self.assertTrue(math.isfinite(estimate['remainingSeconds']))
        self.assertTrue(estimate['limitedTimingEvidence'])
        self.assertEqual(estimate['timingVersion'], 'invalid_timing')
        profile.pop('timing')
        profile.update(warmSeconds=1e308, inputBytes=1)
        estimate = self.service._routing_timing(model, profile, 100, self.fixture.settings)
        self.assertTrue(math.isfinite(estimate['remainingSeconds']))
        self.assertEqual(estimate['timingVersion'], 'invalid_timing')

    def test_stale_missing_and_wrong_context_never_claim_warmth(self):
        model = self.model()
        self.assertTrue(self.service._routing_residency(model, self.inventory, self.fixture.settings))
        for mutation in ('stale', 'missing', 'context'):
            inventory = copy.deepcopy(self.inventory)
            if mutation == 'stale': inventory['loadedObservedAt'] = (dt.datetime.now(dt.timezone.utc)-dt.timedelta(seconds=10)).isoformat()
            elif mutation == 'missing': inventory.pop('loadedObservedAt')
            else: inventory['loaded'][2]['context_length'] = 16384
            self.assertIsNone(self.service._routing_residency(model, inventory, self.fixture.settings))
        empty = dict(self.inventory, loaded=[])
        self.assertFalse(self.service._routing_residency(model, empty, self.fixture.settings))

    def test_classifier_switch_cost_changes_fast_choice(self):
        after = copy.deepcopy(self.inventory)
        after['loaded'] = [after['loaded'][3]]
        self.node.inventory = lambda **kwargs: copy.deepcopy(after if self.node.calls else self.inventory)
        model, decision = self.service.select_for_request({'text'}, {'routingMode':'fast'}, 'Explain.',
            request_messages=[dict(role='user', content='Explain.')])
        self.assertEqual(model['id'], 'quality')
        estimate = decision['latencyEstimate']
        self.assertFalse(estimate['residency'])
        self.assertAlmostEqual(estimate['sequenceSeconds'], estimate['selectionSeconds']+estimate['remainingSeconds'])
        self.assertEqual(estimate['inputEstimate'], 'assembled_request')
        self.assertEqual(len(self.node.calls), 1)

    def test_both_models_resident_keeps_fast_choice(self):
        self.node.inventory = lambda **kwargs: copy.deepcopy(self.inventory)
        model, decision = self.fixture.select(routingMode='fast')
        self.assertEqual(model['id'], 'fast')
        self.assertTrue(decision['latencyEstimate']['residency'])
        self.assertEqual(decision['latencyEstimate']['loadSeconds'], 0)

    def test_failed_residency_read_does_not_reuse_cached_warm_flag(self):
        def inventory(**kwargs):
            if self.node.calls: raise OSError('synthetic observation failure')
            return copy.deepcopy(self.inventory)
        self.node.inventory = inventory
        _, decision = self.fixture.select(routingMode='fast')
        self.assertFalse(decision['fallback'])
        self.assertEqual(decision['residencyObservation']['status'], 'unavailable')
        self.assertIsNone(decision['latencyEstimate']['residency'])
        self.assertTrue(decision['latencyEstimate']['limitedTimingEvidence'])

    def test_observed_policy_drift_stops_before_answer(self):
        def inventory(**kwargs):
            result = copy.deepcopy(self.inventory)
            if self.node.calls: result['inferencePolicySha256'] = 'f'*64
            return result
        self.node.inventory = inventory
        with self.assertRaisesRegex(ValueError, 'policy changed during routing'):
            self.fixture.select()
        self.assertEqual(len(self.node.calls), 1)

    def test_cancel_and_deadline_during_residency_read_stop(self):
        event = threading.Event()
        def inventory(**kwargs):
            if self.node.calls: event.set()
            return copy.deepcopy(self.inventory)
        self.node.inventory = inventory
        with self.assertRaisesRegex(ValueError, 'cancelled'):
            self.service.select_for_request({'text'}, {}, 'Explain.', cancel_event=event)
        with self.assertRaisesRegex(ValueError, 'deadline'):
            self.service._observe_after_classifier(self.model(), self.fixture.settings, threading.Event(), time.monotonic()-1)

    def test_observation_over_its_bound_is_unavailable(self):
        model = self.service._routing_model(self.model('classifier'))
        self.node.inventory = lambda **kwargs: copy.deepcopy(self.inventory)
        clock = iter([0, 6, 6])
        with mock.patch.object(self.service, '_routing_guard'), mock.patch.object(ai.time, 'monotonic', side_effect=lambda: next(clock)):
            inventory, observation = self.service._observe_after_classifier(model, self.fixture.settings, threading.Event(), None)
        self.assertIsNone(inventory)
        self.assertEqual(observation['status'], 'unavailable')

    def test_slot_released_before_observation_and_answer(self):
        observed = []
        def inventory(**kwargs):
            if self.node.calls and not observed:
                observed.append(True)
                self.assertFalse(self.service.slots['local'].locked())
            return copy.deepcopy(self.inventory)
        self.node.inventory = inventory
        model, _ = self.fixture.select()
        result = self.service.infer(model, [dict(role='user',content='Explain.')])
        self.assertEqual(result['content'], 'A grounded reply.')
        self.assertEqual(observed, [True])
        self.assertFalse(self.service.slots['local'].locked())

    def test_manual_bypasses_sequence_and_old_timing_is_labelled(self):
        self.node.inventory = mock.Mock(side_effect=AssertionError('manual classification observation'))
        model, decision = self.fixture.select(model='fast')
        self.assertEqual(decision['mode'], 'manual')
        self.assertNotIn('residencyObservation', decision)
        profile = dict(self.fixture.evidence['profiles'][2]); profile.pop('timing')
        estimate = self.service._routing_timing(model, profile, 100, self.fixture.settings)
        self.assertTrue(estimate['limitedTimingEvidence'])
        self.assertIsNone(estimate['expectedOutputTokens'])


if __name__ == '__main__': unittest.main()
