'use strict';
const $=id=>document.getElementById(id);
const key='motchi-phone-pending-v1',draftKey='motchi-phone-draft-v1';
const read=(store,key,fallback)=>{try{return JSON.parse(store.getItem(key))??fallback}catch{return fallback}};
let state={},connected=false,refreshing=false,posting=false,pending=read(localStorage,key,null),confirmation=null;
let voice=null,voiceBusy=false,voiceGeneration=0,voiceAbort=null,voiceTimer=null;
const saved=read(sessionStorage,draftKey,{});$('draft').value=saved.text||'';
let selection=typeof saved.selection==='string'?saved.selection:'',submittedText=null;
const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n};
const saveDraft=()=>{try{sessionStorage.setItem(draftKey,JSON.stringify({text:$('draft').value,selection}))}catch{}};
function savePending(value){if(value)localStorage.setItem(key,JSON.stringify(value));else localStorage.removeItem(key);pending=value}
async function api(path,body,options={}){
 const controller=options.controller||new AbortController(),timer=setTimeout(()=>controller.abort(),options.timeout||20000);
 try{
  const headers={'X-Motchi-Phone':'1'};if(body!==undefined)headers['Content-Type']=options.audio?'audio/wav':'application/json';
  const response=await fetch(path,{method:body===undefined?'GET':'POST',headers,credentials:'same-origin',cache:'no-store',redirect:'error',signal:controller.signal,body:body===undefined?undefined:options.audio?body:JSON.stringify(body)});
  const value=await response.json();if(!response.ok){const error=new Error(value.error||'The Mac could not finish this request.');error.status=response.status;throw error}return value;
 }finally{clearTimeout(timer)}
}
function controls(){
 const busy=voiceBusy||!!voice,blocked=!connected||busy||!!pending||posting;
 $('send').disabled=blocked||!selection;$('ask').disabled=blocked||selection.startsWith('new:');
 $('record').disabled=!connected||!!pending||voiceBusy;$('record').textContent=voice?'Finish recording':'◉ Record';
 $('cancel-record').hidden=!busy;$('draft').readOnly=busy;$('destination').disabled=busy;
 document.querySelectorAll('.reply').forEach(button=>button.disabled=blocked||button.dataset.available!=='true');
 $('pair-form').querySelector('button').disabled=!!pending||posting;
}
function showReceipt(result){
 if(!pending||result.operation!==pending.operation)return;
 const text=typeof result.result?.text==='string'?result.result.text:JSON.stringify(result.result||{});
 pending={...pending,state:result.state};savePending(pending);
 $('receipt-card').hidden=false;$('receipt').textContent=`${pending.label}\n${result.state==='working'?'Waiting for confirmation…':result.state}\n${text}`;
 $('review-receipt').hidden=result.state==='working';
 if(result.state==='done'){
  if(pending.kind==='discuss'){$('discussion').hidden=false;$('discussion').textContent='Motchi · '+text}
  if(submittedText!==null&&$('draft').value===submittedText){$('draft').value='';saveDraft()}
 }
 controls();
}
function renderReceipts(){
 $('receipts').replaceChildren();const receipts=read(localStorage,'motchi-phone-receipts-v1',[]);for(const receipt of [...receipts].reverse())$('receipts').append(node('p',`${receipt.label} · ${receipt.state} · ${receipt.operation}`));if(!receipts.length)$('receipts').append(node('p','Reviewed delivery receipts appear here. Unconfirmed messages are never replayed.'));
}
function render(){
 renderReceipts();
 const targets=[...(state.chats||[]),...(state.starts||[]).map(row=>({...row,agent:row.client,newChat:true}))];
 $('destination').replaceChildren(new Option('All chats · ask Motchi',''));
 for(const row of targets)$('destination').add(new Option(`${row.newChat?'New ':''}${row.agent} · ${row.title}`,row.id));
 let chat=targets.find(row=>row.id===selection);
 if(selection&&!chat)$('destination').add(new Option('Previous destination unavailable',selection));
 $('destination').value=selection;
 $('chat-status').textContent=chat?.newChat?'Start a separate task in this offered project.':chat?.status||(selection?'This destination is unavailable. Choose another chat explicitly.':'Discuss progress, checklists and questions across your chats.');
 $('latest').hidden=!chat?.reply?.text;$('latest').textContent=chat?.reply?.text?`${chat.agent} · ${chat.title}\n${chat.reply.text}`:'';
 $('questions').replaceChildren();
 for(const question of chat?.questions||[]){
  const card=node('div',undefined,'question');card.append(node('small',`${chat.agent} asks · ${chat.title}`),node('p',question.question));
  for(const choice of question.options||[]){const label=typeof choice==='string'?choice:choice.label||choice.title||'';if(!label)continue;const button=node('button',label);button.onclick=()=>{if(voice||voiceBusy)return;$('draft').value=label;saveDraft()};card.append(button)}
  const button=node('button','Reply to this question','reply');button.dataset.available=String(question.canReply===true);button.onclick=()=>prepare('answer',question.id);card.append(button);
  if(!question.canReply)card.append(node('small','The original question connection is unavailable. Your answer has not been sent.'));
  $('questions').append(card);
 }
 if(chat?.needsNativeApproval)$('questions').append(node('p','A tool permission is waiting with its original owner on the Mac.','subtle'));
 $('limits').textContent=state.limits||'No fresh model limit is available.';
 $('notices').replaceChildren();
 for(const notice of [...(state.notices||[])].reverse().slice(0,30)){const item=node('div',undefined,'notice');item.append(node('small',notice.agentName||'Motchi'),node('strong',notice.title||'Update'),node('p',notice.message||''));$('notices').append(item)}
 if(!state.notices?.length)$('notices').append(node('p','No updates yet.'));
 $('projects').replaceChildren();
 for(const project of state.projects||[]){const item=node('div',undefined,'project'),p=project.progress||{};item.append(node('strong',project.name),node('p',p.known?`${p.completed} / ${p.total} tasks complete`:'Progress unknown'));
  for(const task of (project.overall?.tasks||p.tasks||[]).filter(task=>!task.done).slice(0,12))item.append(node('p','○ '+task.title));$('projects').append(item)}
 if(!state.projects?.length)$('projects').append(node('p','No project checklists are available.'));
 controls();
}
async function refresh(){
 if(refreshing||document.hidden)return;refreshing=true;const pendingAtStart=posting?null:pending?.operation;
 try{
  const next=await api('/api/control');state=next;connected=true;$('pairing').hidden=true;$('workspace').hidden=false;
  $('connection').textContent='Mac connected · updated '+new Date().toLocaleTimeString();render();
  if(pending&&pending.device!==state.device){$('receipt-card').hidden=false;$('receipt').textContent='This saved receipt belongs to an earlier phone pairing. Check the original chat on the Mac before composing again. It will not be replayed.';$('review-receipt').hidden=false}
  else if(pendingAtStart&&pending?.operation===pendingAtStart){const result=await api('/api/result?operation='+encodeURIComponent(pendingAtStart));showReceipt(result)}
 }catch(error){connected=false;$('connection').textContent='Disconnected · '+(error.name==='AbortError'?'The Mac did not respond. Check Tailscale and keep the Mac awake.':error.message);if(error.status===401){$('pairing').hidden=false;if(pending){$('workspace').hidden=false;$('receipt-card').hidden=false;$('receipt').textContent='Your previous pairing expired or was revoked. This saved operation will not be resent. Check the chat on the Mac before keeping this receipt and pairing again.';$('review-receipt').hidden=false}}controls()}
 finally{refreshing=false}
}
$('pair-form').onsubmit=async event=>{event.preventDefault();if(pending||posting)return;$('pair-error').textContent='Connecting…';
 try{await api('/api/pair',{client:'browser',code:$('code').value,name:$('device-name').value||'My phone'});$('code').value='';$('pair-error').textContent='';await refresh()}catch(error){$('pair-error').textContent=error.message}
};
$('destination').onchange=()=>{selection=$('destination').value;$('discussion').hidden=true;saveDraft();render()};$('draft').oninput=saveDraft;$('refresh').onclick=refresh;
function prepare(kind,questionId){
 $('action-error').textContent='';pending=read(localStorage,key,pending);if(pending||posting||voice||voiceBusy||!connected){controls();return}
 const text=$('draft').value.trim();if(!text){$('action-error').textContent='Speak or type a message first.';return}
 if(kind==='send'&&!selection){$('action-error').textContent='Choose an agent chat first.';return}
 if(kind==='send'&&selection.startsWith('new:'))kind='start';
 confirmation={kind,selection:selection||null,questionId,text};
 $('confirm-title').textContent=kind==='start'?'Start a new task chat?':kind==='answer'?'Submit this answer?':kind==='discuss'?'Ask Motchi?':'Send to this agent?';
 $('confirm-destination').textContent=$('destination').selectedOptions[0].textContent;$('confirm-text').textContent=text;$('confirm').showModal();
}
$('ask').onclick=()=>prepare('discuss');$('send').onclick=()=>prepare('send');$('keep-editing').onclick=()=>{$('confirm').close();confirmation=null};
$('confirm-send').onclick=async()=>{
 if(!confirmation||posting||read(localStorage,key,null))return;
 const body={...confirmation,operation:crypto.randomUUID()},label=$('confirm-destination').textContent;confirmation=null;$('confirm').close();
 try{savePending({operation:body.operation,kind:body.kind,selection:body.selection,device:state.device,label,state:'working'})}catch{$('action-error').textContent='Browser storage is unavailable. Nothing was sent; enable site storage first.';return}
 posting=true;submittedText=$('draft').value;controls();$('receipt-card').hidden=false;$('receipt').textContent='Sending to '+label+'…';$('review-receipt').hidden=true;
 try{showReceipt(await api('/api/control',body))}catch(error){$('receipt').textContent='Delivery not confirmed. Your draft is preserved. Checking the receipt; this message will not be resent automatically.'}
 finally{posting=false;controls();await refresh()}
};
$('review-receipt').onclick=()=>{
 if(connected&&pending?.state==='working'&&pending.device===state.device)return;
 if(!window.confirm('Keep this receipt and compose a new message? Check the chat before repeating any unconfirmed message.'))return;
 try{const receipts=read(localStorage,'motchi-phone-receipts-v1',[]);localStorage.setItem('motchi-phone-receipts-v1',JSON.stringify([...receipts,pending].slice(-20)));savePending(null);submittedText=null;$('review-receipt').hidden=true;$('receipt-card').hidden=true;renderReceipts();controls()}catch{$('action-error').textContent='Could not save the receipt. Please keep this page open.'}
};
function wav(chunks,rate){
 const count=chunks.reduce((total,chunk)=>total+chunk.length,0),all=new Float32Array(count);let at=0;for(const chunk of chunks){all.set(chunk,at);at+=chunk.length}
 const frames=Math.min(960000,Math.floor(count*16000/rate)),buffer=new ArrayBuffer(44+frames*2),data=new DataView(buffer);
 const word=(offset,text)=>{for(let i=0;i<text.length;i++)data.setUint8(offset+i,text.charCodeAt(i))};
 word(0,'RIFF');data.setUint32(4,36+frames*2,true);word(8,'WAVE');word(12,'fmt ');data.setUint32(16,16,true);data.setUint16(20,1,true);data.setUint16(22,1,true);data.setUint32(24,16000,true);data.setUint32(28,32000,true);data.setUint16(32,2,true);data.setUint16(34,16,true);word(36,'data');data.setUint32(40,frames*2,true);
 for(let i=0;i<frames;i++){const first=Math.floor(i*rate/16000),end=Math.max(first+1,Math.floor((i+1)*rate/16000));let sum=0;for(let j=first;j<end&&j<count;j++)sum+=all[j];const sample=Math.max(-1,Math.min(1,sum/(end-first)));data.setInt16(44+i*2,sample<0?sample*32768:sample*32767,true)}
 return buffer;
}
async function release(recording){clearInterval(voiceTimer);voiceTimer=null;if(!recording)return;recording.stream?.getTracks().forEach(track=>track.stop());recording.node?.disconnect();recording.source?.disconnect();if(recording.context?.state!=='closed')await recording.context.close().catch(()=>{})}
async function cancelVoice(){voiceGeneration++;voiceAbort?.abort();voiceAbort=null;const active=voice;voice=null;voiceBusy=false;await release(active);$('record-time').textContent='';$('voice-state').textContent='Recording cancelled. Nothing was sent to an agent.';controls()}
async function finishVoice(){
 if(!voice)return;const active=voice,generation=voiceGeneration;voice=null;voiceBusy=true;await release(active);controls();$('record-time').textContent='';$('voice-state').textContent='Transcribing on your Mac…';
 try{voiceAbort=new AbortController();const result=await api('/api/transcribe',wav(active.chunks,active.context.sampleRate),{audio:true,timeout:120000,controller:voiceAbort});if(generation!==voiceGeneration)return;$('draft').value=[$('draft').value.trim(),result.text].filter(Boolean).join('\n').slice(0,3000);saveDraft();$('voice-state').textContent='Review your transcript, then choose Ask Motchi, Send or Reply.'}
 catch(error){if(generation===voiceGeneration)$('voice-state').textContent=error.name==='AbortError'?'Transcription timed out. Nothing was sent to an agent; type or record again.':error.message}
 finally{if(generation===voiceGeneration){voiceBusy=false;voiceAbort=null;controls()}}
}
$('record').onclick=async()=>{
 if(voice){await finishVoice();return}if(voiceBusy||pending||!connected)return;
 if(!navigator.mediaDevices?.getUserMedia||!window.AudioWorkletNode){$('voice-state').textContent='This browser cannot record locally. Use recent Safari or Chrome, or type your message.';return}
 const generation=++voiceGeneration;voiceBusy=true;controls();$('voice-state').textContent='Allow this phone’s microphone to begin recording.';
 const active={chunks:[],samples:0,context:null,stream:null};
 try{active.context=new (window.AudioContext||window.webkitAudioContext)();await active.context.resume();active.stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true},video:false});if(generation!==voiceGeneration){await release(active);return}
  await active.context.audioWorklet.addModule('voice.js');if(generation!==voiceGeneration){await release(active);return}
  active.source=active.context.createMediaStreamSource(active.stream);active.node=new AudioWorkletNode(active.context,'motchi-recorder');
  active.node.port.onmessage=event=>{if(voice!==active)return;active.chunks.push(event.data);active.samples+=event.data.length;if(active.samples>=active.context.sampleRate*60)finishVoice()};
  active.source.connect(active.node);active.node.connect(active.context.destination);voice=active;voiceBusy=false;const started=Date.now();
  voiceTimer=setInterval(()=>{const elapsed=Math.floor((Date.now()-started)/1000);$('record-time').textContent=elapsed+'s / 60s';if(elapsed>=60)finishVoice()},250);
  $('voice-state').textContent='Listening on your phone. Tap Finish when you are ready.';controls();
 }catch(error){await release(active);if(generation===voiceGeneration){voiceBusy=false;$('voice-state').textContent='Could not record: '+error.message+'. Typing still works.';controls()}}
};
$('cancel-record').onclick=cancelVoice;
document.addEventListener('visibilitychange',()=>{if(document.hidden){if(voice||voiceBusy)cancelVoice()}else refresh()});window.addEventListener('pagehide',()=>{if(voice||voiceBusy)cancelVoice()});
window.addEventListener('storage',event=>{if(event.key===key){pending=read(localStorage,key,null);controls();refresh()}});
if('serviceWorker' in navigator)navigator.serviceWorker.register('sw.js',{scope:'/phone/'}).catch(()=>{});
controls();refresh();setInterval(refresh,5000);
