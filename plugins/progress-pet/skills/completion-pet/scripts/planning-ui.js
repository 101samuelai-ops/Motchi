/* Native companion planning and attention controls. All text is rendered as text. */
let attentionState={entries:[],mutedProjects:[],metrics:{}},planningVisit=null;
const planningStyle=document.createElement('style');
planningStyle.textContent=`
.project-context{display:flex;gap:8px;align-items:center;padding:5px 22px;font:10px/1.5 -apple-system,sans-serif;color:#aebbaf}.project-context span{flex:1;overflow-wrap:anywhere}.project-context button{font-size:10px;background:transparent;border:1px solid #aec69b55;border-radius:9px;color:inherit;padding:4px 7px}
.planning-card{margin:8px 0;padding:10px;border:1px solid #bed3a840;border-radius:10px;font:11px/1.6 -apple-system,sans-serif}.planning-card progress{width:100%;height:8px;accent-color:#bcd6a4}.planning-card summary{cursor:pointer}.planning-card input[type=text],.planning-card textarea,.planning-input{width:100%;padding:7px;border:1px solid #ffffff30;background:#ffffff0b;color:inherit;border-radius:7px;font:12px/1.5 inherit}.planning-card select{max-width:100%;background:#303631;color:inherit}.planning-member{display:flex;gap:8px;align-items:center;margin:7px 0;font-size:11px}.planning-member input{flex:none}.planning-title{margin:18px 0 6px;font-size:14px}.stage-badge{font-size:10px;border:1px solid #a4b39366;border-radius:8px;padding:2px 6px}.inbox-resolved{opacity:.65}
body[data-animation=off] .pet-head,body[data-animation=off] .pet-eyes,body[data-animation=off] .tail,body[data-animation=off] .pet-mouth{animation:none!important;transition:none!important}
body[data-animation=subtle] .tail,body[data-animation=subtle] .pet-mouth{animation:none!important}body[data-animation=subtle] .pet-head{animation-duration:4s!important}
[data-pet-state=waiting] .pet-head{transform:rotate(-6deg)}[data-pet-state=celebrating] .pet-head{animation:pet-hello .75s ease-out 1}
`;
document.head.append(planningStyle);
const contextLine=uiElement('div',null,'project-context'),contextText=uiElement('span'),inboxButton=uiElement('button','Attention');
inboxButton.type='button';inboxButton.onclick=()=>openSettings('attention');contextLine.append(contextText,inboxButton);$('composer').before(contextLine);

function planningText(parent,title,value,change,multiline=false){
 const input=uiElement(multiline?'textarea':'input');if(!multiline)input.type='text';input.value=value||'';input.className='planning-input';input.setAttribute('aria-label',title);input.onchange=()=>change(input.value);settingsRow(parent,title,'',input);return input;
}
function planningButton(parent,title,action){return settingsButton(parent,title,action)}
function planningCard(parent,title){const box=uiElement('section',null,'planning-card');box.append(uiElement('strong',title));parent.append(box);return box}
function planningDetails(parent,title){const box=uiElement('details',null,'planning-card');box.append(uiElement('summary',title));parent.append(box);return box}
function planningSend(item,operation,extra={}){control('projectPlanning',{selection:item.id,revision:item.planning.revision,operation,...extra})}
function attentionSend(operation,extra={}){send({action:'attentionAction',operation,requestId:'attention-'+(++nextId),operationId:crypto.randomUUID(),...extra})}
function shortDate(at){return at?new Date(at*1000).toLocaleString():'Not recorded'}
function appendAnswerSources(parent,answer){
 if(answer.deliveryStatus&&!answer.chatHandoff)parent.append(uiElement('p','Delivery: '+answer.deliveryStatus+(answer.chatId?' · chat '+answer.chatId:'')+(answer.turnId?' · turn '+answer.turnId:''),'setting-note'));
 if(!answer.details&&!answer.evidence?.length&&!answer.sources?.length)return;
 const box=planningDetails(parent,'Explanation and sources');
 if(answer.details)box.append(uiElement('p',answer.details,'setting-note'));
 for(const source of answer.sources||[])box.append(uiElement('p',source.name+' · '+source.selectedSections+'/'+source.availableSections+' available history sections · last review '+shortDate(source.lastReviewedAt)+(source.reviewPending?' · still reviewing':'')+(source.limitedSources?' · some history unavailable':''),'setting-note'));
 for(const evidence of answer.evidence||[]){box.append(uiElement('p','“'+evidence.quote+'”','setting-note'));const origin=items.find(i=>i.id===evidence.chat);if(origin?.threadId)planningButton(box,'Open source chat',()=>send({action:'openThread',threadId:origin.threadId}));else box.append(uiElement('p','Source chat: '+evidence.chat+' · message '+evidence.messageId,'setting-note'))}
}
function refreshPlanningIdentity(){
 const item=current();contextText.textContent=item?((item.overallProgress?.name||item.title)+' · '+(item.agentConnected?'MCP · confirmed run pickup':item.managedCodex?'Codex connected · confirmed steering':'Tracked · confirm a new connected chat')):'Choose a project';
 const count=attentionState.entries.filter(e=>!e.resolvedAt&&!e.dismissed).length;inboxButton.textContent='Attention'+(count?' · '+count:'');
 document.body.dataset.animation=sharedSettings.animationIntensity||'normal';
 document.body.dataset.motion=sharedSettings.animationIntensity==='off'?'reduced':visualSettings.motion;
 document.querySelector('.head>strong').textContent=sharedSettings.characterName||'Motchi';
 const plan=item?.planning?.summary;
 if(plan?.milestoneId){let badge=$('milestoneSummary');if(!badge){badge=uiElement('button');badge.id='milestoneSummary';badge.className='setting-button';$('currentProgress').after(badge)}badge.textContent=plan.name+' · '+(plan.percent==null?'Progress unknown':plan.completed+'/'+plan.total+' · '+plan.percent+'%')+' · '+plan.requiredStage;badge.onclick=()=>openSettings('planning')}
 else $('milestoneSummary')?.remove();
}

