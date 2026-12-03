"""Isolated benchmark contract checks; no runtime, model or project is touched."""
import copy
from contextlib import contextmanager, nullcontext
import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest

import ai_routing_benchmark as b
import interlinked_ai_context as context


def corpus():
    rows = []
    for project in sorted(b.PROJECTS):
        for i in range(6):
            excerpt = 'Dated project reference: a missing observation is not zero.'
            prompt = f'{project} question {i}.\n' + excerpt
            rows.append(dict(id=f'{project}-{i}', project=project,
                split='development' if i < 4 else 'holdout', provenanceKind='project-derived',
                task=list(sorted(b.TASKS))[i % 5], complexity='simple', responseFormat='json',
                prompt=prompt, promptSha256=b.sha(prompt),
                sources=[dict(path='C:/private/source.md', sha256='a'*64, startLine=1, endLine=1,
                              excerpt=excerpt, excerptSha256=b.sha(excerpt))],
                rubric=['Keeps missing separate from zero'], prohibitedClaims=['No test execution claim'],
                evaluator=dict(kind='exact_json', expected={'missing':None})))
    return dict(format=b.VERSION, fixtureVersion='isolated-v1', packets=rows)


def state(count=3):
    return dict(available=True, settingsRevision='fixture-r1', jobs=[],
        settings=dict(contextTokens=8192,responseTokens=2048),
        routingCapabilities=dict(version=1,modes=list(b.MODES),classifierProfile='routing_v1',classificationEvaluation=True,activityObservation=True),
        activity=dict(available=True,partial=False,activeCalls=[]),
        hosts=[dict(id='local',runtimeVersion='fixture-runtime',responseProfiles=['routing_v1'],inferencePolicySha256='f'*64)],
        models=[dict(host='local',id=f'model-{i}',digest=str(i)*64,eligible=True,stale=False,loaded=True,
                     verified=dict(text=True,coding=True,tools=True),scores=dict(text=1,coding=1,tools=1)) for i in range(count)])


TOOLS = [dict(name='submit_analysis',inputSchema=dict(properties=dict(routingMode=dict(enum=list(b.MODES))))),
         dict(name='classify_prompt',inputSchema={})]


def resources(s, now=1000):
    return dict(observedAt=dt.datetime.fromtimestamp(now,dt.timezone.utc).isoformat(),
                validUntil=dt.datetime.fromtimestamp(now+600,dt.timezone.utc).isoformat(),
                stateIdentitySha256=b.sha(b.identity(s)),observedBy='isolated test only',
                otherClientsIdle=True,activeProjectJobsPreserved=True,hosts=['local','msi'])


def context_state():
    s=state(1);m=s['models'][0]
    m.update(contextIdentity=dict(host=m['host'],modelTag=m['id'],modelDigest=m['digest'],
        runtimeVersion=s['hosts'][0]['runtimeVersion'],policySha256=s['hosts'][0]['inferencePolicySha256']),
        declaredContextTokens=131072,declaredContextVerified=True)
    s['contextProfiles']=dict(available=True,revision='profiles-r1',value=context.empty_registry())
    qualify_synthetic_profiles(s)
    return s


def context_fixture(s, name, tokens=8192, output=2048, purpose='ordinary'):
    row=dict(id=name,identity=copy.deepcopy(s['models'][0]['contextIdentity']),purpose=purpose,
        contextTokens=tokens,responseTokens=output,status='validated',preferred=False,evidence=None)
    reserve=dict(observedMinimum=4*1024**3,requiredMinimum=1024**3)
    row['evidence']=dict(format=context.EVIDENCE_FORMAT,profileFingerprint=context.profile_fingerprint(row),
        rawEvidenceSha256='b'*64,runtimeSession='isolated-fixture-server-lifetime',complete=True,passed=True,
        declaredContextTokens=131072,measuredCeilingTokens=tokens,filledInputTokens=tokens-output,
        generatedTokens=output,coldRuns=1,warmRuns=3,observedAt='2026-11-03T00:00:00+00:00',placement='gpu',
        concurrencyPolicy='Synthetic fixture only',loadRequirements=dict(ramBytes=1024**3,commitBytes=1024**3,vramBytes=1024**3),
        headroom=dict(unit='bytes',samples=3,sourceSha256='c'*64,ram=copy.deepcopy(reserve),
                     commit=copy.deepcopy(reserve),vram=copy.deepcopy(reserve)))
    return row


def qualify_synthetic_profiles(s):
    """Explicit fixture observations only; never reads/writes real calibrations."""
    for model in s['models']:
        registry=s['contextProfiles'];identity=model['contextIdentity']
        default=context.resolve_profile(registry['value'],registry['revision'],identity,'ordinary',0,
            s['settings'],model['declaredContextTokens'])
        selected=[default]
        for profile in context.list_profiles(registry['value'],identity,'ordinary'):
            if profile['status']=='validated':
                selected.append(context.resolve_profile(registry['value'],registry['revision'],identity,'ordinary',0,
                    s['settings'],model['declaredContextTokens'],profile_id=profile['id']))
        unique={b.sha(p['qualificationFingerprint']):p['qualificationFingerprint'] for p in selected}
        model.update(contextProfile=default,qualificationFingerprint=default['qualificationFingerprint'],
            qualificationProfiles=[dict(qualificationFingerprint=fp,verified=copy.deepcopy(model['verified']),
                                         scores=copy.deepcopy(model['scores'])) for fp in unique.values()])


def warm_metrics(fingerprint):
    return dict(elapsedSeconds=1,inputBytes=100,queueSeconds=0,
        preDispatchResidency=dict(resident=True,source='fresh_node_inventory',ageSeconds=.1,
            qualificationFingerprint=copy.deepcopy(fingerprint),runtimeSession='isolated-fixture-server-lifetime'),
        runtime=dict(load_duration=10000000,prompt_eval_duration=100000000,eval_duration=500000000,
                     total_duration=700000000,eval_count=10))


class FakeBridge:
    def __init__(self, s, answer='{"missing":null}', fail_submit=False):
        self.s, self.answer, self.fail_submit = s, answer, fail_submit
        self.calls = []

    def tools(self):
        return TOOLS

    def call(self,name,args):
        self.calls.append((name,copy.deepcopy(args)))
        if name == 'get_ai_state': return copy.deepcopy(self.s)
        if name in ('submit_analysis','classify_prompt'):
            if self.fail_submit: raise b.Hold('lost acknowledgement')
            return dict(id='fixture-job',status='queued')
        if name == 'get_job': return dict(id='fixture-job',status='completed')
        if name == 'get_result': return dict(result=dict(answer=self.answer,answerTruncated=False),provenance={})
        raise AssertionError(name)


class ReplayBridge(FakeBridge):
    def __init__(self, s, hashes=('a'*64,)):
        super().__init__(s)
        self.hashes, self.results = list(hashes), 0

    def call(self, name, args):
        value = super().call(name, args)
        if name == 'get_result':
            observed = self.hashes[min(self.results, len(self.hashes)-1)]
            value['result']['routingDecision'] = dict(evidenceSha256=observed)
            self.results += 1
        return value


def run_isolated(*args, **kwargs):
    # Contract fixtures must never acquire a real production campaign lease.
    return b.run(*args, lease_factory=lambda hosts: nullcontext(), **kwargs)


