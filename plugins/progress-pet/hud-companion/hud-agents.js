/* Artwork identities adapted from Agent HUD, Apache-2.0. See HUD-THIRD-PARTY-NOTICES.txt.
 * Motchi grouping reads only supplied agent metadata, never names inferred from a project title. */
((root)=>{
  const names={codex:'Codex',claude:'Claude Code',cursor:'Cursor',openai:'ChatGPT',antigravity:'Antigravity',
    deepseek:'DeepSeek',grok:'Grok','grok-bot':'Grok Bot',opencode:'OpenCode',kimi:'Kimi',glm:'GLM',pi:'Pi',
    copilot:'GitHub Copilot',openclaw:'OpenClaw',hermes:'Hermes',zcode:'ZCode',codebuddy:'CodeBuddy',
    workbuddy:'WorkBuddy',qwen:'Qwen',qoder:'Qoder',devin:'Devin',minimax:'MiniMax',ark:'Volcengine Ark',
    kilo:'Kilo Code',mimocode:'MiMo Code',cline:'Cline','roo-code':'Roo Code',goose:'Goose',trae:'TRAE',droid:'Factory Droid'};
  const aliases={'claude-code':'claude',anthropic:'claude',chatgpt:'openai','codex-cli':'codex','openai-codex':'codex',
    'github-copilot':'copilot','grok-cli':'grok','opencode-go':'opencode','opencode-dark':'opencode',
    'qoder-cn':'qoder','qoder-work':'qoder',qoderwork:'qoder','qoder-dark':'qoder','trae-cn':'trae',
    'qwen-code':'qwen','cursor-agent':'cursor'};
  const files={codex:'chatgpt',openai:'chatgpt',kilo:'kilocode',mimocode:'xiaomimimo'};
  const templates=new Set(['grok','cursor','kimi','pi','copilot','hermes','zcode','kilo','mimocode','cline','roo-code','goose','trae']);
  const own=(value,key)=>Object.prototype.hasOwnProperty.call(value,key);
  function identify(item){
    let raw;
    if(item.agentSource)raw=item.agentSource;
    else if(item.agentConnected)raw=item.agentContext?.agent_id;
    else if(item.threadId||item.managedCodex||item.hookConnected||item.mochiConnected)raw='codex';
    if(typeof raw!=='string'||!raw.trim()||['mcp','motchi-ui'].includes(raw))return null;
    raw=raw.trim().slice(0,80);
    const normalized=raw.toLowerCase().replace(/[\s_]+/g,'-'),id=own(aliases,normalized)?aliases[normalized]:normalized;
    return {id,name:own(names,id)?names[id]:raw,file:own(names,id)&&id!=='droid'?(files[id]||id):null,
      tint:id==='codex'||id==='openai'?'#10a37f':templates.has(id)?'#f5f5f7':null};
  }
  function groups(items,selection){
    const byAgent=new Map(),seen=new Set();
    for(const item of items){
      if(seen.has(item.id))continue;seen.add(item.id);
      const agent=identify(item);if(!agent)continue;
      if(!byAgent.has(agent.id))byAgent.set(agent.id,{...agent,count:0,selected:false,attention:0,active:0});
      const group=byAgent.get(agent.id);group.count++;group.selected ||= item.id===selection;
      group.attention+=(item.questions?.length||0)+(item.approvals?.length||0);group.active+=Number(item.status==='active');
    }
    return [...byAgent.values()].sort((a,b)=>Number(b.selected)-Number(a.selected)||b.attention-a.attention||b.active-a.active||a.name.localeCompare(b.name));
  }
  const api={identify,groups};
  if(typeof module==='object'&&module.exports)module.exports=api;
  else root.MOTCHI_HUD_AGENTS=api;
})(globalThis);
