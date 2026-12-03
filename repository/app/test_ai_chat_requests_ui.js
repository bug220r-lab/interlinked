// Synthetic UI contract fixtures; no browser, app, models or network.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'web/app.js'),'utf8');
const helpers=source.slice(source.indexOf('let aiChatSubmission=null;'),source.indexOf('async function aiSearch()'));
let sequence=0;
function fixture(store=new Map()){
 const elements=new Map(),requests=[];
 const context={JSON,crypto:{randomUUID:()=>String(++sequence).padStart(32,'0')},
  sessionStorage:{getItem:k=>store.get(k)||null,setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k)},
  $:id=>{if(!elements.has(id))elements.set(id,{value:id==='ai-prompt'?'Synthetic request':'',disabled:false});return elements.get(id);},
  aiAttachments:[],aiPending:false,aiConversation:null,aiConversationValue:null,aiHistoryContextReset:false,
  aiRunning:status=>['queued','running'].includes(status),aiOverride:()=>({}),aiAudioKind:()=> 'speech',
  aiRoutingMode:()=> 'balanced',aiConversationForSelection:id=>id,aiHistoryChatOptions:()=>({historyEnabled:false}),
  aiRenderAttachments(){},aiRenderConversation(){},aiPoll:async()=>{},
  api:async(route,body)=>{requests.push(JSON.parse(JSON.stringify(body)));throw new Error('synthetic acknowledgement loss');}};
 vm.createContext(context);vm.runInContext(helpers,context);
 return {context,elements,requests,store};
}
(async()=>{
 const a=fixture();await assert.rejects(a.context.aiSend(),/acknowledgement/);await assert.rejects(a.context.aiSend(),/acknowledgement/);
 assert.equal(a.requests[0].requestId,a.requests[1].requestId);assert.deepEqual(a.requests[0],a.requests[1]);
 const reload=fixture(a.store);await assert.rejects(reload.context.aiSend(),/acknowledgement/);
 assert.equal(reload.requests[0].requestId,a.requests[0].requestId);
 reload.context.$('ai-prompt').value='Explicit changed request';await assert.rejects(reload.context.aiSend(),/acknowledgement/);
 assert.notEqual(reload.requests[1].requestId,reload.requests[0].requestId);
 const success=fixture();success.context.api=async(route,body)=>{success.requests.push(body);return {id:'a'.repeat(32),status:'completed',messages:[]};};
 success.context.aiPoll=async()=>{throw new Error('poll failed after acknowledgement');};
 await assert.rejects(success.context.aiSend(),/poll failed/);assert.equal(success.store.size,0);
 assert.equal(success.context.$('ai-prompt').value,'');
 const history=fixture();await assert.rejects(history.context.aiSend());history.context.aiHistoryChatOptions=()=>({historyEnabled:true,historyProject:'fixture'});
 await assert.rejects(history.context.aiSend());assert.notEqual(history.requests[0].requestId,history.requests[1].requestId);
 console.log('PASS: exact retries, reload retention, changed arguments, acknowledged poll failure, History binding.');
})().catch(error=>{console.error(error);process.exitCode=1;});
