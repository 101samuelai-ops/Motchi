'use strict';
const $=id=>document.getElementById(id);
const key='motchi-phone-pending-v1',draftKey='motchi-phone-draft-v1',receiptsKey='motchi-phone-receipts-v1';
const read=(store,storageKey,fallback)=>{try{return JSON.parse(store.getItem(storageKey))??fallback}catch{return fallback}};
let state={},connected=false,refreshing=false,posting=false,pending=read(localStorage,key,null),confirmation=null;
let voice=null,voiceBusy=false,voiceGeneration=0,voiceAbort=null,voiceTimer=null;
const saved=read(sessionStorage,draftKey,{});
const draftMap=(saved&&typeof saved.drafts==='object'&&saved.drafts&&!Array.isArray(saved.drafts))?{...saved.drafts}:{};
let selection=typeof saved.selection==='string'?saved.selection:'';
if(typeof saved.text==='string'&&saved.text&&!draftMap[selection])draftMap[selection]=saved.text;
$('draft').value=draftMap[selection]||'';
let submittedText=null;
const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n};
const saveDraft=()=>{
 draftMap[selection]=$('draft').value;
 try{sessionStorage.setItem(draftKey,JSON.stringify({selection,text:$('draft').value,drafts:draftMap}))}catch{}
};
function savePending(value){if(value)localStorage.setItem(key,JSON.stringify(value));else localStorage.removeItem(key);pending=value}
function setDrawer(open){
 if(open){document.body.dataset.drawer='open';$('drawer-scrim').hidden=false;$('drawer-toggle').setAttribute('aria-expanded','true');}
 else{delete document.body.dataset.drawer;$('drawer-scrim').hidden=true;$('drawer-toggle').setAttribute('aria-expanded','false');}
}
function setConnectionState(kind,text){
 const bar=$('conn-bar'),dot=$('sidebar-dot');
 bar.className='conn-bar'+(kind?' is-'+kind:'');
 $('connection').textContent=text;
 dot.className='status-dot '+(kind==='connected'?'is-ok':kind==='uncertain'?'is-err':(kind==='disconnected'||kind==='pairing')?'is-warn':'');
 $('sidebar-conn').textContent=kind==='connected'?'Mac Paired · Encrypted':kind==='pairing'?'Pairing required':kind==='uncertain'?'Receipt check needed':'Disconnected';
}
function selectDestination(nextSelection,closeDrawer=false){
 if(voice||voiceBusy)return;
 saveDraft();
 if(nextSelection!==selection){
  selection=nextSelection;
  $('discussion').hidden=true;
  $('draft').value=draftMap[selection]||'';
  saveDraft();
 }
 if(closeDrawer)setDrawer(false);
 render();
}
function updateInstallHandoff(){
 const box=$('install-handoff');
 const ua=navigator.userAgent||'';
 const isAppleMobile=/iPad|iPhone|iPod/.test(ua)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
 const standalone=window.navigator.standalone===true||window.matchMedia?.('(display-mode: standalone)')?.matches;
 if(isAppleMobile&&!standalone){
  box.hidden=false;
  box.textContent='Safari tab and Home Screen app storage stay separate on iPhone/iPad. Tap Share → Add to Home Screen first, then open the installed Motchi app and tap Scan pairing QR inside it (or paste the link).';
 }else{
  box.hidden=true;
  box.textContent='';
 }
}
async function decodeQrImage(file){
 if(typeof window.jsQR!=='function')throw Error('Local QR scanner is unavailable. Paste the pairing link below.');
 if(!file||file.size>20_000_000)throw Error('Choose a smaller QR photo or paste the pairing link below.');
 let bitmap=null,objectUrl=null,img=null;
 try{
  if(typeof createImageBitmap==='function'){
   try{bitmap=await createImageBitmap(file);}catch{bitmap=null;}
  }
  const source=bitmap||await new Promise((resolve,reject)=>{
   objectUrl=URL.createObjectURL(file);
   const image=new Image();
   image.onload=()=>{img=image;resolve(image)};
   image.onerror=()=>reject(Error('Could not read that image. Try another photo or paste the pairing link below.'));
   image.src=objectUrl;
  });
  const naturalW=source.width||source.naturalWidth||0,naturalH=source.height||source.naturalHeight||0;
  if(!naturalW||!naturalH)throw Error('Could not read image dimensions.');
  const canvas=document.createElement('canvas');
  const ctx=canvas.getContext('2d',{willReadFrequently:true});
  if(!ctx)throw Error('Canvas decoding is unavailable in this browser.');
  const scales=[];
  if(Math.max(naturalW,naturalH)<=1200)scales.push(1);
  for(const maxDim of [1200,600]){
   const s=Math.min(1,maxDim/Math.max(naturalW,naturalH));
   if(!scales.some(prev=>Math.abs(prev-s)<0.05))scales.push(s);
  }
  for(const scale of scales){
   const w=Math.max(1,Math.round(naturalW*scale)),h=Math.max(1,Math.round(naturalH*scale));
   canvas.width=w;canvas.height=h;
   ctx.fillStyle='#ffffff';
   ctx.fillRect(0,0,w,h);
   ctx.drawImage(source,0,0,w,h);
   const imageData=ctx.getImageData(0,0,w,h);
   const decoded=window.jsQR(imageData.data,w,h,{inversionAttempts:'attemptBoth'});
   if(decoded?.data)return decoded.data.trim();
  }
  return null;
 }finally{
  if(bitmap&&typeof bitmap.close==='function')bitmap.close();
  if(objectUrl)URL.revokeObjectURL(objectUrl);
  if(img)img.src='';
 }
}
function updateInvitePreview(){
 const box=$('invite-preview'),raw=$('code').value.trim();
 if(!raw){box.hidden=true;box.className='invite-preview';box.replaceChildren();return;}
 try{
  const inv=MotchiPhoneCrypto.parse(raw);
  const originOk=inv.relay===location.origin;
  box.hidden=false;
  box.className='invite-preview'+(originOk&&inv.scope==='control'?'':' is-warn');
  box.replaceChildren();
  const line1=node('div');line1.append(node('strong','Invitation preview · '+(inv.scope==='control'?'Conversation & control':'Read-only status')));
  const line2=node('div','Host '+inv.hostId.slice(0,8)+'… · Fingerprint sha256:'+inv.certificateSHA256.slice(0,12)+'…');
  const line3=node('div',!originOk?'Warning: invitation relay does not match this browser origin.':inv.scope!=='control'?'Status-only invitations cannot pair this conversation web app.':'Ready to pair securely over encrypted relay.');
  box.append(line1,line2,line3);
 }catch(_){
  box.hidden=true;box.className='invite-preview';box.replaceChildren();
 }
}
async function api(path,body,options={}){
 const controller=options.controller||new AbortController(),timer=setTimeout(()=>controller.abort(),options.timeout||20000);
 try{
  return await MotchiSecure.request(path,body,{audio:options.audio,signal:controller.signal});
 }finally{clearTimeout(timer)}
}
function controls(){
 const busy=voiceBusy||!!voice,blocked=!connected||busy||!!pending||posting;
 $('send').disabled=blocked||!selection;$('ask').disabled=blocked||selection.startsWith('new:');
 $('record').disabled=!connected||!!pending||voiceBusy;$('record').textContent=voice?'Finish recording':'◉ Record';
 $('cancel-record').hidden=!busy;$('draft').readOnly=busy;$('destination').disabled=busy;
 document.querySelectorAll('.reply').forEach(button=>button.disabled=blocked||button.dataset.available!=='true');
 $('pair-form').querySelector('button[class="primary"], button:not(#scan-qr)').disabled=!!pending||posting;
 const scanBtn=$('scan-qr');if(scanBtn)scanBtn.disabled=!!pending||posting;
}
function showReceipt(result){
 if(!pending||result.operation!==pending.operation)return;
 const text=typeof result.result?.text==='string'?result.result.text:JSON.stringify(result.result||{});
 pending={...pending,state:result.state};savePending(pending);
 $('receipt-card').hidden=false;$('receipt').textContent=`${pending.label}\n${result.state==='working'?'Waiting for confirmation…':result.state}\n${text}`;
 $('review-receipt').hidden=result.state==='working';
 if(result.state==='uncertain')setConnectionState('uncertain','Delivery unconfirmed · check receipt before resending');
 if(result.state==='done'){
  if(pending.kind==='discuss'){$('discussion').hidden=false;$('discussion').textContent='Motchi · '+text}
  if(submittedText!==null&&$('draft').value===submittedText){$('draft').value='';saveDraft()}
 }
 controls();
}
function renderReceipts(){
 $('receipts').replaceChildren();const receipts=read(localStorage,receiptsKey,[]);
 for(const receipt of [...receipts].reverse())$('receipts').append(node('p',`${receipt.label} · ${receipt.state} · ${receipt.operation}`));
 if(!receipts.length)$('receipts').append(node('p','Reviewed delivery receipts appear here. Unconfirmed messages are never replayed.'));
}
function renderNavigation(targets,chat){
 // Left sidebar / mobile drawer
 const navGeneral=$('nav-general'),navChats=$('nav-chats'),navStarts=$('nav-starts'),navProjects=$('nav-projects');
 navGeneral.replaceChildren();navChats.replaceChildren();navStarts.replaceChildren();navProjects.replaceChildren();

 const makeNavItem=(id,title,sub,extra={})=>{
  const b=node('button',undefined,'nav-item');b.type='button';
  b.setAttribute('aria-current',String(selection===id));
  const txt=node('span',undefined,'nav-item-text');
  txt.append(node('span',title,'nav-item-title'));
  if(sub)txt.append(node('span',sub,'nav-item-sub'));
  b.append(txt);
  if(extra.questions>0)b.append(node('span',String(extra.questions),'q-badge'));
  if(draftMap[id]&&draftMap[id].trim())b.append(node('span',undefined,'draft-dot'));
  b.onclick=()=>selectDestination(id,true);
  return b;
 };

 navGeneral.append(makeNavItem('','General Chat · Motchi','Cross-project questions & guidance'));
 const activeChats=state.chats||[];
 if(!activeChats.length)navChats.append(node('p','No active agent chats','nav-empty'));
 for(const row of activeChats){
  navChats.append(makeNavItem(row.id,row.title,[row.agent,row.status].filter(Boolean).join(' · '),{questions:(row.questions||[]).length}));
 }
 const startRows=(state.starts||[]).map(row=>({...row,agent:row.client,newChat:true}));
 if(!startRows.length)navStarts.append(node('p','No offered project folders','nav-empty'));
 for(const row of startRows){
  navStarts.append(makeNavItem(row.id,row.title,'New '+row.agent+' chat'));
 }
 const projectRows=state.projects||[];
 if(!projectRows.length)navProjects.append(node('p','No checklists loaded','nav-empty'));
 for(const project of projectRows){
  const p=project.progress||{};
  const b=node('button',undefined,'nav-item');b.type='button';
  const txt=node('span',undefined,'nav-item-text');
  txt.append(node('span',project.name,'nav-item-title'));
  txt.append(node('span',p.known?`${p.completed}/${p.total} complete`:'Progress unknown','nav-item-sub'));
  b.append(txt);
  b.onclick=()=>{
   setDrawer(false);
   const panel=$('projects-panel');panel.open=true;panel.scrollIntoView({behavior:'smooth',block:'nearest'});
  };
  navProjects.append(b);
 }

 // Top destination island
 const island=$('agent-island');island.replaceChildren();
 const addChip=(id,label,kind,qCount)=>{
  const chip=node('button',undefined,'island-chip'+(kind?' is-'+kind:''));chip.type='button';
  chip.setAttribute('aria-pressed',String(selection===id));
  chip.append(node('span',undefined,'island-dot'),node('span',label));
  if(qCount>0)chip.append(node('span',String(qCount),'q-badge'));
  if(draftMap[id]&&draftMap[id].trim())chip.append(node('span',undefined,'draft-dot'));
  chip.onclick=()=>selectDestination(id,false);
  island.append(chip);
 };
 addChip('','Motchi · General','',0);
 for(const row of targets){
  addChip(row.id,(row.newChat?'New ':'')+(row.agent||'Agent')+' · '+row.title,row.newChat?'new':'agent',(row.questions||[]).length);
 }
 if(selection&&!chat){
  addChip(selection,'Previous destination unavailable','agent',0);
 }
}
function render(){
 renderReceipts();
 const targets=[...(state.chats||[]),...(state.starts||[]).map(row=>({...row,agent:row.client,newChat:true}))];
 $('destination').replaceChildren(new Option('All chats · ask Motchi',''));
 for(const row of targets)$('destination').add(new Option(`${row.newChat?'New ':''}${row.agent} · ${row.title}`,row.id));
 const chat=targets.find(row=>row.id===selection);
 if(selection&&!chat)$('destination').add(new Option('Previous destination unavailable',selection));
 $('destination').value=selection;
 $('active-title').textContent=chat?`${chat.agent} · ${chat.title}`:(selection?'Previous destination unavailable':'Motchi · General');
 $('scope-pill').hidden=!connected;
 if(connected)$('scope-pill').textContent='Encrypted · Control';
 renderNavigation(targets,chat);
 $('chat-status').textContent=chat?.newChat?'Start a separate task in this offered project.':chat?.status||(selection?'This destination is unavailable. Choose another chat explicitly.':'Discuss progress, checklists and questions across your chats.');
 $('latest').hidden=!chat?.reply?.text;$('latest').textContent=chat?.reply?.text?`${chat.agent} · ${chat.title}\n${chat.reply.text}`:'';
 $('questions').replaceChildren();
 for(const question of chat?.questions||[]){
  const card=node('div',undefined,'question');card.append(node('small',`${chat.agent} asks · ${chat.title}`),node('p',question.question));
  for(const choice of question.options||[]){const label=typeof choice==='string'?choice:choice.label||choice.title||'';if(!label)continue;const button=node('button',label);button.type='button';button.onclick=()=>{if(voice||voiceBusy)return;$('draft').value=label;saveDraft()};card.append(button)}
  const button=node('button','Reply to this question','reply');button.type='button';button.dataset.available=String(question.canReply===true);button.onclick=()=>prepare('answer',question.id);card.append(button);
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
  setConnectionState(pending?.state==='uncertain'?'uncertain':'connected','Mac connected · updated '+new Date().toLocaleTimeString());render();
  if(pending&&pending.device!==state.device){$('receipt-card').hidden=false;$('receipt').textContent='This saved receipt belongs to an earlier pairing. Check the original chat on the Mac before composing again. It will not be replayed.';$('review-receipt').hidden=false}
  else if(pendingAtStart&&pending?.operation===pendingAtStart){const result=await api('/api/result?operation='+encodeURIComponent(pendingAtStart));showReceipt(result)}
 }catch(error){
  connected=false;
  const msg='Disconnected · '+(error.name==='AbortError'?'The Mac did not respond. Check the remote connection and keep the Mac awake.':error.message);
  setConnectionState(error.status===401?'pairing':'disconnected',msg);
  $('pairing').hidden=false;$('scope-pill').hidden=true;updateInstallHandoff();
  if(error.status===401){
   if(pending){$('workspace').hidden=false;$('receipt-card').hidden=false;$('receipt').textContent='Your previous pairing expired or was revoked. This saved operation will not be resent. Check the chat on the Mac before keeping this receipt and pairing again.';$('review-receipt').hidden=false}
  }
  controls();
 }
 finally{refreshing=false}
}
$('drawer-toggle').onclick=()=>setDrawer(document.body.dataset.drawer!=='open');
$('drawer-close').onclick=()=>setDrawer(false);
$('drawer-scrim').onclick=()=>setDrawer(false);
document.addEventListener('keydown',event=>{if(event.key==='Escape'&&document.body.dataset.drawer==='open')setDrawer(false)});
$('code').addEventListener('input',updateInvitePreview);
$('scan-qr').onclick=()=>{if(!pending&&!posting)$('qr-file').click();};
$('qr-file').addEventListener('change',async()=>{
 const input=$('qr-file'),file=input.files?.[0];
 input.value='';
 if(!file||pending||posting)return;
 $('pair-error').textContent='';
 $('qr-status').textContent='Decoding pairing QR locally…';
 try{
  const raw=await decodeQrImage(file);
  if(!raw)throw Error('No pairing QR was detected in that photo. Hold steady closer to the screen or paste the pairing link below.');
  MotchiPhoneCrypto.parse(raw);
  $('code').value=raw;
  updateInvitePreview();
  $('qr-status').textContent='Pairing QR decoded locally. Review the invitation below, then tap Connect securely.';
 }catch(error){
  updateInvitePreview();
  $('pair-error').textContent=error?.message||'Could not read a valid Motchi pairing QR from that image. Paste the pairing link below.';
  $('qr-status').textContent='Decode a photo of your Mac’s pairing QR locally on this device, or paste the link below. No image is uploaded.';
 }
});
$('pair-form').onsubmit=async event=>{event.preventDefault();if(pending||posting)return;posting=true;controls();$('pair-error').textContent='Connecting…';
 try{await MotchiSecure.pair($('code').value,$('device-name').value||'My device');$('code').value='';updateInvitePreview();$('pair-error').textContent='';await refresh()}catch(error){$('pair-error').textContent=error.message}finally{posting=false;controls()}
};
$('destination').onchange=()=>selectDestination($('destination').value,false);
$('draft').oninput=()=>{saveDraft();renderNavigation([...(state.chats||[]),...(state.starts||[]).map(row=>({...row,agent:row.client,newChat:true}))],(state.chats||[]).concat(state.starts||[]).find(r=>r.id===selection))};
$('refresh').onclick=refresh;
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
 try{showReceipt(await api('/api/control',body))}catch(error){$('receipt').textContent='Delivery not confirmed. Your draft is preserved. Checking the receipt; this message will not be resent automatically.';setConnectionState('uncertain','Delivery unconfirmed · checking receipt')}
 finally{posting=false;controls();await refresh()}
};
$('review-receipt').onclick=()=>{
 if(connected&&pending?.state==='working'&&pending.device===state.device)return;
 if(!window.confirm('Keep this receipt and compose a new message? Check the chat before repeating any unconfirmed message.'))return;
 try{const receipts=read(localStorage,receiptsKey,[]);localStorage.setItem(receiptsKey,JSON.stringify([...receipts,pending].slice(-20)));savePending(null);submittedText=null;$('review-receipt').hidden=true;$('receipt-card').hidden=true;renderReceipts();controls();refresh()}catch{$('action-error').textContent='Could not save the receipt. Please keep this page open.'}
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
 const generation=++voiceGeneration;voiceBusy=true;controls();$('voice-state').textContent='Allow this device’s microphone to begin recording.';
 const active={chunks:[],samples:0,context:null,stream:null};
 try{active.context=new (window.AudioContext||window.webkitAudioContext)();await active.context.resume();active.stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true},video:false});if(generation!==voiceGeneration){await release(active);return}
  await active.context.audioWorklet.addModule('voice.js');if(generation!==voiceGeneration){await release(active);return}
  active.source=active.context.createMediaStreamSource(active.stream);active.node=new AudioWorkletNode(active.context,'motchi-recorder');
  active.node.port.onmessage=event=>{if(voice!==active)return;active.chunks.push(event.data);active.samples+=event.data.length;if(active.samples>=active.context.sampleRate*60)finishVoice()};
  active.source.connect(active.node);active.node.connect(active.context.destination);voice=active;voiceBusy=false;const started=Date.now();
  voiceTimer=setInterval(()=>{const elapsed=Math.floor((Date.now()-started)/1000);$('record-time').textContent=elapsed+'s / 60s';if(elapsed>=60)finishVoice()},250);
  $('voice-state').textContent='Listening on your device. Tap Finish when you are ready.';controls();
 }catch(error){await release(active);if(generation===voiceGeneration){voiceBusy=false;$('voice-state').textContent='Could not record: '+error.message+'. Typing still works.';controls()}}
};
$('cancel-record').onclick=cancelVoice;
document.addEventListener('visibilitychange',()=>{if(document.hidden){if(voice||voiceBusy)cancelVoice()}else refresh()});window.addEventListener('pagehide',()=>{if(voice||voiceBusy)cancelVoice()});
window.addEventListener('storage',event=>{if(event.key===key){pending=read(localStorage,key,null);controls();refresh()}});
if('serviceWorker' in navigator)navigator.serviceWorker.register('sw.js',{scope:'/phone/'}).catch(()=>{});
updateInstallHandoff();updateInvitePreview();controls();refresh();setInterval(refresh,5000);
