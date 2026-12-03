"""Classifier context/evidence regressions using existing routing fixtures only."""
from copy import deepcopy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

import interlinked_ai as ai
from test_ai_context import profile, registry
import test_ai_routing as routing_fixture


SESSION='fixture-server-pid:start-ticks-1'
CLASSIFIER_IDENTITY=dict(host='local',modelTag='classifier',modelDigest='d'*64,
                         runtimeVersion='fixture-v1',policySha256=None)


class ClassifierNode(routing_fixture.Node):
    def inventory(self, **kwargs):
        value=super().inventory(**kwargs)
        value['runtime']['session']=SESSION
        for model in value['models']:
            model['details']=dict(context_length=131072)
        value['resources']=dict(memory=dict(available=32*1024**3,commitAvailable=64*1024**3),
                                gpus=[dict(totalBytes=16*1024**3,usedBytes=1024**3)])
        return value


class ClassifierContext(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='classifier-context-fixture-')
        self.root=Path(self.temp.name)
        self.service=ai.AIService(SimpleNamespace(state=self.root,kit=self.root,demo=True),node_factory=ClassifierNode)
        self.service.refresh();self.node=self.service.nodes['local']
        for name,char in [('quality','a'),('balanced','b'),('fast','c'),('classifier','d')]:
            fp=self.service.qualification(dict(host='local',id=name,digest=char*64))
            self.service.calibration[ai.qualification_key(fp)]={cap:dict(passed=True,score=1,seconds=1,
                contextTokens=8192,runtimeVersion='fixture-v1',benchmarkVersion=3,
                qualificationFingerprint=fp) for cap in ('text','coding','tools')}
        self.evidence=dict(format='interlinked-routing-evidence-v2',profiles=[],classifiers=[])
        for char,quality,seconds in [('a',100,6),('b',98,4),('c',92,1)]:
            self.evidence['profiles'].append(routing_fixture.RoutingTests.profile(self,char,quality=quality,warmSeconds=seconds,task='analysis'))

    def tearDown(self):
        self.service.close();self.temp.cleanup()

    def memory_profile(self, name, tokens, *, purpose='ordinary', preferred=False):
        return profile(name,tokens,512 if purpose=='routing_v1' else 2048,validated=True,
                       preferred=preferred,identity=CLASSIFIER_IDENTITY,purpose=purpose)

    def seed(self, *rows):
        state=self.service.context_status()
        self.service.context_configuration.save(registry(*rows),state['revision'])

    def classifier_evidence(self, tokens):
        return routing_fixture.RoutingTests.profile(self,'d',contextTokens=tokens,responseTokens=512,
                                    profile='routing_v1',purpose='routing_v1')

    def save(self):self.service.write(self.service.root/'routing-evidence.json',self.evidence)

    def select(self):
        prompt='Explain the supplied synthetic source.'
        return self.service.select_for_request({'text'},{},prompt,
            request_messages=[dict(role='user',content=prompt)])

    def test_classifier_keeps_qualified_ordinary_fallback_when_default_is_uncalibrated(self):
        self.seed(self.memory_profile('ordinary8k',8192),self.memory_profile('ordinary64k',65536,preferred=True),
                  self.memory_profile('routing16k',16384,purpose='routing_v1',preferred=True))
        listed=next(row for row in self.service.models(required_capabilities={'text'}) if row['id']=='classifier')
        self.assertEqual(listed['qualificationFingerprint']['contextTokens'],8192)
        self.assertTrue(listed['verified']['text'])
        self.evidence['classifiers']=[self.classifier_evidence(16384)];self.save()
        _,decision=self.select()
        self.assertFalse(decision['fallback'],decision.get('fallbackReason'))
        self.assertEqual(len(self.node.calls),1)
        name,_,options=self.node.calls[0]
        self.assertEqual(name,'classifier')
        self.assertEqual(options['response_profile'],'routing_v1')
        self.assertEqual(options['options'],dict(num_ctx=16384,num_predict=512))

    def test_classifier_task_evidence_matches_actual_small_profile_not_preferred_metadata(self):
        self.seed(self.memory_profile('ordinary8k',8192),
                  self.memory_profile('routing16k',16384,purpose='routing_v1'),
                  self.memory_profile('routing64k',65536,purpose='routing_v1',preferred=True))
        self.evidence['classifiers']=[self.classifier_evidence(65536)];self.save()
        _,decision=self.select()
        self.assertTrue(decision['fallback'])
        self.assertFalse(self.node.calls,'64K task evidence cannot authorize a16K classifier request.')
        self.evidence['classifiers'].append(self.classifier_evidence(16384));self.save()
        _,decision=self.select()
        self.assertFalse(decision['fallback'],decision.get('fallbackReason'))
        self.assertEqual(len(self.node.calls),1)
        self.assertEqual(self.node.calls[0][2]['options'],dict(num_ctx=16384,num_predict=512))

    def test_forged_or_cached_fingerprint_needs_actual_passing_v3_text_record(self):
        self.seed(self.memory_profile('ordinary8k',8192),self.memory_profile('routing16k',16384,purpose='routing_v1'))
        cached=next(row for row in self.service.models(required_capabilities={'text'}) if row['id']=='classifier')
        self.assertTrue(cached['verified']['text'])
        key=ai.qualification_key(cached['qualificationFingerprint'])
        original=deepcopy(self.service.calibration[key])
        for stale in ('missing','v2'):
            if stale=='missing':self.service.calibration.pop(key,None)
            else:
                self.service.calibration[key]=deepcopy(original)
                self.service.calibration[key]['text']['benchmarkVersion']=2
            with self.subTest(stale=stale),self.assertRaisesRegex(ValueError,'calibration|qualif'):
                self.service.evaluate_classifier(cached,'Classify this synthetic request.')
            self.assertFalse(self.node.calls)

    def test_retained_old_text_record_does_not_authorize_removed_ordinary_profile(self):
        self.seed(self.memory_profile('ordinary8k',8192),self.memory_profile('routing16k',16384,purpose='routing_v1'))
        cached=next(row for row in self.service.models(required_capabilities={'text'}) if row['id']=='classifier')
        old_key=ai.qualification_key(cached['qualificationFingerprint'])
        old_revision=cached['contextProfile']['registryRevision']
        self.seed(self.memory_profile('ordinary16k',16384),self.memory_profile('routing16k',16384,purpose='routing_v1'))
        self.assertIn(old_key,self.service.calibration)
        self.assertNotEqual(old_revision,self.service.context_status()['revision'])
        with self.assertRaises(ValueError):
            self.service.evaluate_classifier(cached,'Classify this synthetic request.')
        self.assertFalse(self.node.calls,'An old seven-field text record cannot retain a removed profile authority.')

    def test_tools_only_cached_authority_cannot_replace_required_text_calibration(self):
        self.seed(self.memory_profile('ordinary8k',8192),self.memory_profile('routing16k',16384,purpose='routing_v1'))
        cached=next(row for row in self.service.models(required_capabilities={'text'}) if row['id']=='classifier')
        key=ai.qualification_key(cached['qualificationFingerprint'])
        tools=deepcopy(self.service.calibration[key]['tools'])
        self.service.calibration[key]={'tools':tools}
        cached.update(verified={'tools':True},scores={'tools':1},trials={'tools':deepcopy(tools)})
        with self.assertRaisesRegex(ValueError,'text|calibration|qualif'):
            self.service.evaluate_classifier(cached,'Classify this synthetic request.')
        self.assertFalse(self.node.calls,'A valid tools record cannot substitute for required classifier text calibration.')


if __name__=='__main__':unittest.main()
