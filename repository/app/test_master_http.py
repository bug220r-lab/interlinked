"""Real loopback MASTER API checks using isolated demo state and preview only."""
from pathlib import Path
import argparse
import http.client
import importlib.util
import json
import os
import sys
import threading
import time
import uuid
from unittest.mock import patch


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--worker',type=Path,required=True)
    args=parser.parse_args()
    root=args.output.absolute()/('master-http-'+uuid.uuid4().hex)
    root.mkdir(parents=True)
    source=Path(__file__).resolve().with_name('interlinked_gui.py')
    spec=importlib.util.spec_from_file_location('master_http_gui',source)
    g=importlib.util.module_from_spec(spec);sys.modules[spec.name]=g;spec.loader.exec_module(g)
    runtime=g.demo_runtime(root/'state');runtime.master_worker=args.worker.absolute()
    controller=g.load_companion('interlinked_controller').controller_class(g)(runtime)
    server=None;checks=[]

    def check(condition,label):
        if not condition:raise AssertionError(label)
        checks.append(label)

    def until(predicate,label):
        deadline=time.monotonic()+8
        while time.monotonic()<deadline:
            value=predicate()
            if value:return value
            time.sleep(.04)
        raise AssertionError(label)

    try:
        server=g.Server(controller,token='private-fixture-token')
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        def request(method,path,body=None,headers=None,token=True):
            connection=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
            supplied={'X-INTERLINKED-Token':server.token} if token else {}
            data=None if body is None else json.dumps(body)
            if data is not None:supplied.update({'Content-Type':'application/json','Origin':server.origin})
            supplied.update(headers or {})
            try:
                connection.request(method,path,data,supplied)
                response=connection.getresponse();return response.status,dict(response.getheaders()),response.read()
            finally:connection.close()

        def settings(body):
            current=json.loads(request('GET','/api/master/state')[2])
            return request('POST','/api/master/settings',dict(body,expectedRevision=current['settingsRevision']))

        long_directory=root/('metadata-'+('x'*70))/('level-'+('y'*55))
        os.makedirs(g.fs(long_directory))
        long_record=long_directory/('record-'+('z'*35)+'.json')
        g.write_json(long_record,{'format':'long-path-fixture-v1'})
        check(len(str(long_record))>260 and g.read_json(long_record)['format']=='long-path-fixture-v1',
              'Normal Windows paths support atomic private metadata writes beyond 260 characters')

        check(request('GET','/api/state')[0]==200,'Core project API is available before MASTER operations')
        until(lambda:request('GET','/api/master/frame')[0]==200,'Real native preview did not arrive')
        for path in ('/api/master/state','/api/master/settings','/api/master/frame','/api/master/attention'):
            check(request('GET',path,token=False)[0]==403,path+' requires capability token')
            check(request('GET',path,headers={'Host':'foreign.invalid'})[0]==403,path+' rejects foreign Host')
            check(request('GET',path,headers={'Origin':'https://foreign.invalid'})[0]==403,path+' rejects foreign Origin')
            check(request('GET',path,headers={'Sec-Fetch-Site':'cross-site'})[0]==403,path+' rejects cross-site source')
            check(request('GET',path+'?token='+server.token)[0]==404,path+' refuses query-string capability')
        status,headers,picture=request('GET','/api/master/frame')
        check(status==200 and headers['Content-Type']=='image/jpeg' and picture[:2]==b'\xff\xd8','Preview endpoint returns actual encoded native JPEG')
        check(headers['Cache-Control']=='no-store','Private preview is not cached')
        fixed=server.master.preview_frame()
        with patch.object(server.master,'preview_frame',return_value=fixed):
            status,headers,picture=request('GET','/api/master/frame')
            check(status==200 and picture==fixed[0] and headers['ETag']==f'"{fixed[1]}"'
                  and headers['X-INTERLINKED-Frame-Observed-At']==fixed[2],
                  'Frame bytes, sequence and observation time are from the same publication')
            same=request('GET','/api/master/frame',headers={'If-None-Match':headers['ETag']})
            check(same[0]==304 and same[2]==b'' and same[1]['Cache-Control']=='no-store',
                  'A repeated frame has no JPEG body and does not enter the browser cache')
        until(lambda:request('GET','/api/master/frame',headers={'If-None-Match':headers['ETag']})[0]==200,
              'A newly produced frame is delivered after a conditional preview request')
        snapshot=json.loads(request('GET','/api/master/state')[2])
        check(snapshot['demo'] and len(snapshot['projects'])==3,'Demo snapshot contains three truthful default project stations')
        check(not snapshot['violet']['connected'],'No fixture or source inspection claims actual Dot connection')
        check(not snapshot['display']['connected'],'Preview alone does not connect to hardware')
        check(snapshot['subagents']['workingCount'] is None,'No child evidence is unavailable rather than zero over HTTP')
        counter_root=root/'counter-project';counter_root.mkdir()
        counter_projects=[dict(row,root=str(counter_root)) if row['id']=='interlinked' else row for row in snapshot['settings']['projects']]
        check(settings({'projects':counter_projects})[0]==200,'Synthetic counter root uses the guarded project registration path')
        counter_module=g.load_companion('interlinked_master')
        child_event=counter_module.sanitize_hook(dict(hook_event_name='SubagentStart',session_id='counter-parent',agent_id='counter-child',turn_id='counter-turn',cwd=str(counter_root)))
        counter_module.publish_event(server.master.feed,child_event);server.master.refresh(collect_git=False)
        counter_snapshot=json.loads(request('GET','/api/master/state')[2])
        counter_project=next(row for row in counter_snapshot['projects'] if row['id']=='interlinked')
        check(counter_project['subagents']['workingCount']==1 and counter_snapshot['subagents']['workingCount']==1 and counter_snapshot['subagents']['status']=='partial',
              'Authenticated HTTP exposes observed project counts and a partial total for unobserved projects')
        check(until(lambda:counter_module.bridge_snapshot(server.master.feed)['subagents']==counter_snapshot['subagents'],
                    'Reduced MCP snapshot did not catch up to the current subagent count'),
              'Reduced MCP snapshot carries the same total without extra controls')
        snapshot=counter_snapshot
        for path,body in (('/api/master/settings',{'fps':5}),('/api/master/display',{'connect':False})):
            check(request('POST',path,body,token=False)[0]==409,path+' requires capability token')
            check(request('POST',path,body,headers={'Origin':'https://foreign.invalid'})[0]==409,path+' rejects foreign write origin')
            check(request('POST',path,body,headers={'Origin':''})[0]==409,path+' requires exact write origin')
        revision=snapshot['settingsRevision']
        check(request('POST','/api/master/settings',{'fps':5})[0]==409,'MASTER writes require an expected settings revision')
        check(settings({'fps':5})[0]==200,'Valid MASTER preference changes are accepted')
        check(json.loads(request('GET','/api/master/settings')[2])['fps']==5,'MASTER settings roundtrip uses authenticated endpoint')
        until(lambda:server.master.state()['display'].get('targetFps')==5,'Worker did not apply the initial 5 FPS target')
        check(settings({'fps':30,'layout':'violet_web'})[0]==200,'Violet Web accepts the 30 FPS target through the revision-guarded API')
        saved=json.loads(request('GET','/api/master/settings')[2])
        check((saved['layout'],saved['fps'])==('violet_web',30),'Violet Web and 30 FPS survive the settings roundtrip')
        initial_sequence=server.master.preview_frame()[1]
        def running_violet_web():
            display=json.loads(request('GET','/api/master/state')[2])['display']
            if (display.get('targetFps')==30 and (display.get('renderFps') or 0)>0
                    and server.master.preview_frame()[1]>initial_sequence):
                return display
        first_report=until(running_violet_web,'The worker did not advance the preview at the selected target')
        def next_render_sample():
            display=running_violet_web()
            if display and display['frameSequence']>first_report['frameSequence']:
                return display['renderFps']
        preview_render_fps=until(next_render_sample,'No second native render interval at the 30 FPS target')
        check(preview_render_fps>0,'The preview worker reports a 30 FPS target and publishes new frames')
        check(settings({'fps':5})[0]==200,'A saved 5 FPS fallback remains selectable after 30 FPS')
        conflict=request('POST','/api/master/settings',{'fps':10,'expectedRevision':revision})
        conflict_value=json.loads(conflict[2])
        check(conflict[0]==409 and conflict_value['code']=='CONFIGURATION_CONFLICT' and conflict_value['current']['settings']['fps']==5,
              'Stale settings writes return the current settings without overwriting them')
        for body in ({'helperPins':{'USBLCDNEW.dll':'a'*64}},{'executable':'cmd.exe'}, {'requireHelperPins':False},
                     {'projects':[{'id':'bad','label':'Bad','root':r'\\MSI\ProjectLibrary'}]},
                     {'captureEnabled':True}, {'fps':20}, {'fps':45}, {'fps':60}):
            check(settings(body)[0]==409,'Untrusted MASTER configuration capability is rejected: '+str(next(iter(body))))
        check(settings({'fps':10})[0]==200,'Second configuration commit creates a recoverable prior version')
        for scope in ('master','library'):
            route='/api/configuration/history?scope='+scope
            check(request('GET',route,token=False)[0]==403,'Configuration history requires capability: '+scope)
            check(request('GET',route,headers={'Origin':'https://foreign.invalid'})[0]==403,'Configuration history rejects foreign origin: '+scope)
            check(request('GET',route)[0]==200,'Owned configuration history is readable: '+scope)
        history=json.loads(request('GET','/api/configuration/history?scope=master')[2])
        check(history['items'] and len(history['items'])<=3,'MASTER exposes bounded previous configurations')
        snapshot_id=history['items'][0]['id']
        preview=json.loads(request('POST','/api/configuration/preview',{'scope':'master','snapshotId':snapshot_id})[2])
        check('previewId' in preview and 'proposed' in preview,'Restore preview exposes proposed metadata and an opaque capability')
        check(settings({'fps':15})[0]==200,'A concurrent change invalidates an earlier restore preview')
        check(request('POST','/api/configuration/restore',{'scope':'master','previewId':preview['previewId']})[0]==409,'Stale restore previews cannot overwrite intervening configuration')
        check(request('POST','/api/configuration/preview',{'scope':'master','snapshotId':'../outside'})[0]==409,'Recovery refuses arbitrary filesystem paths')
        check(request('POST','/api/configuration/restore',{'scope':'library','previewId':'unknown','path':'settings.json'})[0]==409,'Recovery refuses extra caller-supplied paths')
        m=g.load_companion('interlinked_master')
        observed=m.utc()
        m.collect_attention(server.master.feed,[dict(id='fixture',health=dict(status='failed',observedAt=observed,source='Synthetic test'),activity=dict(status='unknown'))])
        queue=json.loads(request('GET','/api/master/attention')[2])
        attention_id=queue['items'][-1]['id']
        def project_evidence():
            return [(row['id'],row['health'],row['activity']) for row in json.loads(request('GET','/api/master/state')[2])['projects']]
        before_health=project_evidence()
        check(not queue['items'][-1]['acknowledged'],'Reading attention does not acknowledge it')
        for body in ({'ids':[attention_id,'unknown']},{'ids':[attention_id],'action':'release'}):
            check(request('POST','/api/master/attention/acknowledge',body)[0]==409,'Attention rejects invalid whole batches and action fields')
        check(request('POST','/api/master/attention/acknowledge',{'ids':[attention_id]},token=False)[0]==409,'Attention acknowledgment requires capability')
        acknowledged=json.loads(request('POST','/api/master/attention/acknowledge',{'ids':[attention_id]})[2])
        check(acknowledged['resolvesProjectFailure'] is False and acknowledged['queue']['items'][-1]['acknowledged'],'Reviewing exact attention IDs updates only review state')
        check(project_evidence()==before_health,'Attention review leaves project health and activity untouched')
        fixture_project=json.loads(request('GET','/api/catalog')[2])['projects'][0]['id']
        check(request('POST','/api/preferences',{'favorite':fixture_project,'enabled':True})[0]==200,'Library favorite changes remain server-side deltas')
        check(request('POST','/api/preferences',{'recent':fixture_project})[0]==200,'Recent changes retain their own configuration history')
        library_history=json.loads(request('GET','/api/configuration/history?scope=library')[2])
        check(library_history['items'],'Library exposes its separate recovery history')
        controller.hub.prefs_path.write_bytes(b'{corrupt-library-fixture')
        unavailable_preferences=json.loads(request('GET','/api/catalog')[2])['preferences']
        check(unavailable_preferences['preferencesAvailable'] is False and request('GET','/api/state')[0]==200,'Corrupt preferences do not stop catalog or workflow API access')
        check(request('POST','/api/preferences',{'favorite':fixture_project,'enabled':False})[0]==409,'Ordinary preference edits cannot overwrite corrupt content')
        library_preview=json.loads(request('POST','/api/configuration/preview',{'scope':'library','snapshotId':library_history['items'][0]['id']})[2])
        restored_preferences=json.loads(request('POST','/api/configuration/restore',{'scope':'library','previewId':library_preview['previewId']})[2])
        check(restored_preferences['preferencesAvailable'] and request('GET','/api/state')[0]==200,'Explicit library recovery restores metadata without creating a project action')
        check(request('POST','/api/master/display',{'connect':False})[0]==200,'Display-only disconnect command is accepted without project effects')
        check(request('POST','/api/master/display',{'action':'release','project':'anything'})[0]==409,'Display route cannot dispatch project operations')
        check(request('POST','/api/master/display',{'connect':True,'executable':'bad.exe'})[0]==409,'Display route cannot launch arbitrary executables')
        check(request('POST','/api/master/display',{'action':'enable_sensors'})[0]==409,'Synthetic demo cannot trigger elevated sensor setup')
        check(json.loads(request('GET','/api/state')[2])['canQuit'],'MASTER settings do not create a project operation or held editing session')
        # Only this test-owned preview process is terminated. No USB connect was sent.
        worker=server.master._worker
        worker.kill();worker.wait(timeout=3)
        until(lambda:request('GET','/api/master/frame')[0]==503,'Exited renderer must not serve stale cached JPEGs')
        failed=json.loads(request('GET','/api/master/state')[2])
        check(not failed['display']['connected'],'Worker failure clears LCD connection claim')
        check(request('GET','/api/state')[0]==200 and request('GET','/api/catalog')[0]==200,'Worker failure leaves core project and catalog APIs available')
        # A corrupt private display configuration is isolated from library startup.
        server.shutdown();server.server_close();server=None
        m=g.load_companion('interlinked_master')
        m.write_json(runtime.state/'master/settings.json',{'format':'corrupt-fixture','settings':{}})
        server=g.Server(controller,token='second-fixture-token')
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        check(request('GET','/api/state')[0]==200,'Core API starts with corrupt MASTER configuration')
        fallback=json.loads(request('GET','/api/master/state')[2])
        check(fallback['display']['status']=='configuration_error','Corrupt MASTER configuration is explicitly reported')
        check(request('GET','/api/master/frame')[0]==503,'Broken MASTER has no fabricated preview frame')
        check(request('POST','/api/master/settings',{'fps':10})[0]==409,'Broken MASTER preserves configuration rather than silently overwriting it')
        check(request('GET','/api/master/state',token=False)[0]==403,'Fallback state remains capability-protected')
        check(fallback['settingsValid'] is False and not fallback['lifecyclePreferencesKnown'],'Fallback settings have no startup/background authority')
        saved_history=json.loads(request('GET','/api/configuration/history?scope=master')[2])
        recovery_preview=json.loads(request('POST','/api/configuration/preview',{'scope':'master','snapshotId':saved_history['items'][0]['id']})[2])
        recovered=json.loads(request('POST','/api/configuration/restore',{'scope':'master','previewId':recovery_preview['previewId']})[2])
        check(recovered['restartRequired'] and not recovered['state']['lifecyclePreferencesKnown'],'Unavailable MASTER recovery requires restart and preserves unknown startup preferences')
        check(request('GET','/api/master/frame')[0]==503,'Recovery does not start a renderer or connect hardware')
        report=dict(format='interlinked-master-http-tests-v1',ok=True,checks=checks,count=len(checks),
                    violetWebTargetFps=30,previewWorkerRenderFpsSample=preview_render_fps,hardwareConnected=False,productionModified=False)
        (root/'receipt.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps({'ok':True,'checks':len(checks),'receipt':str(root/'receipt.json')}))
    finally:
        if server is not None:server.shutdown();server.server_close()
        controller.close()
    return 0


if __name__=='__main__':raise SystemExit(main())
