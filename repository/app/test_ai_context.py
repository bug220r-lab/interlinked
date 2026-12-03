"""Pure context policy tests; no model, service, filesystem state, or network."""
from copy import deepcopy
import unittest

import interlinked_ai_context as context


IDENTITY = dict(host='local', modelTag='fixture:exact', modelDigest='a'*64,
                runtimeVersion='fixture-runtime-1', policySha256=None)
LEGACY = dict(contextTokens=8192, responseTokens=6144, requestSeconds=180,
              queueSeconds=600, disabledModels=[], speakReplies=False)


def profile(name, tokens=8192, output=2048, *, validated=False, preferred=False,
            identity=None, purpose='ordinary', placement='gpu'):
    row = dict(id=name, identity=deepcopy(identity or IDENTITY), purpose=purpose,
               contextTokens=tokens, responseTokens=output,
               status='validated' if validated else 'configured', preferred=preferred, evidence=None)
    if validated:
        observed = dict(observedMinimum=4*1024**3, requiredMinimum=1024**3)
        row['evidence'] = dict(format=context.EVIDENCE_FORMAT,
            profileFingerprint=context.profile_fingerprint(row), rawEvidenceSha256='b'*64,
            runtimeSession='fixture-server-pid:start-ticks-1',
            complete=True, passed=True, declaredContextTokens=131072,
            measuredCeilingTokens=tokens, filledInputTokens=tokens-output,
            generatedTokens=output, coldRuns=1, warmRuns=3,
            observedAt='2026-11-03T00:00:00+00:00', placement=placement,
            concurrencyPolicy='Synthetic host fixture; one inference, normal desktop retained',
            loadRequirements=dict(ramBytes=2*1024**3, commitBytes=3*1024**3,
                                  vramBytes=0 if placement == 'cpu' else 6*1024**3),
            headroom=dict(unit='bytes', samples=20, sourceSha256='c'*64,
                          ram=deepcopy(observed), commit=deepcopy(observed),
                          vram=None if placement == 'cpu' else deepcopy(observed)))
    return row


def registry(*rows):
    return dict(format=context.FORMAT, profiles=list(rows))


def resolve(value, size=100, purpose='ordinary', identity=None, **kwargs):
    return context.resolve_profile(value, 'revision-1', identity or IDENTITY, purpose,
                                   size, LEGACY, 131072, **kwargs)


