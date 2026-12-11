'use strict';
// Synthetic DOM and mocked loopback requests only. No native models or credentials.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(path.join(__dirname,'web/app.js'),'utf8'),html=fs.readFileSync(path.join(__dirname,'web/index.html'),'utf8');
const ui=source.split('// BEGIN NATIVE LAUNCHER INTERFACE\n')[1].split('// END NATIVE LAUNCHER INTERFACE')[0];
const bindings=source.split('// BEGIN NATIVE LAUNCHER BINDINGS\n')[1].split('// END NATIVE LAUNCHER BINDINGS')[0];
const elements={},requests=[],checks=[],handlers={};
function element(){return {hidden:false,disabled:false,textContent:'',value:'',checked:false,children:[],listeners:{},attributes:{},className:'',
 append(...rows){this.children.push(...rows);},replaceChildren(...rows){this.children=rows;},setAttribute(k,v){this.attributes[k]=v;},
 addEventListener(k,fn){this.listeners[k]=fn;},async emit(k){if(this.listeners[k])await this.listeners[k]({preventDefault(){}});}};}
const get=id=>elements[id]??=element(),read=code=>vm.runInContext(code,context);
const credential={name:'GITHUB_PAT_TOKEN',available:true,source:'process'};
const profiles=[{id:'v5-reviewed',label:'Qwen V5',description:'Existing reviewed candidate',kind:'v5',qualification:'Exploratory',monitorAvailable:true,workspaces:[{id:'bench-dev',label:'Benchmark development',requiresGithub:true},{id:'docs',label:'Documentation',requiresGithub:false}]},{id:'violet-reviewed',label:'VIOLET',description:'Qualified startup candidate',kind:'violet',qualification:'Native protocol passed',monitorAvailable:false,workspaces:[{id:'bench-dev',label:'Benchmark development',requiresGithub:true}]}];
let snapshot={available:true,demo:false,profiles,selection:{profileId:'v5-reviewed',workspaceId:'bench-dev',monitor:true},session:null,credential,busy:false};
let pendingGet=null,pendingMutation=null,failGet=false,failCredential=false;
const context={document:{createElement:()=>element()},$:get,stopped:false,crypto:{randomUUID:()=> '11111111-2222-3333-4444-555555555555'},addEventListener:(k,fn)=>{handlers[k]=fn;},
 api:async(route,body)=>{requests.push({route,body});
  if(route==='/api/launcher/state'){if(pendingGet)return await pendingGet;if(failGet)throw new Error('Local service disconnected');return structuredClone(snapshot);}
  if(pendingMutation)return await pendingMutation;
  if(route==='/api/launcher/credential'){if(failCredential)throw new Error('Rejected '+body.value);snapshot={...snapshot,credential:{...credential,source:body.remember?'protected-store':'process'}};return structuredClone(snapshot);}
  if(route==='/api/launcher/select'){snapshot={...snapshot,selection:{...body}};return structuredClone(snapshot);}
  if(route==='/api/launcher/start'){snapshot={...snapshot,busy:true,selection:{profileId:body.profileId,workspaceId:body.workspaceId,monitor:body.monitor},session:{id:'owned-session-1',profileId:body.profileId,label:'Qwen V5',phase:'VERIFYING',message:'Checking the registered candidate.',startedUtc:'2026-12-11T10:00:00Z',canStop:true,canDismiss:false,clientRunning:false,steps:[{id:'verify',label:'Candidate integrity',state:'RUNNING'}],events:[]}};return structuredClone(snapshot);}
  if(route==='/api/launcher/stop'){snapshot={...snapshot,session:{...snapshot.session,phase:'STOPPING',message:'Normal shutdown requested.',canStop:false}};return structuredClone(snapshot);}
  if(route==='/api/launcher/dismiss'){snapshot={...snapshot,session:null,busy:false};return structuredClone(snapshot);}
  throw new Error('Unexpected route '+route);
 }};