function renderPlanning(pane){
 const item=current(),plan=item?.planning;
 if(!plan?.summary){pane.append(uiElement('p','Choose a project with available planning state.','setting-note'));return}
 const scope=plan.summary,tasks=item.checklist?.tasks||item.overallProgress?.tasks||[],siblings=items.filter(i=>i.cwd===item.cwd);
 const summary=planningCard(pane,scope.name);
 summary.append(uiElement('p',scope.percent==null?'Progress unknown':scope.completed+' / '+scope.total+' complete · '+scope.percent+'%'));
 if(scope.percent!=null){const bar=uiElement('progress');bar.max=100;bar.value=scope.percent;bar.setAttribute('aria-label','Milestone progress');summary.append(bar)}
 summary.append(uiElement('p','Completion means '+scope.requiredStage+'. '+scope.agreedTotal+' agreed tasks; '+scope.excludedInactive+' postponed/replaced; '+scope.excludedParents.length+' grouped parents excluded.','setting-note'));
 summary.append(uiElement('p',Object.entries(scope.stages).map(([k,v])=>k+': '+v).join(' · '),'setting-note'));
 if(scope.issue)summary.append(uiElement('p',scope.issue,'settings-error'));
 if(scope.weighted)summary.append(uiElement('p','Effort-weighted progress: '+(scope.weighted.percent??'Unknown')+'%. '+scope.weighted.explanation,'setting-note'));
 settingsChoice(summary,'Current milestone','Overall project is always available.',plan.activeMilestone||'',[['','Overall project'],...plan.milestones.map(m=>[m.id,m.name])],v=>planningSend(item,'selectMilestone',{milestoneId:v||null}));
 const returnBox=planningDetails(pane,'Where we left off');
 const back=plan.return;returnBox.append(uiElement('p',back.firstVisit?'No previous check recorded. This is the current state.':'Since '+shortDate(back.since),'setting-note'));
 for(const [key,label] of [['completed','Completed since last check'],['current','Current priorities'],['postponed','Postponed']]){
  returnBox.append(uiElement('strong',label+(key==='completed'?' · '+(back.completedCount??back.completed.length):key==='postponed'?' · '+(back.postponedCount??back.postponed.length):''))); for(const t of back[key]||[])returnBox.append(uiElement('p',t.title));if(!back[key]?.length)returnBox.append(uiElement('p','None recorded.','setting-note'));
 }
 returnBox.append(uiElement('p',back.nextDecision?'Next decision: '+back.nextDecision.value:'No unresolved decision recorded.','setting-note'));
 if(back.historyLimited)returnBox.append(uiElement('p','Some earlier changes are outside retained history.','setting-note'));
 planningButton(returnBox,'Mark this summary read',()=>planningSend(item,'visit',{throughSequence:back.throughSequence}));
 if(planningVisit?.projectId===item.projectIdentity)planningButton(returnBox,'I understand the current status',()=>attentionSend('understood',{projectId:item.projectIdentity,visitId:planningVisit.id}));

 const editor=planningDetails(pane,'Review milestone and chat membership');
 let milestone=plan.milestones.find(m=>m.id===plan.activeMilestone),name=milestone?.name||'',taskIds=new Set(milestone?.tasks||[]),chatIds=new Set(milestone?.chats||[]);
 planningText(editor,'Milestone name',name,v=>name=v);
 editor.append(uiElement('p','Only selected tasks count in this milestone. Chats keep their original source and project folder. A chat can contribute to several releases.','setting-note'));
 for(const [rows,chosen,label] of [[tasks,taskIds,'Tasks'],[siblings,chatIds,'Chats']]){
  const list=planningDetails(editor,label);
  for(const row of rows){const line=uiElement('label',null,'planning-member'),check=uiElement('input');check.type='checkbox';check.checked=chosen.has(row.id);check.setAttribute('aria-label',label+': '+row.title);check.onchange=()=>check.checked?chosen.add(row.id):chosen.delete(row.id);line.append(check,uiElement('span',row.title));list.append(line)}
 }
 planningButton(editor,'Save reviewed milestone',()=>planningSend(item,'milestone',{milestoneId:milestone?.id,name,taskIds:[...taskIds],chatIds:[...chatIds]}));
 planningButton(editor,'Create as another release',()=>planningSend(item,'milestone',{name,taskIds:[...taskIds],chatIds:[...chatIds]}));

 const criteria=planningDetails(pane,'Completion criteria and evidence');
 let required=scope.requiredStage,definition=scope.criteria;
 settingsChoice(criteria,'Required completion stage','Changing this can reopen tasks without the required evidence.',required,['implemented','verified','accepted'].map(x=>[x,x]),v=>required=v);
 planningText(criteria,'Completion checks',definition,v=>definition=v,true);
 planningButton(criteria,'Save completion criteria',()=>planningSend(item,'criteria',{requiredStage:required,criteria:definition})).disabled=!!item.agentProjectId;
 let taskId=tasks[0]?.id||'',stage='verified',evidence='';
 const evidenceBox=uiElement('p',null,'setting-note');
 const updateEvidence=()=>{const saved=plan.taskStages[taskId];evidenceBox.textContent=saved?('Current: '+saved.stage+(saved.legacy?' · legacy checkmark; verification/acceptance unknown':'')+'\n'+Object.entries(saved.evidence||{}).map(([s,e])=>s+': '+e.quote+' · '+shortDate(e.at)+(e.chat?' · source chat '+e.chat:'')).join('\n')):''};
 settingsChoice(criteria,'Evidence task','Choose its exact checklist identity.',taskId,tasks.map(t=>[t.id,t.title]),v=>{taskId=v;updateEvidence()});criteria.append(evidenceBox);updateEvidence();
 settingsChoice(criteria,'Record stage','Only record a stage supported by the actual outcome. Acceptance is your confirmation.',stage,['implemented','verified','accepted'].map(x=>[x,x]),v=>stage=v);
 planningText(criteria,'Supporting evidence','',v=>evidence=v,true);
 planningButton(criteria,'Record reviewed evidence',()=>planningSend(item,'stage',{taskId,stage,evidence})).disabled=!!item.agentProjectId||!tasks.length;

 const weightsBox=planningDetails(pane,'Optional effort weights and parent groups');
 let enabled=plan.useWeights;const weights={...plan.weights},parents={...plan.parents};
 settingsToggle(weightsBox,'Use reviewed effort weights','Equal task counts remain visible. This is not an estimate of time.',enabled,v=>enabled=v);
 for(const t of tasks){const row=planningDetails(weightsBox,t.title);const input=uiElement('input');input.type='number';input.min='.1';input.max='100';input.step='.1';input.value=weights[t.id]||1;input.setAttribute('aria-label','Weight: '+t.title);input.onchange=()=>weights[t.id]=Number(input.value);row.append(input);
  settingsChoice(row,'Parent: '+t.title,'A selected parent is excluded when its subtasks count.',parents[t.id]||'',[['','No parent'],...tasks.filter(x=>x.id!==t.id).map(x=>[x.id,x.title])],v=>{if(v)parents[t.id]=v;else delete parents[t.id]})}
 planningButton(weightsBox,'Save reviewed weights',()=>planningSend(item,'weights',{enabled,weights,parents}));
 const prediction=planningDetails(pane,'Optional forecast');settingsToggle(prediction,'Enable forecast','Requires evidenced history and stable scope. Dates are never commitments.',plan.forecast.enabled,v=>planningSend(item,'forecast',{enabled:v}));
 prediction.append(uiElement('p',plan.forecast.available?plan.forecast.earliest+' to '+plan.forecast.latest:plan.forecast.reason,'setting-note'));
 if(plan.forecast.available)prediction.append(uiElement('p',plan.forecast.reason+' '+plan.forecast.assumptions,'setting-note'));
 const history=planningDetails(pane,'Why progress changed');for(const e of scope.scopeHistory)history.append(uiElement('p',shortDate(e.at)+' · '+e.reason+' '+(e.kind==='scope'?(e.beforeCount??0)+' → '+(e.afterCount??0)+' agreed tasks.':''),'setting-note'));
 if(!scope.scopeHistory.length)history.append(uiElement('p','No scope changes recorded yet.','setting-note'));
}

