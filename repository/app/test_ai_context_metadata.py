"""Synthetic coordinator/bridge metadata: context acceptance is not quality.

Use a real owned ConfigStore in TemporaryDirectory and the integration fixture's
fake node. These attestations are test inputs, never installed-model evidence.
Only the fixture module is imported, so unittest does not discover its TestCase
as an additional suite in this file. No real model, node, browser or transport.
"""
from copy import deepcopy
import json
import unittest

import interlinked_ai_bridge as bridge
import test_ai_context_integration as integration


FINGERPRINT_FIELDS = {
    'host', 'modelTag', 'modelDigest', 'runtimeVersion', 'policySha256',
    'contextTokens', 'responseTokens',
}


class ContextMetadata(unittest.TestCase):
    def setUp(self):
        self.fixture = integration.ContextIntegration()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.service = self.fixture.service
        self.node = self.fixture.node

    def two_profiles(self):
        self.fixture.seed_profiles(
            self.fixture.make_profile('small', 8192),
            self.fixture.make_profile('large', 65536),
            self.fixture.make_profile('other-host', 32768,
                                      identity=dict(integration.IDENTITY, host='msi')),
            self.fixture.make_profile('other-alias', 49152,
                                      identity=dict(integration.IDENTITY, modelTag='fixture:alias')),
            integration.profile('fixed-history', 16384, 4096, validated=True,
                                identity=integration.IDENTITY, purpose='history_v1'),
        )
        self.fixture.calibrate('small')
        return self.service.models()[0]

    def assert_current_fingerprints(self, rows):
        for row in rows:
            self.assertEqual(set(row), {'qualificationFingerprint', 'verified', 'scores'})
            fingerprint = row['qualificationFingerprint']
            self.assertEqual(set(fingerprint), FINGERPRINT_FIELDS)
            self.assertEqual(
                {key: fingerprint[key] for key in integration.IDENTITY},
                integration.IDENTITY,
            )
            self.assertEqual(fingerprint['responseTokens'], 2048)

    def test_8k_pass_and_64k_unqualified_are_distinct_exact_bindings(self):
        model = self.two_profiles()
        before = len(self.node.wire)
        rows = model['qualificationProfiles']
        self.assert_current_fingerprints(rows)
        self.assertEqual(len(rows), 2)
        by_context = {row['qualificationFingerprint']['contextTokens']: row for row in rows}
        self.assertEqual(set(by_context), {8192, 65536})
        self.assertTrue(by_context[8192]['verified']['text'])
        self.assertGreater(by_context[8192]['scores']['text'], 0)
        self.assertEqual(by_context[65536]['verified'], {})
        self.assertEqual(by_context[65536]['scores'], {})
        self.assertEqual(model['qualificationFingerprint'], by_context[8192]['qualificationFingerprint'])
        self.assertEqual(model['contextProfile']['ceilingTokens'], 65536)
        # A memory-validated ceiling remains distinct from capability calibration.
        self.assertTrue(model['contextProfile']['memoryValidated'])
        self.assertEqual(len(self.node.wire), before)
        self.assertLessEqual(len(rows), len(self.service.context_status()['value']['profiles']))

    def test_bridge_retains_bounded_metadata_without_private_trials(self):
        model = self.two_profiles()
        private_path = str(self.fixture.root / 'private-fixture' / 'source.txt')
        sentinel = 'PRIVATE_RAW_FIXTURE_MUST_NOT_LEAVE_COORDINATOR'
        model['privatePath'] = private_path
        model['rawFixture'] = {'prompt': sentinel}
        model['trials']['text']['privatePath'] = private_path
        model['trials']['text']['rawFixture'] = sentinel
        before = len(self.node.wire)
        reduced = bridge.model_summary(model)
        self.assertEqual(reduced['qualificationProfiles'], model['qualificationProfiles'])
        self.assert_current_fingerprints(reduced['qualificationProfiles'])
        self.assertNotIn('trials', reduced)
        encoded = json.dumps(reduced)
        self.assertNotIn(sentinel, encoded)
        self.assertNotIn(private_path, encoded)
        self.assertNotIn(json.dumps(private_path), encoded)
        self.assertNotIn('rawFixture', encoded)
        self.assertNotIn('privatePath', encoded)
        self.assertLessEqual(len(reduced['qualificationProfiles']), 512)
        # The projection cannot mutate the coordinator's retained observation.
        small = next(row for row in reduced['qualificationProfiles']
                     if row['qualificationFingerprint']['contextTokens'] == 8192)
        small['verified']['text'] = False
        original = next(row for row in model['qualificationProfiles']
                        if row['qualificationFingerprint']['contextTokens'] == 8192)
        self.assertTrue(original['verified']['text'])
        self.assertEqual(len(self.node.wire), before)

    def test_changed_runtime_session_excludes_stale_validated_metadata(self):
        self.two_profiles()
        before = len(self.node.wire)
        self.node.session = 'fixture-server-pid:restarted-session'
        self.service.refresh()
        model = self.service.models()[0]
        self.assertIsNone(model['qualificationFingerprint'])
        self.assertIsNone(model['contextProfile'])
        self.assertEqual(model['qualificationProfiles'], [])
        self.assertEqual(model['verified'], {})
        self.assertIn('session changed', model['contextError'].lower())
        reduced = bridge.model_summary(model)
        self.assertEqual(reduced['qualificationProfiles'], [])
        self.assertEqual(reduced['contextError'], model['contextError'])
        self.assertEqual(len(self.node.wire), before)

    def test_configured_only_preserves_legacy_fingerprint_not_candidate(self):
        self.fixture.calibrate()
        original = deepcopy(self.service.models()[0]['qualificationFingerprint'])
        self.fixture.post_candidates(integration.registry(
            self.fixture.make_profile('pending-large', 65536, validated=False),
        ))
        self.assertTrue((self.service.root / 'context-profiles.json').is_file())
        before = len(self.node.wire)
        model = self.service.models()[0]
        self.assertEqual(model['qualificationFingerprint'], original)
        self.assertEqual(set(original), FINGERPRINT_FIELDS)
        self.assertEqual(original['contextTokens'], 8192)
        self.assertTrue(model['verified']['text'])
        selection = model['contextProfile']
        self.assertEqual(selection['status'], 'legacy_pending_candidates')
        self.assertTrue(selection['legacy'])
        self.assertFalse(selection['memoryValidated'])
        self.assertIsNone(selection['profileId'])
        self.assertIsNone(selection['ceilingTokens'])
        self.assertEqual(selection['configuredCeilingTokens'], 65536)
        rows = model['qualificationProfiles']
        self.assert_current_fingerprints(rows)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['qualificationFingerprint'], original)
        self.assertTrue(rows[0]['verified']['text'])
        self.assertNotIn(65536, [row['qualificationFingerprint']['contextTokens'] for row in rows])
        self.assertEqual(bridge.model_summary(model)['qualificationProfiles'], rows)
        self.assertEqual(len(self.node.wire), before)


if __name__ == '__main__':
    unittest.main()
