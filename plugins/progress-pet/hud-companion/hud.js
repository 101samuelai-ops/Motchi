/* Loaded only by the optional native HUD. Existing action/reply handlers stay authoritative. */
(() => {
  const enabled = new URLSearchParams(location.search).has('hud') || window.MOTCHI_HUD;
  if (!enabled) return;
  document.body.classList.add('hud', 'hud-resting');
  document.body.classList.toggle('hud-host-pet',!!window.MOTCHI_HOST_PET);
  const style = document.createElement('link'); style.rel='stylesheet';style.href='hud.css';document.head.append(style);document.head.append(document.getElementById('motchiUI'));
  const island=document.createElement('section');island.className='hud-island';island.setAttribute('aria-label','Motchi island');
  island.innerHTML='<button class="rest-pet" aria-label="Talk with Motchi"></button><div class="hud-drag" title="Drag to move Motchi"><div class="hud-agent-row"><span id="hudAgentMarks"></span><strong id="hudAgentLabel">No agents yet</strong><span id="hudAgentCount" hidden></span></div><small><i id="hudDot"></i><span id="hudStatus">Getting ready</span></small></div><button id="hudMic" aria-label="Enable microphone" aria-pressed="false">◉</button><button id="hudHide" aria-label="Hide island" title="Hide · restore from the dog menu">−</button>';
  document.body.append(island);
  document.getElementById('chatScroll').insertBefore(document.getElementById('requestPanel'),document.getElementById('liveSpeech'));
  // Keep project tools and historical receipts out of the main conversation.
  const shell=document.querySelector('.shell'),context=document.createElement('section');
  context.id='conversationContext';context.className='conversation-context';context.hidden=true;
  context.setAttribute('aria-label','Projects and records');
  const contextToggle=uiElement('button','···');contextToggle.type='button';contextToggle.id='contextToggle';
  contextToggle.className='settings-open';contextToggle.setAttribute('aria-label','Projects and records');
  contextToggle.setAttribute('aria-controls',context.id);contextToggle.setAttribute('aria-expanded','false');
  document.getElementById('workbenchOpen').before(contextToggle);shell.append(context);
  const contextHeader=uiElement('header'),contextClose=uiElement('button','×');contextClose.type='button';contextClose.setAttribute('aria-label','Close projects and records');
  contextHeader.append(uiElement('strong','项目与记录'),contextClose);context.append(contextHeader);
  for(const node of [document.querySelector('.picker'),document.querySelector('.conversation-routing'),document.querySelector('.project-context'),document.getElementById('currentProgress'),document.getElementById('projectDetails'),document.getElementById('workDraft'),document.getElementById('requestReceipts')])if(node)context.append(node);
  const utilities=uiElement('nav',null,'context-utilities');utilities.append(document.getElementById('workbenchOpen'),document.getElementById('settingsOpen'));context.append(utilities);
  document.getElementById('workbenchOpen').textContent='➤ Enquiries and paper planes';document.getElementById('settingsOpen').textContent='Settings';
  function showContext(open){context.hidden=!open;document.body.classList.toggle('context-open',open);contextToggle.setAttribute('aria-expanded',String(open));if(!open)contextToggle.focus();}
  window.showMotchiContext=showContext;
  contextToggle.onclick=()=>showContext(context.hidden);contextClose.onclick=()=>showContext(false);
  context.addEventListener('keydown',event=>{if(event.key==='Escape'){event.stopPropagation();showContext(false)}},true);
  for(const id of ['project','openScope','newTask','continueTask','askMode','messageAgent'])document.getElementById(id).addEventListener(id==='project'?'change':'click',()=>showContext(false));
  const latest=uiElement('button','↓ 最新对话');latest.type='button';latest.id='latestConversation';latest.hidden=true;
  document.getElementById('composer').before(latest);
  function focusLatest(){const scroll=document.getElementById('chatScroll');scroll.dataset.reading='false';keepChatBottom();latest.hidden=true;}
  latest.onclick=focusLatest;
  document.getElementById('chatScroll').addEventListener('scroll',()=>{latest.hidden=document.getElementById('chatScroll').dataset.reading!=='true'});
  document.getElementById('composer').addEventListener('submit',focusLatest);
  const actions=document.createElement('nav');actions.className='hud-actions';actions.setAttribute('aria-label','Work and approvals');
  const execute=uiElement('button','Run task'),chat=uiElement('button','Ask Motchi'),approvalsButton=uiElement('button','Review approval');
  execute.id='hudExecute';chat.id='hudAsk';approvalsButton.id='hudApprovals';
  for(const button of [execute,chat,approvalsButton])button.type='button';
  actions.append(execute,chat,approvalsButton);context.append(actions);
  function revealWork(){
    showContext(true);const box=document.getElementById('workDraft');box.scrollIntoView({block:'nearest'});
    box.querySelector('textarea:not(:disabled),button:not(:disabled)')?.focus();
  }
  execute.onclick=()=>{
    const item=current();if(!item)return;
    if(workDrafts.has(selected)){revealWork();return;}
    if(busy()||item.questions?.length||item.approvals?.length)return;
    const input=document.getElementById('question'),text=input.value;
    document.getElementById(item.managedCodex||item.agentConnected?'continueTask':'newTask').click();
    if(text.trim()){submit(text);revealWork();}else input.focus();
    sync();
  };
  chat.onclick=()=>{document.getElementById('askMode').click();document.getElementById('question').focus();sync();};
  approvalsButton.onclick=()=>{
    const panel=document.getElementById('requestPanel');panel.scrollIntoView({block:'start'});
    panel.querySelector('#approvalCards button:not(:disabled),#review:not([hidden]):not(:disabled)')?.focus();
  };
  const notice=document.createElement('div');notice.className='hud-notice';document.body.append(notice);
  const autoQuestions=new Set();
  let receivedNotices=[],noticeSignature='';
  const updates=document.createElement('details');updates.className='motchi-updates';updates.hidden=true;
  const updatesTitle=document.createElement('summary');updatesTitle.textContent='Updates from Motchi';
  const updatesBody=document.createElement('div');updates.append(updatesTitle,updatesBody);
  context.append(updates);
  function renderUpdates(rows){
    const signature=JSON.stringify(rows);if(signature===noticeSignature)return;noticeSignature=signature;
    updatesBody.replaceChildren();
    for(const row of rows.slice().reverse()){
      const card=document.createElement('article');
      card.append(uiElement('strong',`${row.agentName} · ${row.title}`),uiElement('p',row.message),uiElement('small',new Date(row.at*1000).toLocaleString()));
      updatesBody.append(card);
    }
    updates.hidden=!rows.length;receivedNotices=rows.map(r=>r.id);
  }
  if(native)setInterval(()=>send({action:'desktopVoice',conversationReady:true,requests:items.flatMap(i=>(i.questions||[]).map(q=>q.hudRequestId).filter(Boolean)),completed:items.map(i=>i.agentReply?.key).filter(Boolean),notices:receivedNotices}),750);
  let motionSignature='',petSignature='',pose='',noticeTimer,lastHeight=0,agentSignature='',questionContextSignature='',presentedQuestion='',barCount=1;
  function syncAgents(){
    if(!window.MOTCHI_HUD_AGENTS||!window.MOTCHI_AGENT_ARTWORK)return;
    const groups=window.MOTCHI_HUD_AGENTS.groups(items,selected),signature=JSON.stringify(groups);
    if(signature===agentSignature)return;agentSignature=signature;
    const marks=document.getElementById('hudAgentMarks');marks.replaceChildren();
    const count=Math.max(1,Math.min(3,groups.length));document.body.style.setProperty('--bar-length',`${104+24*count}px`);
    if(count!==barCount){barCount=count;if(native)send({action:'hudMetrics',count})}
    for(const agent of groups.slice(0,3)){
      const mark=document.createElement('span');mark.className='hud-agent-icon';mark.dataset.agent=agent.id;
      mark.setAttribute('role','img');mark.setAttribute('aria-label',agent.name);
      const file=['opencode','qoder'].includes(agent.file)?agent.file+'-dark':agent.file;
      const artwork=Object.prototype.hasOwnProperty.call(window.MOTCHI_AGENT_ARTWORK,file)?window.MOTCHI_AGENT_ARTWORK[file]:null;
      if(artwork){
        if(agent.tint){mark.style.backgroundColor=agent.tint;mark.style.maskImage=`url("${artwork}")`;mark.style.webkitMaskImage=`url("${artwork}")`;}
        else mark.style.backgroundImage=`url("${artwork}")`;
      }else{mark.textContent='◇';mark.classList.add('generic')}
      marks.append(mark);
    }
    document.getElementById('hudAgentLabel').textContent=groups[0]?.name||'No agents yet';
    const overflow=document.getElementById('hudAgentCount');overflow.hidden=true;
    island.querySelector('.hud-drag').title=groups.map(g=>`${g.name} · ${g.count} tracked ${g.count===1?'chat':'chats'}`).concat('Drag to move Motchi').join('\n');
  }
  for(const file of ['hud-agents.js','hud-agent-artwork.js']){
    const script=document.createElement('script');script.src=file;script.onload=sync;document.head.append(script);
  }
  function restingDog(kind){
    const coat=({motchi:'#f0d5ab',shiba:'#e7a15c',husky:'#8595a9',cat:'#c6bdde'})[kind]||'#f0d5ab';
    const dark=kind==='husky'?'#344657':kind==='cat'?'#5b526c':'#806146';
    return `<svg viewBox="0 0 110 65" role="img" aria-label="Motchi lying down"><g class="rest-body"><path d="M77 45q30 0 22-20q-4-8-11 0" fill="none" stroke="${coat}" stroke-width="9" stroke-linecap="round"/><ellipse cx="62" cy="43" rx="31" ry="15" fill="${coat}" stroke="${dark}" stroke-width="1.5"/><ellipse cx="33" cy="42" rx="23" ry="17" fill="${coat}" stroke="${dark}" stroke-width="1.5"/><path d="M16 36q-14-20-3-20q14 1 15 12m15 0q14-19 17-6q0 13-10 17" fill="${coat}" stroke="${dark}" stroke-width="1.5"/><ellipse cx="32" cy="48" rx="13" ry="9" fill="#fff0da"/><path d="M20 40q5 4 10 0m8 0q5 4 10 0" fill="none" stroke="${dark}" stroke-width="2" stroke-linecap="round"/><ellipse cx="33" cy="46" rx="3" ry="2" fill="${dark}"/><ellipse cx="23" cy="57" rx="16" ry="4" fill="#fff0da"/><ellipse cx="57" cy="57" rx="14" ry="4" fill="#fff0da"/></g><text class="zzz" x="68" y="20">z z</text></svg>`;
  }
  function sync(){
    const kind=sharedSettings.character||document.querySelector('.dog')?.dataset.character||'motchi';
    if(kind!==pose){pose=kind;if(kind==='husky'&&window.MotchiPet)MotchiCharacters.render(island.querySelector('.rest-pet'),kind);else{island.querySelector('.rest-pet').motchiPet?.destroy();island.querySelector('.rest-pet').motchiPet=null;island.querySelector('.rest-pet').innerHTML=restingDog(kind);}if(native)send({action:'hudCharacter',character:kind})}
    const motion=(!hudAnimations||sharedSettings.animationIntensity==='off'?'reduced':visualSettings.motion)||'system';
    if(native&&motion!==motionSignature){motionSignature=motion;send({action:'hudCharacter',character:kind,motion})}
    const restingPet=island.querySelector('.rest-pet').motchiPet;
    if(restingPet){restingPet.setReducedMotion(motion==='reduced');restingPet.setPaused(!document.body.classList.contains('hud-resting'));restingPet.setState(items.some(i=>i.questions?.length||i.approvals?.length)?'question':'idle');}
    syncPetMotion();syncAgents();
    const petState=items.some(i=>i.questions?.length||i.approvals?.length)?'question':Date.now()<petCelebrationUntil?'complete':petEngaged?({waiting:'question'}[document.body.dataset.petState]||document.body.dataset.petState||'idle'):'idle';
    const petProjection=JSON.stringify([petState,petEngaged]);
    if(native&&petProjection!==petSignature){petSignature=petProjection;send({action:'hudCharacter',petState,engaged:petEngaged});}
    document.body.dataset.intensity=sharedSettings.animationIntensity||'normal';
    const q=hudQuestion(),context=q?{selection:selected,questionId:q.id}:null;
    const contextSignature=JSON.stringify(context);
    if(contextSignature!==questionContextSignature){questionContextSignature=contextSignature;if(native)send({action:'desktopVoice',questionContext:context});}
    const v=desktopVoiceState,count=items.reduce((n,i)=>n+(i.questions?.length||0)+(i.approvals?.length||0),0);
    const questionKey=q?JSON.stringify([selected,q.id,q.question,q.options]):'';
    if(native&&q?.canReply&&q.source!=='checklist'&&!current()?.approvals?.length&&v.enabled&&!v.typing&&!textTurn&&!editing()&&!busy()&&!v.speaking&&!v.busy&&!(v.voicedMs>0&&['listening','possible-end'].includes(v.stage))&&v.stage!=='processing'&&!autoQuestions.has(questionKey)){
      petAutoQuestion=true;autoQuestions.add(questionKey);if(autoQuestions.size>200)autoQuestions.delete(autoQuestions.values().next().value);
      send({action:'hudExpand',listen:false});
      send({action:'desktopVoice',autoQuestion:true,activate:true,questionContext:context});
    }
    const active=items.filter(i=>i.status==='active').length;
    const approvalCount=items.reduce((n,i)=>n+(i.approvals?.length||0),0),questionCount=count-approvalCount;
    const waiting=[questionCount?`${questionCount} ${questionCount===1?'question':'questions'}`:'',approvalCount?`${approvalCount} ${approvalCount===1?'approval':'approvals'}`:''].filter(Boolean).join(' · ');
    document.getElementById('hudStatus').textContent=v.issue?'Microphone needs attention':v.speaking?'Speaking':v.stage==='processing'?'Thinking…':count?`${waiting} waiting`:v.enabled?'Listening for Motchi':active?`${active} active · Mic paused`:'Microphone paused';
    island.dataset.mic=v.starting?'starting':v.enabled?'on':'off';island.setAttribute('aria-label',v.enabled?'Motchi island · microphone on':'Motchi island · microphone paused');
    const mic=document.getElementById('hudMic');mic.setAttribute('aria-pressed',String(!!v.enabled));mic.setAttribute('aria-label',v.enabled?'Pause microphone':'Enable microphone');
    document.body.classList.toggle('no-requests',!((current()?.questions?.length||0)+(current()?.approvals?.length||0)));
    const item=current(),agent=window.MOTCHI_HUD_AGENTS?.identify(item||{}),approvals=item?.approvals||[],draft=workDrafts.get(selected);
    actions.hidden=!item;
    execute.textContent=draft?(draft.status==='draft'?'Review task':'Task receipt'):'Run task';
    execute.disabled=!item||(!draft&&(busy()||!!item.questions?.length||!!approvals.length));
    execute.title=draft?'Open this task and its delivery status':item?'Review work for '+item.title:'Choose a project first';
    chat.hidden=composeMode==='ask'&&!focusedApproval();
    approvalsButton.hidden=!approvals.length;approvalsButton.textContent=`Review ${approvals.length===1?'approval':'approvals'} · ${approvals.length}`;
    const attention=approvals.length?(item?.questions?.length?'Reply and approval needed':approvals.some(a=>a.canDecide)?'Approval needed':'Review in Codex'):'Motchi asks';
    document.getElementById('attentionTitle').textContent=attention+' · '+(agent?.name||(item?.agentConnected?'Connected agent':'Codex'));
    document.getElementById('projectDetails').hidden=false;
    if(!document.body.classList.contains('hud-resting')){
      const content=document.getElementById('requestPanel').offsetHeight+document.getElementById('messages').offsetHeight+document.getElementById('liveSpeech').offsetHeight+document.getElementById('workDraft').offsetHeight;
      const height=!document.getElementById('settingsLayer').hidden?620:Math.min(620,Math.max(350,Math.ceil(content+300)));
      if(height!==lastHeight){lastHeight=height;if(native)send({action:'hudSize',height})}
    }
  }
  window.placeHud=state=>{
    window.MotchiSurface?.apply(state.look);
    document.body.classList.toggle('hud-external-host',!!state.externalHost);
    document.body.classList.toggle('hud-host-pet',!!state.externalHost&&!!state.externalPet);
    document.body.dataset.dock=state.dock||'free';
    document.body.dataset.bubbleAbove=String(!!state.above);
    document.body.style.setProperty('--island-x',`${state.x||0}px`);
    document.body.style.setProperty('--island-y',`${state.y||0}px`);
    setHudState(!!state.expanded);
  };
  window.setHudState=(expanded)=>{
    const wasResting=document.body.classList.contains('hud-resting');
    clearTimeout(departureTimer);clearTimeout(introTimer);
    document.body.classList.remove('intro','departing','dismissed','tracking','announcement');
    document.body.classList.toggle('hud-resting',!expanded);
    if(expanded&&wasResting&&!document.querySelector('.dog').motchiPet&&document.body.dataset.motion!=='reduced'&&!matchMedia('(prefers-reduced-motion:reduce)').matches){
      document.querySelector('.dog').animate([{transform:'translateY(20px) scale(.7)',opacity:0},{transform:'translateY(-5px) scale(1.05)',opacity:1},{transform:'none',opacity:1}],{duration:320,easing:'ease-out'});
    }
    if(!expanded){listenedPresentation=false;petEngaged=false;document.getElementById('settingsLayer').hidden=true;showContext(false);}
    else if(wasResting){listenedPresentation=false;window.syncMotchiChatHistory?.();focusLatest();}
    if(expanded)listenOnOpen();
    sync();
  };
  window.hudNotice=text=>{notice.textContent=text;clearTimeout(noticeTimer);noticeTimer=setTimeout(()=>notice.textContent='',1500)};
  for(const [event,value] of [['pointerenter',true],['pointerleave',false],['focus',true],['blur',false]])island.querySelector('.rest-pet').addEventListener(event,()=>island.querySelector('.rest-pet').motchiPet?.setHover(value));
  island.querySelector('.rest-pet').onclick=()=>{petAutoQuestion=false;petEngaged=true;if(native)send({action:'hudExpand'});else setHudState(true)};
  island.querySelector('.hud-drag').onpointerdown=e=>{if(e.button===0&&native)send({action:'hudDrag'})};
  document.getElementById('hudHide').onclick=()=>{if(native)send({action:'hudHide'});else document.body.hidden=true};
  document.getElementById('hudMic').onclick=()=>microphone.set(!desktopVoiceState.enabled);
  const existingSettings=renderSettings;
  renderSettings=()=>{
    existingSettings();
    if(settingsSection==='general'){
      const pane=document.getElementById('settingsPane');
      pane.append(uiElement('p','The island shows the agents with tracked chats; hover for their names and counts. Drag an agent icon to move it. Pause the microphone and Hide/Show remain in the dog menu and the open conversation. It docks vertically at either side, horizontally at the top or bottom; drag it away to float. Hiding keeps wake listening available until you pause the microphone. Restore it from the dog menu.','setting-note'));
      settingsButton(pane,'Hide island',()=>send({action:'hudHide'}));
      settingsButton(pane,'Reset island position',()=>send({action:'hudReset'}));
    }
  };
  const original=window.receive;
  window.receive=data=>{
    original(data);
    if(data.type==='snapshot'){
      renderUpdates(data.hudNotices||[]);
      const q=hudQuestion(),key=q?selected+':'+q.id:'';
      if(key&&key!==presentedQuestion){redrawMessages();renderConversationTab();}
      presentedQuestion=key;
    }
    sync();
    if(data.type==='showNotices'){showContext(true);updates.open=true;updates.scrollIntoView({block:'nearest'});}
    if(data.type==='answer'&&data.dismissed){if(native)send({action:'dismiss'});else setHudState(false)}
    if(data.type==='snapshot'&&data.attentionSelection){renderConversationTab();sync()}
  };
  if(!native)document.getElementById('close').onclick=()=>setHudState(false);
  setInterval(sync,500);sync();if(native)send({action:'hudReady'});
})();
