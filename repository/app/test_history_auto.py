"""Real coordinator plus staged History consumer with fake nodes and sources.

No network, actual models, production state, or personal archive is accessed.
"""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

sys.path.insert(0,str(Path(__file__).resolve().parent))
import interlinked_ai as ai
import interlinked_history_service as history_module


class Node:
    def __init__(self,root):
        self.calls=[];self.runtime='fixture-v1';self.policy=None
        self.classification='{"task":"analysis","complexity":"simple","responseFormat":"text"}'
        self.after_classifier=None;self.before_answer=None;self.observe=None
    def inventory(self,**kwargs):
        if self.observe:self.observe()
        return dict(runtime={'version':self.runtime,'session':'fixture-session'},inferencePolicySha256=self.policy,
            responseProfiles=['routing_v1','history_v1'],loadedObservedAt=ai.utc(),resources={},
            models=[dict(name=name,digest=char*64,size=1,details={'context_length':32768})
                for name,char in [('history','a'),('ordinary','b'),('classifier','c')]],
            loaded=[dict(name='classifier',digest='c'*64,context_length=8192)])
    def chat(self,model,messages,**kwargs):
        self.calls.append(dict(model=model,messages=copy.deepcopy(messages),options=copy.deepcopy(kwargs.get('options')),
            profile=kwargs.get('response_profile')))
        if kwargs.get('response_profile')=='routing_v1':
            if self.after_classifier:self.after_classifier()
            content=self.classification
        else:
            if self.before_answer:self.before_answer()
            content='The supplied archive records a fixture fact [1].'
        return dict(message=dict(content=content),eval_count=8,prompt_eval_count=10,load_duration=0,
            total_duration=1000000,prompt_eval_duration=100000,eval_duration=900000)


class HistoryCoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.runtime=SimpleNamespace(state=self.root/'state',kit=self.root,demo=True)
        self.runtime.state.mkdir()
        self.service=ai.AIService(self.runtime,node_factory=Node)
        self.service.refresh();self.node=self.service.nodes['local']
        self.history=object.__new__(history_module.HistoryController)
        self.history.ai=self.service;self.history.profiles={};self.history.close=lambda:None
        self.policy={'revision':'fixture-policy-1'}
        self.source=dict(id='source-1',title='Fixture archive',kind='conversation',timestamp=None,
                         metadata={'role':'user'},text='RETRIEVED_PRIVATE_FIXTURE fact')
        self.history.store=SimpleNamespace(status=lambda:copy.deepcopy(self.policy),exclusions=lambda:[],
            source=lambda source_id:copy.deepcopy(self.source),memories=lambda **kw:[])
        self.history.search=lambda *args:[dict(id='source-1',excerpt=self.source['text'])]
        self.service.history_backend=self.history
        for name in ('ordinary','classifier'):
            model=next(m for m in self.service.models() if m['id']==name)
            fp=self.service.qualification(model)
            self.service.calibration[ai.qualification_key(fp)]=dict(text=dict(passed=True,score=1,seconds=.1,
                qualificationFingerprint=fp,runtimeVersion='fixture-v1',benchmarkVersion=3))
        model=next(m for m in self.service.models(purpose='history_v1') if m['id']=='history')
        fp=self.service.qualification(model,response_profile='history_v1')
        self.history_fp=fp
        self.history.profiles[self.history._profile_key(fp)]=dict(passed=True,passedCases=3,cases=3,seconds=1,
            qualificationFingerprint=fp,profile=dict(history_module.PROFILE))
        classifier=next(m for m in self.service.models() if m['id']=='classifier')
        classifier_fp=self.service.qualification(classifier,response_profile='routing_v1')
        common=dict(fixtureVersion='fixture-history-auto-v1',graderVersion='fixture-v1',quality=100,
                    criticalPassed=True,samples=4,warmSeconds=1,coldSeconds=2,inputBytes=100)
        self.evidence=dict(format='interlinked-routing-evidence-v2',profiles=[dict(fp,**common,purpose='history_v1',task='analysis')],
            classifiers=[dict(classifier_fp,**common,purpose='routing_v1',profile='routing_v1')])
        self.save()
    def save(self):self.service.write(self.service.root/'routing-evidence.json',self.evidence)
    def tearDown(self):self.service.close();self.temp.cleanup()
    def wait(self,row):
        until=time.monotonic()+5
        while self.service.conversations[row['id']]['status'] in ('queued','running') and time.monotonic()<until:time.sleep(.005)
        for thread in self.service.threads[1:]:thread.join(3)
        return self.service.conversations[row['id']]
    def answer(self,**kwargs):
        return self.history.answer([dict(role='user',content='Explain the fixture archive.')],**kwargs)
    def test_actual_core_all_modes_classify_then_answer_exact_history_profile(self):
        for mode in ('balanced','fast','best_quality'):
            result=self.answer(routing_body={'routingMode':mode})
            self.assertEqual(result['routingDecision']['mode'],mode)
            self.assertFalse(result['routingDecision']['limitedEvidence'])
            self.assertEqual(result['model']['id'],'history')
            self.assertEqual(result['model']['contextProfile']['purpose'],'history_v1')
            self.assertTrue(result['model']['contextProfilePinned'])
            self.assertEqual(self.node.calls[-2]['profile'],'routing_v1')
            self.assertEqual(self.node.calls[-1]['options'],dict(num_ctx=16384,num_predict=4096))
    def test_classifier_never_receives_retrieved_chunks(self):
        self.answer()
        self.assertNotIn('RETRIEVED_PRIVATE_FIXTURE',json.dumps(self.node.calls[0]['messages']))
        self.assertIn('RETRIEVED_PRIVATE_FIXTURE',json.dumps(self.node.calls[-1]['messages']))
    def test_empty_provider_fails_without_ordinary_fallback(self):
        self.history.profiles={}
        with self.assertRaisesRegex(ValueError,'capability tests'):self.answer()
        self.assertEqual([c['profile'] for c in self.node.calls],['routing_v1'])
    def test_same_budget_ordinary_evidence_cannot_qualify_history(self):
        self.evidence['profiles'][0].pop('purpose');self.save()
        result=self.answer()
        self.assertTrue(result['routingDecision']['limitedEvidence'])
        self.assertEqual(result['model']['id'],'history')
    def test_known_failed_history_profile_excluded_even_when_classifier_fails(self):
        self.evidence['profiles'][0]['criticalPassed']=False;self.save();self.node.classification='malformed'
        with self.assertRaisesRegex(ValueError,'quality or critical'):self.answer()
        self.assertEqual(len(self.node.calls),1)
    def test_classifier_failure_fallback_stays_in_history_scope(self):
        self.node.classification='malformed'
        result=self.answer()
        self.assertTrue(result['routingDecision']['fallback'])
        self.assertTrue(result['routingDecision']['limitedEvidence'])
        self.assertEqual(result['model']['id'],'history')
    def test_manual_exact_no_classifier_and_rejects_ordinary_only_model(self):
        result=self.answer(model_id='history',host='local')
        self.assertEqual(result['routingDecision']['mode'],'manual')
        self.assertEqual([c['profile'] for c in self.node.calls],['history_v1'])
        with self.assertRaisesRegex(ValueError,'capability tests'):self.answer(model_id='ordinary',host='local')
        self.assertEqual(len(self.node.calls),1)
    def test_classified_coding_cannot_borrow_ordinary_capability(self):
        ordinary=next(m for m in self.service.models() if m['id']=='ordinary')
        fp=self.service.qualification(ordinary)
        self.service.calibration[ai.qualification_key(fp)]['coding']=dict(passed=True,score=1,seconds=.1,
            qualificationFingerprint=fp,runtimeVersion='fixture-v1',benchmarkVersion=3)
        self.node.classification='{"task":"coding","complexity":"simple","responseFormat":"code"}'
        with self.assertRaisesRegex(ValueError,'capability tests'):self.answer()
        self.assertEqual(len(self.node.calls),1)
    def qualify_history_coding(self):
        fingerprint=self.history_fp
        key=ai.qualification_key(fingerprint)
        self.service.calibration[key]={'coding':dict(passed=True,score=1,seconds=.1,
            qualificationFingerprint=fingerprint,runtimeVersion='fixture-v1',benchmarkVersion=3)}
        return key
    def test_revoked_history_coding_at_bind_cannot_use_stale_candidate(self):
        key=self.qualify_history_coding()
        snapshot=self.service.settings_value()
        candidate=self.history.routing_candidates(snapshot,100)[0]
        self.assertTrue(candidate['verified']['coding'])
        self.service.calibration.pop(key)
        with self.assertRaisesRegex(ValueError,'matching nontext capability'):
            self.service.bind_context(candidate,[dict(role='user',content='Repair fixture code.')],
                snapshot=snapshot,capabilities={'text','coding'},purpose='history_v1')
        self.assertEqual(self.node.calls,[])
    def test_history_coding_bind_rejects_ordinary_fingerprint_even_under_history_key(self):
        key=self.qualify_history_coding()
        snapshot=self.service.settings_value()
        candidate=self.history.routing_candidates(snapshot,100)[0]
        ordinary=next(m for m in self.service.models() if m['id']=='history')
        ordinary_fingerprint=self.service.qualification(ordinary)
        self.assertNotEqual(ordinary_fingerprint,self.history_fp)
        self.service.calibration[key]['coding']['qualificationFingerprint']=ordinary_fingerprint
        with self.assertRaisesRegex(ValueError,'matching nontext capability'):
            self.service.bind_context(candidate,[dict(role='user',content='Repair fixture code.')],
                snapshot=snapshot,capabilities={'text','coding'},purpose='history_v1')
        self.assertEqual(self.node.calls,[])
    def test_history_coding_revoked_after_selection_stops_before_answer(self):
        key=self.qualify_history_coding()
        self.node.classification=json.dumps(dict(task='coding',complexity='simple',responseFormat='code'))
        def revoke(model,routing):
            self.assertEqual(set(model['requiredCapabilities']),{'text','coding'})
            self.service.calibration.pop(key)
        with self.assertRaisesRegex(ValueError,'History nontext capability calibration changed while queued'):
            self.answer(on_selected=revoke)
        self.assertEqual([c['profile'] for c in self.node.calls],['routing_v1'])
        self.assertFalse(self.service.slots['local'].locked())
    def test_queued_history_coding_rechecks_exact_receipt_after_host_slot_wait(self):
        class ObservedSlot:
            def __init__(self):self.lock=threading.Lock();self.waiting=threading.Event()
            def acquire(self,*args,**kwargs):
                if self.lock.locked():self.waiting.set()
                return self.lock.acquire(*args,**kwargs)
            def release(self):self.lock.release()
            def locked(self):return self.lock.locked()
        for case in ('exact','revoked','benchmark_v2','wrong_budget','wrong_policy'):
            with self.subTest(case=case):
                self.node.calls=[]
                key=self.qualify_history_coding()
                self.node.classification=json.dumps(dict(task='coding',complexity='simple',responseFormat='code'))
                slot=ObservedSlot();self.service.slots['local']=slot
                selected=threading.Event();outcome={}
                def hold(model,routing):
                    self.assertEqual(set(model['requiredCapabilities']),{'text','coding'})
                    self.assertTrue(slot.acquire(timeout=1));selected.set()
                def answer():
                    try:outcome['answer']=self.answer(on_selected=hold)
                    except Exception as error:outcome['error']=error
                thread=threading.Thread(target=answer,daemon=True);thread.start()
                released=False
                try:
                    self.assertTrue(selected.wait(2))
                    # The event is set by the answer's real blocked acquire,
                    # after classification released the same host's slot.
                    self.assertTrue(slot.waiting.wait(2))
                    self.assertTrue(thread.is_alive())
                    self.assertEqual([c['profile'] for c in self.node.calls],['routing_v1'])
                    trial=self.service.calibration[key]['coding']
                    if case=='revoked':self.service.calibration.pop(key)
                    elif case=='benchmark_v2':trial['benchmarkVersion']=2
                    elif case=='wrong_budget':
                        trial['qualificationFingerprint']=dict(self.history_fp,contextTokens=8192)
                    elif case=='wrong_policy':
                        trial['qualificationFingerprint']=dict(self.history_fp,policySha256='f'*64)
                    # Purpose is intentionally outside the seven-field
                    # capability fingerprint; exact-budget evidence is valid.
                    slot.release();released=True;thread.join(3)
                    self.assertFalse(thread.is_alive())
                    if case=='exact':
                        self.assertNotIn('error',outcome)
                        self.assertEqual(outcome['answer']['model']['id'],'history')
                        self.assertEqual([c['profile'] for c in self.node.calls],['routing_v1','history_v1'])
                    else:
                        self.assertIsInstance(outcome.get('error'),ValueError)
                        self.assertIn('History nontext capability calibration changed while queued',str(outcome['error']))
                        self.assertNotIn('answer',outcome)
                        self.assertEqual([c['profile'] for c in self.node.calls],['routing_v1'])
                    self.assertFalse(slot.locked())
                finally:
                    if not released and slot.locked():slot.release()
                    thread.join(3)
    def test_settings_change_during_classification_stops_without_fallback(self):
        def change():
            current=self.service.settings_value();value=copy.deepcopy(current['value']);value['responseTokens']=4096
            self.service.post('settings',dict(value=value,settingsRevision=current['revision']))
        self.node.after_classifier=change
        with self.assertRaisesRegex(ValueError,'configuration_changed'):self.answer()
        self.assertEqual(len(self.node.calls),1)
    def test_runtime_drift_after_classification_stops_without_answer(self):
        self.node.after_classifier=lambda:setattr(self.node,'runtime','changed-runtime')
        with self.assertRaisesRegex(ValueError,'Runtime changed'):self.answer()
        self.assertEqual(len(self.node.calls),1)
    def test_cancel_during_classifier_stops_and_releases_slot(self):
        event=threading.Event();self.node.after_classifier=event.set
        with self.assertRaisesRegex(ValueError,'cancelled'):self.answer(cancel=event)
        self.assertEqual(len(self.node.calls),1)
        self.assertFalse(self.service.slots['local'].locked())
    def test_same_host_classifier_slot_is_released_before_observation_and_answer(self):
        observed=[]
        def observe():
            if self.node.calls and not observed:
                self.assertFalse(self.service.slots['local'].locked());observed.append(True)
        self.node.observe=observe
        self.answer()
        self.assertEqual(observed,[True]);self.assertFalse(self.service.slots['local'].locked())
        self.assertEqual([c['profile'] for c in self.node.calls],['routing_v1','history_v1'])
    def test_history_policy_drift_during_selection_stops_answer(self):
        self.node.after_classifier=lambda:self.policy.update(revision='changed')
        with self.assertRaisesRegex(ValueError,'during model selection'):self.answer()
        self.assertEqual(len(self.node.calls),1)
    def test_async_chat_selection_receipt_precedes_answer_and_retains_timings(self):
        snapshots=[];original=self.service.write
        def write(path,value):
            if path.parent.name=='conversations':snapshots.append(copy.deepcopy(value))
            return original(path,value)
        self.service.write=write
        def before_answer():
            selected=snapshots[-1]
            self.assertEqual(selected['routingPhase'],'selected')
            self.assertEqual(selected['routingDecision']['mode'],'fast')
            self.assertEqual(selected['model']['contextProfile']['purpose'],'history_v1')
            self.assertTrue(selected['model']['contextProfilePinned'])
        self.node.before_answer=before_answer
        row=self.wait(self.service.chat(dict(text='Query',historyEnabled=True,routingMode='fast')))
        self.assertEqual(row['status'],'completed',row.get('error'))
        self.assertEqual(snapshots[0]['routingPhase'],'pending')
        self.assertEqual(row['selectionIdentity'],{'mode':'auto'})
        self.assertIn('answerMetrics',row['messages'][-1]['routingDecision'])
        self.assertIn('totalSeconds',row['routingDecision'])
    def test_manual_to_auto_and_auto_to_manual_require_new_conversations(self):
        row=self.wait(self.history.chat(dict(text='Query',model='history',host='local')))
        before=copy.deepcopy(row)
        with self.assertRaisesRegex(ValueError,'separate Auto'):
            self.history.chat(dict(text='Auto change',conversationId=row['id']))
        self.assertEqual(self.service.conversations[row['id']],before)
        auto=self.wait(self.history.chat(dict(text='Auto query')))
        before=copy.deepcopy(auto)
        with self.assertRaisesRegex(ValueError,'separate Auto'):
            self.history.chat(dict(text='Manual change',model='history',host='local',conversationId=auto['id']))
        self.assertEqual(self.service.conversations[auto['id']],before)
    def test_managed_request_checkpoint_runs_after_each_durable_phase(self):
        observed=[]
        def checkpoint(body,row):
            saved=self.service.read(self.service.root/'conversations'/(row['id']+'.json'))
            self.assertEqual(saved['routingPhase'],row['routingPhase'])
            self.assertEqual(body['requestId'],'e'*32)
            observed.append((row['status'],row['routingPhase']))
        self.service._chat_request_checkpoint=checkpoint
        row=self.wait(self.history.chat(dict(text='Query',requestId='e'*32)))
        self.assertEqual(row['status'],'completed')
        self.assertEqual(observed,[('queued','pending'),('running','classifying'),('running','selected'),('completed','selected')])
    def test_real_history_managed_pending_and_completed_duplicate_reuse_one_decision(self):
        entered=threading.Event();release=threading.Event()
        def hold_classifier():entered.set();release.wait(3)
        self.node.after_classifier=hold_classifier
        body=dict(requestId='e'*32,text='Query',historyEnabled=True,routingMode='fast')
        first=self.service.chat(body)
        self.assertTrue(entered.wait(2))
        try:
            thread_count=len(self.service.threads)
            pending=self.service.chat(copy.deepcopy(body))
            self.assertEqual(pending['id'],first['id'])
            self.assertEqual(pending['requestId'],body['requestId'])
            self.assertIn(pending['status'],('queued','running'))
            self.assertEqual(len(self.service.threads),thread_count)
            self.assertEqual([c['profile'] for c in self.node.calls],['routing_v1'])
        finally:release.set();self.wait(first)
        completed=self.service.chat(copy.deepcopy(body))
        self.assertEqual(completed['status'],'completed')
        self.assertEqual(completed['routingDecision']['mode'],'fast')
        self.assertEqual(completed['model']['id'],'history')
        self.assertEqual(len(completed['messages']),2)
        self.assertEqual([c['profile'] for c in self.node.calls],['routing_v1','history_v1'])
        with self.assertRaisesRegex(ValueError,'different chat arguments'):
            self.service.chat(dict(body,routingMode='balanced'))
    def test_real_history_selected_managed_receipt_restart_is_interrupted_without_replay(self):
        body=dict(requestId='e'*32,text='Query',historyEnabled=True,routingMode='best_quality')
        saved={}
        def capture_selected():
            saved['receipt']=self.service.read(self.service._chat_request_path(body['requestId']))
            saved['conversation']=copy.deepcopy(next(iter(self.service.conversations.values())))
            self.assertEqual(saved['receipt']['routingPhase'],'selected')
            self.assertEqual(saved['conversation']['model']['contextProfile']['purpose'],'history_v1')
        self.node.before_answer=capture_selected
        first=self.service.chat(body);self.wait(first)
        self.service.close()
        self.service.write(self.service._chat_request_path(body['requestId']),saved['receipt'])
        self.service.write(self.service.root/'conversations'/(first['id']+'.json'),saved['conversation'])
        self.service=ai.AIService(self.runtime,node_factory=Node)
        recovered=self.service.chat(copy.deepcopy(body))
        self.assertEqual(recovered['status'],'interrupted')
        self.assertEqual(recovered['routingDecision']['mode'],'best_quality')
        self.assertEqual(recovered['model']['id'],'history')
        self.assertEqual(len(recovered['messages']),1)
        self.assertEqual(self.service.nodes['local'].calls,[])
        self.assertIsNone(self.service.history_backend)
    def test_selected_request_checkpoint_failure_prevents_answer_dispatch(self):
        def checkpoint(body,row):
            if row['status']=='running' and row['routingPhase']=='selected':raise ValueError('Fixture checkpoint failure')
        self.service._chat_request_checkpoint=checkpoint
        row=self.wait(self.history.chat(dict(text='Query',requestId='e'*32)))
        self.assertEqual(row['status'],'failed')
        self.assertIn('checkpoint failure',row['error'])
        self.assertEqual([c['profile'] for c in self.node.calls],['routing_v1'])
    def test_thread_start_failure_is_durable_and_does_not_leave_unstarted_thread(self):
        before=len(self.service.threads)
        with mock.patch.object(history_module.threading.Thread,'start',side_effect=RuntimeError('fixture start failure')):
            with self.assertRaisesRegex(RuntimeError,'fixture start failure'):
                self.history.chat(dict(text='Query'))
        self.assertEqual(len(self.service.threads),before)
        row=next(iter(self.service.conversations.values()))
        self.assertEqual(row['status'],'failed')
        self.assertEqual(self.service.read(self.service.root/'conversations'/(row['id']+'.json'))['status'],'failed')
        self.assertEqual(self.node.calls,[])
    def test_auto_mode_change_preserves_identity_and_history(self):
        row=self.wait(self.history.chat(dict(text='First query',routingMode='balanced')))
        next_row=self.wait(self.history.chat(dict(text='Next query',routingMode='best_quality',conversationId=row['id'])))
        self.assertEqual(row['id'],next_row['id']);self.assertEqual(len(next_row['messages']),4)
        self.assertEqual(next_row['messages'][1]['routingDecision']['mode'],'balanced')
        self.assertEqual(next_row['messages'][3]['routingDecision']['mode'],'best_quality')
    def test_legacy_manual_record_is_preserved_on_auto_attempt(self):
        cid='d'*32;row=dict(id=cid,status='idle',model={'host':'local','id':'history'},messages=[dict(role='user',content='Old manual')])
        self.service.conversations[cid]=copy.deepcopy(row)
        with self.assertRaisesRegex(ValueError,'separate Auto'):
            self.history.chat(dict(text='New auto',conversationId=cid))
        self.assertEqual(self.service.conversations[cid],row)
        self.assertEqual(self.node.calls,[])
    def test_restart_preserves_pending_and_selected_intent_without_repeating(self):
        for number,phase in enumerate(('pending','selected')):
            cid=str(number+1)*32
            row=dict(id=cid,status='running',routingPhase=phase,messages=[dict(role='user',content='Pending fixture')],
                selectionIdentity={'mode':'auto'},routingMode='balanced')
            if phase=='selected':row.update(model={'host':'local','id':'history','digest':'a'*64},routingDecision={'purpose':'history_v1','mode':'balanced'})
            self.service.write(self.service.root/'conversations'/(cid+'.json'),row)
        self.service.close()
        self.service=ai.AIService(self.runtime,node_factory=Node)
        for cid in ('1'*32,'2'*32):self.assertEqual(self.service.conversations[cid]['status'],'interrupted')
        self.assertEqual(self.service.conversations['2'*32]['routingDecision']['purpose'],'history_v1')
        self.assertEqual(self.service.nodes['local'].calls,[])


if __name__=='__main__':unittest.main()
