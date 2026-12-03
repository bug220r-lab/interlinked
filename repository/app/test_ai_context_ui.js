'use strict';
// Disposable DOM/API fixtures only: no model, service, personal state or browser.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const ui=require('./web/ai_context.js');
let checks=0;
const check=(value,label)=>{assert.ok(value,label);checks++;};
const copy=value=>JSON.parse(JSON.stringify(value));
const identity={host:'local',modelTag:'fixture:tag',modelDigest:'a'.repeat(64),runtimeVersion:'fixture-1',policySha256:null};
const model={host:'local',id:'fixture:tag',digest:identity.modelDigest,capabilities:['completion'],contextIdentity:identity,contextProfile:{contextTokens:8192,responseTokens:2048,ceilingTokens:16384,configuredCeilingTokens:32768,status:'legacy',legacy:true,memoryValidated:false,declaredContextTokens:32768,declaredContextVerified:true}};
const row=(id,status='configured',contextTokens=8192)=>({id,identity:copy(identity),purpose:'ordinary',contextTokens,responseTokens:2048,status,preferred:false,evidence:status==='validated'?{observedAt:'2026-11-03T00:00:00Z',coldRuns:1,warmRuns:2}:null});
const state=profiles=>({models:[copy(model)],contextProfiles:{available:true,revision:'revision-1',value:{format:'interlinked-ai-context-profiles-v1',profiles}}});
function element(tag){return {tagName:tag,value:'',children:[],listeners:{},disabled:false,textContent:'',attributes:{},append(...values){this.children.push(...values);},replaceChildren(...values){this.children=values;},setAttribute(key,value){this.attributes[key]=value;},addEventListener(type,fn){this.listeners[type]=fn;}};}
const doc={createElement:element};
function fixture(snapshot){
 const container=element('section'),calls=[],errors=[];let current=snapshot,controller;
 controller=ui.create(container,{document:doc,save:async payload=>{calls.push(copy(payload));current={...current,contextProfiles:{available:true,revision:'revision-2',value:payload.value}};},refresh:async()=>controller.render(current),error:error=>errors.push(error.message)});
 controller.render(current);
 return {container,calls,errors,controller,e:controller.elements,set(value){current=value;controller.render(value);}};
}
const input=(node,value)=>{node.value=String(value);node.listeners.input();};
const submit=fixture=>fixture.e.form.listeners.submit({preventDefault(){}});
(async()=>{
 const snapshot=state([row('validated','validated',16384),row('draft')]),before=copy(snapshot);
 const payload=ui.candidateMutation(snapshot,model,{id:'new-profile',contextTokens:32768,responseTokens:4096});
 const created=payload.value.profiles.at(-1);
 check(payload.profilesRevision==='revision-1'&&created.status==='configured'&&created.evidence===null,'Saving a candidate carries observed revision and cannot create validation evidence');
 check(JSON.stringify(created.identity)===JSON.stringify(identity)&&created.purpose==='ordinary'&&!created.preferred,'Candidate binds exact five-field identity and ordinary purpose');
 assert.deepEqual(snapshot,before);checks++;
 assert.deepEqual(payload.value.profiles.slice(0,2),before.contextProfiles.value.profiles);checks++;
 assert.throws(()=>ui.candidateMutation(snapshot,model,{id:'validated',contextTokens:32768,responseTokens:4096}),/read-only/);checks++;
 assert.throws(()=>ui.candidateMutation(snapshot,model,{id:'draft',contextTokens:24576,responseTokens:4096}),/Select that profile explicitly/);checks++;
 assert.throws(()=>ui.candidateMutation(snapshot,model,{id:'duplicate',contextTokens:8192,responseTokens:2048}),/already records/);checks++;
 for(const bad of [2047,32769,8192.5]){assert.throws(()=>ui.candidateMutation(state([]),model,{id:'bad',contextTokens:bad,responseTokens:128}),/Context/);checks++;}
 for(const output of [127,8193,7680]){assert.throws(()=>ui.candidateMutation(state([]),model,{id:'bad',contextTokens:8192,responseTokens:output}),/Output/);checks++;}
 const unknown=copy(model);delete unknown.contextIdentity.policySha256;
 check(ui.identityOf(unknown)===null&&ui.identityOf(model).policySha256===null,'Missing policy is unknown, distinct from explicit null');
 check(ui.declaredLimit({...model,contextProfile:{...model.contextProfile,declaredContextVerified:false}})===null&&ui.declaredLimit({...model,contextProfile:{}})===null,'Unverified or unknown declared limit cannot become an editable1Mcandidate');
 assert.throws(()=>ui.candidateMutation(state([]),{...model,stale:true},{id:'stale',contextTokens:8192,responseTokens:2048}),/stale/);checks++;
 assert.throws(()=>ui.candidateMutation(state([]),{...model,capabilities:['embedding']},{id:'embedding',contextTokens:8192,responseTokens:2048}),/separate retrieval/);checks++;
 const other=row('other');other.identity.modelDigest='b'.repeat(64);
 assert.throws(()=>ui.candidateMutation(state([other]),model,{id:'other',contextTokens:8192,responseTokens:2048}),/different model identity/);checks++;
 check(ui.rowsFor(state([other,row('same')]),model).length===1,'Profile list filters exact digest, runtime and policy binding');
 const f=fixture(snapshot);check(!f.calls.length&&!f.controller.isDirty(),'Rendering reads metadata without a write, test or inference');
 const first=fixture(state([]));check(first.e.record.textContent.includes('Current legacy context stays active'),'First candidate explains that legacy budgets remain active pending context and memory validation');
 input(first.e.contextInput,2048);check(first.e.responseInput.max==='1535','Output control reserves more than512tokens inside the selectedcontext');
 f.e.profileSelect.value='validated';f.e.profileSelect.listeners.change();
 check(f.e.nameInput.disabled&&f.e.contextInput.disabled&&f.e.responseInput.disabled&&f.e.save.disabled,'Existing validated profile controls are read-only');
 f.e.profileSelect.value='';f.e.profileSelect.listeners.change();
 input(f.e.nameInput,'candidate');input(f.e.contextInput,24576);input(f.e.responseInput,3072);
 f.set({...snapshot,models:[copy(model)]});
 check(f.e.contextInput.value==='24576'&&f.e.nameInput.value==='candidate'&&f.controller.isDirty(),'Ordinary polling preserves an unsaved draft');
 await submit(f);
 check(f.calls.length===1&&f.calls[0].value.profiles.at(-1).contextTokens===24576&&!f.controller.isDirty(),'Explicit save makes one revision-checked configured-candidate mutation');
 check(f.e.status.textContent.includes('pending')||f.e.status.textContent.includes('Candidate saved'),'Saved candidate retains pending-verification feedback');
 const conflict=fixture(state([]));input(conflict.e.nameInput,'retained');input(conflict.e.contextInput,16384);
 conflict.set({...state([]),contextProfiles:{...state([]).contextProfiles,revision:'changed'}});
 check(conflict.e.nameInput.value==='retained'&&conflict.e.save.disabled&&conflict.e.status.textContent.includes('revision changed'),'Changed revision retains the draft and prevents stale submission');
 await submit(conflict);check(conflict.calls.length===0,'Programmatic submission cannot bypass revision conflict');
 const drift=fixture(state([]));input(drift.e.nameInput,'bound');const changed=copy(model);changed.contextIdentity.modelDigest='b'.repeat(64);drift.set({...state([]),models:[changed]});
 await submit(drift);check(drift.calls.length===0&&drift.e.save.disabled,'Changed model identity prevents saving an old draft');
 const gone=fixture(state([]));input(gone.e.nameInput,'unavailable');gone.set({...state([]),models:[]});
 check(gone.e.modelSelect.children.some(option=>option.textContent==='Selected model unavailable')&&gone.e.save.disabled,'Unavailable selected model remains visible and cannot become a different model silently');
 const readonly=fixture({...state([]),contextProfiles:{available:false,error:'Fixture store offline'}});
 check(readonly.e.save.disabled&&readonly.e.status.textContent==='Fixture store offline','Unavailable registry disables mutation with a readable reason');
 const malicious=copy(model);malicious.id='<script>literal</script>';malicious.contextIdentity.modelTag=malicious.id;
 const literal=fixture({...state([]),models:[malicious]});
 check(literal.e.modelSelect.children[0].textContent.includes('<script>literal</script>'),'Untrusted model labels render as literal text');
 const selected=ui.summary(model);check(selected.budget.includes('8,192')&&selected.ceiling.includes('16,384')&&selected.ceiling.includes('32,768')&&selected.state.includes('Legacy'),'Selected request budget, validated ceiling, candidate ceiling and legacy status stay distinct');
 check(ui.summary({...model,capabilities:['embedding']}).budget.includes('embedding'),'Embedding model summary does not offer chat context qualification');
 let rejectSave,saveCalls=0;const rejected=ui.create(element('section'),{document:doc,save:()=>{saveCalls++;return new Promise((_,reject)=>{rejectSave=reject;});},refresh:async()=>{}});rejected.render(state([]));
 input(rejected.elements.nameInput,'pending');const submitting=rejected.elements.form.listeners.submit({preventDefault(){}});
 await rejected.elements.form.listeners.submit({preventDefault(){}});check(saveCalls===1,'Pending save blocks duplicate submissions');
 rejectSave(new Error('Fixture revision conflict'));await submitting;
 check(rejected.isDirty()&&rejected.elements.nameInput.value==='pending'&&rejected.elements.status.textContent==='Fixture revision conflict','Rejected mutation preserves the draft and readable failure');
 const html=fs.readFileSync(path.join(__dirname,'web/index.html'),'utf8'),app=fs.readFileSync(path.join(__dirname,'web/app.js'),'utf8'),module=fs.readFileSync(path.join(__dirname,'web/ai_context.js'),'utf8');
 check(html.indexOf('/ai_context.js')<html.indexOf('/app.js')&&html.includes('id="ai-context-profiles"')&&html.includes('id="ai-context-settings-open"'),'Module loads before app; Models and Settings expose the context controls');
 check(app.includes("api('/api/ai/context_profiles',value)")&&!module.includes('innerHTML')&&!module.includes('eval('),'One existing authenticated API path saves candidates and untrusted data never becomes code');
 console.log(JSON.stringify({status:'PASS',checks,scope:'Synthetic exact-identity candidate editing, readonly validation, bounds, revision/digest drift, safe DOM and UI hooks; no runtime acceptance.'}));
})().catch(error=>{console.error(error);process.exitCode=1;});