class LegacyAndIdentity(unittest.TestCase):
    def test_empty_registry_preserves_legacy_budgets_and_exact_qualification(self):
        row = resolve(context.empty_registry(), 1536)
        self.assertEqual((row['contextTokens'], row['responseTokens'], row['inputBudgetBytes']), (8192,6144,1536))
        self.assertTrue(row['legacy'])
        self.assertFalse(row['memoryValidated'])
        self.assertIsNone(row['ceilingTokens'])
        self.assertEqual(row['qualificationFingerprint'], dict(IDENTITY, contextTokens=8192, responseTokens=6144))
        with self.assertRaisesRegex(ValueError, 'input budget'):
            resolve(context.empty_registry(), 1537)

    def test_legacy_history_and_routing_keep_protocol_budgets(self):
        history = resolve(context.empty_registry(), purpose='history_v1')
        routing = resolve(context.empty_registry(), purpose='routing_v1')
        self.assertEqual((history['contextTokens'],history['responseTokens']), (16384,4096))
        self.assertEqual((routing['contextTokens'],routing['responseTokens']), (8192,512))
        with self.assertRaisesRegex(ValueError, 'separate pipeline'):
            resolve(context.empty_registry(), purpose='embedding_v1')

    def test_partial_registry_does_not_change_unrelated_host_tag_or_purpose(self):
        value = registry(profile('other-host', identity=dict(IDENTITY,host='msi')))
        self.assertTrue(resolve(value)['legacy'])
        value = registry(profile('other-tag', identity=dict(IDENTITY,modelTag='fixture:alias')))
        self.assertTrue(resolve(value)['legacy'])
        value = registry(profile('history',16384,4096,purpose='history_v1'))
        self.assertTrue(resolve(value)['legacy'])

    def test_same_binding_stale_digest_runtime_or_policy_fails_closed(self):
        for field, changed in [('modelDigest','d'*64),('runtimeVersion','different'),('policySha256','e'*64)]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'stale digest/runtime/policy'):
                resolve(registry(profile('stale',identity=dict(IDENTITY,**{field:changed}))))
        identity = deepcopy(IDENTITY);identity.pop('policySha256')
        with self.assertRaisesRegex(ValueError, 'explicit policy'):
            resolve(context.empty_registry(), identity=identity)

    def test_model_declared_limit_is_enforced_without_silent_downsize(self):
        with self.assertRaisesRegex(ValueError, 'declared'):
            context.resolve_profile(context.empty_registry(),'r',IDENTITY,'ordinary',10,LEGACY,4096)
        with self.assertRaisesRegex(ValueError, 'declared'):
            context.resolve_profile(registry(profile('large',65536,validated=True)),'r',IDENTITY,'ordinary',10,LEGACY,32768)

    def test_unknown_declared_limit_preserves_only_legacy_compatibility(self):
        legacy=context.resolve_profile(context.empty_registry(),'r',IDENTITY,'ordinary',100,LEGACY,None)
        self.assertEqual((legacy['contextTokens'],legacy['responseTokens']),(8192,6144))
        self.assertIsNone(legacy['declaredContextTokens'])
        self.assertFalse(legacy['declaredContextVerified'])
        self.assertFalse(legacy['memoryValidated'])
        unrelated=registry(profile('msi',identity=dict(IDENTITY,host='msi')))
        self.assertTrue(context.resolve_profile(unrelated,'r',IDENTITY,'ordinary',100,LEGACY,None)['legacy'])
        for value in (registry(profile('candidate')),registry(profile('tested',validated=True))):
            with self.subTest(value=value),self.assertRaisesRegex(ValueError,'currently verified'):
                context.resolve_profile(value,'r',IDENTITY,'ordinary',100,LEGACY,None)

    def test_text_profiles_do_not_qualify_vision_or_control_compatible_audio(self):
        value=registry(profile('text',65536,validated=True))
        vision=resolve(value,100,purpose='vision')
        audio=resolve(value,100,purpose='audio_compat')
        self.assertEqual((vision['contextTokens'],vision['responseTokens']),(8192,6144))
        self.assertTrue(vision['legacy'])
        self.assertTrue(audio['legacy'])
        self.assertFalse(audio['nativeContextControl'])
        self.assertEqual(audio['qualificationFingerprint'],vision['qualificationFingerprint'])
        with self.assertRaisesRegex(ValueError,'compatible audio'):
            context.validate_registry(registry(profile('audio',purpose='audio_compat')))
        value=registry(profile('vision',65536,validated=True,purpose='vision'))
        self.assertEqual(resolve(value,100,purpose='vision')['contextTokens'],65536)
        self.assertTrue(resolve(value,100,purpose='ordinary')['legacy'])