function renderAttention(pane){
 pane.append(uiElement('p','Questions, permissions, blockers and review work across projects. Dismissing a notice leaves its source request open.','setting-note'));
 const pending=planningCard(pane,'Needs attention'),archive=planningDetails(pane,'Dismissed and resolved history');
 for(const row of attentionState.entries){const box=planningCard(row.dismissed||row.resolvedAt?archive:pending,row.projectName+' · '+row.kind);box.classList.toggle('inbox-resolved',!!row.resolvedAt);box.append(uiElement('p',row.title),uiElement('p',row.action,'setting-note'),uiElement('p',shortDate(row.firstSeen)+(row.resolvedAt?' · no longer pending':''),'setting-note'));
  planningButton(box,'Open source',()=>{selectProject(row.selection);send({action:'select',selection:row.selection,autoFollow:false});closeSettings();render()}).disabled=!items.some(i=>i.id===row.selection);
  planningButton(box,row.dismissed?'Restore notice':'Dismiss notice',()=>attentionSend(row.dismissed?'restore':'dismiss',{entryId:row.id}));
 }
 if(!attentionState.entries.some(e=>!e.resolvedAt&&!e.dismissed))pending.append(uiElement('p','Nothing currently needs your attention.'));
 const mute=planningDetails(pane,'Mute by project');const seen=new Set();for(const item of items){if(!item.projectIdentity||seen.has(item.projectIdentity))continue;seen.add(item.projectIdentity);settingsToggle(mute,item.overallProgress?.name||item.title,'Keep requests in this inbox without interrupting.',attentionState.mutedProjects.includes(item.projectIdentity),v=>attentionSend(v?'mute':'unmute',{projectId:item.projectIdentity}))}
 const metrics=planningDetails(pane,'Local usefulness measures'),m=attentionState.metrics;
 metrics.append(uiElement('p',(m.notices||0)+' notices shown · '+(m.decisionsResolved||0)+' source requests resolved · '+(m.dismissals||0)+' dismissals · '+(m.mutes||0)+' project mutes · '+(m.restored||0)+' notices restored.','setting-note'));
 metrics.append(uiElement('p',m.understandingSamples?m.averageUnderstandingSeconds+' seconds average to your “I understand” click across '+m.understandingSamples+' checks.':'No measured understanding time yet. Open Milestones and mark when the status is clear.','setting-note'));
 metrics.append(uiElement('p',m.scope||'Private local measurements; no data is sent to an analytics service.','setting-note'));planningButton(metrics,'Reset local measurements',()=>attentionSend('resetMetrics'));
 if(m.notices)metrics.append(uiElement('p','Per shown actionable notice: '+(m.dismissRate||0).toFixed(2)+' dismissals and '+(m.muteRate||0).toFixed(2)+' mute actions. Repeat actions can make these ratios exceed 1.','setting-note'));
}

