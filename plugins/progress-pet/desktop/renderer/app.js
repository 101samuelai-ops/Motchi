'use strict';
const $=selector=>document.querySelector(selector);
let settings={},snapshot={projects:[],drafts:[],questions:[]},selected=null,processing,stream,audio,source,worklet;
let requestFingerprint='',draftEdits=new Map(),replyEdits=new Map();
let sequence=0,inflight=0,voiceGeneration=0,spokenToken=0,closingTimer;
const companion=$('#companion'),messages=$('#messages');
const node=(tag,text,className)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(className)n.className=className;return n;};
async function call(action,args){try{return await window.motchi.invoke(action,args);}catch(error){notice(error.message);throw error;}}
function notice(text){$('#status').textContent=text;$('#settings-status').textContent=text;}
function bubble(text,role='assistant'){
  const n=node('div',text,'message '+role);messages.append(n);messages.scrollTop=messages.scrollHeight;return n;
}
function waiting(text){if(!processing){processing=bubble(text);processing.classList.add('processing');}else processing.textContent=text;}
function settled(){processing?.remove();processing=null;companion.classList.remove('thinking');}
function applySettings(value){
  settings=value;document.documentElement.style.fontSize=settings.text_size+'px';
  document.body.classList.toggle('light',settings.theme==='light');document.body.classList.toggle('dark',settings.theme==='dark');
  companion.classList.toggle('reduce-motion',settings.reduce_motion);
  $('#mic').textContent=settings.microphone?'Pause microphone':'Enable microphone';if(!settings.microphone)$('#dog-state').textContent='Microphone paused';
  $('#connection').textContent=settings.development?'Local development skill · not published':settings.agensiConnected?'Agensi connected':'Connect Agensi in Settings';
  render();
}
function render(){
  const project=$('#project'),old=selected;project.replaceChildren(node('option','All projects'));project.firstChild.value='';
  for(const p of snapshot.projects){const o=node('option',p.name);o.value=p.id;project.append(o);}project.value=old||'';
  const p=snapshot.projects.find(p=>p.id===selected);
  const progress=$('#progress');progress.replaceChildren();
  const ring=node('div',undefined,'ring'),inside=node('span');ring.append(inside);
  const info=node('div');
  if(p){const value=p.progress;ring.classList.toggle('unknown',value.percent===null);ring.style.setProperty('--p',value.percent??0);
    ring.style.setProperty('--color',p.needs_input?'#dfb66c':value.percent===100?'#a9d59b':value.stale?'#dfb66c':'#91bbdb');
    inside.textContent=value.percent===null?'?':value.percent+'%';info.append(node('strong',p.name));
    info.append(node('small',`${value.scope==='request'?'Current request':'Overall project'} · ${value.total===null||!value.total?'Progress unknown':`${value.completed}/${value.total} complete`}`));
    if(value.scope==='request')info.append(node('small',`${value.agent_id} · ${value.active_runs} active request${value.active_runs===1?'':'s'}`));
  }else{const total=snapshot.projects.length;ring.classList.add('unknown');inside.textContent=total?String(total):'?';
    info.append(node('strong',total?'Your project overview':'Your projects, in perspective.'));
    info.append(node('small',total?`${total} registered project${total===1?'':'s'} · choose one for its progress`:'Add a project to see its recorded progress.'));}
  progress.append(ring,info);renderChecklist(p);renderRequests();
}
function renderChecklist(p){
  const list=$('#checklist');list.replaceChildren();$('#undo').hidden=!p?.revision;
  if(!p){list.append(node('p','Choose a project to see its checklist.'));$('#coverage').textContent='';return;}
  let tasks=settings.checklist_order==='recorded'?p.tasks:p.remaining;
  if(!settings.unfinished_only&&settings.checklist_order!=='recorded')tasks=[...p.remaining,...p.tasks.filter(t=>t.status==='completed')];
  if(settings.unfinished_only)tasks=tasks.filter(t=>t.status!=='completed');
  if(!tasks.length)list.append(node('p',p.tasks.length?'No unfinished tasks in the recorded checklist.':'Progress unknown — no checklist has been supplied.'));
  for(const t of tasks){
    const label=node('label'),check=document.createElement('input');check.type='checkbox';check.checked=t.status==='completed';
    check.addEventListener('change',()=>call('manual-task',{project_id:p.id,task_id:t.id,status:check.checked?'completed':'pending',revision:p.revision}).catch(()=>render()));
    const detail=node('span',t.title);detail.append(node('small',`${t.priority||'normal'} · ${t.status}${t.manual?' · protected correction':''}`));
    if(t.evidence?.quote){const evidence=node('details'),summary=node('summary','Source');evidence.append(summary,node('p',t.evidence.quote));detail.append(evidence);}
    label.append(check,detail);list.append(label);
  }
  $('#coverage').textContent=(p.source_coverage||[]).length?'Supplied sources: '+p.source_coverage.map(s=>s.agent+' / '+s.conversation+' / '+s.run+': '+s.status+'; '+JSON.stringify(s.coverage)).join(' · '):'Coverage: imported checklist and explicitly supplied agent messages only. No universal chat access.';
}
function renderRequests(){
  const fingerprint=JSON.stringify([snapshot.questions,snapshot.drafts,selected]);if(requestFingerprint===fingerprint)return;requestFingerprint=fingerprint;
  const area=$('#requests');area.replaceChildren();
  for(const q of snapshot.questions){
    const card=node('section',undefined,'request');card.append(node('p',`${q.name}: ${q.question}`));
    for(const choice of JSON.parse(q.options)){const b=node('button',choice);b.onclick=()=>call('reply',{question_id:q.id,answer:choice}).catch(()=>{});card.append(b);}
    const reply=document.createElement('input');reply.placeholder='Your reply…';reply.value=replyEdits.get(q.id)||'';reply.oninput=()=>replyEdits.set(q.id,reply.value);reply.setAttribute('aria-label','Clarification reply');
    const submit=node('button','Reply');submit.onclick=()=>call('reply',{question_id:q.id,answer:reply.value}).catch(()=>{});card.append(reply,submit);area.append(card);
  }
  for(const draft of snapshot.drafts.filter(d=>!selected||d.project===selected)){
    if(!['draft','queued','uncertain','failed'].includes(draft.status))continue;
    const card=node('section',undefined,'request');const p=snapshot.projects.find(p=>p.id===draft.project);
    card.append(node('p',`${p?.name||'Project'} → ${draft.agent} · ${draft.status}`));
    if(draft.status==='draft'){
      const input=document.createElement('textarea');input.value=draftEdits.get(draft.id)||draft.body;input.oninput=()=>draftEdits.set(draft.id,input.value);input.setAttribute('aria-label','Editable task draft');
      const target=p?.runs.find(r=>r.agent===draft.agent&&r.conversation===draft.conversation&&r.run===draft.run);const submit=node('button',target?.status==='active'?'Confirm & queue for this run':'Saved draft · destination run ended');submit.disabled=target?.status!=='active';submit.onclick=()=>call('confirm-work',{operation_id:draft.id,instruction:input.value,digest:draft.digest}).catch(()=>{});
      const related=document.createElement('select');related.setAttribute('aria-label','New or existing task');const separate=node('option','Add as a separate checklist task');separate.value='';related.append(separate);for(const t of p?.remaining||[]){const o=node('option','Extend existing: '+t.title);o.value=t.id;related.append(o);}submit.onclick=()=>call('confirm-work',{operation_id:draft.id,instruction:input.value,digest:draft.digest,task_id:related.value||null}).catch(()=>{});
      card.append(input,related,submit,node('small',`Conversation ${draft.conversation} · run ${draft.run}. Queuing does not inject into an idle agent.`));
    }else card.append(node('small',draft.status==='uncertain'?'Delivery may have occurred. Check the agent; this instruction will not replay automatically.':draft.status==='queued'?'Waiting for this exact agent/run to pick up the confirmed instruction.':'Delivery failed. Review the destination before creating another instruction.'));
    area.append(card);
  }
}
async function startCapture(){
  if(stream)return;
  try{
    stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true},video:false});
    audio=new AudioContext();await audio.audioWorklet.addModule('pcm-worklet.js');
    source=audio.createMediaStreamSource(stream);worklet=new AudioWorkletNode(audio,'motchi-pcm');
    const silence=audio.createGain();silence.gain.value=0;source.connect(worklet);worklet.connect(silence);silence.connect(audio.destination);
    worklet.port.onmessage=event=>{
      if(!stream||inflight>=3)return;
      const bytes=new Uint8Array(event.data);const pcm=btoa(String.fromCharCode(...bytes));inflight++;
      window.motchi.invoke('audio',{pcm,sequence:sequence++}).catch(error=>notice(error.message)).finally(()=>inflight--);
    };
    await audio.resume();settings.microphone=true;$('#mic').textContent='Pause microphone';notice('Microphone on · local wake listening');
  }catch(error){stopCapture();await window.motchi.invoke('microphone',{enabled:false}).catch(()=>{});bubble('Microphone unavailable. Allow access in system privacy settings, then try again.','error');}
}
function stopCapture(){stream?.getTracks().forEach(t=>t.stop());stream=null;worklet?.disconnect();source?.disconnect();audio?.close().catch(()=>{});audio=null;settings.microphone=false;$('#mic').textContent='Enable microphone';$('#live').hidden=true;}
async function speak(text){
  const token=++spokenToken;speechSynthesis.cancel();
  const voices=speechSynthesis.getVoices();const language=/[\u3400-\u9fff]/.test(text)?'zh':'en';
  const voice=voices.find(v=>v.lang.toLowerCase().startsWith(language));
  if(!voice){await window.motchi.invoke('playback',{playing:false});notice('Answer shown. Install an '+(language==='zh'?'Chinese':'English')+' system voice for speech.');return;}
  const utterance=new SpeechSynthesisUtterance(text);utterance.voice=voice;utterance.rate=1.05;
  let finished=false;
  const finish=()=>{if(finished)return;finished=true;if(spokenToken===token){companion.classList.remove('speaking');window.motchi.invoke('playback',{playing:false}).catch(()=>{});}};
  utterance.onend=finish;utterance.onerror=finish;
  await window.motchi.invoke('playback',{playing:true});
  if(spokenToken!==token)return;companion.classList.add('speaking');speechSynthesis.speak(utterance);
}
function dismiss(){
  settled();spokenToken++;speechSynthesis.cancel();companion.classList.remove('enter');companion.classList.add('leaving');
  clearTimeout(closingTimer);closingTimer=setTimeout(()=>window.motchi.invoke('hide').catch(()=>{}),settings.reduce_motion?0:companion.classList.contains('announcement')?400:780);
}
window.motchi.subscribe(value=>{
  switch(value.event){
    case 'settings':applySettings(value.settings);break;
    case 'snapshot':snapshot=value;if(selected&&!snapshot.projects.some(p=>p.id===selected))selected=null;render();break;
    case 'show':clearTimeout(closingTimer);companion.classList.remove('leaving');companion.classList.toggle('announcement',value.kind==='announcement');if(value.fresh){companion.classList.remove('enter');void companion.offsetWidth;companion.classList.add('enter');}break;
    case 'dismiss':dismiss();break;
    case 'question':settled();bubble(value.text,'user');selected=value.projectId;render();waiting('I’m looking into that.');companion.classList.add('thinking');$('#live').hidden=true;break;
    case 'processing':waiting(value.text);break;
    case 'answer':settled();{const n=bubble(value.text);if(value.projectId)n.append(node('small',snapshot.projects.find(p=>p.id===value.projectId)?.name||'Project'));n.append(node('span',value.elapsed_ms?`Answered in ${(value.elapsed_ms/1000).toFixed(1)}s`:'','scope-label'));if(value.spoken)speak(value.text).catch(error=>notice(error.message));else window.motchi.invoke('playback',{playing:false}).catch(()=>{});}break;
    case 'answer-error':settled();bubble(value.text,'error');break;
    case 'settled':settled();break;
    case 'runtime-error':notice(value.text);break;
    case 'announcement':waiting(value.text);break;
    case 'review-status':notice(value.text);break;
    case 'clear-chat':messages.replaceChildren();bubble('A fresh conversation. Your project records are still here.');break;
    case 'capture-start':startCapture();break;
    case 'capture-stop':stopCapture();break;
    case 'project-choice':{const n=bubble('Which project do you mean?');for(const p of value.choices){const b=node('button',p.name);b.onclick=async()=>{selected=p.id;await call('select',{project_id:p.id});await call('ask',{text:value.question});};n.append(b);}break;}
    case 'voice':
      if(value.generation<voiceGeneration)break;voiceGeneration=value.generation;
      if(value.kind==='level'){document.documentElement.style.setProperty('--level',Math.max(0,Math.min(1,value.level)));break;}
      if(value.kind==='activated'||value.kind==='listening'){companion.classList.add('listening');$('#live').hidden=false;$('#live-text').textContent=value.message||'I’m listening…';$('#finish').hidden=false;$('#dog-state').textContent='Listening';}
      if(value.kind==='caption'){$('#live').hidden=false;$('#live-text').textContent=value.text;}
      if(value.kind==='question'){companion.classList.remove('listening');$('#dog-state').textContent='Thinking';$('#finish').hidden=true;}
      if(value.kind==='dismissed'){companion.classList.remove('listening');$('#live').hidden=true;$('#dog-state').textContent='Listening for Motchi';}
      if(value.kind==='paused'){$('#live').hidden=true;$('#finish').hidden=true;$('#dog-state').textContent='Microphone paused';}
      if(value.kind==='idle'){$('#dog-state').textContent=value.message||'Listening for Motchi';}
      if(value.kind==='error')notice(value.message);
      break;
  }
});
$('#composer').onsubmit=event=>{event.preventDefault();const text=$('#question').value;if(!text.trim())return;$('#question').value='';call('ask',{text}).catch(()=>{});};
$('#project').onchange=async event=>{selected=event.target.value||null;await call('select',{project_id:selected});render();};
$('#add-project').onclick=()=>call('add-project').catch(()=>{});
$('#close').onclick=()=>call('end').catch(()=>{});
$('#mic').onclick=()=>call('microphone',{enabled:!settings.microphone}).catch(()=>{});
$('#talk').onclick=async()=>{spokenToken++;speechSynthesis.cancel();await call('playback',{playing:false});if(!settings.microphone)await call('microphone',{enabled:true});await call('talk');};
$('#finish').onclick=()=>call('finish').catch(()=>{});
$('#undo').onclick=()=>{const p=snapshot.projects.find(p=>p.id===selected);if(p)call('undo',{project_id:p.id,revision:p.revision}).catch(()=>{});};
$('#settings-button').onclick=()=>{$('#settings').showModal();showSettings('general');};
$('#settings-close').onclick=()=>$('#settings').close();
document.addEventListener('keydown',event=>{if(event.key==='Escape'&&!$('#settings').open)call('end').catch(()=>{});});