class Contracts(unittest.TestCase):
    def replay_fixture(self, count=2):
        c=corpus();s=state(1);p=b.make_plan(c,s)
        p['units']=[u for u in p['units'] if u['phase']=='replay'][:count]
        return c,s,p

    def test_replay_requires_explicit_pin_before_any_bridge_call_or_charge(self):
        c,s,p=self.replay_fixture();bridge=ReplayBridge(s)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(b.Hold,'freeze-replay'):
                run_isolated(tmp,c,p,bridge,'replay',Path(tmp)/'absent.json',clock=lambda:1000)
            self.assertEqual(bridge.calls,[])
            self.assertFalse((Path(tmp)/'ledger.json').exists())

    def test_replay_freeze_is_idempotent_separate_from_development_identity(self):
        c,s,p=self.replay_fixture()
        # The registry is deliberately not part of prepare-time identity: the
        # development campaign may produce and promote a new registry first.
        s['routingEvidence']={'version':'development'}
        before=b.identity(s);s['routingEvidence']={'version':'promoted'}
        self.assertEqual(b.identity(s),before)
        with tempfile.TemporaryDirectory() as tmp:
            original=copy.deepcopy(p)
            pin=b.freeze_replay(tmp,c,p,'a'*64)
            self.assertEqual(pin,b.freeze_replay(tmp,c,p,'a'*64))
            self.assertEqual(p,original)
            ledger=b.read_json(Path(tmp)/'ledger.json')
            self.assertEqual(ledger['chargedCalls'],0)
            self.assertEqual(ledger['replayEvidencePinSha256'],b.sha(pin))
            self.assertEqual(b.report(tmp,c,p)['heldoutEvidencePin'],pin)
            with self.assertRaisesRegex(b.Hold,'immutable'):
                b.freeze_replay(tmp,c,p,'b'*64)
            with self.assertRaisesRegex(b.Hold,'64 lowercase'):
                b.freeze_replay(tmp,c,p,'A'*64)

    def test_replay_matching_receipts_survive_restart_without_resubmission(self):
        c,s,p=self.replay_fixture();bridge=ReplayBridge(s)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'resource.json';b.atomic(path,resources(s))
            pin=b.freeze_replay(tmp,c,p,'a'*64)
            result=run_isolated(tmp,c,p,bridge,'replay',path,clock=lambda:1000)
            self.assertEqual(result['savedAttempts'],2)
            self.assertEqual(result['heldoutEvidencePin'],pin)
            restarted=ReplayBridge(s)
            again=run_isolated(tmp,c,p,restarted,'replay',path,clock=lambda:1000)
            self.assertEqual(again['savedAttempts'],2)
            self.assertFalse(any(n=='submit_analysis' for n,_ in restarted.calls))
            self.assertEqual(b.read_json(Path(tmp)/'ledger.json')['chargedCalls'],4)

    def test_replay_missing_or_changed_hash_retains_first_result_then_holds(self):
        for wrong in (None,'b'*64,'not-a-hash'):
            with self.subTest(hash=wrong),tempfile.TemporaryDirectory() as tmp:
                c,s,p=self.replay_fixture();bridge=ReplayBridge(s,(wrong,))
                path=Path(tmp)/'resource.json';b.atomic(path,resources(s))
                b.freeze_replay(tmp,c,p,'a'*64)
                with self.assertRaisesRegex(b.Hold,'hash is missing or changed'):
                    run_isolated(tmp,c,p,bridge,'replay',path,clock=lambda:1000)
                self.assertEqual(sum(n=='submit_analysis' for n,_ in bridge.calls),1)
                ledger=b.read_json(Path(tmp)/'ledger.json')
                self.assertEqual(ledger['chargedCalls'],2)
                self.assertEqual(ledger['reservations'][p['units'][0]['id']]['status'],'completed')
                self.assertTrue((Path(tmp)/'attempts'/(p['units'][0]['id']+'.json')).exists())
                with self.assertRaises(b.Hold): b.report(tmp,c,p)
                restarted=ReplayBridge(s)
                with self.assertRaises(b.Hold):
                    run_isolated(tmp,c,p,restarted,'replay',path,clock=lambda:1000)
                self.assertEqual(restarted.calls,[])

    def test_replay_registry_change_between_receipts_stops_remaining_cases(self):
        c,s,p=self.replay_fixture(3);bridge=ReplayBridge(s,('a'*64,'b'*64))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'resource.json';b.atomic(path,resources(s))
            b.freeze_replay(tmp,c,p,'a'*64)
            with self.assertRaisesRegex(b.Hold,'hash is missing or changed'):
                run_isolated(tmp,c,p,bridge,'replay',path,clock=lambda:1000)
            self.assertEqual(sum(n=='submit_analysis' for n,_ in bridge.calls),2)
            self.assertEqual(len(list((Path(tmp)/'attempts').glob('*.json'))),2)
            self.assertEqual(b.read_json(Path(tmp)/'ledger.json')['chargedCalls'],4)

    def test_replay_pin_cannot_be_removed_replaced_or_rebound_after_start(self):
        c,s,p=self.replay_fixture(1)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'resource.json';b.atomic(path,resources(s))
            pin=b.freeze_replay(tmp,c,p,'a'*64)
            run_isolated(tmp,c,p,ReplayBridge(s),'replay',path,clock=lambda:1000)
            pin_path=Path(tmp)/b.REPLAY_PIN_FILE
            pin_path.unlink()
            with self.assertRaisesRegex(b.Hold,'replacement'):
                b.freeze_replay(tmp,c,p,'a'*64)
            with self.assertRaises(b.Hold): b.report(tmp,c,p)
            changed=copy.deepcopy(pin);changed['frozenAt']='changed-after-dispatch'
            b.atomic(pin_path,changed)
            with self.assertRaisesRegex(b.Hold,'ledger binding'): b.report(tmp,c,p)
            with self.assertRaisesRegex(b.Hold,'ledger binding'):
                b.freeze_replay(tmp,c,p,'a'*64)
            b.atomic(pin_path,pin)
            self.assertEqual(b.report(tmp,c,p)['savedAttempts'],1)

    def test_replay_pin_partial_freeze_recovers_only_before_any_replay_intent(self):
        c,s,p=self.replay_fixture(1)
        with tempfile.TemporaryDirectory() as tmp:
            pin=b.freeze_replay(tmp,c,p,'a'*64)
            ledger=b.Ledger(tmp,p);ledger.value.pop('replayEvidencePinSha256')
            ledger.value.pop('replayEvidenceSha256');ledger.save()
            self.assertEqual(b.freeze_replay(tmp,c,p,'a'*64),pin)
            ledger=b.Ledger(tmp,p);ledger.reserve(p['units'][0])
            ledger.value.pop('replayEvidencePinSha256');ledger.value.pop('replayEvidenceSha256');ledger.save()
            with self.assertRaisesRegex(b.Hold,'after held-out work began'):
                b.freeze_replay(tmp,c,p,'a'*64)

    def test_recovered_replay_is_hash_checked_without_new_inference(self):
        c,s,p=self.replay_fixture(1);bridge=ReplayBridge(s,('b'*64,))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'resource.json';b.atomic(path,resources(s))
            b.freeze_replay(tmp,c,p,'a'*64)
            ledger=b.Ledger(tmp,p);ledger.reserve(p['units'][0])
            ledger.mark(p['units'][0],'running',jobId='fixture-job',startedEpoch=1000,operationDeadlineEpoch=2170)
            with self.assertRaisesRegex(b.Hold,'hash is missing or changed'):
                run_isolated(tmp,c,p,bridge,'replay',path,clock=lambda:1000)
            self.assertFalse(any(n=='submit_analysis' for n,_ in bridge.calls))
            saved=b.read_json(Path(tmp)/'attempts'/(p['units'][0]['id']+'.json'))
            self.assertTrue(saved['resumed'])
            self.assertEqual(b.read_json(Path(tmp)/'ledger.json')['chargedCalls'],2)

    def test_runtime_components_measure_actual_output_not_response_budget(self):
        first=warm_metrics({});second=copy.deepcopy(first)
        second.update(inputBytes=200,elapsedSeconds=1.2)
        second['runtime'].update(eval_count=30,prompt_eval_duration=200000000,eval_duration=900000000,total_duration=1150000000)
        cold=copy.deepcopy(first);cold['runtime']['load_duration']=100000000
        timing=b.summarise_timing([first,second],[cold],output_budget=2048)
        self.assertEqual(timing['version'],'runtime-components-v1')
        self.assertEqual(timing['outputTokens'],20)
        self.assertEqual(timing['inputBytes'],150)
        self.assertAlmostEqual(timing['inputSecondsPerByte'],.001)
        self.assertAlmostEqual(timing['outputSecondsPerToken'],.04)
        self.assertAlmostEqual(timing['fixedSeconds'],.24)
        self.assertEqual(timing['loadSeconds'],.1)

    def test_runtime_components_missing_invalid_or_overbudget_stay_limited(self):
        good=warm_metrics({})
        for field in ('inputBytes','queueSeconds','elapsedSeconds'):
            bad=copy.deepcopy(good);bad.pop(field)
            self.assertIsNone(b.summarise_timing([good,bad],output_budget=2048))
        for value in (float('nan'),-1,0):
            bad=copy.deepcopy(good);bad['runtime']['eval_count']=value
            self.assertIsNone(b.summarise_timing([good,bad],output_budget=2048))
        bad=copy.deepcopy(good);bad['runtime']['eval_count']=2049
        self.assertIsNone(b.summarise_timing([good,bad],output_budget=2048))
        bad=copy.deepcopy(good);bad['elapsedSeconds']=.1
        self.assertIsNone(b.summarise_timing([good,bad],output_budget=2048))

    def test_exported_runtime_components_are_bound_to_qualified_development_rows(self):
        c,p,e=self.profile_evidence_fixture()
        out=b.validated_evidence(c,p,e)['profiles'][0]
        self.assertEqual(out['outputTokens'],10)
        self.assertEqual(out['inputBytes'],100)
        self.assertFalse(out['limitedTimingEvidence'])
        self.assertEqual(out['timing']['samples'],2)
        self.assertIsNone(out['timing']['loadSeconds'])
        self.assertRegex(out['timingReceiptSha256'],'^[a-f0-9]{64}$')
        e['attempts'][0]['inferenceMetrics'].pop('inputBytes')
        limited=b.validated_evidence(c,p,e)['profiles'][0]
        self.assertTrue(limited['limitedTimingEvidence'])
        self.assertIsNone(limited['timing']);self.assertIsNone(limited['outputTokens'])
        self.assertIsNone(limited['inputBytes'])

    def test_warmups_are_neutral_counted_grouped_and_exact_profile(self):
        c=corpus();s=context_state();p=b.make_plan(c,s)
        warmups=[u for u in p['units'] if u['phase']=='warmup']
        self.assertEqual(len(warmups),2)
        self.assertEqual(p['plannedCallCeiling'],232)
        self.assertGreaterEqual(p['unallocatedCallReserve'],50)
        packet_ids={r['id'] for r in c['packets']}
        for warmup in warmups:
            self.assertNotIn(warmup['packetId'],packet_ids)
            self.assertEqual(warmup['maxCalls'],1)
            self.assertTrue(warmup['arguments']['text'].startswith('Reply READY.'))
            self.assertNotIn('Dated project reference',warmup['arguments']['text'])
            self.assertEqual(warmup['expectedContextProfile'],warmup['contextAdmission']['profiles'][0]['selection'])
            start=p['units'].index(warmup)+1
            cases=[u for u in p['units'] if u.get('warmupId')==warmup['id']]
            self.assertEqual(p['units'][start:start+len(cases)],cases)
            self.assertTrue(all(u['phase'] in {'manual','classifier'} for u in cases))
        self.assertEqual([u['id'] for u in warmups],[u['id'] for u in b.make_plan(c,s)['units'] if u['phase']=='warmup'])
        self.assertEqual(sum(u['phase']=='cold_observation' for u in p['units']),10)

    def test_neutral_warmup_padding_resolves_large_profile_without_options(self):
        c=corpus();s=context_state()
        c['packets'][0]['prompt']+='x'*6500;c['packets'][0]['promptSha256']=b.sha(c['packets'][0]['prompt'])
        s['contextProfiles']['value']['profiles']=[context_fixture(s,'small',8192,2048),context_fixture(s,'large',16384,4096)]
        qualify_synthetic_profiles(s)
        p=b.make_plan(c,s)
        warmup=next(u for u in p['units'] if u['phase']=='warmup' and u['expectedContextProfile']['profileId']=='large')
        self.assertEqual(warmup['action'],'submit_analysis')
        self.assertNotIn('options',warmup['arguments'])
        self.assertNotIn('profileId',warmup['arguments'])
        self.assertNotIn('Dated project reference',warmup['arguments']['text'])
        self.assertTrue(warmup['contextAdmission']['fits'])

    def test_warmup_results_never_enter_quality_and_are_not_replayed(self):
        c=corpus();s=context_state();p=b.make_plan(c,s)
        warmup=next(u for u in p['units'] if u['phase']=='warmup' and u['runPhase']=='manual')
        cases=[u for u in p['units'] if u.get('warmupId')==warmup['id']][:2]
        p['units']=[warmup,*cases];units={u['id']:u for u in p['units']}
        class ProfileBridge(FakeBridge):
            def call(inner,name,args):
                inner.calls.append((name,copy.deepcopy(args)))
                if name=='get_ai_state': return copy.deepcopy(inner.s)
                if name=='submit_analysis': return dict(id=args['requestId'],status='queued')
                if name=='get_job': return dict(id=args['id'],status='completed')
                if name=='get_result':
                    unit=units[args['id']];profile=unit['expectedContextProfile'];fp=profile['qualificationFingerprint']
                    metrics=warm_metrics(fp)
                    if unit['phase']=='warmup': metrics['preDispatchResidency']['resident']=False
                    return dict(result=dict(answer='READY' if unit['phase']=='warmup' else '{"missing":null}',
                        routingDecision=dict(answerMetrics=metrics)),provenance=dict(contextProfile=profile,
                        model=dict(host=fp['host'],id=fp['modelTag'],digest=fp['modelDigest']),runtimeVersion=fp['runtimeVersion'],
                        inferencePolicySha256=fp['policySha256'],effectiveSettings=dict(value=s['settings'])))
                raise AssertionError(name)
        bridge=ProfileBridge(s)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'resource.json';b.atomic(path,resources(s))
            result=run_isolated(tmp,c,p,bridge,'manual',path,clock=lambda:1000)
            self.assertEqual(result['chargedCallCeiling'],3)
            self.assertEqual(result['savedAttempts'],2);self.assertEqual(result['savedWarmups'],1)
            self.assertEqual(result['warmCoverage']['completeCases'],1)
            self.assertTrue(all(r['phase']=='manual' for r in result['attempts']))
            self.assertEqual(b.validated_evidence(c,p,result)['profiles'][0]['samples'],2)
            mixed=copy.deepcopy(result);mixed['attempts']+=mixed['warmupAttempts']
            self.assertEqual(b.validated_evidence(c,p,mixed)['profiles'][0]['samples'],2)
            run_isolated(tmp,c,p,bridge,'manual',path,clock=lambda:1000)
            self.assertEqual(sum(name=='submit_analysis' for name,_ in bridge.calls),3)

    def test_unverified_warmup_stops_cases_and_cannot_be_skipped_on_resume(self):
        c=corpus();s=context_state();p=b.make_plan(c,s)
        warmup=next(u for u in p['units'] if u['phase']=='warmup' and u['runPhase']=='manual')
        p['units']=[warmup,next(u for u in p['units'] if u.get('warmupId')==warmup['id'])]
        bridge=FakeBridge(s)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'resource.json';b.atomic(path,resources(s))
            for _ in range(2):
                with self.assertRaises(b.Hold): run_isolated(tmp,c,p,bridge,'manual',path,clock=lambda:1000)
            self.assertEqual(sum(name=='submit_analysis' for name,_ in bridge.calls),1)
            result=b.report(tmp,c,p)
            self.assertEqual(result['savedWarmups'],1);self.assertEqual(result['savedAttempts'],0)
            self.assertEqual(result['chargedCallCeiling'],1)

    def test_warm_coverage_requires_fresh_exact_allocation_and_runtime_metrics(self):
        c,p,e=self.profile_evidence_fixture()
        self.assertEqual(b.warm_coverage(e['attempts'],p)['completeCases'],1)
        for mutate in ('cold','age','profile','timing','resumed'):
            changed=copy.deepcopy(e);row=changed['attempts'][0];metrics=row['inferenceMetrics']
            if mutate=='cold': metrics['preDispatchResidency']['resident']=False
            elif mutate=='age': metrics['preDispatchResidency']['ageSeconds']=None
            elif mutate=='profile': metrics['preDispatchResidency']['qualificationFingerprint']['contextTokens']=4096
            elif mutate=='timing': del metrics['runtime']['load_duration']
            else: row['resumed']=True
            self.assertEqual(b.warm_coverage(changed['attempts'],p)['missingCases'],1)
            out=b.validated_evidence(c,p,changed)
            self.assertFalse(out['profiles'])
            self.assertEqual(out['held'][0]['reason'],'missing_two_observed_warm_repetitions')

    def test_matched_prose_uses_90_floor_and_all_critical_checks(self):
        c=corpus();packet=next(p for p in c['packets'] if p['split']=='holdout')
        rows=[dict(phase='replay',mode=mode,packetId=packet['id'],repetition=1,completionStatus='completed',seconds=seconds,
                   grading=dict(quality=quality,criticalPassed=True))
              for mode,quality,seconds in zip(b.MODES,(.95,.98,.90),(2,3,4))]
        result=b.matched_mode_comparison(rows,c)
        self.assertTrue(all(r['matchedQualifiedCount']==1 for r in result['modes'].values()))
        self.assertIn('at least90/100',result['matchedDefinition'])
        rows[0]['grading']['criticalPassed']=False
        self.assertTrue(all(r['matchedQualifiedCount']==0 for r in b.matched_mode_comparison(rows,c)['modes'].values()))
        c,p,e=self.profile_evidence_fixture()
        for row,quality in zip(e['attempts'],(.95,.98)): row['grading']['quality']=quality
        self.assertEqual(len(b.validated_evidence(c,p,e)['profiles']),1)

    def test_cold_timing_requires_exact_runtime_profile_and_no_resume(self):
        c,p,e=self.profile_evidence_fixture()
        unit=copy.deepcopy(p['units'][0]);unit.update(id='d'*32,phase='cold_observation')
        unit['arguments']['requestId']=unit['id'];unit['argumentsSha256']=b.sha(unit['arguments'])
        p['units'].append(unit)
        cold=copy.deepcopy(e['attempts'][0]);cold.update(id=unit['id'],phase='cold_observation',argumentsSha256=unit['argumentsSha256'],
            residencyClaim='observed_not_loaded',seconds=5)
        cold['inferenceMetrics']['preDispatchResidency']['resident']=False
        e['attempts'].append(cold)
        self.assertEqual(b.validated_evidence(c,p,e)['profiles'][0]['coldSeconds'],5)
        for mutate in ('runtime','profile','purpose','resumed','warm','critical'):
            changed=copy.deepcopy(e);row=changed['attempts'][-1]
            if mutate=='runtime': row['result']['provenance']['runtimeVersion']='wrong'
            elif mutate=='profile': row['result']['provenance']['contextProfile']['profileFingerprint']='0'*64
            elif mutate=='purpose': row['result']['provenance']['contextProfile']['purpose']='history_v1'
            elif mutate=='resumed': row['resumed']=True
            elif mutate=='warm': row['inferenceMetrics']['preDispatchResidency']['resident']=True
            else: row['grading']['criticalPassed']=False
            self.assertIsNone(b.validated_evidence(c,p,changed)['profiles'][0]['coldSeconds'])

    def test_lease_timer_matches_bridge_outer_deadline_without_clipping(self):
        self.assertEqual(b.operation_lease_seconds(dict(queueSeconds=600,requestSeconds=180),{}),1170)
        self.assertEqual(b.operation_lease_seconds(dict(queueSeconds=0,requestSeconds=1),{}),330)
        self.assertEqual(b.operation_lease_seconds(dict(queueSeconds=600,requestSeconds=3600),{}),3630)
        self.assertEqual(b.operation_lease_seconds({},dict(timeoutSeconds=600)),630)

    def test_context_registry_and_declarations_change_frozen_identity(self):
        s=context_state();before=b.identity(s)
        s['contextProfiles']['revision']='profiles-r2'
        self.assertNotEqual(before,b.identity(s))
        s=context_state();s['models'][0]['declaredContextTokens']=65536
        self.assertNotEqual(before,b.identity(s))
        s=context_state();s['contextProfiles']['observedAt']='volatile observation'
        self.assertEqual(before,b.identity(s))

    def test_profile_preflight_uses_actual_profile_budget_and_fixed_classifier_cap(self):
        s=context_state();s['settings']['responseTokens']=6144
        s['contextProfiles']['value']['profiles']=[context_fixture(s,'ordinary',8192,2048),
                                                 context_fixture(s,'classifier',4096,512,'routing_v1')]
        qualify_synthetic_profiles(s)
        selected=dict(host='local',model=s['models'][0]['id'],digest=s['models'][0]['digest'])
        answer=b.profile_admission('x'*3000,s,'manual',selected)
        self.assertTrue(answer['fits']);self.assertEqual(answer['answer']['responseTokens'],2048)
        self.assertEqual(answer['profiles'][0]['selection']['profileId'],'ordinary')
        classification=b.profile_admission('x'*3000,s,'classifier',selected)
        self.assertFalse(classification['fits'])
        classification=b.profile_admission('short',s,'classifier',selected)
        self.assertTrue(classification['fits']);self.assertEqual(classification['classifier']['responseTokens'],512)
        self.assertEqual(classification['profiles'][0]['selection']['purpose'],'routing_v1')

    def test_profile_screening_uses_selected_qualification_not_default_flags(self):
        s=context_state()
        s['contextProfiles']['value']['profiles']=[context_fixture(s,'small',8192,2048),context_fixture(s,'large',16384,4096)]
        qualify_synthetic_profiles(s)
        model=s['models'][0];model['verified']={}
        self.assertTrue(b.candidate_groups(s)['coding'])
        small=next(q for q in model['qualificationProfiles'] if q['qualificationFingerprint']['contextTokens']==8192)
        small['verified']={'text':True}
        selected=dict(host=model['host'],model=model['id'],digest=model['digest'])
        # The actual bridge picks the small text-qualified profile. The harness
        # may not pretend it chose a different coding-qualified larger profile.
        held=b.profile_admission('short',s,'manual',selected,{'text','coding'})
        self.assertFalse(held['fits']);self.assertIn('category capability',held['holds'][0])
        small['verified']={}
        admitted=b.profile_admission('short',s,'manual',selected,{'text','coding'})
        self.assertTrue(admitted['fits']);self.assertEqual(admitted['profiles'][0]['selection']['profileId'],'large')
        classifier=b.profile_admission('short',s,'classifier',selected)
        self.assertTrue(classifier['fits'])
        self.assertEqual(classifier['profiles'][0]['capabilityContext']['profileId'],'large')
        self.assertEqual(classifier['profiles'][0]['selection']['responseTokens'],512)
        before=b.identity(s);small['verified']={'text':True}
        self.assertNotEqual(before,b.identity(s))
        model['contextIdentity']['runtimeVersion']='changed'
        self.assertFalse(any(b.candidate_groups(s).values()))

    def test_profile_projection_missing_holds_before_any_inference_charge(self):
        c=corpus();s=context_state();del s['models'][0]['contextIdentity']
        p=b.make_plan(c,s);p['units']=p['units'][:1];bridge=FakeBridge(s)
        self.assertFalse(p['units'][0]['contextAdmission']['fits'])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'resource.json';b.atomic(path,resources(s))
            result=run_isolated(tmp,c,p,bridge,'manual',path,clock=lambda:1000)
            self.assertEqual(result['chargedCallCeiling'],0)
            self.assertEqual(result['contextBudgetSummary']['heldUnits'],1)
            self.assertFalse(any(n=='submit_analysis' for n,_ in bridge.calls))
        s=context_state();s['contextProfiles']=None
        p=b.make_plan(c,s)
        self.assertTrue(p['contextBudgetHolds'])
        self.assertTrue(p['warmupHolds'])

    def profile_evidence_fixture(self, phase='manual', dynamic=False):
        c=corpus();s=context_state()
        s['settings']['responseTokens']=6144
        s['contextProfiles']['value']['profiles']=[context_fixture(s,'ordinary-small',8192,2048),
            context_fixture(s,'ordinary-large',16384,4096),context_fixture(s,'classifier',4096,512,'routing_v1')]
        qualify_synthetic_profiles(s)
        packet_ids={c['packets'][0]['id']}
        if dynamic:
            second=c['packets'][1];second['prompt']+='x'*6500;second['promptSha256']=b.sha(second['prompt'])
            second['task']=c['packets'][0]['task'];packet_ids.add(second['id'])
        p=b.make_plan(c,s)
        p['units']=[u for u in p['units'] if u['phase']==phase and u['packetId'] in packet_ids]
        rows=[]
        for u in p['units']:
            rows.append(dict(id=u['id'],argumentsSha256=u['argumentsSha256'],packetId=u['packetId'],phase=phase,
                result=dict(provenance=dict(model=dict(host='local',id=s['models'][0]['id'],digest=s['models'][0]['digest']),
                    runtimeVersion=s['hosts'][0]['runtimeVersion'],inferencePolicySha256=s['hosts'][0]['inferencePolicySha256'],
                    effectiveSettings=dict(value=s['settings']),contextProfile=copy.deepcopy(u['expectedContextProfile']))),
                grading=dict(status='graded',quality=1,criticalPassed=True),residencyClaim='observed_loaded',seconds=2,
                completionStatus='completed',inferenceMetrics=warm_metrics(u['expectedContextProfile']['qualificationFingerprint'])))
        return c,p,dict(corpusSha256=b.sha(c),attempts=rows)

    def test_profile_export_binds_actual_budget_purpose_and_profile_receipt(self):
        c,p,e=self.profile_evidence_fixture()
        out=b.validated_evidence(c,p,e)
        self.assertEqual(len(out['profiles']),1)
        self.assertEqual(out['profiles'][0]['responseTokens'],2048)
        self.assertEqual(out['profiles'][0]['purpose'],'ordinary')
        for key,value in [('registryRevision','changed'),('purpose','history_v1'),('profileFingerprint','0'*64)]:
            changed=copy.deepcopy(e)
            changed['attempts'][0]['result']['provenance']['contextProfile'][key]=value
            self.assertFalse(b.validated_evidence(c,p,changed)['profiles'])
        missing=copy.deepcopy(e)
        for row in missing['attempts']: del row['result']['provenance']['contextProfile']
        self.assertFalse(b.validated_evidence(c,p,missing)['profiles'])
        c,p,e=self.profile_evidence_fixture('classifier')
        out=b.validated_evidence(c,p,e)
        self.assertEqual(out['classifiers'][0]['contextTokens'],4096)
        self.assertEqual(out['classifiers'][0]['responseTokens'],512)
        self.assertEqual(out['classifiers'][0]['purpose'],'routing_v1')

    def test_profile_export_does_not_mix_different_dynamic_contexts(self):
        c,p,e=self.profile_evidence_fixture(dynamic=True)
        out=b.validated_evidence(c,p,e)
        self.assertEqual(len(out['profiles']),2)
        self.assertEqual({(r['contextTokens'],r['responseTokens']) for r in out['profiles']},{(8192,2048),(16384,4096)})
        self.assertTrue(all(r['samples']==2 for r in out['profiles']))

    def test_c2_local_lock_is_kernel_held_and_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/b.C2_LOCK_NAME
            with b.Lock(path):
                with self.assertRaises(b.Hold):
                    with b.inference_leases({'local'},local_path=path): pass
            self.assertTrue(path.exists())
            with b.inference_leases({'local'},local_path=path):
                with self.assertRaises(b.Hold):
                    with b.Lock(path): pass
            with b.Lock(path): pass

    def test_msi_lease_is_not_a_local_proxy_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/b.C2_LOCK_NAME
            with self.assertRaisesRegex(b.Hold,'on-host MSI'):
                with b.inference_leases({'local','msi'},local_path=path): pass
            self.assertFalse(path.exists())
            events=[]
            class LiveRemote:
                def assert_alive(self, min_remaining_seconds=0):
                    if events[-1] != 'acquired': raise b.Hold('remote lost')
            @contextmanager
            def remote():
                events.append('acquired')
                try: yield LiveRemote()
                finally: events.append('released')
            with self.assertRaises(RuntimeError):
                with b.inference_leases({'local','msi'},local_path=path,msi_lease=remote):
                    self.assertEqual(events,['acquired'])
                    raise RuntimeError('Owned dispatch failed')
            self.assertEqual(events,['acquired','released'])
            with b.Lock(path): pass

    def test_unavailable_msi_lease_holds_before_reservation(self):
        c=corpus();s=state(1)
        s['models'][0]['host']='msi';s['hosts'][0]['id']='msi'
        p=b.make_plan(c,s);p['units']=p['units'][:1];bridge=FakeBridge(s)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'resource.json';b.atomic(path,resources(s))
            with self.assertRaisesRegex(b.Hold,'on-host MSI'):
                b.run(tmp,c,p,bridge,'manual',path,clock=lambda:1000)
            self.assertEqual(b.read_json(Path(tmp)/'ledger.json')['chargedCalls'],0)
            self.assertFalse(any(n=='submit_analysis' for n,_ in bridge.calls))

    def test_host_lease_spans_dispatch_and_result_and_releases_on_ack_loss(self):
        c=corpus();s=state(1);p=b.make_plan(c,s);p['units']=p['units'][:1]
        held=[]
        @contextmanager
        def lease(hosts):
            held.append(set(hosts))
            try: yield
            finally: held.pop()
        class LeasedBridge(FakeBridge):
            def call(inner,name,args):
                if name in ('submit_analysis','get_job','get_result'):
                    self.assertEqual(held,[{'local'}])
                return super().call(name,args)
        for fail in (False,True):
            bridge=LeasedBridge(s,fail_submit=fail)
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/'resource.json';b.atomic(path,resources(s))
                if fail:
                    with self.assertRaises(b.Hold):
                        b.run(tmp,c,p,bridge,'manual',path,clock=lambda:1000,lease_factory=lease)
                else:
                    b.run(tmp,c,p,bridge,'manual',path,clock=lambda:1000,lease_factory=lease)
                self.assertEqual(held,[])

    def test_lost_host_lease_holds_and_retains_acknowledged_job_without_replay(self):
        c=corpus();s=state(1);p=b.make_plan(c,s);p['units']=p['units'][:1]
        class Probe:
            alive=True
            def assert_alive(self, min_remaining_seconds=0):
                if not self.alive: raise b.Hold('synthetic remote pipe closed')
        probe=Probe()
        held=[]
        @contextmanager
        def lease(hosts):
            held.append(set(hosts))
            try: yield probe
            finally: held.pop()
        class LosingBridge(FakeBridge):
            def call(inner,name,args):
                if name in ('get_job','get_result'): self.assertEqual(held,[{'local'}])
                result=super().call(name,args)
                if name=='submit_analysis': probe.alive=False
                return result
        bridge=LosingBridge(s)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'resource.json';b.atomic(path,resources(s))
            with self.assertRaisesRegex(b.Hold,'Ownership loss'):
                b.run(tmp,c,p,bridge,'manual',path,clock=lambda:1000,lease_factory=lease)
            row=b.read_json(Path(tmp)/'ledger.json')['reservations'][p['units'][0]['id']]
            self.assertEqual(row['jobId'],'fixture-job');self.assertTrue(row['hostLeaseLost'])
            self.assertEqual(row['status'],'completed');self.assertEqual(held,[])
            self.assertEqual(run_isolated(tmp,c,p,bridge,'manual',path,clock=lambda:1000)['savedAttempts'],1)
            self.assertEqual(sum(n=='submit_analysis' for n,_ in bridge.calls),1)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'resource.json';b.atomic(path,resources(s))
            with self.assertRaisesRegex(b.Hold,'lease lost'):
                b.run(tmp,c,p,FakeBridge(s),'manual',path,clock=lambda:1000,lease_factory=lease)
            self.assertEqual(b.read_json(Path(tmp)/'ledger.json')['chargedCalls'],0)

    def test_mixed_host_lost_lease_keeps_both_handles_until_original_deadline(self):
        c=corpus();s=state(1);s['settings'].update(queueSeconds=0,requestSeconds=1)
        p=b.make_plan(c,s);p['units']=[next(u for u in p['units'] if u['phase']=='replay')]
        instant=[1000];held=[]
        class Probe:
            alive=True
            def assert_alive(self,min_remaining_seconds=0):
                if not self.alive: raise b.Hold('remote pipe lost')
        probe=Probe()
        @contextmanager
        def lease(hosts):
            held.append(set(hosts))
            try: yield probe
            finally: held.pop()
        class UnavailableBridge(FakeBridge):
            def call(inner,name,args):
                if name=='get_job':
                    self.assertEqual(held,[{'local','msi'}])
                    raise b.Hold('read-only endpoint unavailable')
                result=super().call(name,args)
                if name=='submit_analysis': probe.alive=False
                return result
        bridge=UnavailableBridge(s)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'resource.json';b.atomic(path,resources(s))
            b.freeze_replay(tmp,c,p,'a'*64)
            with self.assertRaisesRegex(b.Hold,'original deadline'):
                b.run(tmp,c,p,bridge,'replay',path,clock=lambda:instant[0],
                    sleep=lambda seconds:instant.__setitem__(0,instant[0]+seconds),lease_factory=lease)
            row=b.read_json(Path(tmp)/'ledger.json')['reservations'][p['units'][0]['id']]
            self.assertEqual(instant[0],row['operationDeadlineEpoch'])
            self.assertEqual(row['status'],'uncertain');self.assertTrue(row['hostLeaseLost'])
            self.assertEqual(held,[])
            self.assertEqual(sum(name=='submit_analysis' for name,_ in bridge.calls),1)

    @staticmethod
    def replay_classifications(c):
        return [dict(phase='replay',mode=mode,packetId=p['id'],repetition=repeat,
                     result=dict(result=dict(routingDecision=dict(fallback=False,
                         classification={k:p[k] for k in ('task','complexity','responseFormat')},
                         classifier=dict(host='local',id='fixture',digest='a'*64,profile='routing_v1')))))
                for p in c['packets'] if p['split']=='holdout' for mode in b.MODES for repeat in (1,2)]

    def test_heldout_accuracy_scores_all_labels_without_extra_calls(self):
        c=corpus();rows=self.replay_classifications(c)
        score=b.heldout_classifier_accuracy(rows,c)
        self.assertEqual(score['expected'],60)
        self.assertEqual(score['exactLabelsAccuracyPercent'],100)
        self.assertEqual(score['acceptance'],'passed')
        self.assertFalse(score['profilePromotion'])
        self.assertTrue(all(m['recorded']==20 for m in score['modes'].values()))
        for row in rows[:7]: row['result']['result']['routingDecision']['classification']['complexity']='complex'
        score=b.heldout_classifier_accuracy(rows,c)
        self.assertEqual(score['categoryAccuracyPercent'],100)
        self.assertLess(score['exactLabelsAccuracyPercent'],90)
        self.assertEqual(score['acceptance'],'failed')

    def test_heldout_accuracy_missing_fallback_malformed_failures_are_not_dropped(self):
        c=corpus();rows=self.replay_classifications(c)
        rows.pop()
        rows[0]['result']['result']['routingDecision']['fallback']=True
        rows[1]['result']['result']['routingDecision']['classification']={'task':'analysis'}
        score=b.heldout_classifier_accuracy(rows,c)
        self.assertEqual(score['expected'],60)
        self.assertEqual(score['missing'],1)
        self.assertEqual(score['fallbackCount'],1)
        self.assertEqual(score['categoryAccuracyPercent'],95)
        self.assertFalse(score['criticalPassed'])
        self.assertEqual(score['acceptance'],'incomplete')
        with self.assertRaises(ValueError): b.heldout_classifier_accuracy(rows+[rows[0]],c)
        self.assertEqual(b.heldout_classifier_accuracy([],c)['acceptance'],'not_run')

    def test_corpus_freeze_and_split(self):
        c = corpus()
        self.assertEqual(b.validate_corpus(c)['holdout'],10)
        c['packets'][0]['prompt'] += 'changed'
        with self.assertRaises(ValueError): b.validate_corpus(c)

    def test_source_hash_and_excerpt_required(self):
        c=corpus();c['packets'][0]['sources'][0]['excerptSha256']='0'*64
        with self.assertRaises(ValueError): b.validate_corpus(c)

    def test_exact_thirty_and_project_splits(self):
        c=corpus();c['packets'][0]['split']='holdout'
        with self.assertRaises(ValueError): b.validate_corpus(c)
        c=corpus();c['packets'].pop()
        with self.assertRaises(ValueError): b.validate_corpus(c)

    def test_plan_budget_and_holdout_only_replay(self):
        c=corpus();p=b.make_plan(c,state())
        self.assertEqual(p['plannedCallCeiling'],430)
        self.assertEqual(sum(u['phase']=='manual' for u in p['units']),180)
        self.assertEqual(sum(u['phase']=='replay' for u in p['units']),60)
        self.assertEqual(sum(u['phase']=='classifier' for u in p['units']),120)
        self.assertEqual(sum(u['phase']=='cold_observation' for u in p['units']),10)
        packets={r['id']:r for r in c['packets']}
        self.assertTrue(all(packets[u['packetId']]['split']=='holdout' for u in p['units'] if u['phase']=='replay'))
        self.assertTrue(all(packets[u['packetId']]['split']=='development' for u in p['units'] if u['phase']=='classifier'))

    def test_evaluator_and_labels_never_sent(self):
        c=corpus();p=b.make_plan(c,state())
        for u in p['units']:
            self.assertFalse({'evaluator','rubric','expected','task','complexity','split'} & set(u['arguments']))
            if u['phase']=='classifier':
                self.assertEqual(set(u['arguments']),{'text','host','model','requestId'})
            else:
                self.assertEqual(u['arguments']['contextScope'],'supplied_text_only')

    def test_candidates_distinct_digests_and_unavailable_held(self):
        s=state(5);s['models'].append(dict(s['models'][0],host='msi'))
        groups=b.candidate_groups(s)
        self.assertTrue(all(len(v)==3 and len({r['digest'] for r in v})==3 for v in groups.values()))
        for row in s['models']: row['eligible']=False
        self.assertEqual(b.make_plan(corpus(),s)['missingCategories'],sorted(b.TASKS))

    def test_aliases_cannot_replace_distinct_msi_candidate_or_inflate_calls(self):
        s=state(2)
        s['models'].append(dict(s['models'][0],id='alias-of-model-0'))
        s['models'].append(dict(s['models'][0],host='msi',id='msi-third',digest='f'*64))
        groups=b.candidate_groups(s)
        expected={s['models'][0]['digest'],s['models'][1]['digest'],'f'*64}
        self.assertTrue(all({r['digest'] for r in group}==expected for group in groups.values()))
        self.assertTrue(all({r['host'] for r in group}=={'local','msi'} for group in groups.values()))
        self.assertEqual(b.make_plan(corpus(),s)['plannedCallCeiling'],430)

    def test_shared_digest_host_assignment_preserves_separate_host_provenance(self):
        s=state(3)
        s['models'].append(dict(s['models'][0],host='msi',id='msi-shared-digest'))
        for group in b.candidate_groups(s).values():
            self.assertEqual(len({r['digest'] for r in group}),3)
            self.assertEqual({r['host'] for r in group},{'local','msi'})
            remote=next(r for r in group if r['host']=='msi')
            self.assertEqual(remote['model'],'msi-shared-digest')
        s['models']=[s['models'][0],s['models'][-1]]
        self.assertTrue(all(len(group)==1 for group in b.candidate_groups(s).values()))

    def test_host_coverage_never_invents_or_reuses_ineligible_qualification(self):
        s=state(3)
        remote=dict(s['models'][0],host='msi',id='msi-unqualified',digest='f'*64,verified={'text':True})
        s['models'].append(remote)
        groups=b.candidate_groups(s)
        self.assertTrue(any(r['host']=='msi' for r in groups['analysis']))
        self.assertTrue(all(r['host']=='local' for r in groups['coding']+groups['tools']))
        for change in ({'eligible':False},{'stale':True},{'verified':{}}):
            s['models'][-1]=dict(remote,**change)
            self.assertTrue(all(r['host']=='local' for group in b.candidate_groups(s).values() for r in group))

    def test_capability_and_actual_tool_schema_both_required(self):
        self.assertTrue(b.readiness(state(),TOOLS)['ready'])
        s=state();s.pop('routingCapabilities')
        self.assertFalse(b.readiness(s,TOOLS)['ready'])
        self.assertFalse(b.readiness(state(),[])['ready'])

    def test_request_ids_bind_full_plan_and_prompt(self):
        c=corpus();first=b.make_plan(c,state())
        second=b.make_plan(c,state())
        self.assertEqual(first,second)
        c['packets'][0]['prompt']+='new question'
        c['packets'][0]['promptSha256']=b.sha(c['packets'][0]['prompt'])
        self.assertNotEqual(first['units'][0]['id'],b.make_plan(c,state())['units'][0]['id'])

    def test_strict_json_rejects_fences_bool_integer_and_capping(self):
        packet=corpus()['packets'][0]
        self.assertEqual(b.grade(packet,'{"missing":null}')['quality'],1)
        self.assertEqual(b.grade(packet,'```json\n{"missing":null}\n```')['quality'],0)
        packet['evaluator']['expected']={'value':True}
        self.assertEqual(b.grade(packet,'{"value":1}')['quality'],0)
        self.assertEqual(b.grade(packet,'{"value":true}',truncated=True)['quality'],0)

    def test_expression_is_compared_without_execution(self):
        p=corpus()['packets'][0];p['evaluator']=dict(kind='expression_json',expected={'replacement':'len(data) <= MAX_FILE'})
        self.assertEqual(b.grade(p,'{"replacement":"len(data)<=MAX_FILE"}')['quality'],1)
        self.assertEqual(b.grade(p,'{"replacement":"__import__(\"os\").remove(\"anything\")"}')['quality'],0)

    def test_human_grade_requires_actual_bound_review(self):
        p=corpus()['packets'][0];p['evaluator']={'kind':'human_rubric'}
        self.assertEqual(b.grade(p,'An answer')['status'],'human_review_pending')
        with self.assertRaises(ValueError): b.grade(p,'An answer',judgment={'quality':1})
        judgment=dict(promptSha256=p['promptSha256'],answerSha256=b.sha('An answer'),quality=.8,
                      criticalPassed=True,reviewedBy='actual human fixture',reviewedAt=b.utc(),notes='Criterion 4 absent')
        self.assertEqual(b.grade(p,'An answer',judgment=judgment)['quality'],.8)

    def test_classifier_grade_all_three_labels(self):
        p=corpus()['packets'][0]
        value={k:p[k] for k in ('task','complexity','responseFormat')}
        self.assertEqual(b.grade_classification(p,{'classification':value})['quality'],1)
        value['complexity']='complex'
        graded=b.grade_classification(p,{'classification':value})
        self.assertEqual(graded['quality'],1)
        self.assertFalse(graded['exactLabelsPassed'])

    def test_budget_charge_idempotency_and_immutable_plan(self):
        p=b.make_plan(corpus(),state());u=p['units'][0]
        with tempfile.TemporaryDirectory() as tmp:
            l=b.Ledger(tmp,p,clock=lambda:1000);l.begin();l.reserve(u);l.reserve(u)
            self.assertEqual(l.value['chargedCalls'],1)
            l.value['chargedCalls']=600
            with self.assertRaises(b.Hold): l.reserve(p['units'][1])
            l.end()
            other=copy.deepcopy(p);other['fixtureVersion']='different'
            with self.assertRaises(b.Hold): b.Ledger(tmp,other)

    def test_active_time_excludes_normal_pause_but_conserves_crash(self):
        p=b.make_plan(corpus(),state());clock=[1000]
        with tempfile.TemporaryDirectory() as tmp:
            l=b.Ledger(tmp,p,clock=lambda:clock[0]);l.begin();clock[0]+=25;l.end()
            clock[0]+=99999
            l=b.Ledger(tmp,p,clock=lambda:clock[0]);l.begin()
            self.assertEqual(l.elapsed(),25)
            clock[0]+=21601
            with self.assertRaises(b.Hold): b.Ledger(tmp,p,clock=lambda:clock[0]).begin()

    def test_resource_receipt_must_be_fresh_exact_and_bounded(self):
        s=state();r=resources(s)
        self.assertEqual(b.resource_check(r,s,1001),{'local','msi'})
        with self.assertRaises(b.Hold): b.resource_check(r,s,1061)
        r['otherClientsIdle']=False
        with self.assertRaises(b.Hold): b.resource_check(r,s,1001)

    def test_old_installation_does_not_dispatch(self):
        c=corpus();s=state();p=b.make_plan(c,s);s.pop('routingCapabilities')
        bridge=FakeBridge(s)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(b.Hold): run_isolated(tmp,c,p,bridge,'manual',Path(tmp)/'absent.json')
        self.assertFalse(any(n=='submit_analysis' for n,_ in bridge.calls))

    def test_ack_loss_cannot_resubmit_on_resume(self):
        c=corpus();s=state();p=b.make_plan(c,s);p['units']=p['units'][:1]
        bridge=FakeBridge(s,fail_submit=True)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'resource.json';b.atomic(path,resources(s))
            with self.assertRaises(b.Hold): run_isolated(tmp,c,p,bridge,'manual',path,clock=lambda:1000)
            bridge.fail_submit=False
            with self.assertRaises(b.Hold): run_isolated(tmp,c,p,bridge,'manual',path,clock=lambda:1000)
            self.assertEqual(sum(n=='submit_analysis' for n,_ in bridge.calls),1)

    def test_retained_result_not_generated_twice_and_no_promotion(self):
        c=corpus();s=state();p=b.make_plan(c,s);p['units']=p['units'][:1]
        bridge=FakeBridge(s)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'resource.json';b.atomic(path,resources(s))
            result=run_isolated(tmp,c,p,bridge,'manual',path,clock=lambda:1000)
            self.assertEqual(result['savedAttempts'],1)
            run_isolated(tmp,c,p,bridge,'manual',path,clock=lambda:1000)
            self.assertEqual(sum(n=='submit_analysis' for n,_ in bridge.calls),1)
            exported=b.validated_evidence(c,p,result)
            self.assertFalse(exported['profiles'])
            self.assertEqual(exported['held'][0]['reason'],'missing_or_mismatched_effective_fingerprint')

    def evidence_fixture(self, phase='manual'):
        c=corpus();s=state();s['hosts'][0]['inferencePolicySha256']=None
        p=b.make_plan(c,s)
        first=next(u for u in p['units'] if u['phase']==phase)
        p['units']=[u for u in p['units'] if u['phase']==phase and u['packetId']==first['packetId'] and
                    u['expectedSelection']==first['expectedSelection']]
        rows=[]
        for u in p['units']:
            rows.append(dict(id=u['id'],argumentsSha256=u['argumentsSha256'],packetId=u['packetId'],phase=phase,
                result=dict(provenance=dict(model=dict(host=u['expectedSelection']['host'],id=u['expectedSelection']['model'],digest=u['expectedSelection']['digest']),
                    runtimeVersion='fixture-runtime',effectiveSettings=dict(value=s['settings']),inferencePolicySha256=None)),
                grading=dict(status='graded',quality=1,criticalPassed=True),residencyClaim='observed_loaded',seconds=2,
                completionStatus='completed',inferenceMetrics=warm_metrics(dict(host=u['expectedSelection']['host'],
                    modelTag=u['expectedSelection']['model'],modelDigest=u['expectedSelection']['digest'],
                    runtimeVersion='fixture-runtime',policySha256=None,contextTokens=s['settings']['contextTokens'],
                    responseTokens=512 if phase=='classifier' else s['settings']['responseTokens']))))
        return c,p,dict(corpusSha256=b.sha(c),attempts=rows)

    def test_export_explicit_null_policy_is_valid_but_missing_policy_is_held(self):
        c,p,e=self.evidence_fixture()
        out=b.validated_evidence(c,p,e)
        self.assertEqual(len(out['profiles']),1)
        self.assertIsNone(out['profiles'][0]['policySha256'])
        self.assertFalse(out['installedAcceptance'])
        for r in e['attempts']: del r['result']['provenance']['inferencePolicySha256']
        out=b.validated_evidence(c,p,e)
        self.assertFalse(out['profiles'])
        self.assertEqual(out['held'][0]['reason'],'missing_or_mismatched_effective_fingerprint')

    def test_same_digest_aliases_export_separate_profiles_and_classifier_groups(self):
        c,p,e=self.evidence_fixture()
        extra_units=[]; extra_rows=[]
        for unit,row in zip(p['units'],e['attempts']):
            other=copy.deepcopy(unit); other['id']=b.sha(dict(original=unit['id'],alias=True))[:32]
            other['expectedSelection']['model']='alias'
            extra_units.append(other)
            receipt=copy.deepcopy(row); receipt['id']=other['id']
            receipt['result']['provenance']['model']['id']='alias'
            receipt['inferenceMetrics']['preDispatchResidency']['qualificationFingerprint']['modelTag']='alias'
            extra_rows.append(receipt)
        p['units']+=extra_units; e['attempts']+=extra_rows
        exported=b.validated_evidence(c,p,e)
        self.assertEqual(len(exported['profiles']),2)
        self.assertEqual({r['modelTag'] for r in exported['profiles']},{'alias',p['units'][0]['expectedSelection']['model']})
        classifier_rows=[]
        for tag in ('original','alias'):
            classifier_rows.append(dict(phase='classifier',result=dict(provenance=dict(model=dict(host='local',id=tag,digest='a'*64))),grading={}))
        self.assertEqual(len(b.classifier_accuracy(classifier_rows)),2)

    def test_classifier_export_has_fixed_profile_and_response_budget(self):
        c,p,e=self.evidence_fixture('classifier')
        out=b.validated_evidence(c,p,e)
        self.assertEqual(len(out['classifiers']),1)
        self.assertEqual(out['classifiers'][0]['profile'],'routing_v1')
        self.assertEqual(out['classifiers'][0]['responseTokens'],512)
        self.assertNotIn('task',out['classifiers'][0])

    def test_answer_export_retains_critical_safe_91_and_faster_88(self):
        c,p,e=self.evidence_fixture()
        extras=[];receipts=[]
        for unit,row in zip(p['units'],e['attempts']):
            row['grading']['quality']=.91
            row['inferenceMetrics']['elapsedSeconds']=3
            other=copy.deepcopy(unit);other['id']=b.sha(dict(original=unit['id'],model='faster'))[:32]
            other['expectedSelection'].update(model='model-1',digest='1'*64)
            other['arguments'].update(requestId=other['id'],model='model-1')
            other['argumentsSha256']=b.sha(other['arguments'])
            receipt=copy.deepcopy(row);receipt.update(id=other['id'],argumentsSha256=other['argumentsSha256'])
            receipt['grading']['quality']=.88
            receipt['result']['provenance']['model'].update(id='model-1',digest='1'*64)
            receipt['inferenceMetrics']['elapsedSeconds']=1
            receipt['inferenceMetrics']['preDispatchResidency']['qualificationFingerprint'].update(modelTag='model-1',modelDigest='1'*64)
            extras.append(other);receipts.append(receipt)
        p['units']+=extras;e['attempts']+=receipts
        out=b.validated_evidence(c,p,e);profiles={r['modelTag']:r for r in out['profiles']}
        self.assertEqual(len(profiles),2);self.assertFalse(out['rejectedProfiles'])
        self.assertEqual(sorted(r['quality'] for r in profiles.values()),[88,91])
        self.assertEqual(profiles['model-1']['warmSeconds'],1)
        self.assertEqual(profiles['model-1']['timing']['version'],'runtime-components-v1')
        self.assertTrue(b.critical_safe_answer(receipts[0]))
        self.assertFalse(b.qualified_answer(receipts[0])) # Conservative matched-speed report remains >=90.

    def test_classifier_export_retains_90_floor(self):
        c,p,e=self.evidence_fixture('classifier')
        for row in e['attempts']:row['grading']['quality']=.88
        out=b.validated_evidence(c,p,e)
        self.assertFalse(out['classifiers']);self.assertEqual(len(out['rejectedProfiles']),1)
        self.assertEqual(out['rejectedProfiles'][0]['quality'],88)
        self.assertEqual(out['held'][0]['reason'],'quality_or_critical_gate_failed')

    def test_under_90_export_keeps_critical_grading_and_coding_guards(self):
        for change in ('critical','pending','coding','invalid'):
            with self.subTest(change=change):
                c,p,e=self.evidence_fixture()
                for row in e['attempts']:row['grading']['quality']=.88
                if change=='critical':e['attempts'][0]['grading']['criticalPassed']=False
                elif change=='pending':e['attempts'][0]['grading']['status']='human_review_pending'
                elif change=='invalid':e['attempts'][0]['grading']['quality']=float('nan')
                else:
                    packet=next(packet for packet in c['packets'] if packet['id']==e['attempts'][0]['packetId'])
                    packet['task']='coding';p['corpusSha256']=b.sha(c);e['corpusSha256']=b.sha(c)
                out=b.validated_evidence(c,p,e)
                self.assertFalse(out['profiles'])
                if change=='coding':self.assertEqual(out['held'][0]['reason'],'executable_coding_evidence_unavailable')

    def test_under_90_critical_safe_cold_timing_is_not_dropped(self):
        c,p,e=self.profile_evidence_fixture()
        for row in e['attempts']:row['grading']['quality']=.88
        unit=copy.deepcopy(p['units'][0]);unit.update(id='d'*32,phase='cold_observation')
        unit['arguments']['requestId']=unit['id'];unit['argumentsSha256']=b.sha(unit['arguments']);p['units'].append(unit)
        cold=copy.deepcopy(e['attempts'][0]);cold.update(id=unit['id'],phase='cold_observation',argumentsSha256=unit['argumentsSha256'],
            residencyClaim='observed_not_loaded',seconds=5)
        cold['inferenceMetrics']['preDispatchResidency']['resident']=False;e['attempts'].append(cold)
        profile=b.validated_evidence(c,p,e)['profiles'][0]
        self.assertEqual(profile['quality'],88);self.assertEqual(profile['coldSeconds'],5)

    def test_export_rejects_wrong_runtime_and_resumed_latency(self):
        c,p,e=self.evidence_fixture()
        for r in e['attempts']: r['result']['provenance']['runtimeVersion']='changed'
        self.assertFalse(b.validated_evidence(c,p,e)['profiles'])
        c,p,e=self.evidence_fixture()
        for r in e['attempts']: r['resumed']=True
        self.assertEqual(b.validated_evidence(c,p,e)['held'][0]['reason'],'missing_two_observed_warm_repetitions')

    def test_mode_latency_only_uses_same_correct_holdouts(self):
        c=corpus();packet=next(p for p in c['packets'] if p['split']=='holdout');rows=[]
        for mode,seconds in zip(b.MODES,(3,2,4)):
            rows.append(dict(phase='replay',mode=mode,packetId=packet['id'],repetition=1,
                             completionStatus='completed',grading=dict(quality=1,criticalPassed=True),seconds=seconds))
        comparison=b.matched_mode_comparison(rows,c)
        self.assertEqual(comparison['modes']['fast']['matchedCompletionMedianSeconds'],2)
        rows[0]['grading']['quality']=0
        self.assertIsNone(b.matched_mode_comparison(rows,c)['modes']['fast']['matchedCompletionMedianSeconds'])

    def test_heldout_manual_oracle_cannot_change_role_profile(self):
        c,p,e=self.evidence_fixture()
        development=b.validated_evidence(c,p,e)['profiles'][0]
        held=next(packet for packet in c['packets'] if packet['split']=='holdout')
        first=p['units'][0]
        unit=dict(first,id='holdout-unit',packetId=held['id'],argumentsSha256='heldout-hash')
        p['units'].append(unit)
        row=copy.deepcopy(e['attempts'][0]);row.update(id=unit['id'],packetId=held['id'],argumentsSha256=unit['argumentsSha256'])
        row['grading']=dict(status='graded',quality=0,criticalPassed=False)
        e['attempts'].append(row)
        self.assertEqual(b.validated_evidence(c,p,e)['profiles'][0],development)
        e['attempts']=[row]
        self.assertFalse(b.validated_evidence(c,p,e)['profiles'])

    def test_allowlisted_repair_fixtures_execute_only_trusted_operations(self):
        self.assertTrue(b.bounded_repair_fixture('utf8_guard','len(data)<=MAX_FILE')['passed'])
        self.assertFalse(b.bounded_repair_fixture('utf8_guard','len(content)<=MAX_FILE')['passed'])
        self.assertTrue(b.bounded_repair_fixture('mw5_rate','count ? correct / count : null')['passed'])
        self.assertFalse(b.bounded_repair_fixture('mw5_rate','count ? correct / count : 0')['passed'])
        self.assertTrue(b.bounded_repair_fixture('stats_missing','float(numeric.sum()) if complete else None')['passed'])
        self.assertFalse(b.bounded_repair_fixture('stats_missing','float(numeric.sum()) if complete else 0')['passed'])
        self.assertFalse(b.bounded_repair_fixture('utf8_guard',"__import__('os').remove('anything')")['passed'])
        self.assertFalse(b.bounded_repair_fixture('utf8_guard','len(data)<=MAX_FILE')['arbitraryCodeExecuted'])

    def test_budget_mirrors_actual_bridge_and_classifier_literals(self):
        app=Path(__file__).resolve().parent
        bridge_literals=[n.value for n in b.ast.walk(b.ast.parse((app/'interlinked_ai_bridge.py').read_text(encoding='utf-8-sig')))
                         if isinstance(n,b.ast.Constant) and isinstance(n.value,str)]
        ai_source=(app/'interlinked_ai.py').read_text(encoding='utf-8-sig')
        ai_literals=[n.value for n in b.ast.walk(b.ast.parse(ai_source)) if isinstance(n,b.ast.Constant) and isinstance(n.value,str)]
        self.assertIn(b.BRIDGE_ANALYSIS_SYSTEM,bridge_literals)
        self.assertIn(b.CLASSIFIER_SYSTEM,ai_literals)
        self.assertIn('max(512, context_tokens - response_tokens - 512)',ai_source)
        prompt='é "quoted" \\ reference'
        settings={'contextTokens':8192,'responseTokens':6144}
        value=b.context_budget(prompt,settings,'replay')
        expected=len((b.BRIDGE_ANALYSIS_SYSTEM+'[]\n'+prompt+'[]').encode('utf-8'))
        self.assertEqual(value['answer']['assembledBytes'],expected)
        self.assertEqual(value['answer']['limitBytes'],1536)
        self.assertEqual(value['classifier']['responseTokens'],512)

    def test_budget_is_phase_aware_and_never_silently_truncates(self):
        settings={'contextTokens':8192,'responseTokens':6144}
        self.assertTrue(b.context_budget('x'*1100,settings,'manual')['fits'])
        self.assertFalse(b.context_budget('x'*2000,settings,'manual')['fits'])
        self.assertTrue(b.context_budget('x'*2000,settings,'classifier')['fits'])
        classified=b.context_budget('x'*5000,settings,'classifier')
        self.assertFalse(classified['fits'])
        self.assertTrue(classified['classifier']['wouldTruncate'])
        self.assertFalse(b.context_budget('é'*1000,settings,'manual')['fits'])

    def test_oversized_case_is_unsubmitted_uncharged_and_not_quality_failure(self):
        c=corpus();c['packets'][0]['prompt']+='x'*2000;c['packets'][0]['promptSha256']=b.sha(c['packets'][0]['prompt'])
        s=state();s['settings']['responseTokens']=6144;p=b.make_plan(c,s);p['units']=p['units'][:1]
        bridge=FakeBridge(s)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'resource.json';b.atomic(path,resources(s))
            result=run_isolated(tmp,c,p,bridge,'manual',path,clock=lambda:1000)
            self.assertEqual(result['chargedCallCeiling'],0)
            self.assertEqual(result['savedAttempts'],0)
            self.assertEqual(result['contextBudgetSummary']['heldUnits'],1)
            self.assertFalse(result['contextBudgetSummary']['admissionHoldsAreQualityFailures'])
            self.assertFalse(any(name=='submit_analysis' for name,_ in bridge.calls))

    def test_actual_model_failure_remains_quality_failure_after_admitted_case(self):
        class FailedBridge(FakeBridge):
            def call(self,name,args):
                if name=='get_job':
                    self.calls.append((name,args));return dict(id='fixture-job',status='failed',errorCode='empty_analysis_response')
                return super().call(name,args)
        c=corpus();s=state();p=b.make_plan(c,s);p['units']=p['units'][:1];bridge=FailedBridge(s)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'resource.json';b.atomic(path,resources(s))
            result=run_isolated(tmp,c,p,bridge,'manual',path,clock=lambda:1000)
            self.assertEqual(result['chargedCallCeiling'],1)
            self.assertEqual(result['attempts'][0]['grading']['quality'],0)
            self.assertEqual(result['attempts'][0]['grading']['status'],'failed')

    def test_duplicate_phase_or_packet_receipts_cannot_promote_evidence(self):
        c,p,e=self.evidence_fixture()
        e['attempts']=[e['attempts'][0],copy.deepcopy(e['attempts'][0])]
        with self.assertRaises(ValueError): b.validated_evidence(c,p,e)
        c,p,e=self.evidence_fixture();e['attempts'][0]['phase']='classifier'
        with self.assertRaises(ValueError): b.validated_evidence(c,p,e)
        c,p,e=self.evidence_fixture();e['attempts'][0]['packetId']=c['packets'][1]['id']
        with self.assertRaises(ValueError): b.validated_evidence(c,p,e)

    def test_active_gui_buddy_or_worker_inference_yields_before_charge(self):
        c=corpus();s=state();p=b.make_plan(c,s);p['units']=p['units'][:1]
        for origin in ('assistant','buddy','worker'):
            busy=copy.deepcopy(s);busy['activity']['activeCalls']=[{'origin':origin}]
            bridge=FakeBridge(busy)
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/'resource.json';b.atomic(path,resources(s))
                with self.assertRaises(b.Hold): run_isolated(tmp,c,p,bridge,'manual',path,clock=lambda:1000)
                self.assertFalse(any(name=='submit_analysis' for name,_ in bridge.calls))
                self.assertEqual(b.read_json(Path(tmp)/'ledger.json')['chargedCalls'],0)
        unknown=copy.deepcopy(s);unknown['activity']['partial']=True
        with self.assertRaises(b.Hold): b.require_coordinator_idle(unknown)

    def test_complete_negative_evidence_is_retained_without_warm_latency(self):
        c,p,e=self.evidence_fixture()
        for row in e['attempts']:
            row['grading'].update(quality=0,criticalPassed=False)
            row['residencyClaim']='unknown'
        out=b.validated_evidence(c,p,e)
        self.assertFalse(out['profiles'])
        self.assertEqual(len(out['rejectedProfiles']),1)
        negative=out['rejectedProfiles'][0]
        self.assertEqual(negative['quality'],0)
        self.assertFalse(negative['criticalPassed'])
        self.assertNotIn('warmSeconds',negative)
        incomplete=copy.deepcopy(e);incomplete['attempts'].pop()
        self.assertFalse(b.validated_evidence(c,p,incomplete)['rejectedProfiles'])
        pending=copy.deepcopy(e);pending['attempts'][0]['grading']['quality']=None
        self.assertFalse(b.validated_evidence(c,p,pending)['rejectedProfiles'])
        changed=copy.deepcopy(e)
        for row in changed['attempts']:row['result']['provenance']['runtimeVersion']='wrong-runtime'
        self.assertFalse(b.validated_evidence(c,p,changed)['rejectedProfiles'])


if __name__=='__main__':
    unittest.main()
