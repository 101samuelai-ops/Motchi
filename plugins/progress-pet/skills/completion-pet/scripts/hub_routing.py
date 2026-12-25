"""Shared Hub policy. Resolution never executes work or substitutes a coordinator.

Only the original native host supplies sessions. MCP callers can address live,
project-scoped cooperative mailboxes; they cannot manufacture native sessions.
"""
import json
import os
import re
import shutil
import time
from pathlib import Path
from agent_store import state
from agent_mailbox import COPILOT_REPLY_PREFIX, Mailbox
from role_profiles import DEFAULT_PROFILES, normalize_profiles

ROLES = tuple(DEFAULT_PROFILES)
ALIASES = {'developer':'coding', 'reviewer':'review', 'tester':'testing',
           'researcher':'research', 'planner':'planning', 'writer':'writing'}
KNOWN_AGENTS = {'codex', 'claude', 'claude-desktop', 'copilot', 'cursor', 'hermes', 'qwen', 'antigravity', 'deepseek', 'opencode'}
CLAUDE_DESKTOP_OFFLINE = (
    'Claude Desktop has no active Paper Plane mailbox for this project. '
    'Open the intended Claude Desktop chat and ask it to check its Motchi mailbox.'
)


def claude_cli_executable():
    for candidate in (
        shutil.which('claude'),
        str(Path.home() / '.local/bin/claude'),
        '/opt/homebrew/bin/claude',
        '/usr/local/bin/claude',
    ):
        if candidate and Path(candidate).is_file() and os.access(candidate, os.X_OK):
            return str(Path(candidate).absolute())
    return None


def codex_cli_executable():
    for candidate in (
        shutil.which('codex'),
        str(Path.home() / '.local/bin/codex'),
        '/opt/homebrew/bin/codex',
        '/usr/local/bin/codex',
    ):
        if candidate and Path(candidate).is_file() and os.access(candidate, os.X_OK):
            return str(Path(candidate).absolute())
    return None


def deepseek_cli_executable():
    for name in ('deepseek-harness', 'deepseek', 'dsh'):
        for candidate in (
            shutil.which(name),
            str(Path.home() / '.local/bin' / name),
            f'/opt/homebrew/bin/{name}',
            f'/usr/local/bin/{name}',
        ):
            if candidate and Path(candidate).is_file() and os.access(candidate, os.X_OK):
                return str(Path(candidate).absolute())
    return None


def command_text(text):
    """Normalize spoken addressing for intent only; delivery keeps literal text."""
    text = re.sub(r'^\s*(?:(?:(?:hey|hi|hello|你好|您好|嘿|嗨)[\s,，!！]*)?'
                  r'(?:motchi|mochi|莫奇|摩奇|莫琪|莫起)[\s,，:：!！]+)+', '', str(text), flags=re.I)
    text = re.sub(r'^(\s*(?:please\s+)?)help me\s+(?=ask\s)', r'\1', text, flags=re.I)
    text = re.sub(r'\bclaude[ \t]+desktop\b', 'claude-desktop', text, flags=re.I)
    return re.sub(r'\bclaude[ \t]+code\b', 'claude', text, flags=re.I)


def purpose(text):
    personal = re.search(
        r'\bmy (?:daily |work |personal )?(?:calendar|agenda|schedule|task list|to-do list|todo list|second brain|personal notes)\b'
        r'|^\s*(?:please\s+)?(?:schedule|book|move|reschedule|cancel)\s+(?:a |the |my )?(?:meeting|appointment|event)\b'
        r'|我的(?:日历|日程|待办|第二大脑)', command_text(text), re.I)
    if personal and not re.search(r'\b(?:build|implement|debug|code|refactor)\b|开发|实现|修复代码', text, re.I):
        return 'personal_assistant'
    for role, pattern in (('review',r'\breview\b|审查|评审'), ('testing',r'\btests?\b|\btesting\b|测试'),
            ('research',r'\bresearch\b|\binvestigate\b|调研|调查'),
            ('planning',r'\bplan\b|\bprioriti[sz]e\b|规划|计划'),
            ('writing',r'\bwrite\b|\bdocument\b|撰写|文案')):
        if re.search(pattern,text,re.I): return role
    return 'coding'


def role_key(value):
    return ALIASES.get(str(value).lower(), str(value).lower())


