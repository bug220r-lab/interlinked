'use strict';
// Context candidates are configuration, never an attestation of model quality.
(function(root){
 const FORMAT='interlinked-ai-context-profiles-v1',SHA=/^[a-f0-9]{64}$/;
 const IDENTITY=['host','modelTag','modelDigest','runtimeVersion','policySha256'];
 const own=(value,key)=>Object.prototype.hasOwnProperty.call(value||{},key);
 const clone=value=>JSON.parse(JSON.stringify(value));
 const integer=value=>Number.isSafeInteger(value);
 function identityOf(model){
  const identity=model?.contextIdentity;
  if(!identity||!IDENTITY.every(key=>own(identity,key)))return null;
  if(!['local','msi'].includes(identity.host)||typeof identity.modelTag!=='string'||!identity.modelTag||
   !SHA.test(identity.modelDigest)||typeof identity.runtimeVersion!=='string'||!identity.runtimeVersion||
   !(identity.policySha256===null||SHA.test(identity.policySha256)))return null;
  return Object.fromEntries(IDENTITY.map(key=>[key,identity[key]]));
 }
 function sameIdentity(left,right){return !!left&&!!right&&IDENTITY.every(key=>own(left,key)&&own(right,key)&&left[key]===right[key]);}
 function modelKey(model){return JSON.stringify([model?.host||model?.hostId,model?.id||model?.name||model?.model]);}
 function declaredLimit(model){
  const value=model?.declaredContextTokens??model?.contextProfile?.declaredContextTokens;
  const verified=model?.declaredContextVerified??model?.contextProfile?.declaredContextVerified;
  return verified===true&&integer(value)&&value>=2048?Math.min(1048576,value):null;
 }
 function chatModel(model){return (model?.capabilities||[]).includes('completion');}
 function rowsFor(snapshot,model){
  const identity=identityOf(model),rows=snapshot?.contextProfiles?.value?.profiles;
  return Array.isArray(rows)?rows.filter(row=>row.purpose==='ordinary'&&sameIdentity(row.identity,identity)):[];
 }
 function editingProblem(snapshot,model){
  const store=snapshot?.contextProfiles;
  if(!store||store.available!==true||store.value?.format!==FORMAT||!Array.isArray(store.value.profiles)||typeof store.revision!=='string'||!store.revision)return store?.error||'Context profiles are unavailable.';
  if(!model)return 'The selected model is unavailable. Refresh its inventory.';
  if(!chatModel(model))return 'Embedding models use a separate retrieval interface.';
  if(model.stale)return 'Refresh this model’s stale inventory before editing a profile.';
  if(!identityOf(model))return 'Exact model, runtime and policy identity are required before editing.';
  if(!declaredLimit(model))return 'The model’s declared context limit has not been observed.';
  return '';
 }
 function candidateMutation(snapshot,model,input){
  const problem=editingProblem(snapshot,model);if(problem)throw new Error(problem);
  const identity=identityOf(model),registry=snapshot.contextProfiles.value;
  const id=String(input.id||'');
  if(!/^[a-z0-9][a-z0-9_-]{0,63}$/.test(id))throw new Error('Use a profile name of 1–64 lowercase letters, numbers, dashes or underscores.');
  const existing=registry.profiles.find(row=>row.id===id);
  if(existing&&(existing.status!=='configured'||existing.purpose!=='ordinary'||!sameIdentity(existing.identity,identity)))throw new Error('That profile is read-only or belongs to a different model identity. Choose a new name.');
  if(existing&&input.originalId!==id)throw new Error('A candidate already uses this name. Select that profile explicitly to update it.');
  if(input.originalId&&input.originalId!==id)throw new Error('An existing profile cannot be renamed here.');
  const context=Number(input.contextTokens),response=Number(input.responseTokens);
  if(!integer(context)||context<2048||context>declaredLimit(model))throw new Error('Context must be an integer from 2,048 to the model’s declared limit.');
  if(!integer(response)||response<128||response>8192||context<=response+512)throw new Error('Output must be 128–8,192 tokens and leave more than 512 tokens inside the context.');
  if(registry.profiles.some(row=>row.id!==id&&row.purpose==='ordinary'&&sameIdentity(row.identity,identity)&&row.contextTokens===context&&row.responseTokens===response))throw new Error('A profile already records this exact context and output budget.');
  const candidate={id,identity,purpose:'ordinary',contextTokens:context,responseTokens:response,status:'configured',preferred:existing?.preferred===true,evidence:null};
  const profiles=clone(registry.profiles),at=profiles.findIndex(row=>row.id===id);
  if(at<0)profiles.push(candidate);else profiles[at]=candidate;
  return {profilesRevision:snapshot.contextProfiles.revision,value:{format:FORMAT,profiles}};
 }
 function summary(model){
  const profile=model?.contextProfile;
  if(!chatModel(model))return {budget:'Separate embedding/retrieval budget',ceiling:'Chat context profiles do not apply.',tone:'unavailable'};
  if(!profile)return {budget:'Request budget unavailable',ceiling:'No current context-profile observation.',tone:'unavailable'};
  const budget=integer(profile.contextTokens)&&integer(profile.responseTokens)?profile.contextTokens.toLocaleString()+' context / '+profile.responseTokens.toLocaleString()+' output':'Request budget unavailable';
  const tested=integer(profile.ceilingTokens)&&profile.ceilingTokens>0?profile.ceilingTokens.toLocaleString():'none';
  const configured=integer(profile.configuredCeilingTokens)&&profile.configuredCeilingTokens>0?profile.configuredCeilingTokens.toLocaleString():'none';
  const state=profile.legacy?(profile.status==='legacy_pending_candidates'?'Legacy budgets active · candidates pending verification · memory headroom unverified':'Legacy budgets · memory headroom unverified'):profile.memoryValidated===true?'Recorded memory validation':['configured','configured_candidate'].includes(profile.status)?'Candidate · pending verification':'No validated selection';
  return {budget,ceiling:'Validated ceiling: '+tested+' · Configured ceiling: '+configured,state,tone:profile.memoryValidated===true?'validated':'pending'};
 }
 function appendSummary(container,model,doc){
  const value=summary(model),box=doc.createElement('div');box.className='ai-context-summary '+value.tone;
  for(const text of ['Selected request budget: '+value.budget,value.ceiling,value.state].filter(Boolean)){const p=doc.createElement('p');p.textContent=text;box.append(p);}container.append(box);return box;
 }
 function create(container,options){
  const doc=options.document||root.document,el=(tag,className,text)=>{const node=doc.createElement(tag);if(className)node.className=className;if(text!==undefined)node.textContent=text;return node;};
  let snapshot=null,selectedKey='',selectedProfile='',baseline=null,dirty=false,busy=false,identityChanged=false;
  const title=el('h2','','Model context profiles'),intro=el('p','master-help','Where validated profiles are available, INTERLINKED chooses the smallest that fits the request’s messages, tools and required output, within the validated ceiling. Configured candidates are not selected automatically; where no validated profile exists, the existing legacy budget remains active.');
  const modelSelect=el('select'),profileSelect=el('select'),nameInput=el('input'),contextInput=el('input'),responseInput=el('input');
  const status=el('p','ai-context-feedback'),identity=el('p','ai-digest'),budget=el('div'),record=el('p','master-help');
  const form=el('form','ai-context-form'),controls=el('div','ai-context-controls'),save=el('button','','Save candidate'),reload=el('button','quiet','Reload profiles');
  const label=(text,input)=>{const node=el('label','',text);node.append(input);return node;};
  for(const input of [contextInput,responseInput]){input.type='number';input.step='1';input.required=true;}
  contextInput.min='2048';responseInput.min='128';responseInput.max='8192';
  nameInput.type='text';nameInput.maxLength=64;nameInput.pattern='[a-z0-9][a-z0-9_-]{0,63}';nameInput.required=true;
  status.setAttribute('role','status');save.type='submit';reload.type='button';
  controls.append(label('Model and host',modelSelect),label('Profile',profileSelect));
  form.append(label('Profile name',nameInput),label('Context tokens',contextInput),label('Maximum output tokens',responseInput),record,save);
  container.replaceChildren(title,intro,controls,identity,budget,form,reload,status);
  function selectedModel(){return (snapshot?.models||[]).find(model=>modelKey(model)===selectedKey);}
  function feedback(message,error=false){status.textContent=message;status.className='ai-context-feedback'+(error?' error':'');}
  function outputBound(){responseInput.max=String(Math.min(8192,Math.max(128,Number(contextInput.value)-513)));}
  function populate(force=false){
   const model=selectedModel(),rows=rowsFor(snapshot,model),row=rows.find(profile=>profile.id===selectedProfile);
   if(!row)selectedProfile='';
   const old=selectedProfile;profileSelect.replaceChildren();const fresh=el('option','','New candidate');fresh.value='';profileSelect.append(fresh);
   for(const profile of rows){const option=el('option','',profile.id+' · '+(profile.status==='validated'?'Validated · read-only':'Pending verification'));option.value=profile.id;profileSelect.append(option);}profileSelect.value=old;
   if(force||!dirty){
    nameInput.value=row?.id||'';contextInput.value=String(row?.contextTokens||Math.min(8192,declaredLimit(model)||8192));
    responseInput.value=String(row?.responseTokens||Math.min(2048,Math.max(128,Number(contextInput.value)-513)));
    baseline={revision:snapshot?.contextProfiles?.revision,identity:identityOf(model)};dirty=false;identityChanged=false;
   }
   const ident=identityOf(model);identity.textContent=ident?[ident.host,ident.modelTag,'Ollama '+ident.runtimeVersion,'Digest '+ident.modelDigest,'Policy '+(ident.policySha256===null?'none':ident.policySha256)].join(' · '):'Exact model identity unavailable.';
   budget.replaceChildren();if(model)appendSummary(budget,model,doc);
   contextInput.max=String(declaredLimit(model)||2048);outputBound();
   record.textContent=row?.status==='validated'?'Recorded validation is read-only. Create a separate candidate to propose another budget.':
    'Saving records a configured candidate for this exact model, runtime and policy. It does not load a model, run a test or establish safe memory use.';
   if(row?.status!=='validated'&&model?.contextProfile?.legacy===true&&!rows.some(profile=>profile.status==='validated'))record.textContent+=' Current legacy context stays active while this candidate awaits context and memory validation.';
   if(row?.status==='validated'&&row.evidence)record.textContent+=' Evidence observed '+String(row.evidence.observedAt||'at an unspecified time')+'; '+String(row.evidence.coldRuns||0)+' cold and '+String(row.evidence.warmRuns||0)+' warm runs.';
   const changed=dirty&&(baseline?.revision!==snapshot?.contextProfiles?.revision||!sameIdentity(baseline?.identity,ident));identityChanged=changed;
   const problem=editingProblem(snapshot,model),readOnly=row?.status==='validated',disabled=!!problem||busy||changed||readOnly;
   for(const input of [nameInput,contextInput,responseInput])input.disabled=disabled;
   nameInput.disabled=disabled||!!row;save.disabled=disabled;modelSelect.disabled=busy;profileSelect.disabled=busy||!!problem;reload.disabled=busy;
   if(changed)feedback('The model identity or profile revision changed. Reload profiles before saving; your draft has been retained.',true);
   else if(problem)feedback(problem,true);
   else if(readOnly)feedback('Validated profile · read-only.');
  }
  function render(value,force=false){
   snapshot=value;const models=(snapshot?.models||[]).filter(chatModel),old=selectedKey;
   modelSelect.replaceChildren();for(const model of models){const option=el('option','',(model.host||model.hostId)+' / '+(model.id||model.name||model.model));option.value=modelKey(model);modelSelect.append(option);}
   if(!selectedKey&&models.length)selectedKey=modelKey(models[0]);
   if(old&&!models.some(model=>modelKey(model)===old)){const option=el('option','','Selected model unavailable');option.value=old;modelSelect.append(option);}
   modelSelect.value=selectedKey;populate(force);
  }
  modelSelect.addEventListener('change',()=>{selectedKey=modelSelect.value;selectedProfile='';dirty=false;feedback('');populate(true);});
  profileSelect.addEventListener('change',()=>{selectedProfile=profileSelect.value;dirty=false;feedback('');populate(true);});
  for(const input of [nameInput,contextInput,responseInput])input.addEventListener('input',()=>{dirty=true;outputBound();feedback('Unsaved candidate · pending verification.');});
  form.addEventListener('submit',async event=>{
   event.preventDefault();if(busy)return;
   try{
    if(identityChanged||baseline?.revision!==snapshot?.contextProfiles?.revision||!sameIdentity(baseline?.identity,identityOf(selectedModel())))throw new Error('The model or profiles changed. Reload profiles before saving.');
    const mutation=candidateMutation(snapshot,selectedModel(),{id:nameInput.value,originalId:selectedProfile,contextTokens:contextInput.value,responseTokens:responseInput.value});
    const legacyActive=selectedModel()?.contextProfile?.legacy===true;
    busy=true;populate();await options.save(mutation);dirty=false;selectedProfile=nameInput.value;
    feedback('Candidate saved · pending context and memory verification.'+(legacyActive?' Current legacy context stays active until a validated profile is available.':' Automatic requests do not use this candidate.'));await options.refresh();
   }catch(error){feedback(String(error?.message||error),true);if(options.error)options.error(error);}
   finally{busy=false;populate();}
  });
  reload.addEventListener('click',async()=>{try{await options.refresh();dirty=false;feedback('');populate(true);}catch(error){feedback(String(error?.message||error),true);}});
  return {render,elements:{modelSelect,profileSelect,nameInput,contextInput,responseInput,form,save,reload,status,record,budget},isDirty:()=>dirty};
 }
 const api={identityOf,sameIdentity,declaredLimit,rowsFor,editingProblem,candidateMutation,summary,appendSummary,create};
 root.InterlinkedAIContext=api;if(typeof module==='object'&&module.exports)module.exports=api;
})(typeof globalThis==='object'?globalThis:this);