const baseRenderSettings=renderSettings;
renderSettings=function(){baseRenderSettings();if($('settingsLayer').hidden)return;const pane=$('settingsPane');
 if(settingsSection==='planning')renderPlanning(pane);
 if(settingsSection==='attention')renderAttention(pane);
 if(settingsSection==='projects')planningButton(pane,'Manage milestones and completion evidence',()=>openSettings('planning'));
 if(settingsSection==='general'){
  settingsChoice(pane,'Answer language','Project instructions take precedence.',sharedSettings.answerLanguage||'auto',[['auto','Match question'],['en','English'],['zh','中文']],v=>updateSetting('answerLanguage',v),true);
  settingsChoice(pane,'Initiative','Choose whether Motchi offers suggestions. Task sending is controlled in Agent roles.',sharedSettings.initiative||'suggest',[['asked','Answer what I ask'],['suggest','Suggest useful next steps']],v=>updateSetting('initiative',v),true);
  settingsChoice(pane,'Notifications','All requests remain available in Attention.',sharedSettings.notificationMode||'action',[['action','Only when I need to act'],['all','Activity and actionable requests'],['off','Inbox only']],v=>updateSetting('notificationMode',v),true);
  settingsToggle(pane,'Quiet hours','Uses this Mac’s local time. Requests remain in the inbox.',sharedSettings.quietHours,v=>updateSetting('quietHours',v),true);
  for(const [key,title] of [['quietStart','Quiet hours start'],['quietEnd','Quiet hours end']]){const input=uiElement('input');input.type='time';input.value=sharedSettings[key]||(key==='quietStart'?'22:00':'08:00');input.setAttribute('aria-label',title);input.onchange=()=>updateSetting(key,input.value);settingsRow(pane,title,'',input)}
  settingsChoice(pane,'Batch notices','Collect incoming requests before opening the popup.',String(sharedSettings.notificationBatchSeconds??30),[['0','Immediately'],['30','30 seconds'],['120','2 minutes'],['300','5 minutes']],v=>updateSetting('notificationBatchSeconds',Number(v)),true);
  const learned=planningDetails(pane,'Suggested preferences');for(const s of window.preferenceSuggestions||[]){const row=planningCard(learned,s.key+' → '+s.value);row.append(uiElement('p',s.count+' repeated corrections · '+s.status+(s.explicit?' · explicit setting currently takes precedence':''),'setting-note'));if(s.status==='suggested')for(const decision of ['accept','reject'])planningButton(row,decision==='accept'?'Apply as my setting':'Reject suggestion',()=>control('preferenceSuggestion',{suggestionId:s.id,decision}));}
  planningButton(learned,'Reset learned suggestions',()=>control('preferenceSuggestion',{decision:'reset'}));
 }
 if(settingsSection==='character'){
  planningText(pane,'Companion name',sharedSettings.characterName||'Motchi',v=>updateSetting('characterName',v));pane.append(uiElement('p','Display name only. Wake calls remain “Motchi” and “莫奇”.','setting-note'));
  settingsChoice(pane,'Temperament','Changes conversational phrasing, not permissions or facts.',sharedSettings.temperament||'friendly',[['friendly','Friendly'],['calm','Calm'],['direct','Direct']],v=>updateSetting('temperament',v),true);
  settingsChoice(pane,'Animation intensity','System Reduce Motion always takes precedence.',sharedSettings.animationIntensity||'normal',[['off','Off'],['subtle','Subtle'],['normal','Normal']],v=>updateSetting('animationIntensity',v),true);
 }
 refreshPlanningIdentity();
};