vm.createContext(context);vm.runInContext(ui+'\n'+bindings,context);
function check(value,label){assert.ok(value,label);checks.push(label);}
function text(node){return [node.textContent,...node.children.flatMap(text)].join(' ');}
(async()=>{
 await context.nativeLauncherPoll();
 check(requests.length===1&&requests[0].body===undefined,'Opening the launcher reads status without starting work');
 check(get('native-launcher-profile').value==='v5-reviewed'&&get('native-launcher-workspace').value==='bench-dev','Registered model and workspace selection is restored');
 check(!get('native-launcher-start').disabled&&get('native-launcher-save').disabled,'A complete idle selection may launch without an unnecessary save');
 check(get('native-launcher-credential-status').textContent==='Available in this process','Credential state reports presence and source only');
 check(get('native-launcher-qualification').textContent.includes('Exploratory')&&get('native-launcher-qualification').textContent.includes('separately'),'Candidate qualification remains distinct from session readiness');
 get('native-launcher-workspace').value='docs';await get('native-launcher-workspace').emit('change');await context.nativeLauncherPoll();
 check(get('native-launcher-workspace').value==='docs'&&!get('native-launcher-save').disabled,'Background polling preserves an unsaved workspace choice');
 await get('native-launcher-save').emit('click');
 check(requests.at(-1).route==='/api/launcher/select'&&requests.at(-1).body.workspaceId==='docs'&&get('native-launcher-save').disabled,'Only explicit Save selection persists the selected workspace');
 get('native-launcher-profile').value='violet-reviewed';await get('native-launcher-profile').emit('change');
 check(!get('native-launcher-monitor').checked&&get('native-launcher-monitor').disabled&&get('native-launcher-workspace').value==='','Profile changes clear unsupported monitor and workspace selections');
 get('native-launcher-workspace').value='bench-dev';await get('native-launcher-workspace').emit('change');
 snapshot={...snapshot,credential:{name:'GITHUB_PAT_TOKEN',available:false,source:null}};await context.nativeLauncherPoll();
 check(get('native-launcher-start').disabled&&!get('native-launcher-credential-form').hidden,'A required missing credential blocks launch and shows the masked input');
 check(html.includes('id="native-launcher-token" type="password"')&&html.includes('autocomplete="off"'),'Credential input is masked and does not request browser autocomplete');
 let releaseCredential;pendingMutation=new Promise(resolve=>{releaseCredential=resolve;});get('native-launcher-token').value='SYNTHETIC_SECRET_CANARY';get('native-launcher-remember').checked=false;
 const credentialRequest=get('native-launcher-credential-form').emit('submit');
 check(get('native-launcher-token').value===''&&!get('native-launcher-remember').checked,'Credential input clears before awaiting the service');
 check(requests.at(-1).body.remember===false,'Credential persistence is opt-in');
 snapshot={...snapshot,credential};releaseCredential(structuredClone(snapshot));await credentialRequest;pendingMutation=null;
 check(get('native-launcher-token').value===''&&get('native-launcher-credential-form').hidden,'Credential success leaves no token in the form');
 check(get('native-launcher-profile').value==='violet-reviewed'&&get('native-launcher-workspace').value==='bench-dev','Credential submission preserves an unsaved model and workspace selection');
 check(!Object.values(elements).some(el=>text(el).includes('SYNTHETIC_SECRET_CANARY')),'Credential canary is absent from rendered state and notices');
 snapshot={...snapshot,credential:{...credential,available:false,source:null}};await context.nativeLauncherPoll();get('native-launcher-token').value='SECRET_REJECTED_CANARY';failCredential=true;await get('native-launcher-credential-form').emit('submit');failCredential=false;
 check(get('native-launcher-token').value===''&&!get('native-launcher-error').hidden&&!text(get('native-launcher-error')).includes('SECRET_REJECTED_CANARY'),'Failed credential submission clears input and does not echo a rejected secret');
 snapshot={...snapshot,credential};await context.nativeLauncherPoll();
 let releaseStart;pendingMutation=new Promise(resolve=>{releaseStart=resolve;});const before=requests.filter(row=>row.route.endsWith('/start')).length;const launch=get('native-launcher-start').emit('click');await get('native-launcher-start').emit('click');
 check(requests.filter(row=>row.route.endsWith('/start')).length===before+1&&get('native-launcher-start').disabled,'Repeated click cannot duplicate an in-flight launch');
 const submitted=requests.at(-1).body;
 check(submitted.requestId==='11111111222233334444555555555555'&&submitted.profileId==='violet-reviewed','Launch binds one request ID and the exact current selection');
 snapshot={...snapshot,busy:true,session:{id:'session-new',profileId:'violet-reviewed',label:'VIOLET',phase:'READY',message:'Native checks passed.',canStop:true,canDismiss:false,clientRunning:true,steps:[{id:'verify',label:'Candidate integrity',state:'PASS'},{id:'protocol',label:'Native protocol',state:'PASS'}],events:[{at:'2026-12-11T10:00:00Z',message:'Protocol passed.'}]}};
 releaseStart(structuredClone(snapshot));await launch;pendingMutation=null;
 check(get('native-launcher-start').disabled&&!get('native-launcher-stop').disabled&&get('native-launcher-workspace').disabled,'Owned active session permits stop while preventing another model launch');
 check(text(get('native-launcher-steps')).includes('Native protocol')&&get('native-launcher-session-meta').textContent.includes('Client process running'),'Session progress and actual client-running status are separate visible facts');
 await get('native-launcher-stop').emit('click');
 check(requests.at(-1).route==='/api/launcher/stop'&&requests.at(-1).body.sessionId==='session-new','Stop targets the current exact session identity');
 check(get('native-launcher-stop').disabled&&get('native-launcher-start').disabled,'Pending graceful shutdown cannot trigger another stop or a model switch');
 snapshot={...snapshot,busy:true,session:{...snapshot.session,phase:'RECOVERY_REQUIRED',canStop:false,canDismiss:true}};await context.nativeLauncherPoll();
 check(!get('native-launcher-dismiss').disabled&&get('native-launcher-dismiss').textContent==='Recheck recovery'&&get('native-launcher-start').disabled,'Recovery provides an explicit recheck while new launches remain blocked');
 snapshot={...snapshot,busy:false,session:{...snapshot.session,phase:'STOPPED',canStop:false,canDismiss:true}};await context.nativeLauncherPoll();
 check(!get('native-launcher-dismiss').disabled&&get('native-launcher-start').disabled,'Terminal session result requires explicit dismissal before another launch');
 let releaseOld;pendingGet=new Promise(resolve=>{releaseOld=resolve;});const oldPoll=context.nativeLauncherPoll();await get('native-launcher-dismiss').emit('click');
 releaseOld({...snapshot,session:{id:'stale-session',phase:'READY',label:'Stale session',canStop:true}});await oldPoll;pendingGet=null;
 check(read('nativeLauncherSnapshot.session')===null&&!get('native-launcher-start').disabled,'Delayed state read cannot overwrite a newer dismiss result with a stale session');
 snapshot={...snapshot,session:null,profiles:profiles.map(row=>({...row,label:'<img onerror=bad>',description:'<script>bad</script>',qualification:'<img onerror=bad>'}))};await context.nativeLauncherPoll();
 check(get('native-launcher-profile').children.some(row=>row.textContent==='<img onerror=bad>')&&get('native-launcher-description').textContent==='<script>bad</script>','Profile labels and description render untrusted markup literally');
 check(!ui.includes('innerHTML')&&!ui.includes('eval(')&&!ui.includes('localStorage')&&!ui.includes('sessionStorage'),'Launcher uses text nodes and never persists credential or selection in browser storage');
 failGet=true;let failed=false;try{await context.nativeLauncherPoll();}catch(_){failed=true;}failGet=false;
 check(failed&&get('native-launcher-start').disabled&&get('native-launcher-notice').textContent.includes('Previous observations'),'Connection loss disables launch while retaining visibly stale observations');
 snapshot={...snapshot,available:false,error:'External runtime owns this inference window.'};await context.nativeLauncherPoll();
 check(get('native-launcher-start').disabled&&get('native-launcher-notice').textContent.includes('External runtime'),'Service refusal is visible and cannot become a ready state');
 snapshot={...snapshot,available:true,demo:true,credential:{...credential,available:false}};await context.nativeLauncherPoll();
 check(!get('native-launcher-demo').hidden&&get('native-launcher-credential-form').hidden&&get('native-launcher-credential-save').disabled,'Demo state is explicit and never requests a real credential');
 get('native-launcher-token').value='PRIVATE';get('native-launcher-remember').checked=true;handlers.pagehide();
 check(get('native-launcher-token').value===''&&!get('native-launcher-remember').checked,'Leaving the page clears any unsubmitted credential');
 check(html.includes('id="ai-tab-launcher"')&&html.includes('id="ai-panel-launcher"')&&source.includes("if(aiView==='launcher'&&typeof nativeLauncherPoll==='function')"),'Native sessions use the existing AI tab and bounded polling flow');
 check(!ui.includes('setInterval(')&&!bindings.includes('setInterval('),'Entering the launcher does not accumulate polling intervals');
 check(requests.every(row=>row.route.startsWith('/api/launcher/')),'The native panel never dispatches existing Ollama, remote-node, library or benchmark operations');
 console.log(JSON.stringify({status:'PASS',count:checks.length,checks,scope:'Synthetic DOM and mocked authenticated-loopback API contracts only; no Windows launch or native inference'},null,2));
})().catch(error=>{console.error(error);process.exitCode=1;});