def explicit_agents(text, agents=()):
    # Topic mentions ("research Codex pricing") are data, never recipients.
    text=command_text(text)
    addressed=re.match(r'^\s*(?:please\s+)?(?:ask|tell|have|let)\s+([a-z0-9][a-z0-9_.-]{0,63})\s+to\s+',text,re.I)
    if addressed:return {addressed[1].lower()}
    known = KNOWN_AGENTS | set(agents)
    question = re.match(r'^\s*(?:please\s+)?ask\s+([a-z0-9][a-z0-9_.-]{0,63})\s+'
                        r'(?:what|which|who|when|where|why|whether|if|how)\s+\S', text, re.I)
    if question and question[1].lower() in known:
        return {question[1].lower()}
    addressed=re.match(r'^\s*(?:请|请你|请帮我|帮我|麻烦你|帮忙)*\s*'
        r'(?:(?:让|叫|交给|派给|分配给|发给|发送给|传给|转给|委派给|给)\s*|'
        r'把.{1,120}?(?:交给|发给|传给|派给)\s*)([a-z0-9][a-z0-9_.-]{0,63})',text,re.I)
    if addressed:return {addressed[1].lower()}
    named=set()
    for agent in known:
        if not agent:continue
        word=re.escape(agent)
        if (re.search(r'^\s*(?:please\s+)?'+word+r'\s*[,，:：]',text,re.I) or
            re.search(r'^\s*(?:please\s+)?use\s+'+word+r'\s+(?:to|for)\b',text,re.I) or
            re.search(r'\busing\s+'+word+r'(?![\w.-])',text,re.I) or
            re.search(r'\b(?:send|delegate|assign|give)\b.{0,120}?\bto\s+'+word+r'(?![\w.-])',text,re.I) or
            re.search(r'^(?:请|让|叫|交给)\s*'+word+r'(?![\w.-])',text,re.I)):
            named.add(agent)
    return named


