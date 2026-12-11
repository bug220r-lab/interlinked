"""Real helper processes with inert launcher fixtures; no model or GPU access."""
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest import mock
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import interlinked_gui as gui
import interlinked_native_launcher as native


FIXTURE = r'''
import json, os, sys, time
from pathlib import Path
root = Path(__file__).parent
role = sys.argv[1]
registry = root / 'runtime' / 'active-server.json'
def write(path, value):
    temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value), encoding='utf-8')
    temporary.replace(path)
if role != 'codex':
    assert 'GITHUB_PAT_TOKEN' not in os.environ
if role == 'verify':
    pass
elif role == 'serve':
    instance='inert-fixture-instance'
    evidence=registry.parent/'sessions'/instance
    evidence.mkdir(parents=True)
    (evidence/'runtime-receipt.json').write_text('{}')
    row=dict(package_id='fixture-native',candidate_build_receipt_sha256='a'*64,
             instance_id=instance,status='ready',launcher_pid=os.getpid(),server_pid=os.getpid(),
             endpoint='http://127.0.0.1:18084',vision_smoke_passed=True,
             runtime_receipt=str(evidence/'runtime-receipt.json'))
    try:
        write(registry,row)
        while True: time.sleep(.03)
    except KeyboardInterrupt:
        pass
    finally:
        row['status']='stopped';write(registry,row)
        (root/'server-cleaned').write_text('finally ran')
elif role == 'protocol':
    row=json.loads(registry.read_text())
    path=Path(row['runtime_receipt']).parent/'protocol-check.json'
    write(path,dict(status='passed',instance_id=row['instance_id'],server_pid=row['server_pid'],
                    candidate_receipt_sha256='a'*64,synthetic_only=True,real_tool_executed=False))
elif role == 'monitor':
    try:
        while True: time.sleep(.03)
    except KeyboardInterrupt:
        pass
    finally:
        (root/'monitor-cleaned').write_text('finally ran')
elif role == 'codex':
    assert os.environ['GITHUB_PAT_TOKEN']=='synthetic-fixture-pat'
    assert sys.argv[2:]==['--project', str(root), '--workspace', 'development']
    import decimal
    assert str(decimal.Decimal('0.25') * 4)=='1.00'
    (root/'client-accepted').write_text('fixture only')
    time.sleep(.4)
else:
    raise ValueError('unknown fixture role')
'''


class ProcessIntegrationTests(unittest.TestCase):
    def test_registered_flow_preserves_cleanup_and_isolates_credentials(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary).resolve(); state=root/'state'; state.mkdir()
            script=root/'fixture.py'; script.write_text(FIXTURE,encoding='utf-8')
            python=str(Path(sys.executable).resolve())
            custom=root/'custom'; custom.mkdir()
            (custom/'sitecustomize.py').write_text("from pathlib import Path\nPath("+repr(str(root/'unexpected-sitecustomize'))+").write_text('unsafe startup')\n")
            runtime=gui.Runtime(root,root/'unused-cache',state,root,{},demo=False)
            runtime.native_inference_slot=threading.Lock()
            service=native.NativeLauncherService(runtime,free_probe=lambda _:True,pid_probe=lambda _:False)
            service.credentials=native.Credentials(service.root,environment={native.SECRET_NAME:'synthetic-fixture-pat'},user_reader=lambda:None)
            commands={role:dict(script=str(script),args=[verb],cwd=str(root)) for role,verb in
                      [('verify','verify'),('server','serve'),('protocol','protocol'),('monitor','monitor'),('client','codex')]}
            commands['client']['args']+=['--project','{project}','--workspace','{workspace}']
            profile=dict(format=native.PROFILE_FORMAT,id='fixture-native',label='Inert native fixture',
                         description='No model execution',kind='v5',qualification='exploratory',python=python,
                         endpoint='http://127.0.0.1:18084',registryPath=str(root/'runtime'/'active-server.json'),
                         packageId='fixture-native',candidateReceiptSha256='a'*64,
                         pins=[dict(path=python,sha256=native.sha(python)),dict(path=str(script),sha256=native.sha(script))],
                         commands=commands,workspaces=[dict(id='dev',label='Fixture',project=str(root),workspace='development')],
                         timeouts=dict(verify=5,ready=5,protocol=5,stop=5))
            gui.write_json(service.root/'profiles.json',dict(format='interlinked-native-profiles-v1',profiles=[profile]))
            try:
                with mock.patch.dict(os.environ,{'PYTHONPATH':str(custom)}):
                    service.start(dict(profileId='fixture-native',workspaceId='dev',monitor=True,requestId=uuid.uuid4().hex))
                    service.thread.join(20)
                self.assertFalse(service.thread.is_alive(),'Synthetic session did not stop')
                self.assertEqual(service.session['phase'],'COMPLETED',service.session)
                self.assertIs(service.session['cleanupConfirmed'],True)
                self.assertEqual(set(service.handles),{'verify','server','protocol','monitor','client'})
                for name in ('server-cleaned','monitor-cleaned','client-accepted'):
                    self.assertTrue((root/name).exists(),name)
                self.assertFalse((root/'unexpected-sitecustomize').exists())
                self.assertNotIn('synthetic-fixture-pat',json.dumps(service.state()))
                for path in service.root.rglob('*.json'):
                    self.assertNotIn('synthetic-fixture-pat',path.read_text(),str(path))
                self.assertTrue(runtime.native_inference_slot.acquire(blocking=False))
                runtime.native_inference_slot.release()
            finally:
                service.close()


if __name__=='__main__':
    unittest.main()