class Selection(unittest.TestCase):
    def setUp(self):
        self.value = registry(profile('small',validated=True),
                              profile('medium',16384,validated=True,preferred=True),
                              profile('large',65536,validated=True), profile('candidate',131072))

    def test_smallest_fitting_profile_and_ceiling_are_distinct(self):
        small = resolve(self.value,100)
        medium = resolve(self.value,6000)
        large = resolve(self.value,60000)
        self.assertEqual([small['profileId'],medium['profileId'],large['profileId']],['small','medium','large'])
        self.assertEqual(small['ceilingTokens'],65536)
        self.assertEqual(small['configuredCeilingTokens'],131072)
        self.assertTrue(large['memoryValidated'])
        with self.assertRaisesRegex(ValueError,'No validated'):
            resolve(self.value,70000)

    def test_zero_bytes_uses_preferred_then_highest_validated_not_candidate(self):
        self.assertEqual(resolve(self.value,0)['profileId'],'medium')
        self.value['profiles'][1]['preferred']=False
        self.assertEqual(resolve(self.value,0)['profileId'],'large')

    def test_candidate_is_only_explicit_and_never_claims_memory_validation(self):
        with self.assertRaisesRegex(ValueError,'administrative trial'):
            resolve(self.value,100,profile_id='candidate')
        with self.assertRaisesRegex(ValueError,'exact administrative'):
            resolve(self.value,100,allow_candidate=True)
        row=resolve(self.value,100,profile_id='candidate',allow_candidate=True)
        self.assertEqual(row['status'],'configured_candidate')
        self.assertFalse(row['memoryValidated'])
        self.assertEqual(row['ceilingTokens'],65536)
        self.assertEqual(resolve(registry(profile('only-candidate')),100)['status'],'legacy_pending_candidates')

    def test_staged_candidates_preserve_legacy_without_selecting_or_enlarging(self):
        value=registry(profile('staged',65536,6144))
        baseline=resolve(context.empty_registry(),100)
        pending=resolve(value,100)
        self.assertEqual(pending['status'],'legacy_pending_candidates')
        self.assertIsNone(pending['profileId'])
        self.assertFalse(pending['memoryValidated'])
        self.assertEqual(pending['qualificationFingerprint'],baseline['qualificationFingerprint'])
        self.assertEqual(pending['configuredCeilingTokens'],65536)
        self.assertIsNone(pending['ceilingTokens'])
        with self.assertRaisesRegex(ValueError,'legacy conservative'):
            resolve(value,1537)
        trial=resolve(value,58000,profile_id='staged',allow_candidate=True)
        self.assertEqual(trial['contextTokens'],65536)
        self.assertFalse(trial['memoryValidated'])

    def test_validated_rows_are_not_silently_downgraded_to_legacy(self):
        value=registry(profile('tested-short-output',validated=True),profile('staged-long-output',16384,6144))
        with self.assertRaisesRegex(ValueError,'No validated'):
            resolve(value,100,minimum_response_tokens=6144)

    def test_manual_model_identity_and_profile_are_exact(self):
        with self.assertRaisesRegex(ValueError,'does not bind'):
            resolve(self.value,100,identity=dict(IDENTITY,host='msi'),profile_id='small')
        with self.assertRaisesRegex(ValueError,'does not bind'):
            resolve(self.value,100,profile_id='unknown')
        self.assertEqual(resolve(self.value,100,profile_id='large')['contextTokens'],65536)

    def test_task_output_floor_filters_profiles_without_enlargement(self):
        value=registry(profile('short',8192,2048,validated=True),profile('long',16384,6144,validated=True))
        self.assertEqual(resolve(value,100,minimum_response_tokens=6144)['profileId'],'long')
        self.assertEqual(resolve(value,100,minimum_response_tokens=6144)['ceilingTokens'],16384)
        with self.assertRaisesRegex(ValueError,'No validated'):
            resolve(value,100,minimum_response_tokens=8192)

    def test_purpose_aliases_share_existing_qualification_identity(self):
        expected=resolve(self.value,100,'analysis')['qualificationFingerprint']
        for purpose in ('assistant','coding','tools','worker','reviewer','buddy'):
            self.assertEqual(resolve(self.value,100,purpose)['qualificationFingerprint'],expected)
        self.assertEqual(context.list_profiles(self.value,IDENTITY,'coding'), self.value['profiles'])

    def test_queue_binds_revision_and_profile_but_unrelated_quality_identity_survives(self):
        selection=resolve(self.value,100)
        with self.assertRaisesRegex(ValueError,'registry changed'):
            context.assert_selection_current(selection,self.value,'revision-2')
        edited=deepcopy(self.value);edited['profiles'][2]['preferred']=False
        self.assertEqual(resolve(edited,100)['qualificationFingerprint'],selection['qualificationFingerprint'])
        changed=deepcopy(self.value);changed['profiles'][0]['contextTokens']=12288
        changed['profiles'][0]['evidence']['profileFingerprint']=context.profile_fingerprint(changed['profiles'][0])
        changed['profiles'][0]['evidence']['measuredCeilingTokens']=12288
        changed['profiles'][0]['evidence']['filledInputTokens']=10240
        with self.assertRaisesRegex(ValueError,'profile changed'):
            context.assert_selection_current(selection,changed,'revision-1')
        self.assertEqual(context.assert_selection_current(selection,self.value,'revision-1'),selection)