class Routing:
    def __init__(self, store):
        self.store = store
        self.mail = Mailbox(store)
        with store.connect() as c:
            c.executescript('''
            CREATE TABLE IF NOT EXISTS hub_tasks(operation TEXT PRIMARY KEY,project TEXT,
                title TEXT,agent TEXT,purpose TEXT,target TEXT);
            CREATE TABLE IF NOT EXISTS hub_announcements(id TEXT PRIMARY KEY,operation TEXT,
                phase TEXT,source TEXT,body TEXT,evidence TEXT,visible INTEGER,created REAL,
                UNIQUE(operation,phase));
            CREATE TABLE IF NOT EXISTS hub_delivery_bindings(operation TEXT PRIMARY KEY,
                receipt_id TEXT NOT NULL,turn_id TEXT);
            ''')

    def accept_legacy(self, preferences):
        if isinstance(preferences,dict) and isinstance(preferences.get('agentRoles'),dict):
            roles=preferences['agentRoles']
            if self.store.setting('hub_legacy_roles')!=roles:self.store.setting('hub_legacy_roles',roles)

    def legacy_roles(self, legacy):
        return legacy if legacy is not None else (self.store.setting('hub_legacy_roles') or {})

    def settings(self, legacy=None, preferences=None):
        legacy=self.legacy_roles(legacy)
        saved = self.store.setting('hub_routing')
        if isinstance(saved,dict):
            defaults={**(self.store.setting('hub_notification_defaults') or {}),**(preferences or {})}
            profiles=normalize_profiles(saved.get('roleProfiles'))
            roles={role:saved.get('roles',{}).get(role,'hermes' if role=='personal_assistant' else '') for role in profiles}
            default_claude_mode = 'cli' if claude_cli_executable() else 'desktop'
            saved_modes = dict(saved.get('agentModes') or {}) if isinstance(saved.get('agentModes'), dict) else {}
            if 'claude' not in saved_modes:
                cm = saved.get('claudeMode') or default_claude_mode
                saved_modes['claude'] = 'cli' if cm == 'cli' else 'normal'
            return {
                'coordinator': self.store.setting('hub_first_host') or '',
                'model': '',
                'brainAgent': '',
                'brainProfile': '',
                'executionMode': 'smart_safety',
                'thinkingProfile': 'concise_senior',
                'thinkingStyle': '',
                'replyStyle': '',
                'globalAgentsMd': '',
                'voiceConfig': {
                    'enabled': True,
                    'autoSpeak': False,
                    'mode': 'design',
                    'language': 'en',
                    'voiceDesign': 'Warm, clear, upbeat companion voice with natural conversational pacing',
                    'studioUrl': 'http://127.0.0.1:8000',
                    'cloneSampleName': '',
                    'agentVoices': {},
                },
                'setupComplete': False,
                'notifyMonitoring': defaults.get('notifyMonitoring', True),
                'notifyTaskDone': defaults.get('notifyTaskDone', True),
                'autoDispatchTasks': defaults.get('autoDispatchTasks', True),
                'claudeMode': default_claude_mode,
                **saved,
                'agentModes': saved_modes,
                'roles': roles,
                'roleProfiles': profiles,
            }
        roles = {r:'' for r in ROLES}
        # Preserve arbitrary historical labels/metadata in their original stores.
        # A collision needs a new explicit choice, never a silent migration winner.
        candidates = {r:set() for r in ROLES}
        for name, agent in (self.store.setting('workbench_roles') or {}).items():
            key=role_key(name)
            if key in candidates and isinstance(agent,str) and agent: candidates[key].add(agent)
        for agent, row in (legacy or {}).items():
            if not isinstance(row,dict): continue
            for name in row.get('tasks',[]):
                key=role_key(name)
                if key in candidates: candidates[key].add(agent)
        for key, agents in candidates.items():
            if len(agents)==1: roles[key]=next(iter(agents))
        roles['personal_assistant']=roles['personal_assistant'] or 'hermes'
        defaults={**(self.store.setting('hub_notification_defaults') or {}),**(preferences or {})}
        default_claude_mode = 'cli' if claude_cli_executable() else 'desktop'
        return dict(coordinator=self.store.setting('hub_first_host') or '', model='',
                    brainAgent='', brainProfile='', executionMode='smart_safety',
                    thinkingProfile='concise_senior', thinkingStyle='', replyStyle='',
                    globalAgentsMd='',
                    voiceConfig={
                        'enabled': True, 'autoSpeak': False, 'mode': 'design',
                        'language': 'en', 'voiceDesign': 'Warm, clear, upbeat companion voice with natural conversational pacing',
                        'studioUrl': 'http://127.0.0.1:8000', 'cloneSampleName': '', 'agentVoices': {},
                    },
                    claudeMode=default_claude_mode,
                    agentModes={'claude': 'cli' if default_claude_mode == 'cli' else 'normal'},
                    setupComplete=False,roleProfiles=normalize_profiles(None),
                    roles=roles, notifyMonitoring=defaults.get('notifyMonitoring',True),
                    notifyTaskDone=defaults.get('notifyTaskDone',True),autoDispatchTasks=defaults.get('autoDispatchTasks',True))

    def notifications(self, native, patch=None):
        saved=self.store.setting('hub_routing')
        if not isinstance(saved,dict):
            flags={k:v for k,v in native.items() if k in ('notifyMonitoring','notifyTaskDone','autoDispatchTasks') and type(v) is bool}
            if flags and self.store.setting('hub_notification_defaults')!=flags:self.store.setting('hub_notification_defaults',flags)
            return native
        if patch:
            flags={k:v for k,v in patch.items() if k in ('notifyMonitoring','notifyTaskDone','autoDispatchTasks') and type(v) is bool}
            if flags:
                with self.store.connect() as c:
                    row=c.execute("SELECT value FROM settings WHERE key='hub_routing'").fetchone()
                    saved=json.loads(row['value']);saved.update(flags)
                    c.execute("UPDATE settings SET value=? WHERE key='hub_routing'",(json.dumps(saved),))
        return {**native,**{k:saved.get(k,native.get(k,True)) for k in ('notifyMonitoring','notifyTaskDone','autoDispatchTasks')}}

    def destinations(self, project, sessions=(), legacy=None, use_named=True):
        legacy=self.legacy_roles(legacy)
        path = Path(self.store.project(project)['path']).resolve()
        rows=[]
        for row in sessions or ():
            if not isinstance(row,dict) or row.get('reachable') is False: continue
            if str(row.get('state','')).lower() in ('offline','disconnected','retired'): continue
            agent=row.get('client') or row.get('source')
            if not isinstance(agent,str) or not self.store.agent_allowed(agent) or agent=='motchi': continue
            folder=row.get('project') or row.get('cwd')
            if not isinstance(folder,str) or not row.get('id'): continue
            if Path(folder).expanduser().resolve()!=path: continue
            if (legacy or {}).get(agent,{}).get('enabled') is False: continue
            rows.append(dict(kind='native', id=row['id'], project=project, agent=agent,
                             label=agent+' · '+str(row.get('title') or 'Chat')))
        for row in self.mail.list(project):
            if row['agent']=='motchi' or (legacy or {}).get(row['agent'],{}).get('enabled') is False: continue
            if row['agent']=='copilot' and row['conversation'].startswith(COPILOT_REPLY_PREFIX): continue
            rows.append(dict(kind='mailbox',id=row['id'],project=project,agent=row['agent'],
                             label=row['agent']+' · '+row['conversation']))
        return list({(r['kind'],r['id']):r for r in rows}.values())

    def snapshot(self, sessions=(), legacy=None, start_folders=None, preferences=None):
        legacy=self.legacy_roles(legacy)
        connected={r['agent'] for p in self.store.list_projects() for r in self.destinations(p['id'],sessions,legacy)}
        if preferences is not None:
            from local_hermes import available
            if available({**preferences,'agentRoles':legacy}):
                connected.add('hermes')
        if (legacy or {}).get('claude', {}).get('enabled') is not False and claude_cli_executable():
            connected.add('claude')
        if (legacy or {}).get('deepseek', {}).get('enabled') is not False and deepseek_cli_executable():
            connected.add('deepseek')
        # Connected native hosts can coordinate without a registered project yet.
        for row in sessions or ():
            if not isinstance(row,dict) or row.get('reachable') is False: continue
            if str(row.get('state','')).lower() in ('offline','disconnected','retired'): continue
            agent=row.get('client') or row.get('source')
            if self.store.agent_allowed(agent) and agent!='motchi' and (legacy or {}).get(agent,{}).get('enabled') is not False:
                connected.add(agent)
        for agent, offer in (start_folders or {}).items():
            if isinstance(offer,dict) and offer.get('folders') and self.store.agent_allowed(agent) and (legacy or {}).get(agent,{}).get('enabled') is not False:
                connected.add(agent)
        settings=self.settings(legacy,preferences)
        suggested={r:settings['roles'].get(r,'') for r in settings['roleProfiles']}
        ordered=sorted(connected)
        first=self.store.setting('hub_first_host')
        if first in ordered:ordered.remove(first);ordered.insert(0,first)
        if ordered and not suggested['coding']:suggested['coding']=ordered[0]
        if len(ordered)>1 and not suggested['review']:suggested['review']=next((agent for agent in ordered if agent!=suggested['coding']),'')
        if not self.store.setting('hub_routing') and not settings['coordinator'] and ordered:
            settings={**settings,'coordinator':ordered[0]}
        profiles_dir = Path.home() / '.hermes' / 'profiles'
        hermes_profiles = ['default'] + (sorted(p.name for p in profiles_dir.iterdir() if p.is_dir()) if profiles_dir.is_dir() else [])
        return {**settings, 'connectedAgents':sorted(connected),'suggestedRoles':suggested,
                'hermesProfiles': hermes_profiles,
                'standaloneProviders':sorted(set(connected) | {'codex','hermes','claude','antigravity','deepseek','cursor','opencode','claude-desktop'}),
                'modelSupport':'Motchi Brain can use any connected agent (Codex, Hermes profiles, Claude CLI/Desktop, Antigravity, DeepSeek Harness, Cursor, OpenCode).'}

    def configure(self, args):
        self.accept_legacy(args.get('legacySettings'))
        legacy=(args.get('legacySettings') or {}).get('agentRoles')
        before=self.store.setting('hub_routing')
        old=self.settings(legacy,args.get('legacySettings'))
        result={k:args.get(k,old.get(k,'')) for k in ('coordinator','model','brainAgent','brainProfile','executionMode','thinkingProfile','thinkingStyle','replyStyle','globalAgentsMd','claudeMode','setupComplete','roles','notifyMonitoring','notifyTaskDone','autoDispatchTasks')}
        if result.get('executionMode') not in ('smart_safety', 'full_access', 'manual_approval'):
            result['executionMode'] = 'smart_safety'
        if result.get('thinkingProfile') not in ('concise_senior', 'deep_planner', 'fast_helper', 'custom'):
            result['thinkingProfile'] = 'concise_senior'
        result['globalAgentsMd'] = str(result.get('globalAgentsMd') or '')[:8000]
        old_voice = old.get('voiceConfig') if isinstance(old.get('voiceConfig'), dict) else {}
        new_voice = args.get('voiceConfig') if isinstance(args.get('voiceConfig'), dict) else {}
        result['voiceConfig'] = {**old_voice, **new_voice}
        modes = dict(old.get('agentModes') or {}) if isinstance(old.get('agentModes'), dict) else {}
        if isinstance(args.get('agentModes'), dict):
            for ag, mode_val in args['agentModes'].items():
                if isinstance(ag, str) and self.store.agent_allowed(ag.lower()) and mode_val in ('normal', 'cli', 'both'):
                    modes[ag.lower()] = mode_val
        if 'claude' in modes and 'claudeMode' not in args:
            result['claudeMode'] = 'cli' if modes['claude'] in ('cli', 'both') else 'desktop'
        elif 'claudeMode' in args and args['claudeMode'] in ('cli', 'desktop') and 'claude' not in (args.get('agentModes') or {}):
            modes['claude'] = 'cli' if args['claudeMode'] == 'cli' else 'normal'
        if result.get('claudeMode') not in ('cli', 'desktop'):
            result['claudeMode'] = 'cli' if claude_cli_executable() else 'desktop'
        result['agentModes'] = modes
        patch=args.get('roleProfiles',{})
        if not isinstance(patch,dict) or any(not isinstance(profile,dict) for profile in patch.values()):
            raise ValueError('Choose valid role profiles.')
        profiles=normalize_profiles({**old['roleProfiles'],**{
            role:{**old['roleProfiles'].get(role,{}),**profile} for role,profile in patch.items()
        }})
        result['roleProfiles']=profiles
        for key in ('coordinator','model'):
            if not isinstance(result[key],str) or len(result[key])>200: raise ValueError('Invalid '+key+'.')
        if result['coordinator'] and not self.store.agent_allowed(result['coordinator']): raise ValueError('Invalid coordinator.')
        if result['model'] and not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_./:@+-]{0,199}',result['model']): raise ValueError('Invalid model identifier.')
        for key in ('setupComplete','notifyMonitoring','notifyTaskDone','autoDispatchTasks'):
            if type(result[key]) is not bool: raise ValueError('Invalid '+key+'.')
        if not isinstance(result['roles'],dict) or set(result['roles'])-set(profiles): raise ValueError('Choose a supported task role.')
        result['roles']={role:result['roles'].get(role,old['roles'].get(role,'')) for role in profiles}
        connected=self.snapshot(args.get('sessions',()),legacy,args.get('startFolders'),args.get('legacySettings'))['connectedAgents']
        for role,agent in result['roles'].items():
            if not isinstance(agent,str) or (agent and not self.store.agent_allowed(agent)): raise ValueError('Invalid role agent.')
            if agent and agent not in connected and agent!=old['roles'].get(role): raise ValueError('Connect '+agent+' before assigning '+role+'.')
        if result['coordinator'] and result['coordinator'] not in connected and result['coordinator']!=old['coordinator']:
            raise ValueError('Connect the coordinator first.')
        if result['coordinator']!='codex' and 'model' not in args:
            result['model']=''
        if result['model'] and result['coordinator']!='codex':
            raise ValueError('Standalone model selection is supported for Codex only. Other coordinators use their own MCP host model.')
        with self.store.connect() as db:
            row=db.execute("SELECT value FROM settings WHERE key='hub_routing'").fetchone()
            if (json.loads(row['value']) if row else None)!=before:
                raise ValueError('Another settings save completed first. Try saving your edits again.')
            db.execute("INSERT INTO settings VALUES('hub_routing',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                       (json.dumps(result,ensure_ascii=False),))
        return self.snapshot(args.get('sessions',()),legacy,args.get('startFolders'),args.get('legacySettings'))

    def role_for(self,text,role=None,settings=None):
        profiles=(settings if settings is not None else self.settings())['roleProfiles']
        if role:
            key=role_key(role)
            if key in profiles:return key
            named=[key for key,profile in profiles.items() if profile['name'].casefold()==str(role).strip().casefold()]
            if len(named)==1:return named[0]
            raise ValueError('Choose a supported task role.')
        addressed=re.match(r'^\s*(?:for|role)\b\s*[:：]?\s*([^:：\n]+)[:：]',command_text(text),re.I)
        if addressed:
            named=[key for key,profile in profiles.items() if profile['name'].casefold()==addressed[1].strip().casefold()]
            if len(named)==1:return named[0]
            raise ValueError('That role is unavailable. Choose a saved role before sending.')
        return purpose(text)

    def with_role_prompt(self,role,text,profiles=None):
        profile=(self.settings()['roleProfiles'] if profiles is None else profiles).get(role)
        if not profile or not profile['promptEnabled']:return text
        return f"Motchi role: {profile['name']}\n{profile['prompt']}\n\nTask handoff:\n{text}"

    @staticmethod
    def with_plan_request(instruction):
        guidance = (
            '\n\nIf Motchi publish_plan is available, post your checklist at the start and update it as steps change. '
            'Keep the exact project and conversation. For an acknowledged cooperative Paper Plane, use its message ID '
            'as both run_id and delivery_id. For native tasks, use the actual turn ID. '
            'Supply a remaining-time range only with a concrete basis.'
        )
        return instruction + guidance if len(instruction) + len(guidance) <= 8000 else instruction

    def resolve(self, project, text, *, role=None, agent=None, target=None, sessions=(), legacy=None, use_named=True):
        legacy=self.legacy_roles(legacy)
        text=state.text(text,'instruction',8000)
        settings=self.settings(legacy)
        role=self.role_for(text,role,settings)
        candidates=self.destinations(project,sessions,legacy)
        if target:
            if not isinstance(target,dict): raise ValueError('Choose an exact destination.')
            if target.get('project') and target['project']!=project:
                return dict(status='unavailable',reason='That exact destination belongs to another project. Nothing was sent.')
            matches=[r for r in candidates if r['id']==target.get('id') and r['kind']==target.get('kind')]
            if target.get('agent'):matches=[r for r in matches if r['agent']==target['agent']]
            if agent: matches=[r for r in matches if r['agent']==agent]
            if len(matches)!=1:
                reason = (CLAUDE_DESKTOP_OFFLINE if target.get('kind') == 'mailbox' and (target.get('agent') or agent) == 'claude-desktop'
                          else 'That exact destination is offline or belongs to another project. Nothing was sent.')
                return dict(status='unavailable',reason=reason)
            candidates=matches;agent=matches[0]['agent']
        else:
            named=explicit_agents(text,set(settings['roles'].values())|{r['agent'] for r in candidates}) if use_named else set()
            if not agent and len(named)>1:
                return dict(status='needs_choice',reason='Several agents are named. Choose the task recipient.',choices=candidates)
            agent=agent or next(iter(named),None) or settings['roles'].get(role)
            if not agent:
                return dict(status='needs_choice',reason='Assign an agent for '+role+' or choose a recipient. Nothing was sent.',choices=candidates)
            if not self.store.agent_allowed(agent): raise ValueError('Invalid task agent.')
            candidates=[r for r in candidates if r['agent']==agent]
        if not candidates:
            reason = CLAUDE_DESKTOP_OFFLINE if agent == 'claude-desktop' else agent+' is offline or disabled for this project. Nothing was sent.'
            return dict(status='unavailable',reason=reason)
        if len(candidates)>1: return dict(status='needs_choice',reason='Choose the exact '+agent+' chat for this task.',choices=candidates)
        return dict(status='ready',target=candidates[0],agent=agent,purpose=role)

    def remember(self, operation, project, text, agent, purpose, target, explicit=False):
        title=' '.join(text.split())[:160]
        values=(operation,project,title,agent,purpose,json.dumps(dict(target,explicit=bool(explicit)),sort_keys=True))
        with self.store.connect() as c:
            old=c.execute('SELECT * FROM hub_tasks WHERE operation=?',(operation,)).fetchone()
            if old and tuple(old)!=values: raise ValueError('Task operation identity conflict.')
            c.execute('INSERT OR IGNORE INTO hub_tasks VALUES(?,?,?,?,?,?)',values)
        return dict(title=title,agent=agent,purpose=purpose,project=project)

    def validate_claim(self, task, text, args):
        target=json.loads(task['target'])
        if target.get('kind')=='local_hermes':
            from local_hermes import available
            preferences=args.get('legacySettings') or {}
            legacy=preferences.get('agentRoles') or {}
            assigned=self.settings(legacy)['roles'].get(task['purpose'])
            if (not available(preferences) or legacy.get('hermes',{}).get('enabled') is False or
                (not target.get('explicit') and assigned!='hermes')):
                raise ValueError('The Hermes desktop connection or role changed. Your task remains a draft.')
            return
        if target.get('newSession'):
            if not self.new_target_available(target,args):raise ValueError('The original new-chat connection changed. Nothing was sent.')
            return
        result=self.resolve(task['project'],text,role=task['purpose'],
            target=target if target.get('explicit') else None,
            sessions=args.get('sessions',()),legacy=(args.get('legacySettings') or {}).get('agentRoles'))
        if result['status']!='ready' or result['agent']!=task['agent'] or any(result['target'][k]!=target[k] for k in ('kind','id','project')):
            raise ValueError('The task assignment or connection changed. Your draft is saved; choose its recipient again before sending.')

    def new_target_available(self,target,args):
        agent=target.get('agent')
        return bool(agent in ('codex','claude','antigravity') and target.get('folder')==self.store.project(target['project'])['path'] and
            ((args.get('legacySettings') or {}).get('agentRoles') or {}).get(agent,{}).get('enabled') is not False and
            any(isinstance(folder,str) and Path(folder).expanduser().resolve()==Path(target['folder']).resolve()
                for folder in (args.get('startFolders') or {}).get(agent,{}).get('folders',[])))

    def task(self, operation):
        with self.store.connect() as c:
            row=c.execute('SELECT * FROM hub_tasks WHERE operation=?',(operation,)).fetchone()
        return dict(row) if row else None

    def announce(self, operation, phase, title, agent, purpose, evidence):
        if phase not in ('monitoring','sent','finished','turn-ended'): raise ValueError('Invalid lifecycle phase.')
        if not evidence: return
        preferences=self.settings()
        enabled=preferences['notifyTaskDone'] if phase in ('finished','turn-ended') else preferences['notifyMonitoring']
        body={'monitoring':f'Motchi is monitoring {title}', 'sent':f'{title} sent to {agent} for {purpose} · queued delivery is not execution',
              'finished':f'{title} is finished','turn-ended':f'{title} · agent turn ended'}[phase]
        with self.store.connect() as c:
            c.execute('INSERT OR IGNORE INTO hub_announcements VALUES(?,?,?,?,?,?,?,?)',
                ('hub:'+state.digest([operation,phase])[:32],operation,phase,agent,body,json.dumps(evidence),int(enabled),time.time()))

    def delivery(self, operation, receipt):
        task=self.task(operation)
        if not task:return True
        status=receipt.get('state',receipt.get('status'))
        identity=receipt.get('id') or receipt.get('messageId')
        turn=receipt.get('turnId')
        observed=receipt.get('turnEvidence') or {}
        destination=json.loads(task['target'])
        attested=(isinstance(observed,dict) and observed.get('kind')=='transcript/turn-ended' and
            observed.get('messageId')==identity and observed.get('turnId')==turn and isinstance(turn,str) and bool(turn) and
            isinstance(observed.get('to'),dict) and isinstance(receipt.get('to'),dict) and
            all(observed['to'].get(key)==receipt['to'].get(key) for key in ('client','sessionId')) and
            destination.get('kind')=='native' and receipt['to'].get('client')==task['agent'] and
            receipt['to'].get('sessionId')==destination.get('id'))
        if isinstance(observed,dict) and observed.get('kind')=='transcript/turn-ended' and not attested:return False
        binding=None
        if isinstance(identity,str) and identity and status in ('queued','taken','started','received','replied','done'):
            with self.store.connect() as c:
                binding=c.execute('SELECT * FROM hub_delivery_bindings WHERE operation=?',(operation,)).fetchone()
                if binding and (binding['receipt_id']!=identity or
                        (turn and binding['turn_id'] and binding['turn_id']!=turn)):
                    return False
                if not binding and (status!='done' or attested):
                    c.execute('INSERT INTO hub_delivery_bindings VALUES(?,?,?)',(operation,identity,turn if status in ('taken','started') or attested else None))
                elif binding and not binding['turn_id'] and turn and (status in ('taken','started') or attested):
                    c.execute('UPDATE hub_delivery_bindings SET turn_id=? WHERE operation=?',(turn,operation))
                binding=c.execute('SELECT * FROM hub_delivery_bindings WHERE operation=?',(operation,)).fetchone()
        evidence={'receipt':receipt,'task':task['title'],'agent':task['agent'],'purpose':task['purpose'],'project_id':task['project']}
        if binding and status in ('queued','taken','started','received','replied','done'):
            self.announce(operation,'sent',task['title'],task['agent'],task['purpose'],evidence)
        if binding and status in ('taken','started'):
            self.announce(operation,'monitoring',task['title'],task['agent'],task['purpose'],evidence)
        if binding and status=='done' and attested:
            self.announce(operation,'turn-ended',task['title'],task['agent'],task['purpose'],evidence)
        completion=receipt.get('completionEvidence') or {}
        if binding and binding['turn_id'] and binding['turn_id']==turn and status=='done' and completion.get('kind')=='turn/completed' and completion.get('status')=='completed':
            self.announce(operation,'finished',task['title'],task['agent'],task['purpose'],evidence)
        return True

    def plan(self,args):
        steps=args.get('steps',[])
        if not steps:return
        key=tuple(args[k] for k in ('project_id','agent_id','conversation_id','run_id'))
        with self.store.connect() as c:
            routed=c.execute('''SELECT t.operation,t.title,t.purpose FROM run_progress p
                JOIN hub_delivery_bindings b ON b.receipt_id=p.delivery
                JOIN hub_tasks t ON t.operation=b.operation AND t.project=p.project AND t.agent=p.agent
                WHERE p.project=? AND p.agent=? AND p.conversation=? AND p.run=?''',key).fetchone()
        operation=routed['operation'] if routed else 'plan:'+state.digest(key)[:32]
        title=routed['title'] if routed else str(args.get('title') or steps[0]['title'])[:160]
        purpose=routed['purpose'] if routed else 'task'
        evidence={k:args.get(k) for k in ('project_id','agent_id','conversation_id','run_id','event_id','sequence','status','steps')}
        if args.get('status','active')=='active': self.announce(operation,'monitoring',title,args['agent_id'],purpose,evidence)
        if args.get('status')=='finished' and all(s.get('status')=='completed' for s in steps):
            self.announce(operation,'finished',title,args['agent_id'],purpose,evidence)

    def messages(self):
        from datetime import datetime, timezone
        with self.store.connect() as c:
            return [dict(id=r['id'],kind='hub-lifecycle',source=r['source'],message=r['body'],phase=r['phase'],islandAlert=bool(r['visible']),
                         evidence=json.loads(r['evidence']),at=datetime.fromtimestamp(r['created'],timezone.utc).isoformat())
                    for r in c.execute('SELECT * FROM hub_announcements ORDER BY created DESC LIMIT 60')]

    def passive_messages(self, messages, preferences, policy):
        from datetime import datetime
        import hashlib
        settings=self.notifications(preferences)
        minute=datetime.now().strftime('%H:%M')
        start,end=settings.get('quietStart','22:00'),settings.get('quietEnd','08:00')
        quiet=settings.get('quietHours',False) and ((start<=minute<end) if start<end else (minute>=start or minute<end) if start!=end else True)
        result=[]
        for message in messages:
            row=dict(message);project=row.get('project') or row.get('evidence',{}).get('project_id')
            muted=False
            if project:
                try:
                    path=self.store.project(project)['path']
                    row['projectIdentity']=hashlib.sha256(str(Path(path).resolve()).encode()).hexdigest()[:24]
                    muted=row['projectIdentity'] in policy.get('mutedProjects',[])
                except ValueError:muted=True
            flag='notifyTaskDone' if row.get('phase') in ('finished','turn-ended') else 'notifyMonitoring'
            row['islandAlert']=bool(row.get('islandAlert',True) and not quiet and not muted and settings.get('notificationMode','action')!='off' and
                (row.get('kind')!='hub-lifecycle' or settings.get(flag,True)))
            result.append(row)
        return result

    def native_notices(self, settings, notifications, project_key):
        """Native's existing passive feed, with its original per-project policy."""
        with self.store.connect() as c:
            rows=[dict(r) for r in c.execute('SELECT a.*,t.project AS task_project,t.title AS task_title FROM hub_announcements a LEFT JOIN hub_tasks t ON t.operation=a.operation ORDER BY a.created DESC LIMIT 60')]
        result=[]
        for row in rows:
            evidence=json.loads(row['evidence'])
            project=row['task_project'] or evidence.get('project_id')
            muted=False
            if project:
                try:muted=project_key(self.store.project(project)['path']) in notifications.get('mutedProjects',[])
                except ValueError:muted=True
            title=row['task_title'] or evidence.get('task') or next((s.get('title') for s in evidence.get('steps',[]) if s.get('title')),None) or 'Agent task'
            flag='notifyTaskDone' if row['phase'] in ('finished','turn-ended') else 'notifyMonitoring'
            allowed=bool(row['visible'] and settings.get(flag,True) and not notifications.get('quiet',False) and
                         settings.get('notificationMode','action')!='off' and not muted)
            result.append(dict(id=row['id'],kind='hub-lifecycle',agentSource=row['source'],
                agentName={'codex':'Codex','copilot':'Copilot','claude':'Claude','hermes':'Hermes'}.get(row['source'],row['source']),
                title=title,message=row['body'],at=row['created'],islandAlert=allowed,evidence=evidence))
        return result
