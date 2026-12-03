"""Context-specific preload transport/ownership tests; no sockets or real models."""
from copy import deepcopy
from pathlib import Path
import tempfile
import threading
import unittest
from unittest import mock

import interlinked_ai_node as node


MODEL = 'context-load:fixture'
DIGEST = 'a'*64
IDENTITY = dict(computer='FIXTURE', sid='fixture-context-load')
SESSION = '321:987654'


class LocalFixture(node.LocalNode):
    """Intercept every runtime request without constructing telemetry or I/O."""
    def __init__(self):
        self.identity=deepcopy(IDENTITY)
        self.lock=threading.Lock()
        self._schedule=threading.Condition()
        self._interactive_waiters=0
        self._embedding_active=False
        self.owned_models=set()
        self.load_sessions={}
        self.node_session='b'*32
        self._capability_lock=threading.Lock()
        self._capability_cache={}
        self._inference_policy=()
        self.inference_policy_sha256=None
        self.tags=[dict(name=MODEL,digest=DIGEST,details=dict(context_length=131072),capabilities=['completion'])]
        self.loaded=[]
        self.wire=[]
        self.forced_context=None
        self.show=dict(model_info={'fixture.context_length':131072})

    def _runtime_session(self, timeout=8):return SESSION
    def capability_runtime_session(self, timeout=3):return SESSION

    def _request(self, method, path, body=None, cancel=None, timeout=15):
        self.wire.append(dict(method=method,path=path,body=deepcopy(body)))
        if method=='GET' and path=='/api/tags':return dict(models=deepcopy(self.tags))
        if method=='GET' and path=='/api/ps':return dict(models=deepcopy(self.loaded))
        if method=='GET' and path=='/api/version':return dict(version='fixture-runtime')
        if method=='POST' and path=='/api/show':return deepcopy(self.show)
        if method=='POST' and path=='/api/chat':
            return dict(done=True,message=dict(role='assistant',content='{"task":"analysis","complexity":"simple","responseFormat":"text"}'))
        if method=='POST' and path=='/api/generate':
            if body.get('keep_alive')==0:
                self.loaded=[]
            else:
                context=body.get('options',{}).get('num_ctx',65536)
                self.loaded=[dict(name=MODEL,digest=DIGEST,context_length=self.forced_context or context)]
            return dict(done=True)
        raise AssertionError('Unintercepted runtime operation: '+method+' '+path)

    def generate_calls(self):return [row for row in self.wire if row['path']=='/api/generate']