class StrictEvidence(unittest.TestCase):
    def test_strict_schema_bounds_and_boolean_numeric_rejections(self):
        edits=[lambda r:r.update(extra=True), lambda r:r.update(contextTokens=True),
               lambda r:r.update(contextTokens=context.MAX_CONTEXT_TOKENS+1),
               lambda r:r.update(responseTokens=8193),lambda r:r.update(contextTokens=2048,responseTokens=2048),
               lambda r:r.update(purpose='analysis')]
        for edit in edits:
            row=profile('bad');edit(row)
            with self.subTest(row=row),self.assertRaises(ValueError):context.validate_registry(registry(row))
        value=registry(profile('a'));value['extra']=True
        with self.assertRaises(ValueError):context.validate_registry(value)
        with self.assertRaises(ValueError):context.validate_registry(registry(profile('same'),profile('same',16384)))
        with self.assertRaises(ValueError):context.validate_registry(registry(profile('a'),profile('b')))

    def test_history_and_routing_profiles_cannot_reinterpret_old_contract(self):
        with self.assertRaisesRegex(ValueError,'history_v1'):
            context.validate_registry(registry(profile('history',32768,4096,purpose='history_v1')))
        with self.assertRaisesRegex(ValueError,'routing_v1'):
            context.validate_registry(registry(profile('routing',8192,2048,purpose='routing_v1')))
        self.assertEqual(context.validate_registry(registry(profile('history',16384,4096,purpose='history_v1')))['profiles'][0]['contextTokens'],16384)

    def test_configured_cannot_masquerade_as_validated_or_duplicate_preferred(self):
        row=profile('candidate');row['evidence']={'complete':True}
        with self.assertRaisesRegex(ValueError,'cannot carry'):
            context.validate_registry(registry(row))
        with self.assertRaisesRegex(ValueError,'Multiple preferred'):
            context.validate_registry(registry(profile('a',preferred=True),profile('b',16384,preferred=True)))

    def test_resource_evidence_rejects_missing_raw_binding_units_or_headroom(self):
        changes=[lambda e:e.update(rawEvidenceSha256='bad'),lambda e:e.update(complete=False),
                 lambda e:e.update(profileFingerprint='d'*64),lambda e:e['headroom'].update(unit='MiB'),
                 lambda e:e['headroom']['ram'].update(observedMinimum=0),lambda e:e['headroom'].update(vram=None),
                 lambda e:e.update(coldRuns=0),lambda e:e.update(warmRuns=2),
                 lambda e:e.update(filledInputTokens=100),lambda e:e.update(measuredCeilingTokens=16384),
                 lambda e:e.update(observedAt='2026-11-03T00:00:00')]
        for change in changes:
            row=profile('evidence',validated=True);change(row['evidence'])
            with self.subTest(evidence=row['evidence']),self.assertRaises(ValueError):context.validate_registry(registry(row))

    def test_cpu_resource_evidence_and_fingerprint_are_stable_but_not_global(self):
        row=profile('cpu',validated=True,placement='cpu')
        value=context.validate_registry(registry(row))
        fingerprint=context.profile_fingerprint(row)
        row['preferred']=True
        self.assertEqual(context.profile_fingerprint(row),fingerprint)
        row['responseTokens']=1024
        self.assertNotEqual(context.profile_fingerprint(row),fingerprint)
        with self.assertRaisesRegex(ValueError,'belongs to another'):
            context.validate_registry(registry(row))
        value['profiles'][0]['identity']['modelTag']='changed-copy'
        self.assertEqual(row['identity'],IDENTITY)

    def test_incremental_load_requirements_are_required_and_placement_specific(self):
        for change in (lambda e:e.pop('loadRequirements'),
                       lambda e:e['loadRequirements'].update(ramBytes=0),
                       lambda e:e['loadRequirements'].update(commitBytes=True),
                       lambda e:e['loadRequirements'].update(vramBytes=0),
                       lambda e:e['loadRequirements'].update(extra=1)):
            row=profile('load',validated=True);change(row['evidence'])
            with self.subTest(evidence=row['evidence']),self.assertRaises(ValueError):
                context.validate_registry(registry(row))
        row=profile('cpu-load',validated=True,placement='cpu')
        row['evidence']['loadRequirements']['vramBytes']=1
        with self.assertRaisesRegex(ValueError,'CPU placement'):
            context.validate_registry(registry(row))

    def test_runtime_lifetime_is_required_resource_evidence_not_quality_identity(self):
        for session in (None, '', 'x'*201, 'pid\nstart'):
            row=profile('session',validated=True);row['evidence']['runtimeSession']=session
            with self.subTest(session=session),self.assertRaisesRegex(ValueError,'runtime session'):
                context.validate_registry(registry(row))
        missing=profile('session',validated=True);missing['evidence'].pop('runtimeSession')
        with self.assertRaisesRegex(ValueError,'strictly shaped'):
            context.validate_registry(registry(missing))
        first=profile('session',validated=True)
        after=deepcopy(first);after['evidence']['runtimeSession']='fixture-server-pid:start-ticks-2'
        first_selection=resolve(registry(first),100)
        next_selection=resolve(registry(after),100)
        self.assertEqual(first_selection['qualificationFingerprint'],next_selection['qualificationFingerprint'])
        self.assertEqual(set(first_selection['qualificationFingerprint']),context.IDENTITY_KEYS|{'contextTokens','responseTokens'})


if __name__ == '__main__':
    unittest.main()