function setting(label,key,options){
  const row=node('label',undefined,'setting');row.append(node('span',label));let input;
  if(options){input=document.createElement('select');for(const [value,title]of options){const o=node('option',title);o.value=value;input.append(o);}input.value=settings[key];}
  else{input=document.createElement('input');input.type='checkbox';input.checked=!!settings[key];}
  input.onchange=async()=>{try{applySettings(await call('settings',{[key]:options?input.value:input.checked}));$('#settings-status').textContent='Saved';}catch{input.checked=!!settings[key];}};
  row.append(input);return row;
}
function action(label,callback){const b=node('button',label);b.onclick=()=>Promise.resolve(callback()).catch(()=>{});return b;}
function field(label,type='text',placeholder=''){const wrap=node('label',label,'field');const input=document.createElement('input');input.type=type;input.placeholder=placeholder;wrap.append(input);return [wrap,input];}
function showSettings(section){
  for(const b of document.querySelectorAll('[data-section]'))b.classList.toggle('active',b.dataset.section===section);
  $('#settings-title').textContent=({general:'General',voice:'Voice & conversation',character:'Character',projects:'Projects',connections:'Connections',appearance:'Appearance',privacy:'Privacy'})[section];
  const content=$('#settings-content');content.replaceChildren();$('#settings-status').textContent='';
  if(section==='general')content.append(setting('Open at login','start_at_login'),setting('Double right-click to open','double_right_click'),action('Check for software updates',async()=>{const update=await call('check-updates');notice(update.message);if(update.available)$('#settings-content').append(action('Open official installer download',()=>call('open-update')));}),node('p','Motchi stays in the system tray when its conversation is hidden. Ctrl/Cmd + Shift + M opens it.'));
  if(section==='voice')content.append(setting('Spoken replies','spoken_replies'),setting('Keep follow-up conversation open','keep_conversation_open'),
    setting('Recognition language','language',[['auto','English + 中文'],['en','English'],['zh','中文']]),
    setting('Pause style','pause_style',[['natural','Natural'],['patient','Patient']]),
    action(settings.microphone?'Pause microphone':'Enable microphone',()=>call('microphone',{enabled:!settings.microphone})),
    action('Configure local speech models',()=>call('import-models')),node('p','Choose a trusted folder containing wake.json and qwen.json (Mac) or whisper.json (Windows). Models are installed separately. Audio stays local. Wake listening needs the bilingual keyword model.'));
  if(section==='voice'){const voices=speechSynthesis.getVoices();const available=node('p','System reply voices: '+['en','zh'].map(lang=>(lang==='en'?'English':'中文')+': '+(voices.some(v=>v.lang.toLowerCase().startsWith(lang))?'available':'install in OS language settings')).join(' · '));available.id='voice-availability';content.append(available);}
  if(section==='character')content.append(node('p','Motchi — the original dog. Additional characters are not included in this release.'),setting('Reduce motion','reduce_motion'));
  if(section==='projects')content.append(setting('Review supplied history automatically','automatic_checklists'),setting('Show unfinished tasks only','unfinished_only'),setting('Checklist order','checklist_order',[['priority','Priority'],['recorded','Recorded order']]),action('Add project folders',()=>call('add-project')),node('p','Counts come from the shared local store. Existing .progress-pet.json files are imported read-only. Manual corrections remain protected.'));
  if(section==='connections'){
    content.append(node('p',settings.development?'Development skill source is enabled. This is not a live marketplace purchase.':'Connect Agensi to load the purchased skill into memory during use.'),
      action('Connect Agensi',async()=>{applySettings(await call('connect-agensi'));notice('Connected');}),
      action('Disconnect',async()=>applySettings(await call('disconnect-agensi'))),
      node('small','Agensi currently permits one active client per account. Connecting Motchi may disconnect another Agensi client.'),
      action('Use my existing Codex AI',async()=>{applySettings(await call('save-provider',{kind:'codex'}));notice('Using the existing Codex CLI connection.');}));
    const [endpointRow,endpoint]=field('Compatible AI endpoint','url','https://provider.example/v1/chat/completions');
    const [modelRow,model]=field('Model','text','Your model name');const [keyRow,key]=field('API key','password','Stored using system credential protection');
    content.append(endpointRow,modelRow,keyRow,action('Save AI connection',async()=>{applySettings(await call('save-provider',{kind:'compatible',endpoint:endpoint.value,model:model.value,key:key.value}));key.value='';notice('AI connection saved.');}),
      action('Export local MCP configuration',()=>call('export-mcp')),node('p','Codex, Claude Code and Cursor can report project events and pick up explicitly confirmed work. Unsolicited steering and native permission approvals are not claimed for this new runtime. Existing Mac integrations remain separate.'));
  }
  if(section==='appearance'){
    content.append(setting('Theme','theme',[['forest','Forest'],['dark','Dark'],['light','Light']]));
    const row=node('label','Text size','setting'),input=document.createElement('input');input.type='range';input.min=13;input.max=20;input.value=settings.text_size;input.onchange=async()=>applySettings(await call('settings',{text_size:Number(input.value)}));row.append(input);content.append(row);
  }
  if(section==='privacy')content.append(action('Pause microphone',()=>call('microphone',{enabled:false})),action('Clear visible conversation',()=>call('clear-chat')),
    node('p','Ambient wake audio is processed locally and is not archived. Addressed audio is held briefly for local transcription. Submitted text and selected context go to your configured AI provider. Agensi receives skill-loading requests. Project records and delivery receipts stay local. No speaker identification or full duplex is claimed.'));
}
for(const b of document.querySelectorAll('[data-section]'))b.onclick=()=>showSettings(b.dataset.section);
call('ready').then(applySettings).catch(()=>{});