const baseOpenSettings=openSettings;
openSettings=function(section='general'){if(section==='planning'&&current()?.projectIdentity){planningVisit={id:crypto.randomUUID(),projectId:current().projectIdentity};attentionSend('opened',{projectId:planningVisit.projectId,operationId:planningVisit.id})}baseOpenSettings(section)};
const baseRender=render;
render=function(){baseRender();refreshPlanningIdentity()};
const baseReceive=window.receive;
window.receive=function(data){
 if(data.attentionInbox)attentionState=data.attentionInbox;
 if(data.suggestions)window.preferenceSuggestions=data.suggestions;
 if(data.type==='answer'&&['projectPlanning','attentionAction','preferenceSuggestion','workImpact'].includes(data.action)){
  const p=pending.get(String(data.requestId));pending.delete(String(data.requestId));if(p)controlBusy.delete(p.selection);
  const item=items.find(i=>i.id===(data.routedSelection||data.selection));if(item&&data.planning)item.planning=data.planning;
  if(data.settings)sharedSettings=data.settings;settingsError=data.error||'';
  if(data.action==='workImpact'){const draft=workDrafts.get(data.selection);if(draft?.operationId===data.operationId&&draft.text===data.draftText){draft.impact=data.impact;draft.impactText=data.error?null:data.draftText;if(data.expectedDestination)draft.expectedDestination=data.expectedDestination;if(data.error)draft.receipt='Impact review failed: '+data.error;saveWorkDrafts();renderWorkDraft()}}
  else {renderSettings();render();if(data.action==='projectPlanning'&&!data.error)send({action:'snapshot'})}return;
 }
 baseReceive(data);refreshPlanningIdentity();
};
function requestWorkImpact(draft){send({action:'workImpact',selection:draft.selection,text:draft.text,operationId:draft.operationId,requestId:'impact-'+(++nextId)})}
const baseOffer=offerWorkDraft;
offerWorkDraft=function(proposal,mode){baseOffer(proposal,mode);const draft=workDrafts.get(proposal?.selection||selected);if(draft?.status==='draft'&&!draft.impact)requestWorkImpact(draft)};
refreshPlanningIdentity();