class ContextLoad(unittest.TestCase):
    def setUp(self):self.local=LocalFixture()

    def test_native_preload_sends_only_explicit_context_and_binds_readback(self):
        result=self.local.load(MODEL,expected_digest=DIGEST,context_tokens=65536)
        self.assertEqual(result['status'],'loaded')
        self.assertTrue(result['owned'])
        self.assertEqual(self.local.generate_calls()[0]['body'],dict(model=MODEL,stream=False,keep_alive='5m',options={'num_ctx':65536}))
        identity=result['loadIdentity']
        self.assertEqual((identity['requestedContextTokens'],identity['contextTokens']),(65536,65536))
        self.assertEqual(identity['runtimeSession'],SESSION)
        self.assertEqual(self.local.load_identity(MODEL),identity)

    def test_legacy_preload_body_and_identity_remain_unchanged(self):
        result=self.local.load(MODEL,expected_digest=DIGEST)
        self.assertEqual(self.local.generate_calls()[0]['body'],dict(model=MODEL,stream=False,keep_alive='5m'))
        self.assertNotIn('contextTokens',result['loadIdentity'])
        self.assertNotIn('requestedContextTokens',result['loadIdentity'])
        result=self.local.load(MODEL)
        self.assertEqual(result,dict(status='already_loaded',owned=True))

    def test_wrong_resident_context_refuses_without_unloading_or_reconfiguring(self):
        self.local.loaded=[dict(name=MODEL,digest=DIGEST,context_length=8192)]
        with self.assertRaisesRegex(ValueError,'not applied'):
            self.local.load(MODEL,context_tokens=65536)
        self.assertEqual(self.local.loaded[0]['context_length'],8192)
        self.assertFalse(self.local.generate_calls())
        self.assertNotIn(MODEL,self.local.owned_models)

    def test_exact_external_resident_context_is_observed_without_claiming_ownership(self):
        self.local.loaded=[dict(name=MODEL,digest=DIGEST,context_length=65536)]
        result=self.local.load(MODEL,context_tokens=65536)
        self.assertEqual(result,dict(status='already_loaded',owned=False,requestedContextTokens=65536,contextTokens=65536))
        self.assertFalse(self.local.generate_calls())

    def test_runtime_ignoring_requested_context_never_gets_load_ownership(self):
        self.local.forced_context=32768
        with self.assertRaisesRegex(ValueError,'requested context changed'):
            self.local.load(MODEL,context_tokens=65536)
        self.assertNotIn(MODEL,self.local.owned_models)
        self.assertNotIn(MODEL,self.local.load_sessions)
        self.assertEqual(len(self.local.generate_calls()),1)
        self.assertNotEqual(self.local.generate_calls()[0]['body']['keep_alive'],0)

    def test_owned_context_drift_revokes_unload_authority(self):
        self.local.load(MODEL,context_tokens=65536)
        self.local.loaded[0]['context_length']=32768
        with self.assertRaisesRegex(ValueError,'requested context changed'):
            self.local.load_identity(MODEL)
        self.assertNotIn(MODEL,self.local.owned_models)
        self.assertEqual(len(self.local.generate_calls()),1)

    def test_context_range_type_declared_limit_and_digest_are_checked_before_load(self):
        for value in (True,8192.0,2047,1048577,{}):
            with self.subTest(value=value),self.assertRaisesRegex(ValueError,'load context'):
                self.local.load(MODEL,context_tokens=value)
        self.assertFalse(self.local.wire)
        with self.assertRaisesRegex(ValueError,'model-declared'):
            self.local.load(MODEL,context_tokens=262144)
        with self.assertRaisesRegex(ValueError,'Model changed'):
            self.local.load(MODEL,expected_digest='c'*64,context_tokens=8192)
        self.assertFalse(self.local.generate_calls())

    def test_missing_declaration_uses_verified_show_or_refuses_without_guessing(self):
        self.local.tags[0]['details']={}
        result=self.local.load(MODEL,context_tokens=65536)
        self.assertEqual(result['loadIdentity']['contextTokens'],65536)
        other=LocalFixture();other.tags[0]['details']={};other.show={}
        with self.assertRaisesRegex(ValueError,'declared context is unavailable'):
            other.load(MODEL,context_tokens=8192)
        self.assertFalse(other.generate_calls())

    def test_inventory_advertises_context_load_without_losing_runtime_or_commit_data(self):
        resources=dict(memory=dict(available=100,commitAvailable=200),gpus=[])
        with mock.patch.object(node,'resources',return_value=resources):
            inventory=self.local.inventory()
        self.assertIs(inventory['contextLoadV1'],True)
        self.assertIs(inventory['workerTextPagingV1'],True)
        self.assertEqual(inventory['runtime']['session'],SESSION)
        self.assertEqual(inventory['resources']['memory']['commitAvailable'],200)

    def test_loaded_observation_timestamp_precedes_later_inventory_work(self):
        early='2026-11-03T00:00:00+00:00';late='2026-11-03T00:00:10+00:00'
        with mock.patch.object(node,'resources',return_value={}),mock.patch.object(node,'utc',side_effect=[early,late]):
            inventory=self.local.inventory()
        self.assertEqual(inventory['loadedObservedAt'],early)
        self.assertEqual(inventory['observedAt'],late)

    def test_rpc_load_rejects_arbitrary_options_and_unexpected_fields(self):
        for extra in ({'options':{'num_ctx':131072}},{'keep_alive':0},{'path':'arbitrary'}):
            with self.subTest(extra=extra),self.assertRaisesRegex(ValueError,'RPC fields'):
                self.local.execute('load',dict(model=MODEL,context_tokens=8192,**extra))
        self.assertFalse(self.local.wire)

    def test_remote_old_node_refuses_context_load_but_preserves_legacy_api(self):
        remote=node.RemoteNode('https://MSI:47443','d'*64,IDENTITY,'fixture-token')
        def execute(action,payload=None,*args,**kwargs):
            if action=='inventory':return dict(workerOperationRecoveryV1=True)
            return dict(action=action,payload=payload)
        with mock.patch.object(remote,'execute',side_effect=execute) as call:
            remote.inventory()
            with self.assertRaisesRegex(ValueError,'contextLoadV1'):
                remote.load(MODEL,context_tokens=8192)
            result=remote.load(MODEL,expected_digest=DIGEST)
            self.assertEqual(result['payload'],dict(model=MODEL,timeout=300,expected_digest=DIGEST))
            self.assertEqual(sum(row.args[0]=='load' for row in call.call_args_list),1)

    def test_remote_worker_paging_requires_exact_advertisement_and_keeps_chat(self):
        remote=node.RemoteNode('https://MSI:47443','d'*64,IDENTITY,'fixture-token')
        self.assertIs(remote.worker_text_paging_v1,False)
        for advertised,expected in ((True,True),(False,False),('true',False),(1,False),(None,False)):
            inventory={} if advertised is None else dict(workerTextPagingV1=advertised)
            with self.subTest(advertised=advertised),mock.patch.object(remote,'execute',return_value=inventory):
                remote.inventory()
                self.assertIs(remote.worker_text_paging_v1,expected)
        with mock.patch.object(remote,'execute',return_value={'message':{'content':'ok'}}) as call:
            result=remote.chat(MODEL,[dict(role='user',content='Inspect this text.')])
        self.assertEqual(result['message']['content'],'ok')
        self.assertEqual(call.call_args.args[0],'chat')

    def test_remote_rpc_forwards_only_selected_context_and_correlated_readback(self):
        with tempfile.TemporaryDirectory(prefix='context-load-rpc-') as folder:
            service=node.NodeService(self.local,Path(folder)/'node',protector=lambda value,**kwargs:value[::-1])
            remote=node.RemoteNode('https://MSI:47443','d'*64,IDENTITY,'fixture-token')
            packets=[]
            def transport(endpoint,fingerprint,path,body,token,**kwargs):
                self.assertEqual(path,'/node/v1/rpc')
                self.assertEqual(endpoint,'https://MSI:47443')
                packets.append(deepcopy(body))
                return service.rpc(body)
            with mock.patch.object(node,'remote_request',side_effect=transport),mock.patch.object(node,'resources',return_value={}):
                self.assertTrue(remote.inventory()['contextLoadV1'])
                result=remote.load(MODEL,expected_digest=DIGEST,context_tokens=65536)
            load=[row for row in packets if row['action']=='load'][0]
            self.assertEqual(load['payload'],dict(model=MODEL,timeout=300,expected_digest=DIGEST,context_tokens=65536))
            self.assertEqual(result['loadIdentity']['contextTokens'],65536)
            self.assertRegex(load['requestId'],r'^[a-f0-9]{32}$')
            self.assertEqual(self.local.generate_calls()[0]['body']['options'],dict(num_ctx=65536))

    def test_routing_profile_accepts_64k_with_fixed_output_and_refuses_invalid_bounds(self):
        self.local.chat(MODEL,[dict(role='user',content='Classify this fixture.')],
                        options=dict(num_ctx=65536,num_predict=512),response_profile='routing_v1')
        wire=[row for row in self.local.wire if row['path']=='/api/chat'][0]['body']
        self.assertEqual(wire['options'],dict(num_ctx=65536,num_predict=512))
        self.assertEqual(wire['format'],node.ROUTING_SCHEMA)
        self.assertFalse(wire['truncate'])
        before=len(self.local.wire)
        for invalid in (True,1048577):
            with self.subTest(context=invalid),self.assertRaisesRegex(ValueError,'routing context'):
                self.local.chat(MODEL,[dict(role='user',content='fixture')],
                                options=dict(num_ctx=invalid,num_predict=512),response_profile='routing_v1')
        self.assertEqual(len(self.local.wire),before)


if __name__=='__main__':unittest.main()
