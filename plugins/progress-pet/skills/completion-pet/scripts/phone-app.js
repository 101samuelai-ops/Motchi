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
let submittedText=null,submittedSelection=null,submittedAttachments=[];
const draftAttachmentsMap=Object.create(null);
const MAX_PHONE_ATTACHMENTS=4,MAX_PHONE_FILE_BYTES=1_500_000,MAX_PHONE_TOTAL_BYTES=1_500_000;
const PHONE_IMG_EXTS=new Set(['.png','.jpg','.jpeg','.webp','.gif']);
const PHONE_DOC_EXTS=new Set(['.txt','.md','.markdown','.csv','.tsv','.json','.jsonl','.yaml','.yml','.toml','.ini','.cfg','.conf','.xml','.html','.htm','.css','.js','.mjs','.cjs','.ts','.tsx','.jsx','.py','.rs','.swift','.java','.kt','.go','.c','.h','.cpp','.hpp','.sh','.zsh','.sql','.log','.svg','.docx','.xlsx','.pptx','.odt','.rtf','.doc','.pdf']);
const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n};
function phoneExt(name){const i=String(name||'').lastIndexOf('.');return i>=0?name.slice(i).toLowerCase():'';}
function phoneBytes(n){return n<1024?n+' B':n<1048576?Math.max(1,Math.round(n/1024))+' KB':(n/1048576).toFixed(1)+' MB';}
function toBase64(buf){const b=new Uint8Array(buf),parts=[];for(let i=0;i<b.length;i+=0x8000)parts.push(String.fromCharCode(...b.subarray(i,i+0x8000)));return btoa(parts.join(''));}
function getAttachments(key=selection){return draftAttachmentsMap[key]||(draftAttachmentsMap[key]=[]);}
function hasDraftContent(key=selection){return !!(draftMap[key]?.trim()||(draftAttachmentsMap[key]&&draftAttachmentsMap[key].length));}
function revokePreview(item){if(item?.previewUrl){try{URL.revokeObjectURL(item.previewUrl);}catch{}}}
function renderAttachments(){
 const tray=$('attach-tray'),list=getAttachments();
 tray.replaceChildren();tray.hidden=!list.length;
 for(const item of list){
  const chip=node('div',undefined,'attach-chip');
  if(item.previewUrl){const img=document.createElement('img');img.className='attach-thumb';img.src=item.previewUrl;img.alt=item.name;chip.append(img);}
  const meta=node('div',undefined,'attach-meta');
  meta.append(node('span',item.name,'attach-name'),node('span',phoneBytes(item.size),'attach-size'));
  const rm=node('button','×','attach-remove');rm.type='button';rm.setAttribute('aria-label','Remove '+item.name);
  rm.onclick=()=>{
   draftAttachmentsMap[selection]=getAttachments().filter(x=>{if(x.id===item.id){revokePreview(x);return false;}return true;});
   $('action-error').textContent='';
   renderAttachments();renderNavigation([...(state.chats||[]),...(state.starts||[]).map(row=>({...row,agent:row.client,newChat:true}))],(state.chats||[]).concat(state.starts||[]).find(r=>r.id===selection));
  };
  chip.append(meta,rm);tray.append(chip);
 }
}
async function maybeShrinkImage(file){
 if(file.size<=1_150_000)return {blob:file,mime:file.type||'image/png'};
 let bitmap=null,url=null;
 try{
  if(typeof createImageBitmap==='function'){try{bitmap=await createImageBitmap(file);}catch{bitmap=null;}}
  const src=bitmap||await new Promise((resolve,reject)=>{url=URL.createObjectURL(file);const i=new Image();i.onload=()=>resolve(i);i.onerror=()=>reject(Error('Unreadable image'));i.src=url;});
  const w=src.width||src.naturalWidth||0,h=src.height||src.naturalHeight||0;
  if(!w||!h)return {blob:file,mime:file.type||'image/jpeg'};
  const scale=Math.min(1,1600/Math.max(w,h));
  const canvas=document.createElement('canvas');
  canvas.width=Math.max(1,Math.round(w*scale));canvas.height=Math.max(1,Math.round(h*scale));
  const ctx=canvas.getContext('2d');if(!ctx)return {blob:file,mime:file.type||'image/jpeg'};
  ctx.drawImage(src,0,0,canvas.width,canvas.height);
  const outBlob=await new Promise(resolve=>canvas.toBlob(resolve,'image/jpeg',0.84));
  if(outBlob&&outBlob.size>0&&outBlob.size<file.size)return {blob:outBlob,mime:'image/jpeg'};
  return {blob:file,mime:file.type||'image/jpeg'};
 }catch{return {blob:file,mime:file.type||'image/jpeg'};}
 finally{if(bitmap&&typeof bitmap.close==='function')bitmap.close();if(url)URL.revokeObjectURL(url);}
}
async function addPhoneFiles(files,targetKey=selection){
 const list=Array.from(files||[]);if(!list.length)return;
 const current=getAttachments(targetKey),errors=[];
 let count=current.length,total=current.reduce((s,x)=>s+x.size,0);
 for(const file of list){
  if(count>=MAX_PHONE_ATTACHMENTS){errors.push('Attach up to 4 items per message.');break;}
  const ext=phoneExt(file.name);
  const isImg=PHONE_IMG_EXTS.has(ext)||['image/png','image/jpeg','image/webp','image/gif'].includes(file.type);
  const isDoc=PHONE_DOC_EXTS.has(ext)||file.type==='application/pdf'||file.type==='image/svg+xml'||file.type.startsWith('text/');
  if(!isImg&&!isDoc){errors.push('Unsupported format: '+file.name);continue;}
  if(file.size<=0){errors.push(file.name+' is empty.');continue;}
  let finalBlob=file,finalMime=file.type||(isImg?'image/'+(ext.slice(1)==='jpg'?'jpeg':ext.slice(1)):ext==='.pdf'?'application/pdf':'text/plain');
  if(isImg&&file.size>1_150_000){
   const shrunk=await maybeShrinkImage(file);
   finalBlob=shrunk.blob;finalMime=shrunk.mime;
  }
  if(finalBlob.size>MAX_PHONE_FILE_BYTES){errors.push(file.name+' exceeds the 1.5 MB encrypted limit.');continue;}
  if(total+finalBlob.size>MAX_PHONE_TOTAL_BYTES){errors.push('Total attachments exceed the 1.5 MB encrypted limit.');break;}
  const b64=toBase64(await finalBlob.arrayBuffer());
  const previewUrl=isImg?URL.createObjectURL(finalBlob):'';
  current.push({id:crypto.randomUUID(),name:file.name,mime:finalMime,kind:isImg?'image':'document',size:finalBlob.size,data:b64,previewUrl});
  count++;total+=finalBlob.size;
 }
 $('action-error').textContent=errors.join(' ');
 renderAttachments();
 renderNavigation([...(state.chats||[]),...(state.starts||[]).map(row=>({...row,agent:row.client,newChat:true}))],(state.chats||[]).concat(state.starts||[]).find(r=>r.id===selection));
}
function closeAttachMenu(){$('attach-menu').hidden=true;$('attach-btn').setAttribute('aria-expanded','false');}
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
 $('sidebar-conn').textContent=kind==='connected'?'Desktop Paired · Encrypted':kind==='pairing'?'Sign-in required':kind==='uncertain'?'Receipt check needed':'Disconnected';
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
 renderAttachments();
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
let qrStream=null,qrFrame=0,qrScanCanvas=null;
function normalizeServerOrigin(raw){
 const text=String(raw||'').trim();
 if(!text)throw Error('Enter a valid HTTPS relay server URL.');
 const u=new URL(text);
 const local=u.hostname==='127.0.0.1'||u.hostname==='localhost';
 if(u.protocol!=='https:'&&!(local&&u.protocol==='http:'))throw Error('Relay server must use HTTPS.');
 if(u.username||u.password)throw Error('Server URL cannot contain credentials.');
 return u.origin;
}
function extractRelayOrigin(raw){
 const text=String(raw||'').trim();
 if(!text)throw Error('Empty QR code.');
 if(text.startsWith('motchi://pair#')){
  const inv=MotchiPhoneCrypto.parse(text);
  if(inv.relay)return normalizeServerOrigin(inv.relay);
  throw Error('This QR has no relay server URL. Use a relay QR or Change server.');
 }
 if(text.startsWith('motchi://connect')){
  const u=new URL(text);
  const relay=u.searchParams.get('relay')||'';
  return normalizeServerOrigin(relay);
 }
 return normalizeServerOrigin(text);
}
function stopLiveQrScanner(){
 if(qrFrame){cancelAnimationFrame(qrFrame);qrFrame=0;}
 if(qrStream){qrStream.getTracks().forEach(t=>t.stop());qrStream=null;}
 const video=$('qr-video');if(video){video.pause();video.srcObject=null;}
 const box=$('qr-scanner');if(box)box.hidden=true;
}
function handleScannedQr(raw){
 stopLiveQrScanner();
 $('pair-error').textContent='';
 const origin=extractRelayOrigin(raw);
 if(origin!==location.origin){
  $('qr-status').textContent='Switching to relay server '+origin+'…';
  location.assign(origin+'/phone/?connect=1');
  return;
 }
 $('qr-status').textContent='Relay server confirmed ('+location.host+'). Enter the 6-digit PIN from your desktop to sign in.';
 const pin=$('pin');if(pin){pin.focus();}
}
async function startLiveQrScanner(){
 if(pending||posting)return;
 if(qrStream){stopLiveQrScanner();return;}
 $('pair-error').textContent='';
 if(typeof window.jsQR!=='function'){
  $('pair-error').textContent='QR decoder unavailable. Enter the 6-digit PIN directly.';
  return;
 }
 if(!navigator.mediaDevices?.getUserMedia){
  $('qr-status').textContent='Live camera is unavailable in this browser. Tap QR photo or enter the 6-digit PIN.';
  return;
 }
 $('qr-status').textContent='Opening camera scanner…';
 try{
  const stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false});
  qrStream=stream;
  const video=$('qr-video'),box=$('qr-scanner');
  video.srcObject=stream;
  box.hidden=false;
  await video.play();
  $('qr-status').textContent='Point the camera at the Motchi desktop QR code.';
  if(!qrScanCanvas)qrScanCanvas=document.createElement('canvas');
  const ctx=qrScanCanvas.getContext('2d',{willReadFrequently:true});
  const tick=()=>{
   if(!qrStream)return;
   if(video.readyState>=2&&video.videoWidth>0&&video.videoHeight>0&&ctx){
    const scale=Math.min(1,720/Math.max(video.videoWidth,video.videoHeight));
    const w=Math.max(1,Math.round(video.videoWidth*scale)),h=Math.max(1,Math.round(video.videoHeight*scale));
    if(qrScanCanvas.width!==w||qrScanCanvas.height!==h){qrScanCanvas.width=w;qrScanCanvas.height=h;}
    ctx.drawImage(video,0,0,w,h);
    const imgData=ctx.getImageData(0,0,w,h);
    const hit=window.jsQR(imgData.data,w,h,{inversionAttempts:'attemptBoth'});
    if(hit?.data){
     try{handleScannedQr(hit.data);return;}
     catch(err){$('pair-error').textContent=err?.message||'Unrecognized QR code.';return;}
    }
   }
   qrFrame=requestAnimationFrame(tick);
  };
  qrFrame=requestAnimationFrame(tick);
 }catch(error){
  stopLiveQrScanner();
  $('qr-status').textContent='Camera access denied or unavailable. Tap QR photo or enter the 6-digit PIN.';
  $('pair-error').textContent=error?.message||'Could not open camera.';
 }
}
async function redeemPinAndPair(rawPin,deviceName){
 const pin=String(rawPin||'').trim().replace(/[\s-]+/g,'');
 if(!/^(?:\d{6}|\d{9})$/.test(pin))throw Error('Enter the 6-digit PIN shown on your desktop.');
 const res=await fetch('/v1/pair-code',{method:'POST',headers:{'Content-Type':'application/json','Cache-Control':'no-store'},body:JSON.stringify({code:pin})});
 const data=await res.json().catch(()=>({}));
 if(!res.ok||!data.link)throw Error(data.error||'Invalid or expired PIN. Generate a fresh PIN on your desktop.');
 await MotchiSecure.pair(data.link,deviceName||'My device');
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
 if($('attach-btn')){$('attach-btn').disabled=blocked;if(blocked)closeAttachMenu();}
 document.querySelectorAll('.reply').forEach(button=>button.disabled=blocked||button.dataset.available!=='true');
 const pairSubmit=$('pair-submit');if(pairSubmit)pairSubmit.disabled=!!pending||posting;
 const scanBtn=$('scan-qr');if(scanBtn)scanBtn.disabled=!!pending||posting;
 const photoBtn=$('pick-qr-photo');if(photoBtn)photoBtn.disabled=!!pending||posting;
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
  const targetKey=submittedSelection!==null?submittedSelection:selection;
  if(submittedText!==null&&draftMap[targetKey]===submittedText){
   draftMap[targetKey]='';
   if(targetKey===selection)$('draft').value='';
   saveDraft();
  }
  if(submittedAttachments.length){
   const remaining=(draftAttachmentsMap[targetKey]||[]).filter(item=>{
    if(submittedAttachments.some(s=>s.id===item.id)){revokePreview(item);return false;}
    return true;
   });
   draftAttachmentsMap[targetKey]=remaining;
   if(targetKey===selection)renderAttachments();
  }
  submittedText=null;submittedSelection=null;submittedAttachments=[];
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
  if(hasDraftContent(id))b.append(node('span',undefined,'draft-dot'));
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
  if(hasDraftContent(id))chip.append(node('span',undefined,'draft-dot'));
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
$('scan-qr').onclick=()=>{void startLiveQrScanner();};
$('stop-qr').onclick=()=>stopLiveQrScanner();
$('pick-qr-photo').onclick=()=>{if(!pending&&!posting){stopLiveQrScanner();$('qr-file').click();}};
$('qr-file').addEventListener('change',async()=>{
 const input=$('qr-file'),file=input.files?.[0];
 input.value='';
 if(!file||pending||posting)return;
 $('pair-error').textContent='';
 $('qr-status').textContent='Decoding QR photo locally…';
 try{
  const raw=await decodeQrImage(file);
  if(!raw)throw Error('No QR code was detected in that photo. Try Scan QR code or enter the 6-digit PIN.');
  handleScannedQr(raw);
 }catch(error){
  $('pair-error').textContent=error?.message||'Could not read a valid Motchi QR from that image.';
  $('qr-status').textContent='Scan the desktop QR with the built-in camera scanner to confirm the relay server.';
 }
});
$('switch-server').onclick=()=>{
 $('pair-error').textContent='';
 try{
  const origin=normalizeServerOrigin($('server-url').value);
  location.assign(origin+'/phone/?connect=1');
 }catch(error){$('pair-error').textContent=error?.message||'Enter a valid HTTPS relay server URL.';}
};
$('pair-form').onsubmit=async event=>{event.preventDefault();if(pending||posting)return;stopLiveQrScanner();posting=true;controls();$('pair-error').textContent='Verifying PIN and signing in…';
 try{await redeemPinAndPair($('pin').value,$('device-name').value||'My device');$('pin').value='';$('pair-error').textContent='';await refresh()}catch(error){$('pair-error').textContent=error.message}finally{posting=false;controls()}
};
$('destination').onchange=()=>selectDestination($('destination').value,false);
$('draft').oninput=()=>{saveDraft();renderNavigation([...(state.chats||[]),...(state.starts||[]).map(row=>({...row,agent:row.client,newChat:true}))],(state.chats||[]).concat(state.starts||[]).find(r=>r.id===selection))};
$('refresh').onclick=refresh;
$('attach-btn').onclick=()=>{const open=!$('attach-menu').hidden;$('attach-menu').hidden=open;$('attach-btn').setAttribute('aria-expanded',String(!open));};
$('pick-photos').onclick=()=>{closeAttachMenu();$('attach-photos').click();};
$('pick-files').onclick=()=>{closeAttachMenu();$('attach-files').click();};
$('attach-photos').addEventListener('change',e=>{if(e.target.files?.length)void addPhoneFiles(e.target.files,selection);e.target.value='';});
$('attach-files').addEventListener('change',e=>{if(e.target.files?.length)void addPhoneFiles(e.target.files,selection);e.target.value='';});
document.addEventListener('click',e=>{if(!$('attach-menu').hidden&&!e.target.closest('.attach-control'))closeAttachMenu();});
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeAttachMenu();});
{
 let dropDepth=0;
 const prevent=e=>{e.preventDefault();};
 window.addEventListener('dragover',prevent);window.addEventListener('drop',prevent);
 const pane=$('main-pane');
 pane.addEventListener('dragenter',e=>{if(!connected||$('workspace').hidden||voice||voiceBusy||!e.dataTransfer?.types?.includes('Files'))return;e.preventDefault();dropDepth++;$('drop-overlay').hidden=false;});
 pane.addEventListener('dragover',e=>{if(!connected||$('workspace').hidden)return;e.preventDefault();if(e.dataTransfer)e.dataTransfer.dropEffect='copy';});
 pane.addEventListener('dragleave',e=>{e.preventDefault();dropDepth=Math.max(0,dropDepth-1);if(!dropDepth)$('drop-overlay').hidden=true;});
 pane.addEventListener('drop',e=>{e.preventDefault();e.stopPropagation();dropDepth=0;$('drop-overlay').hidden=true;if(!connected||$('workspace').hidden||voice||voiceBusy)return;if(e.dataTransfer?.files?.length)void addPhoneFiles(e.dataTransfer.files,selection);});
}
function prepare(kind,questionId){
 $('action-error').textContent='';closeAttachMenu();pending=read(localStorage,key,pending);if(pending||posting||voice||voiceBusy||!connected){controls();return}
 const text=$('draft').value.trim(),atts=[...getAttachments()];
 if(!text&&!atts.length){$('action-error').textContent='Speak, type a message, or attach a photo or file first.';return}
 if(kind==='send'&&!selection){$('action-error').textContent='Choose an agent chat first.';return}
 if(kind==='send'&&selection.startsWith('new:'))kind='start';
 if(kind!=='discuss'&&atts.some(a=>a.kind==='image')){$('action-error').textContent='Image attachments require Ask Motchi. Text and document files can be sent to agents.';return}
 const apiAttachments=atts.map(a=>({id:a.id,name:a.name,mime:a.mime,data:a.data}));
 confirmation={kind,selection:selection||null,questionId,text,...(apiAttachments.length?{attachments:apiAttachments,_draftItems:atts}:{})};
 $('confirm-title').textContent=kind==='start'?'Start a new task chat?':kind==='answer'?'Submit this answer?':kind==='discuss'?'Ask Motchi?':'Send to this agent?';
 $('confirm-destination').textContent=$('destination').selectedOptions[0].textContent;
 const attLine=atts.length?('Attachments ('+atts.length+'): '+atts.map(a=>a.name).join(', ')):'';
 $('confirm-text').textContent=[text,attLine].filter(Boolean).join('\n\n');
 $('confirm').showModal();
}
$('ask').onclick=()=>prepare('discuss');$('send').onclick=()=>prepare('send');$('keep-editing').onclick=()=>{$('confirm').close();confirmation=null};
$('confirm-send').onclick=async()=>{
 if(!confirmation||posting||read(localStorage,key,null))return;
 const draftItems=confirmation._draftItems||[];
 const body={...confirmation,operation:crypto.randomUUID()};delete body._draftItems;
 const label=$('confirm-destination').textContent;confirmation=null;$('confirm').close();
 try{savePending({operation:body.operation,kind:body.kind,selection:body.selection,device:state.device,label,state:'working'})}catch{$('action-error').textContent='Browser storage is unavailable. Nothing was sent; enable site storage first.';return}
 posting=true;submittedText=$('draft').value;submittedSelection=selection;submittedAttachments=draftItems;controls();$('receipt-card').hidden=false;$('receipt').textContent='Sending to '+label+'…';$('review-receipt').hidden=true;
 try{showReceipt(await api('/api/control',body,{timeout:draftItems.length?60000:20000}))}catch(error){$('receipt').textContent='Delivery not confirmed. Your draft is preserved. Checking the receipt; this message will not be resent automatically.';setConnectionState('uncertain','Delivery unconfirmed · checking receipt')}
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
document.addEventListener('visibilitychange',()=>{if(document.hidden){stopLiveQrScanner();if(voice||voiceBusy)cancelVoice()}else refresh()});window.addEventListener('pagehide',()=>{stopLiveQrScanner();if(voice||voiceBusy)cancelVoice();for(const list of Object.values(draftAttachmentsMap))for(const item of list)revokePreview(item);});
window.addEventListener('storage',event=>{if(event.key===key){pending=read(localStorage,key,null);controls();refresh()}});
if('serviceWorker' in navigator)navigator.serviceWorker.register('sw.js',{scope:'/phone/'}).catch(()=>{});
if(new URLSearchParams(location.search).get('connect')==='1'){$('qr-status').textContent='Relay server ready ('+location.host+'). Enter the 6-digit PIN from your desktop to sign in.';}
if($('server-url'))$('server-url').value=location.origin;
updateInstallHandoff();controls();refresh();setInterval(refresh,5000);
