"""Synthetic request-id checks; no model, installed app, network or personal data."""
from pathlib import Path
import copy
import json
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest import mock

sys.path.insert(0,str(Path(__file__).resolve().parent))
import interlinked_ai as ai

class Contracts(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();root=Path(self.tmp.name)
        self.runtime=SimpleNamespace(state=root,kit=root,demo=True)
        self.service=ai.AIService(self.runtime)
        self.calls=[];self.model='first'
        self.configure(self.service)

    def configure(self,service):
        service.workspaces.search=lambda *a,**k:[]
        def select(needs,body,text,**kwargs):
            self.calls.append(('select',body['requestId']))
            intent=service.read(service._chat_request_path(body['requestId']))
            self.assertEqual(intent['routingPhase'],'pending')
            return dict(host='local',id=self.model,digest='a'*64),dict(mode=body.get('routingMode','balanced'),chosen=self.model)
        def infer(model,messages,**kwargs):
            self.calls.append(('answer',model['id']))
            active=next(r for r in service.chat_requests.values() if r['status']=='running')
            selected=service.read(service._chat_request_path(active['requestId']))
            self.assertEqual(selected['routingPhase'],'selected')
            self.assertEqual(selected['conversationMeta']['model']['id'],model['id'])
            self.assertEqual(selected['conversationMeta']['routingDecision']['chosen'],model['id'])
            self.assertTrue(all(set(m)<= {'role','content'} for m in messages))
            return dict(content='Synthetic answer '+model['id'])
        service.select_for_request=select;service.infer=infer

    def tearDown(self):
        self.service.close();self.tmp.cleanup()

    def finish(self):
        self.service.threads[-1].join(timeout=3)
        self.assertFalse(self.service.threads[-1].is_alive())

    def body(self,**kwargs):
        return dict(requestId='a'*32,text='Synthetic request',**kwargs)

    def test_completed_duplicate_exact_arguments_returns_original_decision(self):
        body=self.body(routingMode='fast');first=self.service.chat(body);self.finish()
        result=self.service.chat(copy.deepcopy(body))
        self.assertEqual(result['id'],first['id']);self.assertEqual(result['status'],'completed')
        self.assertEqual(result['routingDecision']['chosen'],'first')
        self.assertEqual(len(result['messages']),2);self.assertEqual(len(self.calls),2)
        self.assertEqual(result['requestId'],body['requestId'])

    def test_changed_arguments_rejected_even_for_ignored_or_history_fields(self):
        body=self.body();self.service.chat(body);self.finish()
        for edit in ({'text':'Changed'},{'routingMode':'fast'},{'historyEnabled':True},{'extra':1}):
            with self.subTest(edit=edit),self.assertRaisesRegex(ValueError,'different chat arguments'):
                self.service.chat(dict(body,**edit))
        self.assertEqual(len(self.calls),2)

    def test_active_duplicate_returns_receipt_without_new_thread_or_error(self):
        entered=threading.Event();release=threading.Event();original=self.service.select_for_request
        def select(*args,**kwargs):
            entered.set();release.wait(3);return original(*args,**kwargs)
        self.service.select_for_request=select
        body=self.body();first=self.service.chat(body)
        self.assertTrue(entered.wait(2))
        try:
            thread_count=len(self.service.threads)
            duplicate=self.service.chat(body)
            self.assertEqual(duplicate['id'],first['id'])
            self.assertEqual(len(self.service.threads),thread_count)
        finally: release.set();self.finish()
        self.assertEqual(len(self.calls),2)

    def test_prior_request_receipt_does_not_become_later_conversation_selection(self):
        body=self.body();first=self.service.chat(body);self.finish();self.model='second'
        self.service.chat(dict(requestId='b'*32,text='Next request',conversationId=first['id'],routingMode='best_quality'))
        self.finish()
        duplicate=self.service.chat(body)
        self.assertEqual(len(duplicate['messages']),2)
        self.assertEqual(duplicate['routingDecision']['chosen'],'first')
        self.assertEqual(len(self.service.conversations[first['id']]['messages']),4)
        self.assertEqual(len(self.calls),4)

    def test_legacy_without_request_id_remains_supported(self):
        one=self.service.chat(dict(text='One'));self.finish()
        two=self.service.chat(dict(text='Two',conversationId=one['id']));self.finish()
        self.assertNotEqual(one['requestId'],two['requestId'])
        self.assertEqual(one['id'],two['id'])

    def test_durable_intent_precedes_thread_creation_and_failed_start_never_repeats(self):
        body=self.body()
        def start(thread):
            record=self.service.read(self.service._chat_request_path(body['requestId']))
            self.assertEqual(record['requestId'],body['requestId'])
            raise RuntimeError('synthetic thread start failure')
        with mock.patch.object(ai.threading.Thread,'start',start):
            with self.assertRaisesRegex(RuntimeError,'synthetic'):self.service.chat(body)
        duplicate=self.service.chat(body)
        self.assertEqual(duplicate['status'],'failed');self.assertEqual(self.calls,[])
        self.assertEqual(self.service.conversations[duplicate['id']]['status'],'failed')
        next_body=dict(requestId='b'*32,text='Explicit next request',conversationId=duplicate['id'])
        self.service.chat(next_body);self.finish()
        self.assertEqual(self.service.chat(next_body)['status'],'completed')
        self.assertEqual(len(self.calls),2)

    def test_restart_active_selected_receipt_is_uncertain_and_not_repeated(self):
        body=self.body();first=self.service.chat(body);self.finish()
        path=self.service._chat_request_path(body['requestId']);record=self.service.read(path)
        record.update(status='running',routingPhase='selected');self.service.write(path,record)
        conversation=self.service.conversations[first['id']];conversation.update(status='running')
        self.service.write(self.service.root/'conversations'/(first['id']+'.json'),conversation)
        self.service.close();self.service=ai.AIService(self.runtime);self.configure(self.service)
        prior_calls=len(self.calls);result=self.service.chat(body)
        self.assertEqual(result['status'],'interrupted');self.assertEqual(len(self.calls),prior_calls)
        self.assertEqual(result['routingDecision']['chosen'],'first')

    def test_restart_intent_without_conversation_never_creates_thread(self):
        body=self.body();captured=[]
        self.service._chat=lambda body,**kwargs:captured.append(body)
        first=self.service.chat(body);self.assertFalse(first['messages'])
        self.service.close();self.service=ai.AIService(self.runtime);self.configure(self.service)
        result=self.service.chat(body)
        self.assertEqual(result['status'],'interrupted');self.assertEqual(self.calls,[])
        self.assertEqual(result['id'],first['id'])

    def test_restart_terminal_conversation_recovers_receipt_write_window(self):
        body=self.body();self.service.chat(body);self.finish()
        path=self.service._chat_request_path(body['requestId']);record=self.service.read(path)
        record.update(status='running',routingPhase='selected',messageCount=1);self.service.write(path,record)
        self.service.close();self.service=ai.AIService(self.runtime);self.configure(self.service)
        before=len(self.calls);result=self.service.chat(body)
        self.assertEqual(result['status'],'completed');self.assertEqual(len(result['messages']),2)
        self.assertEqual(len(self.calls),before)

    def test_selection_checkpoint_failure_stops_answer_inference(self):
        body=self.body();original=self.service._chat_request_checkpoint
        def checkpoint(body,row):
            if row.get('routingPhase')=='selected' and row['status']=='running':raise OSError('synthetic selected receipt write failure')
            return original(body,row)
        self.service._chat_request_checkpoint=checkpoint
        self.service.chat(body);self.finish()
        self.assertEqual([kind for kind,_ in self.calls],['select'])
        self.assertNotEqual(self.service.chat(body)['status'],'completed')

    def test_common_guard_precedes_history_delegation(self):
        calls=[]
        class History:
            def chat(inner,body):
                calls.append(body)
                row=dict(id=body['conversationId'],title='History',status='completed',messages=[dict(role='user',content=body['text'])],
                         routingDecision=dict(mode='fast',chosen='history-fixture'),routingPhase='selected')
                self.service.conversations[row['id']]=row
                self.service._chat_request_checkpoint(body,row)
                return row
        self.service.local_history=lambda:History()
        body=self.body(historyEnabled=True,routingMode='fast')
        first=self.service.chat(body);duplicate=self.service.chat(body)
        self.assertEqual(first,duplicate);self.assertEqual(len(calls),1)
        self.assertEqual(duplicate['routingDecision']['chosen'],'history-fixture')

if __name__=='__main__':unittest.main()
