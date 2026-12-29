"""Calibrated conversation coordination, Hermes-first reads, folder confirmation, and Orchestra linking.

All decisions preserve native host approvals, ask-before-mkdir safety, explicit
discovered vs reachable vs authorized route truth, and durable SQLite idempotency.
"""
import json
import os
from pathlib import Path
import re
import time
import uuid

from agent_mailbox import COPILOT_REPLY_PREFIX, Mailbox
from agent_store import state
from agent_wake import AgentWake, capabilities as wake_capabilities
from hub_routing import KNOWN_AGENTS, command_text, explicit_agents, purpose
import local_hermes
import project_discussion as discussion

CONFIDENCE_THRESHOLD = 0.90
PENDING_TTL_SECONDS = 600

PERSONAL_SOURCE_PATTERNS = (
    (re.compile(r'\bschool\s*42\b|\b42\s*(?:cursus|intra(?:net)?|projects?)\b|(?<!\w)42\s*项目', re.I), 'school42', 'School 42 records'),
    (re.compile(r'\b(?:outlook|gmail|inbox|unread\s+emails?|my\s+emails?)\b|(?:我的)?(?:未读)?邮件', re.I), 'email', 'personal email'),
    (re.compile(r'\b(?:second\s+brain|personal\s+notes?|my\s+notes?|obsidian|notion)\b|个人笔记|第二大脑', re.I), 'personal_notes', 'personal notes'),
)

CALENDAR_AMBIGUOUS_RE = re.compile(
    r'\b(?:my\s+(?:calendar|schedule|agenda)|calendar\b|what.{0,20}on\s+my\s+(?:calendar|schedule)|meetings?\s+today)\b|(?:我的)?(?:日历|日程)',
    re.I,
)
CALENDAR_QUALIFIED_RE = re.compile(
    r'\b(?:work|personal|home|private|family|school\s*42|team|company)\s+(?:calendar|schedule|agenda)\b|工作(?:日历|日程)|个人(?:日历|日程)|私人(?:日历|日程)',
    re.I,
)

LINK_FOLLOWUP_RE = re.compile(
    r'^\s*(?:can\s+(?:we|you)\s+|could\s+(?:we|you)\s+|please\s+)?'
    r'(?:link|connect|reconnect|attach|check|retry)\s+(?:to|with)?\s*'
    r'([a-z0-9][a-z0-9_.-]{0,63})\b(?:\s+right\s+now|\s+now)?[\s?!.。？！]*$'
    r'|^\s*(?:is|are)\s+([a-z0-9][a-z0-9_.-]{0,63})\s+(?:linked|connected|reachable|online|ready)(?:\s+right\s+now|\s+now)?[\s?!.。？！]*$'
    r'|^\s*(?:现在)?(?:能|可以|帮我)?(?:连接|连上|关联|接入|检查)\s*([a-z0-9][a-z0-9_.-]{0,63})\s*(?:吗|了吗|一下|现在)?[\s?!.。？！]*$',
    re.I,
)

FOLDER_CREATION_RE = re.compile(
    r'^\s*(?:please\s+|can\s+you\s+|could\s+you\s+|help\s+me\s+)?'
    r'(?:create|make|set\s*up|initialize|init|new)\s+'
    r'(?:a\s+|an\s+)?(?:new\s+)?(?:project\s+)?(?:folder|directory|project)'
    r'(?:\s+(?:called|named|for))?(?:\s+([^\n]+?))?\s*[?!.。？！]*$'
    r'|^\s*(?:请|帮我|麻烦)?(?:创建|新建)(?:一个)?(?:新的)?(?:项目)?(?:文件夹|目录|项目)'
    r'(?:[，,\s]*(?:叫|名叫|名为|名称(?:为|是)?)\s*([^\n]+?))?\s*[?!.。？！]*$',
    re.I,
)

ORCHESTRA_HINT_RE = re.compile(
    r'^\s*@team\b|\borchestra\b|\bmulti[- ]role\b|\bwith\s+review\s+and\s+(?:testing|verification)\b'
    r'|\bplan,\s*(?:implement|build|code).{0,60}\breview|\bteam\s+workflow\b|团队协作|多角色协作|编排团队',
    re.I,
)

CONFIRM_RE = re.compile(
    r'^\s*(?:yes|yep|yeah|ok|okay|sure|confirm|confirmed|go\s+ahead|create(?:\s+it|\s+folder|\s+project)?|proceed|do\s+it|send(?:\s+task)?|start(?:\s+task)?|请继续|确认|创建|同意|好的|好|行|是|发送|开始)\s*[.!。！]*$',
    re.I,
)
CANCEL_RE = re.compile(
    r'^\s*(?:no|nope|cancel|never\s*mind|abort|stop|forget\s+it|don\'t|do\s+not|取消|算了|不要|不用了)\s*[.!。！]*$',
    re.I,
)
CODEX_FALLBACK_RE = re.compile(
    r'^\s*(?:ask\s+codex(?:\s+instead)?|use\s+codex|codex(?:\s+instead)?|用\s*codex|让\s*codex\s*回答)\s*[.!。！]*$',
    re.I,
)
WEAK_PERSONAL_CUE_RE = re.compile(
    r'\b(?:42\b|remaining\s+projects?|what\s+projects?\s+(?:are\s+left|remain)|which\s+projects?\s+(?:are\s+left|remain)|unread|emails?|inbox)\b'
    r'|还剩(?:什么|哪些)?项目|没做完的项目',
    re.I,
)

PROJECT_CONTINUE_RE = re.compile(
    r'\b(?:continue\s+(?:editing|working\s+on|developing|building|on)|resume\s+(?:editing|working\s+on)|'
    r'edit\s+(?:the\s+)?project|work\s+on\s+(?:the\s+)?project|switch\s+to\s+.{1,60}?\s+(?:and|to)\s+|'
    r'open\s+.{1,60}?\s+and\s+(?:edit|fix|add|update|implement|build|refactor|change|write|run))\b'
    r'|继续(?:编辑|开发|修改|处理|做)|切换到.{1,40}(?:并|去)(?:编辑|修改|实现|修复|开发)|在.{1,40}(?:里|中)(?:继续)?(?:编辑|修改|实现|修复)',
    re.I,
)

MARK_TASK_RE = re.compile(
    r'^\s*(?:please\s+)?(?:mark|set)\s+(?:checklist\s+)?(?:task\s+)?["\'“]?(.+?)["\'”]?\s+'
    r'(?:as|to)\s+(done|completed|complete|in[ _-]?progress|pending|todo|blocked)'
    r'(?:\s+(?:in|for|on)\s+(.+?))?\s*[.!。！]*$'
    r'|^\s*(?:请|帮我)?把(?:任务|清单项)?\s*["\'“]?(.+?)["\'”]?\s*(?:标记为|设为|改成)\s*'
    r'(已完成|完成|进行中|待办|阻塞)(?:\s*[（(]?(?:在|项目)\s*(.+?)[）)]?)?\s*[.!。！]*$',
    re.I,
)

UNDO_CHECKLIST_RE = re.compile(
    r'^\s*(?:please\s+)?undo\s+(?:the\s+)?(?:last\s+)?checklist\s+(?:change|update|edit)(?:\s+(?:in|for|on)\s+(.+?))?\s*[.!。！]*$'
    r'|^\s*(?:请|帮我)?撤销(?:上一次|最近一次)?清单(?:修改|变更|更新)(?:\s*(?:在|项目)\s*(.+?))?\s*[.!。！]*$',
    re.I,
)

SAVE_COMMENT_RE = re.compile(
    r'^\s*(?:please\s+)?save\s+(?:a\s+)?(?:private\s+)?(?:note|comment)(?:\s+(?:in|for|on)\s+([^:：\n]+?))?\s*[:：]\s*(.+?)\s*$'
    r'|^\s*(?:请|帮我)?(?:保存|添加)(?:一条)?(?:项目)?(?:备注|评论)(?:\s*(?:到|在)\s*([^:：\n]+?))?\s*[:：]\s*(.+?)\s*$',
    re.I | re.S,
)

_STATUS_MAP = {
    'done': 'completed',
    'completed': 'completed',
    'complete': 'completed',
    '已完成': 'completed',
    '完成': 'completed',
    'in progress': 'in_progress',
    'in_progress': 'in_progress',
    'in-progress': 'in_progress',
    '进行中': 'in_progress',
    'pending': 'pending',
    'todo': 'pending',
    '待办': 'pending',
    'blocked': 'blocked',
    '阻塞': 'blocked',
}


def _normalize_agent_name(raw):
    value = command_text(raw or '').strip().lower()
    if value in ('claude code', 'claude-code'):
        return 'claude'
    if value in ('claude desktop',):
        return 'claude-desktop'
    return value


def _ensure_tables(store):
    with store.connect() as db:
        db.executescript(
            '''
            CREATE TABLE IF NOT EXISTS chat_coordination_pending(
                token TEXT PRIMARY KEY,
                thread TEXT NOT NULL,
                kind TEXT NOT NULL,
                question TEXT NOT NULL,
                payload TEXT NOT NULL,
                result TEXT NOT NULL DEFAULT '{}',
                status TEXT NOT NULL,
                created REAL NOT NULL,
                expires REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS chat_coord_thread ON chat_coordination_pending(thread, status, created);
            CREATE TABLE IF NOT EXISTS chat_project_threads(
                project_id TEXT PRIMARY KEY,
                thread_id TEXT NOT NULL,
                agent TEXT NOT NULL DEFAULT 'motchi',
                updated REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS chat_project_transitions(
                operation_id TEXT PRIMARY KEY,
                source_thread TEXT NOT NULL,
                source_turn_id TEXT NOT NULL,
                target_project_id TEXT NOT NULL,
                target_thread TEXT NOT NULL,
                target_agent TEXT NOT NULL,
                target_turn_id TEXT NOT NULL,
                request_text TEXT NOT NULL,
                status TEXT NOT NULL,
                result TEXT NOT NULL DEFAULT '{}',
                created REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS chat_scoped_actions(
                operation_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                result TEXT NOT NULL DEFAULT '{}',
                created REAL NOT NULL
            );
            '''
        )


def remember_project_thread(chat_store, project_id, thread_id, agent='motchi'):
    if not project_id or not thread_id or thread_id == 'motchi-general-chat':
        return
    _ensure_tables(chat_store)
    with chat_store.connect() as db:
        db.execute(
            '''INSERT INTO chat_project_threads(project_id, thread_id, agent, updated)
               VALUES(?,?,?,?)
               ON CONFLICT(project_id) DO UPDATE SET thread_id=excluded.thread_id, agent=excluded.agent, updated=excluded.updated''',
            (project_id, thread_id, agent or 'motchi', time.time()),
        )


def resolve_project_thread(chat_store, project_id, known_threads=None):
    _ensure_tables(chat_store)
    with chat_store.connect() as db:
        row = db.execute('SELECT thread_id FROM chat_project_threads WHERE project_id=?', (project_id,)).fetchone()
    if row and row['thread_id']:
        return row['thread_id']
    if isinstance(known_threads, dict):
        supplied = known_threads.get(project_id)
        if isinstance(supplied, str) and supplied.strip() and supplied.strip() != 'motchi-general-chat':
            remember_project_thread(chat_store, project_id, supplied.strip())
            return supplied.strip()
    thread_id = f'project-chat:{project_id}'
    remember_project_thread(chat_store, project_id, thread_id)
    return thread_id


def _match_projects_in_text(store, text, *, include_general=False):
    raw = str(text or '')
    if not raw.strip():
        return []
    low = raw.casefold()
    matches = []
    for proj in store.list_projects():
        name = str(proj.get('name') or '').strip()
        if not name or len(name) < 2:
            continue
        if not include_general and name.casefold() == 'general tasks':
            continue
        folded = name.casefold()
        is_ascii = all(ord(ch) < 128 for ch in folded)
        if is_ascii:
            pattern = rf'(?<![a-z0-9_]){re.escape(folded)}(?![a-z0-9_])'
            if re.search(pattern, low):
                matches.append(proj)
        else:
            if folded in low:
                matches.append(proj)
    # Remove shorter project names that are strict substrings of a longer matched project name.
    if len(matches) > 1:
        names = [m['name'].casefold() for m in matches]
        filtered = [
            m for m in matches
            if not any(other != m['name'].casefold() and m['name'].casefold() in other for other in names)
        ]
        if filtered:
            matches = filtered
    return matches


def detect_inline_project_link(store, chat_store, question, project_id=None, project_threads=None):
    """Return a navigation-only project link when a General Chat read references one registered project."""
    if project_id:
        return None
    matches = _match_projects_in_text(store, question)
    if len(matches) != 1:
        return None
    proj = matches[0]
    return {
        'projectId': proj['id'],
        'projectName': proj['name'],
        'projectPath': proj['path'],
        'threadId': resolve_project_thread(chat_store, proj['id'], project_threads),
    }


def _general_tasks_project_id(store):
    path = store.folder.parent / 'Projects' / 'General tasks'
    if path.exists():
        canon = os.path.normcase(str(path.resolve()))
        with store.connect() as db:
            row = db.execute('SELECT id FROM projects WHERE path=?', (canon,)).fetchone()
            if row:
                return row['id']
    for proj in store.list_projects():
        if proj.get('name', '').strip().casefold() == 'general tasks':
            return proj['id']
    return None


def _path_is_within(folder_canon, root_canon):
    if not folder_canon or not root_canon:
        return False
    target = Path(folder_canon)
    root = Path(root_canon)
    return target == root or root in target.parents


def _agent_label(agent):
    return {
        'claude-desktop': 'Claude Desktop',
        'opencode': 'OpenCode',
        'codex': 'Codex',
        'antigravity': 'Antigravity',
        'hermes': 'Hermes',
        'claude': 'Claude Code',
        'copilot': 'Copilot',
        'cursor': 'Cursor',
    }.get(agent, agent.capitalize())


def _matching_native_sessions(sessions, agent, project_path, non_general_paths):
    for row in sessions or ():
        if not isinstance(row, dict):
            continue
        if _normalize_agent_name(row.get('client') or row.get('source') or '') != agent:
            continue
        if row.get('reachable') is False or str(row.get('state', '')).lower() in ('offline', 'disconnected', 'retired'):
            continue
        folder = row.get('project') or row.get('cwd')
        if isinstance(folder, str) and (project_path or folder.strip()):
            try:
                canonical_folder = os.path.normcase(str(Path(folder).expanduser().resolve()))
            except OSError:
                canonical_folder = None
        else:
            canonical_folder = None
        if project_path and canonical_folder != project_path:
            continue
        # General Chat must not select a session inside another registered project.
        if not project_path and any(_path_is_within(canonical_folder, root) for root in non_general_paths):
            continue
        yield row


def _eligible_direct_destinations(store, routing, agent, *, project_id=None, sessions=(), preferences=None):
    """Return validated live destinations (cooperative mailboxes + native sessions) for a direct agent conversation."""
    agent = _normalize_agent_name(agent)
    preferences = preferences or {}
    legacy = routing.legacy_roles(preferences.get('agentRoles'))
    if (legacy or {}).get(agent, {}).get('enabled') is False:
        return [], None, f'{_agent_label(agent)} is disabled in Motchi Hub settings.'

    project_path = None
    if project_id:
        proj = store.project(project_id)
        project_path = proj['path']

    mail = Mailbox(store)
    cap = next((c for c in wake_capabilities({'sessions': sessions}) if c['agent'] == agent), None)
    general_id = None if project_id else _general_tasks_project_id(store)
    if project_id:
        projects = [store.project(project_id)]
    elif general_id:
        projects = [store.project(general_id)]
    else:
        projects = []

    mailboxes = []
    seen_mb = set()
    match_agents = ('claude', 'claude-desktop') if agent == 'claude' else (agent,)
    for proj in projects:
        for row in mail.list(proj['id']):
            if row['agent'] not in match_agents or row['id'] in seen_mb:
                continue
            if agent == 'copilot' and row['conversation'].startswith(COPILOT_REPLY_PREFIX):
                continue
            seen_mb.add(row['id'])
            mailboxes.append({
                'kind': 'mailbox',
                'id': row['id'],
                'agent': agent,
                'rawAgent': row['agent'],
                'project': row['project'],
                'projectName': proj['name'],
                'conversation': row['conversation'],
                'run': row['run'],
                'label': f"{_agent_label(agent)} · {row['conversation']}",
            })
        if cap and cap.get('wakeSupported'):
            for enrolled in AgentWake(store).enrolled_sessions(proj['id']):
                if enrolled['agent'] == agent and enrolled['mailbox_id'] not in seen_mb:
                    seen_mb.add(enrolled['mailbox_id'])
                    mailboxes.append({
                        'kind': 'mailbox',
                        'id': enrolled['mailbox_id'],
                        'agent': agent,
                        'project': enrolled['project'],
                        'projectName': proj['name'],
                        'conversation': enrolled['conversation'],
                        'run': enrolled['run'],
                        'label': f"{_agent_label(agent)} · {enrolled['conversation']}",
                    })

    native = []
    seen_nat = set()
    non_general_paths = [] if project_id else [p['path'] for p in store.list_projects() if p['id'] != general_id and p.get('path')]
    for row in _matching_native_sessions(sessions, agent, project_path, non_general_paths):
        if not row.get('id'):
            continue
        folder = row.get('project') or row.get('cwd')
        sid = str(row['id'])
        if sid in seen_nat:
            continue
        seen_nat.add(sid)
        title = str(row.get('title') or sid).strip()
        native.append({
            'kind': 'native',
            'id': sid,
            'agent': agent,
            'project': project_id,
            'conversation': sid,
            'cwd': folder or '',
            'label': f"{_agent_label(agent)} · {title}",
        })

    # Combine: cooperative mailboxes first (exact return receipts), then native sessions without duplicate conversation IDs.
    mb_convs = {m['conversation'] for m in mailboxes}
    destinations = list(mailboxes) + [n for n in native if n['id'] not in mb_convs]
    return destinations, project_path, None


def _run_claude_cli(work, prompt_text, *, project_path=None, route_status=None,
                    on_delta=None, on_run_event=None, tracker=None, permitted=None):
    """Run Claude Code CLI with real stream-json partial deltas and tool-branch tracking."""
    from hub_routing import claude_cli_executable
    from agent_run_stream import AgentRunTracker, run_claude_stream
    claude_bin = claude_cli_executable()
    if not claude_bin:
        return None
    import os as _os
    env = dict(_os.environ)
    env['PATH'] = _os.pathsep.join([str(Path.home()/'.local/bin'), '/opt/homebrew/bin', '/usr/local/bin', env.get('PATH', '')])
    cwd = project_path if (project_path and Path(project_path).is_dir()) else str(work.store.folder)
    exec_mode = (work.routing.settings().get('executionMode') or 'smart_safety').strip()
    active_tracker = tracker or (AgentRunTracker(agent='claude', title='Claude run', prompt=prompt_text, on_event=on_run_event) if (on_run_event or on_delta) else None)
    res = run_claude_stream(
        claude_bin, prompt_text, cwd=cwd, env=env, exec_mode=exec_mode, timeout=120,
        on_delta=on_delta, tracker=active_tracker, permitted=permitted,
    )
    run_snap = active_tracker.snapshot() if active_tracker else None
    if res['ok'] and res['text']:
        return {
            'text': res['text'],
            'deliveryStatus': 'answered',
            **({'agentRun': run_snap, 'agentRuns': [run_snap]} if run_snap else {}),
            'coordination': {
                'mode': 'direct_agent_chat',
                'agent': 'claude',
                'routeKind': 'claude_cli',
                'routeStatus': route_status,
            },
        }
    return {
        'text': res['error'] or 'Claude Code CLI did not return a reply.',
        'deliveryStatus': 'blocked',
        **({'agentRun': run_snap, 'agentRuns': [run_snap]} if run_snap else {}),
        'coordination': {'mode': 'direct_agent_blocked', 'agent': 'claude', 'routeKind': 'claude_cli', 'routeStatus': route_status},
    }


def _run_hermes_cli(work, prompt_text, *, project_path=None, route_status=None,
                    on_delta=None, on_run_event=None, tracker=None, permitted=None):
    """Run local Hermes (sharing Hermes Desktop state.db & config) with stream-json."""
    from agent_run_stream import AgentRunTracker
    active_tracker = tracker or (AgentRunTracker(agent='hermes', title='Hermes run', prompt=prompt_text, on_event=on_run_event) if (on_run_event or on_delta) else None)
    res = local_hermes.run_oneshot(
        prompt_text, project_path=project_path, on_delta=on_delta, tracker=active_tracker, permitted=permitted,
    )
    if res is None:
        return None
    run_snap = active_tracker.snapshot() if active_tracker else None
    if res.get('ok') and res.get('text'):
        return {
            'text': res['text'],
            'deliveryStatus': 'answered',
            **({'agentRun': run_snap, 'agentRuns': [run_snap]} if run_snap else {}),
            'coordination': {
                'mode': 'direct_agent_chat',
                'agent': 'hermes',
                'routeKind': 'local_hermes',
                'sessionId': res.get('sessionId'),
                'routeStatus': route_status,
            },
        }
    return {
        'text': res.get('error') or 'Local Hermes did not return a reply.',
        'deliveryStatus': 'blocked',
        **({'agentRun': run_snap, 'agentRuns': [run_snap]} if run_snap else {}),
        'coordination': {'mode': 'direct_agent_blocked', 'agent': 'hermes', 'routeKind': 'local_hermes', 'routeStatus': route_status},
    }


def _run_codex_cli(work, prompt_text, *, project_path=None, route_status=None,
                   on_delta=None, on_run_event=None, tracker=None, permitted=None):
    """Run local Codex CLI (`codex exec --json`) with real streaming."""
    from hub_routing import codex_cli_executable
    from agent_run_stream import AgentRunTracker, run_codex_stream
    codex_bin = codex_cli_executable()
    if not codex_bin:
        return None
    import os as _os
    env = dict(_os.environ)
    env['PATH'] = _os.pathsep.join([str(Path.home()/'.local/bin'), '/opt/homebrew/bin', '/usr/local/bin', env.get('PATH', '')])
    cwd = project_path if (project_path and Path(project_path).is_dir()) else str(work.store.folder)
    active_tracker = tracker or (AgentRunTracker(agent='codex', title='Codex run', prompt=prompt_text, on_event=on_run_event) if (on_run_event or on_delta) else None)
    res = run_codex_stream(
        codex_bin, prompt_text, cwd=cwd, env=env, timeout=120,
        on_delta=on_delta, tracker=active_tracker, permitted=permitted,
    )
    run_snap = active_tracker.snapshot() if active_tracker else None
    if res['ok'] and res['text']:
        return {
            'text': res['text'],
            'deliveryStatus': 'answered',
            **({'agentRun': run_snap, 'agentRuns': [run_snap]} if run_snap else {}),
            'coordination': {
                'mode': 'direct_agent_chat',
                'agent': 'codex',
                'routeKind': 'codex_cli',
                'routeStatus': route_status,
            },
        }
    return {
        'text': res['error'] or 'Codex CLI did not return a reply.',
        'deliveryStatus': 'blocked',
        **({'agentRun': run_snap, 'agentRuns': [run_snap]} if run_snap else {}),
        'coordination': {'mode': 'direct_agent_blocked', 'agent': 'codex', 'routeKind': 'codex_cli', 'routeStatus': route_status},
    }


def _run_local_cli_fallback(work, agent, prompt_text, *, project_path=None, route_status=None,
                            on_delta=None, on_run_event=None, tracker=None, permitted=None):
    """Self-healing local CLI execution when no live mailbox or native session is open."""
    if agent == 'claude':
        return _run_claude_cli(
            work, prompt_text, project_path=project_path, route_status=route_status,
            on_delta=on_delta, on_run_event=on_run_event, tracker=tracker, permitted=permitted,
        )
    if agent == 'hermes':
        return _run_hermes_cli(
            work, prompt_text, project_path=project_path, route_status=route_status,
            on_delta=on_delta, on_run_event=on_run_event, tracker=tracker, permitted=permitted,
        )
    if agent == 'codex':
        return _run_codex_cli(
            work, prompt_text, project_path=project_path, route_status=route_status,
            on_delta=on_delta, on_run_event=on_run_event, tracker=tracker, permitted=permitted,
        )
    return None


def _dispatch_direct_agent_chat(work, chat_store, request, thread, target_agent, question, dispatch_text, *,
                                project_id=None, target_dest=None, sessions=(), preferences=None, auto_dispatch=True,
                                route_choice=None, on_delta=None, on_run_event=None, permitted=None):
    """Send a turn from a dedicated agent conversation tab directly to that exact bound session/mailbox."""
    from chat_handoff import send as handoff_send

    agent = _normalize_agent_name(target_agent)
    label = _agent_label(agent)
    generation = request['_generationId']
    destinations, project_path, disabled_reason = _eligible_direct_destinations(
        work.store, work.routing, agent, project_id=project_id, sessions=sessions, preferences=preferences,
    )
    route_status = inspect_agent_route(
        work.store, work.routing, agent, project=project_id, sessions=sessions, preferences=preferences,
    )
    if disabled_reason:
        return {
            'text': disabled_reason,
            'deliveryStatus': 'blocked',
            'coordination': {'mode': 'direct_agent_blocked', 'agent': agent, 'routeStatus': route_status},
        }

    # Resolve explicit choice from a pending multi-session prompt if provided.
    if isinstance(route_choice, dict) and route_choice.get('token'):
        pending = _latest_pending(chat_store, thread, token=route_choice['token'], kinds=('direct_session',))
        if not pending or pending['status'] != 'pending':
            raise ValueError('That session choice is no longer active.')
        payload = json.loads(pending['payload'])
        if route_choice.get('action') == 'cancel':
            with chat_store.connect() as db:
                db.execute("UPDATE chat_coordination_pending SET status='cancelled' WHERE token=?", (pending['token'],))
            return {'text': f'Cancelled sending to {label}.', 'deliveryStatus': 'cancelled'}
        target_dest = {
            'kind': route_choice.get('kind') or 'mailbox',
            'id': route_choice.get('destinationId') or route_choice.get('mailboxId') or '',
            'project': route_choice.get('projectId') or project_id,
        }
        question = payload.get('question') or question
        dispatch_text = payload.get('dispatchText') or dispatch_text or question
        with chat_store.connect() as db:
            db.execute("UPDATE chat_coordination_pending SET status='confirmed' WHERE token=?", (pending['token'],))

    if agent == 'claude' and not route_status.get('disabled'):
        routing_cfg = work.routing.settings(preferences=preferences)
        claude_mode = (routing_cfg.get('claudeMode') or ('cli' if route_status.get('routeKind') == 'claude_cli' else 'desktop')).strip().lower()
        if claude_mode == 'cli':
            cli_res = _run_claude_cli(
                work, dispatch_text or question, project_path=project_path, route_status=route_status,
                on_delta=on_delta, on_run_event=on_run_event, permitted=permitted,
            )
            if cli_res is not None:
                return cli_res

    chosen = None
    if isinstance(target_dest, dict) and target_dest.get('id') and target_dest.get('kind'):
        chosen = next(
            (d for d in destinations if d['kind'] == target_dest['kind'] and d['id'] == target_dest['id']
             and (not project_id or not d.get('project') or d['project'] == project_id)),
            None,
        )
        if not chosen:
            extra = {}
            if agent == 'hermes':
                gw_path = project_path or str(work.store.folder.parent / 'Projects' / 'General tasks')
                gw = local_hermes.gateway_status(gw_path)
                if gw['readyForPickup']:
                    extra['pendingAction'] = {
                        'kind': 'hermes_bootstrap',
                        'projectId': project_id or _general_tasks_project_id(work.store),
                        'projectPath': gw_path,
                        'sessionId': target_dest.get('conversation') or '',
                        'label': 'Resume Hermes session via gateway',
                    }
            return {
                'text': f'The bound {label} destination ({target_dest.get("label") or target_dest["id"]}) is offline or its mailbox lease expired. Reconnect that exact session before sending; nothing was sent.',
                'deliveryStatus': 'blocked',
                **extra,
                'coordination': {'mode': 'direct_agent_blocked', 'agent': agent, 'routeStatus': route_status, 'boundDestination': target_dest},
            }
    elif not destinations:
        cli_res = _run_local_cli_fallback(
            work, agent, dispatch_text or question, project_path=project_path, route_status=route_status,
            on_delta=on_delta, on_run_event=on_run_event, permitted=permitted,
        )
        if cli_res is not None:
            return cli_res
        if agent == 'hermes':
            gw_path = project_path or str(work.store.folder.parent / 'Projects' / 'General tasks')
            gw_proj = project_id or _general_tasks_project_id(work.store)
            gw = local_hermes.gateway_status(gw_path)
            if gw['readyForPickup'] and gw_proj:
                return {
                    'text': f'Hermes has no active Paper Plane mailbox here yet, but its local gateway is running. Check in a real Hermes session via the gateway so Hermes opens its own mailbox, then send again.',
                    'deliveryStatus': 'blocked',
                    'pendingAction': {
                        'kind': 'hermes_bootstrap',
                        'projectId': gw_proj,
                        'projectPath': gw_path,
                        'resumableSessions': gw['resumableSessions'][:5],
                        'label': 'Check in Hermes via gateway',
                    },
                    'coordination': {'mode': 'direct_agent_setup', 'agent': 'hermes', 'routeStatus': route_status, 'hermesGateway': gw},
                }
            return {
                'text': f'{gw["reason"] or route_status["blocker"]} {gw["recommendedAction"]}'.strip(),
                'deliveryStatus': 'blocked',
                'coordination': {'mode': 'direct_agent_blocked', 'agent': 'hermes', 'routeStatus': route_status, 'hermesGateway': gw},
            }
        return {
            'text': f'{label} has no active session or Paper Plane mailbox for this conversation. Connect {label} or have it check in first; nothing was sent.',
            'deliveryStatus': 'blocked',
            'coordination': {'mode': 'direct_agent_blocked', 'agent': agent, 'routeStatus': route_status},
        }
    elif len(destinations) > 1:
        if not project_id:
            # General Chat: auto-pick one default General tasks session so agents
            # don't prompt on every new general conversation. Project chats still
            # require an explicit choice when multiple sessions are active.
            general_id = _general_tasks_project_id(work.store)
            chosen = next((d for d in destinations if general_id and d.get('project') == general_id), destinations[0])
        else:
            choices = [
                {
                    'label': f"{d['label']} ({d.get('projectName') or d['kind']})",
                    'action': 'confirm',
                    'agent': agent,
                    'kind': d['kind'],
                    'destinationId': d['id'],
                    'projectId': d.get('project') or project_id,
                }
                for d in destinations
            ]
            token = _save_pending(
                chat_store,
                thread,
                'direct_session',
                question,
                {'agent': agent, 'question': question, 'dispatchText': dispatch_text or question, 'choices': choices},
            )
            return {
                'text': f'Multiple {label} sessions are active. Choose the exact session for this conversation before sending.',
                'awaitingAnswer': True,
                'deliveryStatus': 'needs_choice',
                'pendingRoute': {'token': token, 'kind': 'direct_session', 'agent': agent, 'question': question, 'choices': choices},
                'coordination': {'mode': 'direct_agent_ambiguous', 'agent': agent, 'routeStatus': route_status, 'destinations': destinations},
            }
    else:
        chosen = destinations[0]

    # Route to the validated exact destination!
    if chosen['kind'] == 'mailbox':
        req = dict(request, text=dispatch_text or question)
        sent = handoff_send(
            work.store,
            chat_store,
            req,
            {chosen.get('rawAgent') or agent},
            project=chosen['project'],
            preferences={**(preferences or {}), 'autoDispatchTasks': True if auto_dispatch else False},
            target_mailbox_id=chosen['id'],
            direct_agent_tab=True,
        )
        if not sent.get('deliveryStatus'):
            return {
                **sent,
                'deliveryStatus': 'blocked',
                'coordination': {'mode': 'direct_agent_blocked', 'agent': agent, 'destination': chosen, 'routeStatus': route_status},
            }
        coord = {
            'mode': 'direct_agent_chat',
            'agent': agent,
            'routeKind': 'mailbox',
            'destination': chosen,
            'routeStatus': route_status,
        }
        with chat_store.connect() as db:
            row = db.execute('SELECT result FROM chat_turns WHERE id=?', (generation,)).fetchone()
            latest = json.loads(row['result'] or '{}') if row else {}
            latest['coordination'] = coord
            db.execute('UPDATE chat_turns SET result=? WHERE id=?', (json.dumps(latest, ensure_ascii=False), generation))
        return {**sent, 'coordination': coord}

    # Native exact-session bridge via workbench_queue (reuses existing claim/send/receipt/reply pipeline).
    op_id = f'chat-native-{generation}'
    native_target = {
        'kind': 'native',
        'id': chosen['id'],
        'label': chosen['label'],
        'agent': agent,
        **({'project': project_id} if project_id else {}),
    }
    draft = work.call('draft', {'id': op_id, 'text': dispatch_text or question, 'target': native_target})
    if project_id:
        work.routing.remember(op_id, project_id, dispatch_text or question, agent, 'coding', native_target, explicit=True)
    native_handoff = {
        'operationId': op_id,
        'sessionId': chosen['id'],
        'agent': agent,
        'label': chosen['label'],
        'status': 'queued' if auto_dispatch else 'draft',
        'directAgentTab': True,
    }
    coord = {
        'mode': 'direct_agent_chat',
        'agent': agent,
        'routeKind': 'native',
        'destination': chosen,
        'routeStatus': route_status,
    }
    if not auto_dispatch:
        return {
            'text': f'Draft prepared for {chosen["label"]}. Review and send it below.',
            'awaitingAnswer': True,
            'deliveryStatus': 'awaiting_confirmation',
            'nativeHandoff': native_handoff,
            'workbenchDraft': draft,
            'coordination': coord,
        }
    return {
        'text': f'Waiting for {chosen["label"]}…',
        'deliveryStatus': 'waiting',
        'nativeHandoff': native_handoff,
        'nativeDispatch': {'id': draft['id'], 'revision': draft['revision'], 'sessionId': chosen['id'], 'autoSend': True},
        'coordination': coord,
    }


def _apply_scoped_action_with_transition(work, chat_store, request, source_thread, target_proj, question,
                                         action_kind, perform_fn, *, is_from_general, project_threads=None, op_id=None):
    """Apply a reversible scoped project edit once; when invoked from General Chat, persist into the exact project chat and auto-open it."""
    _ensure_tables(chat_store)
    effective_op = str(op_id or request.get('operationId') or request.get('_generationId') or '')
    source_turn_id = request.get('_generationId') or effective_op
    target_thread = resolve_project_thread(chat_store, target_proj['id'], project_threads)

    if not is_from_general:
        if effective_op:
            with chat_store.connect() as db:
                prev = db.execute('SELECT result FROM chat_scoped_actions WHERE operation_id=?', (effective_op,)).fetchone()
            if prev:
                return {**json.loads(prev['result']), 'idempotentReplay': True}
        action_out = perform_fn()
        if action_out.get('deliveryStatus') == 'applied' and effective_op:
            with chat_store.connect() as db:
                db.execute('INSERT OR IGNORE INTO chat_scoped_actions VALUES(?,?,?,?,?)',
                           (effective_op, target_proj['id'], action_kind, json.dumps(action_out, ensure_ascii=False), time.time()))
        return action_out

    # General Chat -> exact project transition with persistent idempotency and interruption safety.
    if effective_op:
        with chat_store.connect() as db:
            existing = db.execute('SELECT * FROM chat_project_transitions WHERE operation_id=?', (effective_op,)).fetchone()
        if existing:
            saved_result = json.loads(existing['result'] or '{}')
            if existing['status'] == 'pending':
                # Interrupted before transition finalized: check if target turn completed; never replay blind mutation!
                finished_target = None
                if existing['target_turn_id']:
                    with chat_store.connect() as db:
                        finished_target = db.execute(
                            "SELECT id, result FROM chat_turns WHERE id=? AND status='done'",
                            (existing['target_turn_id'],),
                        ).fetchone()
                if finished_target and saved_result:
                    with chat_store.connect() as db:
                        db.execute("UPDATE chat_project_transitions SET status='applied' WHERE operation_id=?", (effective_op,))
                    tmeta = dict(saved_result.get('projectTransition') or {})
                    tmeta['autoOpen'] = False
                    return {**saved_result, 'projectTransition': tmeta, 'idempotentReplay': True}
                with chat_store.connect() as db:
                    db.execute("UPDATE chat_project_transitions SET status='uncertain' WHERE operation_id=?", (effective_op,))
                existing = dict(existing, status='uncertain')
            if existing['status'] == 'uncertain':
                return {
                    'text': f'Previous edit to {target_proj["name"]} was interrupted before completion. Open {target_proj["name"]} to verify before retrying; nothing was replayed.',
                    'deliveryStatus': 'uncertain',
                    'linkedProject': {
                        'projectId': target_proj['id'],
                        'projectName': target_proj['name'],
                        'projectPath': target_proj['path'],
                        'threadId': existing['target_thread'],
                        **({'turnId': existing['target_turn_id']} if existing['target_turn_id'] else {}),
                    },
                    'projectTransition': {
                        'operationId': effective_op,
                        'projectId': target_proj['id'],
                        'projectName': target_proj['name'],
                        'projectPath': target_proj['path'],
                        'targetThread': existing['target_thread'],
                        'targetAgent': existing['target_agent'] or 'motchi',
                        'targetDestination': None,
                        'targetTurnId': existing['target_turn_id'],
                        'status': 'uncertain',
                        'autoOpen': False,
                    },
                }
            if saved_result:
                tmeta = dict(saved_result.get('projectTransition') or {})
                tmeta['autoOpen'] = False
                return {**saved_result, 'projectTransition': tmeta, 'idempotentReplay': True}

    # Persist destination & operation ID BEFORE executing the project mutation or target turn!
    if effective_op:
        with chat_store.connect() as db:
            db.execute(
                '''INSERT INTO chat_project_transitions(
                       operation_id, source_thread, source_turn_id, target_project_id,
                       target_thread, target_agent, target_turn_id, request_text, status, result, created
                   ) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
                (effective_op, source_thread, source_turn_id, target_proj['id'], target_thread, 'motchi', '', question, 'pending', '{}', time.time()),
            )

    action_out = perform_fn()
    if action_out.get('deliveryStatus') != 'applied':
        if effective_op:
            with chat_store.connect() as db:
                db.execute('UPDATE chat_project_transitions SET status=?, result=? WHERE operation_id=?',
                           (action_out.get('deliveryStatus') or 'blocked', json.dumps(action_out, ensure_ascii=False), effective_op))
        return action_out

    # Persist request and applied result ONCE in the exact destination project conversation.
    target_turn = chat_store.begin(target_thread, f'scoped:{effective_op or uuid.uuid4().hex[:12]}', question)
    target_turn_id = target_turn['id']
    if not target_turn.get('existing'):
        target_payload = {
            **action_out,
            'sourceTransition': {'sourceThread': source_thread, 'sourceTurnId': source_turn_id, 'operationId': effective_op},
        }
        chat_store.finish(target_turn_id, target_payload)

    remember_project_thread(chat_store, target_proj['id'], target_thread, agent='motchi')
    link = {
        'projectId': target_proj['id'],
        'projectName': target_proj['name'],
        'projectPath': target_proj['path'],
        'threadId': target_thread,
        'turnId': target_turn_id,
    }
    transition_info = {
        'operationId': effective_op,
        'projectId': target_proj['id'],
        'projectName': target_proj['name'],
        'projectPath': target_proj['path'],
        'targetThread': target_thread,
        'targetAgent': 'motchi',
        'targetDestination': None,
        'targetTurnId': target_turn_id,
        'status': 'applied',
        'autoOpen': True,
    }
    origin_result = {
        **action_out,
        'linkedProject': link,
        'projectTransition': transition_info,
    }
    if effective_op:
        with chat_store.connect() as db:
            db.execute(
                'UPDATE chat_project_transitions SET target_turn_id=?, status=?, result=? WHERE operation_id=?',
                (target_turn_id, 'applied', json.dumps(origin_result, ensure_ascii=False), effective_op),
            )
            db.execute('INSERT OR IGNORE INTO chat_scoped_actions VALUES(?,?,?,?,?)',
                       (effective_op, target_proj['id'], action_kind, json.dumps(origin_result, ensure_ascii=False), time.time()))
    return origin_result


def _try_scoped_project_action(work, chat_store, request, thread, question, *, project_id=None, project_threads=None,
                               from_general=None, op_id=None):
    """Apply explicit, reversible checklist or private comment changes with persistent idempotency, project continuity, and Undo."""
    effective_op = str(op_id or request.get('operationId') or request.get('_generationId') or '')
    is_from_general = (project_id is None) if from_general is None else bool(from_general)
    _ensure_tables(chat_store)

    # 1. Explicit checklist Undo
    undo_m = UNDO_CHECKLIST_RE.match(question)
    if undo_m:
        target_proj = None
        if project_id:
            target_proj = work.store.project(project_id)
        else:
            matches = _match_projects_in_text(work.store, undo_m[1] or undo_m[2] or question)
            if len(matches) > 1:
                choices = [{'label': f"Undo in {p['name']}", 'action': 'scoped_action', 'projectId': p['id']} for p in matches]
                token = _save_pending(chat_store, thread, 'scoped_action', question, {'question': question, 'fromGeneral': is_from_general, 'choices': choices})
                return {
                    'text': 'Multiple projects match that undo request. Choose the exact project first.',
                    'awaitingAnswer': True,
                    'deliveryStatus': 'needs_choice',
                    'pendingRoute': {'token': token, 'kind': 'scoped_action', 'question': question, 'choices': choices},
                    'coordination': {'mode': 'needs_choice', 'originalQuestion': question},
                }
            if len(matches) == 1:
                target_proj = matches[0]
        if not target_proj:
            return {
                'text': 'Name the project whose last checklist change you want to undo, or open that project chat first.',
                'deliveryStatus': 'blocked',
                'coordination': {'mode': 'scoped_action_blocked'},
            }

        def do_undo():
            try:
                restored = work.store.undo(target_proj['id'], target_proj['revision'])
            except ValueError as err:
                return {'text': str(err), 'deliveryStatus': 'blocked', 'coordination': {'mode': 'scoped_action_blocked'}}
            return {
                'text': f'Undid the last checklist change in {target_proj["name"]} (now at revision {restored["revision"]}).',
                'deliveryStatus': 'applied',
                'linkedProject': {
                    'projectId': target_proj['id'],
                    'projectName': target_proj['name'],
                    'projectPath': target_proj['path'],
                    'threadId': resolve_project_thread(chat_store, target_proj['id'], project_threads),
                },
                'coordination': {'mode': 'checklist_undone', 'projectId': target_proj['id'], 'revision': restored['revision']},
            }

        return _apply_scoped_action_with_transition(
            work, chat_store, request, thread, target_proj, question, 'checklist_undo', do_undo,
            is_from_general=is_from_general, project_threads=project_threads, op_id=effective_op,
        )

    # 2. Explicit checklist status change
    mark_m = MARK_TASK_RE.match(question)
    if mark_m:
        raw_task = (mark_m[1] or mark_m[4] or '').strip()
        raw_status = (mark_m[2] or mark_m[5] or '').strip().lower()
        raw_proj = (mark_m[3] or mark_m[6] or '').strip()
        new_status = _STATUS_MAP.get(raw_status)
        if not raw_task or not new_status:
            return None
        target_proj = None
        if project_id:
            target_proj = work.store.project(project_id)
        else:
            matches = _match_projects_in_text(work.store, raw_proj or question)
            if len(matches) > 1:
                choices = [{'label': f"Update in {p['name']}", 'action': 'scoped_action', 'projectId': p['id']} for p in matches]
                token = _save_pending(chat_store, thread, 'scoped_action', question, {'question': question, 'fromGeneral': is_from_general, 'choices': choices})
                return {
                    'text': 'Multiple projects match that checklist update. Choose the exact project before editing.',
                    'awaitingAnswer': True,
                    'deliveryStatus': 'needs_choice',
                    'pendingRoute': {'token': token, 'kind': 'scoped_action', 'question': question, 'choices': choices},
                    'coordination': {'mode': 'needs_choice', 'originalQuestion': question},
                }
            if len(matches) == 1:
                target_proj = matches[0]
        if not target_proj:
            return {
                'text': 'Choose or name an exact registered project before editing its checklist. Nothing was changed.',
                'deliveryStatus': 'blocked',
                'coordination': {'mode': 'scoped_action_blocked'},
            }
        folded_task = raw_task.casefold()
        tasks = target_proj.get('tasks') or []
        exact = [t for t in tasks if t['id'].casefold() == folded_task or t['title'].casefold() == folded_task]
        matched_tasks = exact or [t for t in tasks if folded_task in t['title'].casefold()]
        if not matched_tasks:
            return {
                'text': f'No checklist task matching “{raw_task}” was found in {target_proj["name"]}. Nothing was changed.',
                'deliveryStatus': 'blocked',
                'coordination': {'mode': 'scoped_action_blocked', 'projectId': target_proj['id']},
            }
        if len(matched_tasks) > 1:
            choices = [
                {'label': f"{t['title']} ({t['status']} → {new_status})", 'action': 'scoped_action', 'projectId': target_proj['id'], 'qualifier': t['id']}
                for t in matched_tasks[:6]
            ]
            token = _save_pending(chat_store, thread, 'scoped_action', question, {'question': question, 'fromGeneral': is_from_general, 'status': new_status, 'projectId': target_proj['id'], 'choices': choices})
            return {
                'text': f'Multiple tasks in {target_proj["name"]} match “{raw_task}”. Choose which task to update.',
                'awaitingAnswer': True,
                'deliveryStatus': 'needs_choice',
                'pendingRoute': {'token': token, 'kind': 'scoped_action', 'question': question, 'choices': choices},
                'coordination': {'mode': 'needs_choice', 'projectId': target_proj['id']},
            }
        task = matched_tasks[0]

        def do_mark():
            old_status = task['status']
            updated = work.store.manual_task(target_proj['id'], task['id'], new_status, target_proj['revision'])
            return {
                'text': f'Updated “{task["title"]}” in {target_proj["name"]}: {old_status} → {new_status} (checklist revision {updated["revision"]}).',
                'deliveryStatus': 'applied',
                'linkedProject': {
                    'projectId': target_proj['id'],
                    'projectName': target_proj['name'],
                    'projectPath': target_proj['path'],
                    'threadId': resolve_project_thread(chat_store, target_proj['id'], project_threads),
                },
                'undoAction': {
                    'kind': 'checklist',
                    'projectId': target_proj['id'],
                    'revision': updated['revision'],
                    'label': 'Undo checklist change',
                },
                'coordination': {
                    'mode': 'checklist_updated',
                    'projectId': target_proj['id'],
                    'taskId': task['id'],
                    'oldStatus': old_status,
                    'newStatus': new_status,
                    'revision': updated['revision'],
                },
            }

        return _apply_scoped_action_with_transition(
            work, chat_store, request, thread, target_proj, question, 'checklist_status', do_mark,
            is_from_general=is_from_general, project_threads=project_threads, op_id=effective_op,
        )

    # 3. Explicit private project note/comment
    note_m = SAVE_COMMENT_RE.match(question)
    if note_m:
        raw_proj = (note_m[1] or note_m[3] or '').strip()
        note_body = (note_m[2] or note_m[4] or '').strip()
        if not note_body:
            return None
        target_proj = None
        if project_id:
            target_proj = work.store.project(project_id)
        else:
            matches = _match_projects_in_text(work.store, raw_proj or question)
            if len(matches) > 1:
                choices = [{'label': f"Save note in {p['name']}", 'action': 'scoped_action', 'projectId': p['id']} for p in matches]
                token = _save_pending(chat_store, thread, 'scoped_action', question, {'question': question, 'fromGeneral': is_from_general, 'choices': choices})
                return {
                    'text': 'Multiple projects match that note. Choose which project should store it.',
                    'awaitingAnswer': True,
                    'deliveryStatus': 'needs_choice',
                    'pendingRoute': {'token': token, 'kind': 'scoped_action', 'question': question, 'choices': choices},
                    'coordination': {'mode': 'needs_choice', 'originalQuestion': question},
                }
            if len(matches) == 1:
                target_proj = matches[0]
        if not target_proj:
            return None

        def do_note():
            work.store.append('comments', {
                'project_id': target_proj['id'],
                'agent_id': 'motchi',
                'conversation_id': resolve_project_thread(chat_store, target_proj['id'], project_threads),
                'run_id': 'user',
                'operation_id': effective_op or f'note-{uuid.uuid4().hex[:12]}',
                'text': note_body,
            })
            return {
                'text': f'Saved private note in {target_proj["name"]}: “{note_body[:160]}”.',
                'deliveryStatus': 'applied',
                'linkedProject': {
                    'projectId': target_proj['id'],
                    'projectName': target_proj['name'],
                    'projectPath': target_proj['path'],
                    'threadId': resolve_project_thread(chat_store, target_proj['id'], project_threads),
                },
                'coordination': {'mode': 'comment_saved', 'projectId': target_proj['id']},
            }

        return _apply_scoped_action_with_transition(
            work, chat_store, request, thread, target_proj, question, 'comment', do_note,
            is_from_general=is_from_general, project_threads=project_threads, op_id=effective_op,
        )

    return None


def _execute_project_transition(work, chat_store, request, source_thread, project, question, dispatch_text, *,
                                sessions=(), preferences=None, auto_dispatch=True, project_threads=None):
    """Durably carry a General Chat edit/continuation request once into the exact project conversation."""
    from chat_handoff import send as handoff_send

    _ensure_tables(chat_store)
    op_id = str(request.get('operationId') or request.get('_generationId'))
    source_turn_id = request['_generationId']

    # Persistent idempotency through reload/restart: never double-dispatch or auto-replay uncertain sends.
    with chat_store.connect() as db:
        existing = db.execute('SELECT * FROM chat_project_transitions WHERE operation_id=?', (op_id,)).fetchone()
    if existing:
        saved_result = json.loads(existing['result'] or '{}')
        if existing['status'] == 'pending':
            with chat_store.connect() as db:
                db.execute("UPDATE chat_project_transitions SET status='uncertain' WHERE operation_id=?", (op_id,))
            existing = dict(existing, status='uncertain')
        if existing['status'] == 'uncertain':
            return {
                'text': f'Previous transition to {project["name"]} had uncertain delivery. Open {project["name"]} to verify before making a fresh explicit decision; nothing was replayed.',
                'deliveryStatus': 'uncertain',
                'linkedProject': {
                    'projectId': project['id'],
                    'projectName': project['name'],
                    'projectPath': project['path'],
                    'threadId': existing['target_thread'],
                },
                'projectTransition': {
                    'operationId': op_id,
                    'projectId': project['id'],
                    'projectName': project['name'],
                    'projectPath': project['path'],
                    'targetThread': existing['target_thread'],
                    'targetAgent': existing['target_agent'] or 'motchi',
                    'targetDestination': None,
                    'targetTurnId': existing['target_turn_id'],
                    'status': 'uncertain',
                    'autoOpen': False,
                },
            }
        transition_meta = dict(saved_result.get('projectTransition') or {})
        transition_meta['autoOpen'] = False
        return {**saved_result, 'projectTransition': transition_meta, 'idempotentReplay': True}

    target_thread = resolve_project_thread(chat_store, project['id'], project_threads)
    legacy_roles = (preferences or {}).get('agentRoles')
    task_text = (dispatch_text or question).strip()
    route = work.routing.resolve(project['id'], task_text, sessions=sessions, legacy=legacy_roles)
    target_agent = route.get('agent') if route.get('status') == 'ready' else 'motchi'

    # Persist destination & operation ID BEFORE any external dispatch or target turn creation.
    with chat_store.connect() as db:
        db.execute(
            '''INSERT INTO chat_project_transitions(
                   operation_id, source_thread, source_turn_id, target_project_id,
                   target_thread, target_agent, target_turn_id, request_text, status, result, created
               ) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
            (op_id, source_thread, source_turn_id, project['id'], target_thread, target_agent, '', task_text, 'pending', '{}', time.time()),
        )

    # Create ONE turn in the destination project conversation without copying General Chat history.
    target_turn = chat_store.begin(target_thread, f'transition:{op_id}', question)
    target_turn_id = target_turn['id']
    target_req = {
        **request,
        '_generationId': target_turn_id,
        'text': f'Project: {project["name"]} ({project["path"]})\nTask: {task_text}',
        '_permitted': lambda: chat_store.check(target_turn_id),
    }
    native_dispatch = None
    target_status = 'blocked'
    if target_turn.get('existing'):
        target_result = target_turn['result']
        target_status = target_result.get('deliveryStatus') or 'done'
    else:
        if route['status'] == 'ready':
            dest = route['target']
            if dest['kind'] == 'mailbox':
                sent = handoff_send(
                    work.store,
                    chat_store,
                    target_req,
                    {route['agent']},
                    project=project['id'],
                    preferences={**(preferences or {}), 'autoDispatchTasks': True if auto_dispatch else False},
                    target_mailbox_id=dest['id'],
                )
                target_status = sent.get('deliveryStatus') or 'blocked'
                target_result = {
                    **sent,
                    'deliveryStatus': target_status,
                    'sourceTransition': {'sourceThread': source_thread, 'sourceTurnId': source_turn_id, 'operationId': op_id},
                    'coordination': {'mode': 'project_transition_handoff', 'agent': route['agent'], 'projectId': project['id']},
                }
            else:
                draft_op = f'chat-native-{target_turn_id}'
                native_target = {
                    'kind': 'native',
                    'id': dest['id'],
                    'label': dest['label'],
                    'agent': route['agent'],
                    'project': project['id'],
                }
                draft = work.call('draft', {'id': draft_op, 'text': target_req['text'], 'target': native_target})
                work.routing.remember(draft_op, project['id'], task_text, route['agent'], route.get('purpose') or 'coding', native_target, explicit=True)
                native_handoff = {
                    'operationId': draft_op,
                    'sessionId': dest['id'],
                    'agent': route['agent'],
                    'label': dest['label'],
                    'status': 'queued' if auto_dispatch else 'draft',
                }
                if auto_dispatch:
                    target_status = 'waiting'
                    native_dispatch = {'id': draft['id'], 'revision': draft['revision'], 'sessionId': dest['id'], 'autoSend': True}
                    target_result = {
                        'text': f'Waiting for {dest["label"]}…',
                        'deliveryStatus': 'waiting',
                        'nativeHandoff': native_handoff,
                        'nativeDispatch': native_dispatch,
                        'sourceTransition': {'sourceThread': source_thread, 'sourceTurnId': source_turn_id, 'operationId': op_id},
                        'coordination': {'mode': 'project_transition_handoff', 'agent': route['agent'], 'projectId': project['id']},
                    }
                else:
                    target_status = 'awaiting_confirmation'
                    target_result = {
                        'text': f'Prepared task draft for {dest["label"]} in {project["name"]}. Review and confirm sending below.',
                        'awaitingAnswer': True,
                        'deliveryStatus': 'awaiting_confirmation',
                        'nativeHandoff': native_handoff,
                        'workbenchDraft': draft,
                        'sourceTransition': {'sourceThread': source_thread, 'sourceTurnId': source_turn_id, 'operationId': op_id},
                        'coordination': {'mode': 'project_transition_draft', 'agent': route['agent'], 'projectId': project['id']},
                    }
        elif route['status'] == 'needs_choice':
            target_status = 'needs_choice'
            choices = [
                {
                    'label': c['label'],
                    'action': 'confirm',
                    'agent': c['agent'],
                    'kind': c['kind'],
                    'destinationId': c['id'],
                    'projectId': project['id'],
                }
                for c in (route.get('choices') or [])
            ]
            tok = _save_pending(chat_store, target_thread, 'route', task_text, {'question': task_text, 'projectId': project['id'], 'choices': choices})
            target_result = {
                'text': route.get('reason') or f'Choose which agent/session in {project["name"]} should handle this task.',
                'awaitingAnswer': True,
                'deliveryStatus': 'needs_choice',
                'pendingRoute': {'token': tok, 'kind': 'route', 'question': task_text, 'choices': choices},
                'sourceTransition': {'sourceThread': source_thread, 'sourceTurnId': source_turn_id, 'operationId': op_id},
                'coordination': {'mode': 'needs_choice', 'projectId': project['id']},
            }
        else:
            target_status = 'blocked'
            target_result = {
                'text': route.get('reason') or f'No connected agent is reachable for {project["name"]}. Connect an agent or check its mailbox first.',
                'deliveryStatus': 'blocked',
                'sourceTransition': {'sourceThread': source_thread, 'sourceTurnId': source_turn_id, 'operationId': op_id},
                'coordination': {'mode': 'blocked', 'projectId': project['id']},
            }
        chat_store.finish(target_turn_id, target_result)

    remember_project_thread(chat_store, project['id'], target_thread, agent='motchi')
    transition_info = {
        'operationId': op_id,
        'projectId': project['id'],
        'projectName': project['name'],
        'projectPath': project['path'],
        'targetThread': target_thread,
        'targetAgent': 'motchi',
        'targetDestination': None,
        'routedAgent': target_agent,
        'targetTurnId': target_turn_id,
        'status': target_status,
        'autoOpen': True,
    }
    origin_result = {
        'text': f'Continued in {project["name"]} ({target_status}). Open the linked project turn below to follow or review it.',
        'deliveryStatus': target_status if target_status in ('waiting', 'blocked', 'needs_choice', 'awaiting_confirmation', 'uncertain') else 'transitioned',
        'projectTransition': transition_info,
        'linkedProject': {
            'projectId': project['id'],
            'projectName': project['name'],
            'projectPath': project['path'],
            'threadId': target_thread,
            'turnId': target_turn_id,
        },
        **({'nativeDispatch': native_dispatch} if native_dispatch else {}),
        'coordination': {
            'mode': 'project_transition',
            'projectId': project['id'],
            'projectName': project['name'],
            'targetThread': target_thread,
            'targetTurnId': target_turn_id,
            'agent': target_agent,
        },
    }
    with chat_store.connect() as db:
        db.execute(
            'UPDATE chat_project_transitions SET target_turn_id=?, status=?, result=? WHERE operation_id=?',
            (target_turn_id, target_status, json.dumps(origin_result, ensure_ascii=False), op_id),
        )
    return origin_result


def _try_general_project_transition(work, chat_store, request, thread, question, dispatch_text, *,
                                    project_id=None, sessions=(), preferences=None, auto_dispatch=True, project_threads=None):
    """Detect explicit edit/continue-project intent from General Chat and transition once."""
    if project_id or discussion.discussion_only(question):
        return None
    if not (PROJECT_CONTINUE_RE.search(question) or discussion.work_request(question)):
        return None
    # Explicit named-agent questions ("Ask Hermes what...") stay on the named-agent route unless a registered project is explicitly targeted for editing.
    matches = _match_projects_in_text(work.store, question)
    if not matches:
        return None
    if len(matches) > 1:
        choices = [
            {'label': f"Continue in {p['name']}", 'action': 'project_transition', 'projectId': p['id']}
            for p in matches
        ]
        token = _save_pending(chat_store, thread, 'project_transition', question, {'question': question, 'dispatchText': dispatch_text or question, 'choices': choices})
        return {
            'text': 'Multiple registered projects match your request. Choose which project conversation to open and edit.',
            'awaitingAnswer': True,
            'deliveryStatus': 'needs_choice',
            'pendingRoute': {'token': token, 'kind': 'project_transition', 'question': question, 'choices': choices},
            'coordination': {'mode': 'needs_choice', 'originalQuestion': question},
        }
    return _execute_project_transition(
        work,
        chat_store,
        request,
        thread,
        matches[0],
        question,
        dispatch_text,
        sessions=sessions,
        preferences=preferences,
        auto_dispatch=auto_dispatch,
        project_threads=project_threads,
    )


def _projects_root(store):
    return store.folder.parent / 'Projects'


def validate_folder_candidate(store, raw_name):
    """Validate proposed folder name strictly under Hub's shared Projects root."""
    root = _projects_root(store)
    if root.is_symlink():
        raise ValueError('The shared Projects root folder is a symbolic link and cannot be used safely.')
    if root.exists() and not root.is_dir():
        raise ValueError('The shared Projects root path is not a directory.')
    candidate = '' if raw_name is None else str(raw_name).strip()
    candidate = candidate.strip('\'"“”‘’`')
    if not candidate:
        return None, root, None
    if os.path.isabs(candidate) or candidate.startswith('~') or '/' in candidate or '\\' in candidate or '..' in candidate:
        raise ValueError(f'Folder creation is restricted to a single subfolder directly inside {root}. Paths and traversal are not allowed.')
    if (
        not 1 <= len(candidate) <= 100
        or candidate in ('.', '..')
        or candidate.endswith(('.', ' '))
        or re.search(r'[/\\<>:"|?*$`\x00-\x1f]', candidate)
        or re.fullmatch(r'(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?', candidate, re.I)
    ):
        raise ValueError('Use a plain subfolder name without paths, traversal segments, or special filename characters.')
    target = root / candidate
    if target.is_symlink():
        raise ValueError(f'Target "{candidate}" inside {root} is a symbolic link and cannot be created.')
    resolved_root = root.resolve() if root.exists() else (root.parent.resolve() / root.name)
    resolved_target = resolved_root / candidate
    if resolved_target.parent != resolved_root or (target.exists() and target.resolve() != resolved_target):
        raise ValueError(f'Resolved folder "{resolved_target}" escapes the shared Projects root {resolved_root}.')
    existing_projects = store.list_projects()
    by_path = {p['path']: p for p in existing_projects}
    canonical_target = os.path.normcase(str(resolved_target))
    registered_same_path = by_path.get(canonical_target)
    if target.exists():
        if not target.is_dir():
            raise ValueError(f'A non-directory file named "{candidate}" already exists in {root}.')
        if not registered_same_path:
            raise ValueError(f'A folder named "{candidate}" already exists in {root} outside Hub’s project list. Choose another name.')
    duplicate_case = next(
        (p for p in existing_projects if p['name'].casefold() == candidate.casefold() and p['path'] != canonical_target),
        None,
    )
    if duplicate_case:
        raise ValueError(f'A project named "{duplicate_case["name"]}" is already registered at {duplicate_case["path"]}.')
    return candidate, root, registered_same_path


def _extract_folder_request(question):
    text = str(question or '').strip()
    if not text or discussion.discussion_only(text):
        return None
    # Strip trailing follow-up instruction if user asked to create folder AND dispatch work.
    followup = None
    split_match = re.match(
        r'^(.+?)\s+(?:and|then)\s+((?:ask|tell|have|let|run|create|build|implement|start|use)\b.+)$',
        text,
        re.I | re.S,
    )
    head = text
    if split_match and FOLDER_CREATION_RE.match(split_match[1].strip()):
        head = split_match[1].strip()
        followup = split_match[2].strip()
    parsed = discussion.new_project_request(head)
    if parsed is not None:
        return {'name': parsed['name'], 'followupTask': followup}
    match = FOLDER_CREATION_RE.match(head)
    if not match:
        return None
    raw_name = (match[1] or match[2] or '').strip()
    raw_name = re.sub(r'^(?:called|named|for)\s+', '', raw_name, flags=re.I).strip()
    return {'name': raw_name or None, 'followupTask': followup}


def confirm_or_cancel_folder(store, chat_store, thread, *, token=None, action='confirm', choice_text=None):
    """Execute idempotent confirmed folder creation, or cancel cleanly without filesystem writes."""
    _ensure_tables(chat_store)
    now = time.time()
    with chat_store.connect() as db:
        row = (
            db.execute('SELECT * FROM chat_coordination_pending WHERE token=? AND thread=? AND kind=?', (token, thread, 'folder')).fetchone()
            if token
            else db.execute(
                "SELECT * FROM chat_coordination_pending WHERE thread=? AND kind='folder' AND status='pending' ORDER BY created DESC LIMIT 1",
                (thread,),
            ).fetchone()
        )
    if not row:
        raise ValueError('No matching project folder request is awaiting confirmation.')
    payload = json.loads(row['payload'])
    if row['status'] == 'confirmed':
        return {**json.loads(row['result']), 'idempotentReplay': True}
    if row['status'] == 'cancelled':
        return {'status': 'cancelled', 'text': 'Project folder creation was already cancelled. No folder was created.', 'idempotentReplay': True}
    if now > row['expires']:
        with chat_store.connect() as db:
            db.execute("UPDATE chat_coordination_pending SET status='expired' WHERE token=?", (row['token'],))
        raise ValueError('That folder confirmation request expired. Ask again so I can preview the exact path.')

    if action == 'cancel' or (choice_text and CANCEL_RE.match(choice_text)):
        out = {'status': 'cancelled', 'token': row['token'], 'text': 'Project folder creation cancelled. Nothing was created on disk.'}
        with chat_store.connect() as db:
            db.execute("UPDATE chat_coordination_pending SET status='cancelled', result=? WHERE token=?", (json.dumps(out), row['token']))
        return out

    candidate, root, registered_same_path = validate_folder_candidate(store, payload['name'])
    if not candidate:
        raise ValueError('A project folder name is required before creation.')
    folder = root / candidate
    if registered_same_path:
        store.allow_root(registered_same_path['path'])
        project = store.project(registered_same_path['id'])
        reused = True
    else:
        root.mkdir(parents=True, exist_ok=True)
        folder.mkdir(parents=True, exist_ok=True)
        store.allow_root(folder)
        registered = store.register({'project_path': str(folder.resolve(strict=True)), 'project_name': candidate})
        project = store.project(registered['id'])
        reused = False

    out = {
        'status': 'confirmed',
        'token': row['token'],
        'projectId': project['id'],
        'projectName': project['name'],
        'projectPath': project['path'],
        'rootPath': str(root),
        'reused': reused,
        'followupTask': payload.get('followupTask'),
        'text': (
            f'Reused existing registered project “{project["name"]}” at `{project["path"]}` (ID: `{project["id"]}`).'
            if reused
            else f'Created project folder “{project["name"]}” inside `{root}` at `{project["path"]}` (ID: `{project["id"]}`).'
        ),
    }
    with chat_store.connect() as db:
        db.execute("UPDATE chat_coordination_pending SET status='confirmed', result=? WHERE token=?", (json.dumps(out), row['token']))
    return out


def inspect_agent_route(store, routing, agent, *, project=None, sessions=(), preferences=None, source_key=None):
    """Truthfully distinguish discovered, reachable, authorized, and source-capable routes."""
    agent = _normalize_agent_name(agent)
    preferences = preferences or {}
    legacy = routing.legacy_roles(preferences.get('agentRoles'))
    settings = routing.settings(legacy, preferences)
    disabled = (legacy or {}).get(agent, {}).get('enabled') is False

    projects = store.list_projects()
    all_mailboxes = [m for p in projects for m in Mailbox(store).list(p['id'])
                     if m['agent'] != 'motchi' and not (m['agent'] == 'copilot' and m['conversation'].startswith(COPILOT_REPLY_PREFIX))]
    match_agents = ('claude', 'claude-desktop') if agent == 'claude' else (agent,)
    agent_mailboxes_all = [m for m in all_mailboxes if m['agent'] in match_agents]
    general_id = None if project else _general_tasks_project_id(store)
    if project:
        scoped_mailboxes = [m for m in agent_mailboxes_all if m['project'] == project]
    elif general_id:
        scoped_mailboxes = [m for m in agent_mailboxes_all if m['project'] == general_id]
    else:
        scoped_mailboxes = list(agent_mailboxes_all)

    caps = wake_capabilities({'sessions': sessions}, mailboxes=all_mailboxes)
    cap = next((c for c in caps if c['agent'] == agent), None)

    if cap and cap.get('wakeSupported'):
        seen_ids = {m['id'] for m in scoped_mailboxes}
        enrolled_projects = [project] if project else ([general_id] if general_id else [p['id'] for p in projects])
        for pid in enrolled_projects:
            for enrolled in AgentWake(store).enrolled_sessions(pid):
                if enrolled['agent'] == agent and enrolled['mailbox_id'] not in seen_ids:
                    row_entry = {
                        'id': enrolled['mailbox_id'],
                        'project': enrolled['project'],
                        'agent': enrolled['agent'],
                        'conversation': enrolled['conversation'],
                        'run': enrolled['run'],
                    }
                    scoped_mailboxes.append(row_entry)
                    seen_ids.add(row_entry['id'])

    project_path = None
    if project:
        try:
            project_path = store.project(project)['path']
        except ValueError:
            project_path = None
    non_general_paths = [] if project else [p['path'] for p in projects if p['id'] != general_id and p.get('path')]

    matching_sessions = list(_matching_native_sessions(sessions, agent, project_path, non_general_paths))

    from hub_routing import claude_cli_executable, codex_cli_executable
    agent_mode = str((settings.get('agentModes') or {}).get(agent) or ('cli' if settings.get('claudeMode', 'cli') == 'cli' else 'normal' if agent == 'claude' else 'both')).strip().lower()
    local_exec = (
        local_hermes.executable() if agent == 'hermes'
        else claude_cli_executable() if agent == 'claude'
        else codex_cli_executable() if agent == 'codex'
        else None
    )
    local_ok = local_hermes.available({**preferences, 'agentRoles': legacy}) if agent == 'hermes' else False
    hermes_cli_ok = bool(agent == 'hermes' and local_exec and not disabled)
    codex_cli_ok = bool(agent == 'codex' and local_exec and not disabled)
    claude_cli_ok = bool(agent == 'claude' and local_exec and not disabled)

    discovered = bool(
        agent_mailboxes_all
        or matching_sessions
        or local_exec
        or (cap and (cap.get('sessionCount') or cap.get('mailboxCount') or cap.get('agent') in KNOWN_AGENTS))
        or agent in settings['roles'].values()
        or agent in (legacy or {})
    )

    native_ready = any(
        bool(s.get('supportsNativeRead') or (cap and cap.get('wakeSupported')))
        for s in matching_sessions
    )
    cooperative_ready = bool(scoped_mailboxes) and not disabled
    reachable = bool((native_ready or cooperative_ready or claude_cli_ok or hermes_cli_ok or codex_cli_ok) and not disabled)

    # Authorization checks MUST come from roles or explicit source policy, never UI "Live" or confidence!
    source_policies = store.setting('hub_source_policies')
    if not isinstance(source_policies, dict):
        source_policies = preferences.get('sourcePolicies') if isinstance(preferences.get('sourcePolicies'), dict) else {}
    agent_policy = source_policies.get(agent) if isinstance(source_policies.get(agent), dict) else {}
    denied_sources = set(agent_policy.get('deniedSources') or [])
    approved_sources = set(agent_policy.get('approvedSources') or [])
    saved_routing = store.setting('hub_routing')
    saved_roles = saved_routing.get('roles') if isinstance(saved_routing, dict) and isinstance(saved_routing.get('roles'), dict) else {}
    workbench_roles = store.setting('workbench_roles') or {}
    role_assigned = (
        agent in set(saved_roles.values())
        or agent in set(workbench_roles.values())
        or bool(source_policies and agent_policy.get('authorized'))
    )
    pa_assigned = saved_roles.get('personal_assistant') == agent or workbench_roles.get('personal_assistant') == agent
    source_capable = not disabled and (
        bool(approved_sources & ({source_key} if source_key else approved_sources))
        or (agent == 'hermes' and pa_assigned and (not source_key or source_key not in denied_sources))
    )
    authorized = not disabled and (role_assigned or source_capable or bool(agent_policy.get('authorized')))

    route_kind = (
        'native' if (native_ready and not disabled)
        else 'mailbox' if cooperative_ready
        else 'claude_cli' if claude_cli_ok
        else 'local_hermes' if (hermes_cli_ok or local_ok)
        else 'codex_cli' if codex_cli_ok
        else 'none'
    )
    selected_mailbox = scoped_mailboxes[0] if scoped_mailboxes else None
    selected_session = matching_sessions[0] if (native_ready and matching_sessions) else None

    blocker = None
    if disabled:
        blocker = f'{agent} is disabled in settings.'
    elif not reachable:
        if agent == 'hermes':
            if agent_mailboxes_all and project:
                blocker = f'Hermes has a mailbox in another project, not in the current project ({project}). Open a Hermes Paper Plane mailbox for this project first.'
            elif agent_mailboxes_all and not project and general_id:
                blocker = 'Hermes only has a mailbox in another project, not in General tasks. Open that project or check in Hermes under General tasks first.'
            elif local_ok:
                blocker = (
                    'Hermes is installed locally (`local_hermes`), but has no active Paper Plane mailbox for same-turn Motchi Link results, '
                    'and live idle-session wake for Hermes requires a separate gateway adapter.'
                )
            else:
                blocker = (
                    'Hermes is not reachable right now: there is no active Hermes Paper Plane mailbox, '
                    'and native Hermes idle-session wake requires a separate gateway adapter.'
                )
        else:
            blocker = f'{agent} has no active Paper Plane mailbox or reachable native session for this context.'

    return {
        'agent': agent,
        'discovered': discovered,
        'reachable': reachable,
        'cooperativeReachable': cooperative_ready,
        'nativeReachable': native_ready and not disabled,
        'nativeWakeSupported': bool(cap and cap.get('wakeSupported')),
        'localLaunchAvailable': bool(local_ok or claude_cli_ok),
        'authorized': authorized,
        'sourceCapable': source_capable,
        'disabled': disabled,
        'routeKind': route_kind,
        'agentMode': agent_mode,
        'mailbox': selected_mailbox,
        'allAgentMailboxes': scoped_mailboxes,
        'mailboxCount': len(scoped_mailboxes),
        'session': selected_session,
        'sessionCount': len(matching_sessions),
        'qualificationStatus': cap.get('qualificationStatus') if cap else None,
        'blocker': blocker,
    }


def _detect_personal_source(text):
    for pattern, key, label in PERSONAL_SOURCE_PATTERNS:
        if pattern.search(text):
            return key, label
    return None, None


def _calibrate_specialist_confidence(text, settings, route_status):
    """Deterministic calibrated confidence from observable linguistic + policy evidence."""
    cleaned = command_text(text).strip()
    source_key, source_label = _detect_personal_source(cleaned)
    named = explicit_agents(text, set(settings['roles'].values()))

    if named:
        agent = next(iter(named)) if len(named) == 1 else sorted(named)[0]
        return {
            'confidence': 0.98 if len(named) == 1 else 0.72,
            'candidateAgent': agent,
            'explicit': True,
            'sourceKey': source_key,
            'sourceLabel': source_label or 'explicit agent request',
            'signals': [f'explicit user recipient: {agent}'],
        }

    # Calendar ambiguity rule MUST trigger ask-which-calendar rather than high confidence.
    if CALENDAR_AMBIGUOUS_RE.search(cleaned) and not CALENDAR_QUALIFIED_RE.search(cleaned):
        return {
            'confidence': 0.55,
            'candidateAgent': settings['roles'].get('personal_assistant') or 'hermes',
            'explicit': False,
            'calendarAmbiguous': True,
            'sourceKey': 'calendar',
            'sourceLabel': 'calendar',
            'signals': ['calendar query lacks work/personal qualification'],
        }

    signals = []
    score = 0.0
    if source_key:
        score += 0.62
        signals.append(f'personal source domain detected ({source_label})')
        read_intent = bool(re.search(
            r'\b(?:which|what|show|check|list|read|remain(?:ing)?|left|status|progress|summary|summari[sz]e|unread|due|open)\b'
            r'|哪些|什么|多少|还有|剩余|没做完|查看|检查|未读|进度',
            cleaned,
            re.I,
        ))
        if read_intent and not discussion.discussion_only(cleaned):
            score += 0.22
            signals.append('direct read/status query intent')
        if route_status and route_status.get('sourceCapable') and route_status.get('authorized'):
            score += 0.12
            signals.append('approved specialist policy configured for personal source')
        elif route_status and route_status.get('discovered'):
            score += 0.04
            signals.append('specialist discovered without explicit source approval')
    elif WEAK_PERSONAL_CUE_RE.search(cleaned) and not discussion.discussion_only(cleaned):
        score = 0.68
        signals.append('ambiguous reference that could be personal records or local workspace')

    return {
        'confidence': round(min(0.99, score), 2),
        'candidateAgent': settings['roles'].get('personal_assistant') or 'hermes',
        'explicit': False,
        'calendarAmbiguous': False,
        'sourceKey': source_key,
        'sourceLabel': source_label,
        'signals': signals,
    }


def _find_recent_enquiry_context(chat_store, thread):
    with chat_store.connect() as db:
        rows = db.execute(
            'SELECT id, question, answer, status, result FROM chat_turns WHERE thread=? AND superseded=0 ORDER BY seq DESC LIMIT 6',
            (thread,),
        ).fetchall()
    for r in rows:
        res = json.loads(r['result'] or '{}')
        coord = res.get('coordination') or {}
        if coord.get('mode') in ('blocked', 'needs_choice', 'suggested_route') and coord.get('originalQuestion'):
            return coord.get('originalQuestion'), coord
        if not LINK_FOLLOWUP_RE.match(r['question']) and not CONFIRM_RE.match(r['question']):
            if res.get('deliveryStatus') in ('blocked', 'uncertain') or 'School 42' in r['question'] or coord.get('sourceKey'):
                return r['question'], coord
    return None, {}


def _save_pending(chat_store, thread, kind, question, payload):
    _ensure_tables(chat_store)
    token = 'coord-' + uuid.uuid4().hex[:16]
    now = time.time()
    with chat_store.connect() as db:
        db.execute(
            'INSERT INTO chat_coordination_pending(token, thread, kind, question, payload, status, created, expires) VALUES(?,?,?,?,?,?,?,?)',
            (token, thread, kind, question, json.dumps(payload, ensure_ascii=False), 'pending', now, now + PENDING_TTL_SECONDS),
        )
    return token


def _latest_pending(chat_store, thread, *, token=None, kinds=('folder', 'route', 'calendar', 'draft_confirm')):
    _ensure_tables(chat_store)
    placeholders = ','.join('?' for _ in kinds)
    with chat_store.connect() as db:
        if token:
            return db.execute(f'SELECT * FROM chat_coordination_pending WHERE token=? AND thread=? AND kind IN ({placeholders})', (token, thread, *kinds)).fetchone()
        return db.execute(
            f"SELECT * FROM chat_coordination_pending WHERE thread=? AND status='pending' AND kind IN ({placeholders}) ORDER BY created DESC LIMIT 1",
            (thread, *kinds),
        ).fetchone()


def _resolve_project_for_handoff(store, project_id, mailboxes):
    if project_id:
        return project_id, None
    general_id = _general_tasks_project_id(store)
    if general_id:
        return general_id, None
    distinct_projects = list(dict.fromkeys(m['project'] for m in mailboxes))
    if len(distinct_projects) == 1:
        return distinct_projects[0], None
    if len(distinct_projects) > 1:
        return None, mailboxes
    projects = store.list_projects()
    return (projects[0]['id'], None) if projects else (None, None)


def _dispatch_native_handoff(work, request, agent, text, *, project_id=None, route_status=None, coordination=None, session_id=None, label=None, auto_dispatch=True):
    generation = request['_generationId']
    session = (route_status or {}).get('session') or {}
    sid = session_id or session.get('id')
    if not sid:
        return None
    dest_label = label or f"{_agent_label(agent)} · {session.get('title') or sid}"
    op_id = f'chat-native-{generation}'
    native_target = {
        'kind': 'native',
        'id': sid,
        'label': dest_label,
        'agent': agent,
        **({'project': project_id} if project_id else {}),
    }
    draft = work.call('draft', {'id': op_id, 'text': text, 'target': native_target})
    if project_id:
        work.routing.remember(op_id, project_id, text, agent, 'coding', native_target, explicit=True)
    native_handoff = {
        'operationId': op_id,
        'sessionId': sid,
        'agent': agent,
        'label': dest_label,
        'status': 'queued' if auto_dispatch else 'draft',
    }
    coord = dict(coordination or {})
    coord.setdefault('routeKind', 'native')
    if not auto_dispatch:
        return {
            'text': f'Draft prepared for {dest_label}. Review and send it below.',
            'awaitingAnswer': True,
            'deliveryStatus': 'awaiting_confirmation',
            'nativeHandoff': native_handoff,
            'workbenchDraft': draft,
            'coordination': coord,
        }
    return {
        'text': f'Waiting for {dest_label}…',
        'deliveryStatus': 'waiting',
        'nativeHandoff': native_handoff,
        'nativeDispatch': {'id': draft['id'], 'revision': draft['revision'], 'sessionId': sid, 'autoSend': True},
        'coordination': coord,
    }


def _dispatch_mailbox_handoff(work, chat_store, request, thread, agent, text, *, project_id=None, route_status=None, coordination=None, preferences=None, read_source_mode='fixture', target_mailbox_id=None, route_kind_hint=None):
    from chat_handoff import send

    generation = request['_generationId']
    matching_mailboxes = [m for m in ((route_status or {}).get('allAgentMailboxes') or []) if (not project_id or m['project'] == project_id)]
    if not matching_mailboxes and (route_status or {}).get('mailbox'):
        matching_mailboxes = [route_status['mailbox']]
    if (route_kind_hint == 'native' or (not matching_mailboxes and (route_status or {}).get('routeKind') == 'native')) and not target_mailbox_id:
        auto_dispatch = (preferences or {}).get('autoDispatchTasks') is not False
        native_res = _dispatch_native_handoff(
            work, request, agent, text,
            project_id=project_id, route_status=route_status, coordination=coordination,
            session_id=(route_status or {}).get('session', {}).get('id') if isinstance((route_status or {}).get('session'), dict) else None,
            auto_dispatch=auto_dispatch,
        )
        if native_res is not None:
            return native_res
    if not matching_mailboxes and not target_mailbox_id and (route_status or {}).get('routeKind') in ('claude_cli', 'local_hermes', 'codex_cli'):
        proj_path = None
        if project_id:
            try:
                proj_path = work.store.project(project_id).get('path')
            except Exception:
                proj_path = None
        cli_res = _run_local_cli_fallback(work, agent, text, project_path=proj_path, route_status=route_status)
        if cli_res is not None:
            return cli_res
    resolved_project, ambiguous_mailboxes = _resolve_project_for_handoff(work.store, project_id, matching_mailboxes)
    if ambiguous_mailboxes and not target_mailbox_id:
        choices = [
            {'label': f"{m['agent']} · {m['conversation']}", 'mailboxId': m['id'], 'projectId': m['project']}
            for m in ambiguous_mailboxes
        ]
        token = _save_pending(chat_store, thread, 'route', text, {'agent': agent, 'question': text, 'choices': choices})
        return {
            'text': f'Multiple {agent.title()} Paper Plane mailboxes exist across projects. Choose which one to query.',
            'awaitingAnswer': True,
            'deliveryStatus': 'needs_choice',
            'pendingRoute': {'token': token, 'kind': 'route', 'agent': agent, 'question': text, 'choices': choices},
            'coordination': {'mode': 'needs_choice', 'agent': agent, 'routeStatus': route_status, 'originalQuestion': text},
        }
    if target_mailbox_id and matching_mailboxes:
        exact_mb = next((m for m in matching_mailboxes if m['id'] == target_mailbox_id), None)
        if exact_mb:
            resolved_project = exact_mb['project']
    if not resolved_project:
        return None
    coord = dict(coordination or {})
    coord.setdefault('readSourceMode', read_source_mode)
    coord.setdefault('routeKind', (route_status or {}).get('routeKind', 'mailbox'))
    coord.setdefault('routeStatus', {
        k: (route_status or {}).get(k)
        for k in ('agent', 'discovered', 'reachable', 'authorized', 'sourceCapable', 'routeKind', 'nativeWakeSupported', 'qualificationStatus')
    })
    coord.setdefault('trace', [{'step': 'route', 'agent': agent, 'status': 'queued', 'detail': f'Sending via Paper Plane ({coord["routeKind"]})'}])

    with chat_store.connect() as db:
        row = db.execute('SELECT result FROM chat_turns WHERE id=?', (generation,)).fetchone()
        base = json.loads(row['result'] or '{}') if row else {}
    req = dict(request, text=text)
    target_agent_id = (next((m['agent'] for m in matching_mailboxes if target_mailbox_id and m['id'] == target_mailbox_id), None)
                       or ((route_status or {}).get('mailbox') or {}).get('agent') or agent)
    sent = send(work.store, chat_store, req, {target_agent_id}, project=resolved_project, preferences=preferences, target_mailbox_id=target_mailbox_id)
    if not sent.get('deliveryStatus'):
        return {
            **sent,
            'deliveryStatus': 'blocked',
            'coordination': {**coord, 'mode': 'blocked', 'routeStatus': route_status},
        }
    with chat_store.connect() as db:
        row = db.execute('SELECT result FROM chat_turns WHERE id=?', (generation,)).fetchone()
        latest = json.loads(row['result'] or '{}') if row else {}
        if base.get('userAttachments') and 'userAttachments' not in latest:
            latest['userAttachments'] = base['userAttachments']
        if base.get('_attachmentsDigest') and '_attachmentsDigest' not in latest:
            latest['_attachmentsDigest'] = base['_attachmentsDigest']
        latest['coordination'] = coord
        db.execute('UPDATE chat_turns SET result=? WHERE id=?', (json.dumps(latest, ensure_ascii=False), generation))
    return {**sent, 'coordination': coord}


def _dispatch_orchestra_or_workflow(work, chat_store, turn_id, project_id, text, *, sessions=(), preferences=None, route_context=None):
    from hub_workflow import Workflows
    if not project_id:
        return {
            'status': 'needs_choice',
            'text': 'Choose or create a project folder first before starting an Orchestra or multi-agent workflow.',
            'deliveryStatus': 'blocked',
            'coordination': {'mode': 'blocked', 'reason': 'No project folder selected.'},
        }
    flow = Workflows(work.store)
    try:
        team, clean_text = work.orchestra.select(
            project_id,
            text,
            explicit=False,
        )
    except ValueError as exc:
        err = UserFacingError(str(exc)) if 'UserFacingError' in globals() else exc
        setattr(err, 'user_message', str(exc))
        raise err
    args = {
        'id': f'chatflow-{turn_id}',
        'project': project_id,
        'text': clean_text,
        'sessions': list(sessions or ()),
        'legacySettings': preferences or {},
        'wakeAuthorized': True,
    }
    if team:
        args['orchestra'] = team
    started = flow.start(args)
    wf_status = started.get('status')
    if wf_status in ('needs_choice', 'unavailable') or not started.get('id'):
        reason = started.get('reason') or 'Required workflow role is unassigned or offline.'
        return {
            'text': reason,
            'deliveryStatus': 'blocked',
            'coordination': {
                'mode': 'blocked',
                'reason': reason,
                'workflowStatus': wf_status or 'unavailable',
                'role': started.get('role'),
            },
        }
    target = started.get('target') or {}
    phase = started.get('phase', 'planning' if team else 'development')
    trace = [
        {
            'step': phase,
            'agent': target.get('agent', ''),
            'status': wf_status,
            'detail': f'Started {phase} stage assigned to {target.get("agent", "agent")}.',
        }
    ]
    chat_workflow = {
        'workflowId': started['id'],
        'project': project_id,
        'teamId': team['id'] if team else None,
        'teamName': team['name'] if team else None,
        'phase': phase,
        'status': wf_status,
        'agent': target.get('agent'),
    }
    waiting_text = (
        f'Orchestra ({team["name"]}) running · {phase} ({target.get("agent", "agent")})…'
        if team
        else f'Workflow running · {phase} ({target.get("agent", "agent")})…'
    )
    return {
        'text': waiting_text,
        'deliveryStatus': 'waiting',
        'chatWorkflow': chat_workflow,
        'coordination': {
            'mode': 'orchestra' if team else 'workflow',
            'workflowId': started['id'],
            'teamName': team['name'] if team else None,
            'phase': phase,
            'workflowStatus': wf_status,
            'trace': trace,
            'traceCollapsed': False,
        },
    }


def coordinate_enquiry(work, chat, request, args, bundle, question, dispatch_text):
    """Decide whether a conversation turn is direct agent chat, folder confirmation, scoped action, project transition, specialist routing, follow-up, Orchestra, or read-only Codex."""
    turn_id = request['_generationId']
    thread = chat.store.thread_key(args.get('thread'))
    project_id = args.get('project') or None
    sessions = tuple(args.get('sessions') or ())
    preferences = dict(args.get('legacySettings') or {})
    legacy_roles = preferences.get('agentRoles')
    settings = work.routing.settings(legacy_roles, preferences)
    auto_dispatch = bool(settings.get('autoDispatchTasks', True))
    if 'autoDispatchTasks' not in preferences:
        preferences['autoDispatchTasks'] = auto_dispatch

    # Group Chat room dispatch (Option 1: single event log + Decision Ledger + 3-tier context + MRT Map projection).
    group_match = re.match(r'^(?:group:)?project:([^:]+):([^:]+)$', thread or '')
    if group_match:
        from motchi_orchestration.group_room import GroupRoomStore, dispatch_group_turn, parse_explicit_mentions
        g_proj = project_id or group_match.group(1)
        g_team = group_match.group(2)
        saved_groups = work.store.setting('project_groups') or {}
        team_entry = next((g for g in (saved_groups.get(g_proj) or []) if isinstance(g, dict) and g.get('id') == g_team), None)
        members = list((team_entry or {}).get('agents') or [])
        known_members = set(members) | {'hermes', 'claude', 'codex', 'antigravity'}
        if parse_explicit_mentions(question, known_members):
            proj_path = None
            try:
                proj_path = work.store.project(g_proj).get('path')
            except Exception:
                proj_path = None
            room_store = GroupRoomStore(work.store)
            emit_run, _ = chat.make_emitter() if hasattr(chat, 'make_emitter') else (None, None)

            def _invoke_group_agent(agent_name, compiled_prompt, _ctx, tracker=None):
                route = inspect_agent_route(work.store, work.routing, agent_name, project=g_proj, sessions=sessions, preferences=preferences)
                cli_res = _run_local_cli_fallback(
                    work, agent_name, compiled_prompt, project_path=proj_path, route_status=route,
                    tracker=tracker, on_run_event=emit_run, permitted=request.get('_permitted'),
                )
                if cli_res is not None:
                    return cli_res
                return {'text': route.get('blocker') or f'{agent_name} is unavailable.', 'deliveryStatus': 'blocked', 'coordination': {'routeStatus': route}}

            result = dispatch_group_turn(
                room_store, thread, dispatch_text or question,
                project_id=g_proj, members=members, invoke_agent=_invoke_group_agent,
                on_run_event=emit_run,
            )
            sections = [f"**{_agent_label(r['agent'])}:**\n{r['text']}" for r in result['replies']]
            if result['decisions']:
                dec_lines = ['**Decisions:**']
                for d in result['decisions']:
                    if d['status'] == 'struck_off':
                        dec_lines.append(f"- ~~{d['title']}~~ — *{d['reason']}* (`{d['station_event_id']}`)")
                    else:
                        dec_lines.append(f"- **[{d['status'].upper()}]** {d['title']} (`{d['station_event_id']}`)")
                sections.append('\n'.join(dec_lines))
            return {
                'text': '\n\n'.join(sections) if sections else result.get('note', ''),
                'deliveryStatus': 'answered' if any(r['deliveryStatus'] == 'answered' for r in result['replies']) else 'blocked',
                'groupRoom': result,
                'agentRuns': result.get('agentRuns', []),
                'coordination': {
                    'mode': 'group_room',
                    'roomId': thread,
                    'projectId': g_proj,
                    'replies': len(result['replies']),
                    'decisions': len(result['decisions']),
                    'openGates': len(result['gates']),
                },
            }
    read_source_mode = args.get('readSourceMode') or 'fixture'
    project_threads = args.get('projectThreads') if isinstance(args.get('projectThreads'), dict) else None

    target_agent = _normalize_agent_name(args.get('targetAgent') or '')
    if project_id and not target_agent:
        remember_project_thread(chat.store, project_id, thread)

    # 0. Dedicated agent conversation tab routes directly to that exact bound session/mailbox (never Codex fallback).
    if target_agent and target_agent != 'motchi':
        emit_run, emit_delta = chat.make_emitter() if hasattr(chat, 'make_emitter') else (None, None)
        return _dispatch_direct_agent_chat(
            work,
            chat.store,
            request,
            thread,
            target_agent,
            question,
            dispatch_text,
            project_id=project_id,
            target_dest=args.get('targetDestination'),
            sessions=sessions,
            preferences=preferences,
            auto_dispatch=auto_dispatch,
            route_choice=args.get('routeChoice'),
            on_delta=emit_delta,
            on_run_event=emit_run,
            permitted=request.get('_permitted'),
        )

    # 1. Explicit UI action for pending folder confirmation.
    confirm_folder = args.get('confirmFolder')
    if isinstance(confirm_folder, dict):
        result = confirm_or_cancel_folder(
            work.store,
            chat.store,
            thread,
            token=confirm_folder.get('token'),
            action=confirm_folder.get('action', 'confirm'),
        )
        return {
            'text': result['text'],
            'deliveryStatus': 'confirmed' if result['status'] == 'confirmed' else 'cancelled',
            'projectId': result.get('projectId'),
            'projectName': result.get('projectName'),
            'projectPath': result.get('projectPath'),
            'coordination': {
                'mode': 'folder_created' if result['status'] == 'confirmed' else 'folder_cancelled',
                'token': result.get('token'),
                'projectId': result.get('projectId'),
                'projectName': result.get('projectName'),
                'projectPath': result.get('projectPath'),
                'rootPath': result.get('rootPath'),
                'idempotentReplay': bool(result.get('idempotentReplay')),
            },
        }

    # 2. Explicit UI action for pending route / calendar / project transition / scoped action confirmation.
    route_choice = args.get('routeChoice')
    if isinstance(route_choice, dict) and route_choice.get('token'):
        pending = _latest_pending(
            chat.store,
            thread,
            token=route_choice['token'],
            kinds=('route', 'calendar', 'draft_confirm', 'project_transition', 'scoped_action', 'direct_session'),
        )
        if not pending or pending['status'] != 'pending':
            raise ValueError('That routing choice is no longer active.')
        payload = json.loads(pending['payload'])
        action = route_choice.get('action', 'confirm')
        if action == 'cancel':
            with chat_store_connect(chat.store) as db:
                db.execute("UPDATE chat_coordination_pending SET status='cancelled' WHERE token=?", (pending['token'],))
            return {'text': 'Cancelled. Nothing was sent to any agent.', 'deliveryStatus': 'cancelled'}
        if action == 'fallback_codex':
            with chat_store_connect(chat.store) as db:
                db.execute("UPDATE chat_coordination_pending SET status='confirmed' WHERE token=?", (pending['token'],))
            return {'_overrideQuestion': payload.get('question') or question}
        if pending['kind'] == 'project_transition' or action == 'project_transition':
            chosen_proj_id = route_choice.get('projectId')
            if not chosen_proj_id:
                raise ValueError('Choose a project destination first.')
            proj = work.store.project(chosen_proj_id)
            with chat_store_connect(chat.store) as db:
                db.execute("UPDATE chat_coordination_pending SET status='confirmed' WHERE token=?", (pending['token'],))
            return _execute_project_transition(
                work,
                chat.store,
                request,
                thread,
                proj,
                payload.get('question') or question,
                payload.get('dispatchText') or payload.get('question') or question,
                sessions=sessions,
                preferences=preferences,
                auto_dispatch=auto_dispatch,
                project_threads=project_threads,
            )
        if pending['kind'] == 'scoped_action' or action == 'scoped_action':
            chosen_proj_id = route_choice.get('projectId') or payload.get('projectId') or project_id
            from_general = bool(payload.get('fromGeneral', project_id is None))
            choice_op_id = str(request.get('operationId') or f'scoped-choice-{pending["token"]}')
            with chat_store_connect(chat.store) as db:
                db.execute("UPDATE chat_coordination_pending SET status='confirmed' WHERE token=?", (pending['token'],))
            if chosen_proj_id and route_choice.get('qualifier') and payload.get('status'):
                proj = work.store.project(chosen_proj_id)
                task = next((t for t in proj.get('tasks', []) if t['id'] == route_choice['qualifier']), None)
                if not task:
                    raise ValueError('Selected checklist task no longer exists.')

                def do_chosen_mark():
                    old_status = task['status']
                    updated = work.store.manual_task(proj['id'], task['id'], payload['status'], proj['revision'])
                    return {
                        'text': f'Updated “{task["title"]}” in {proj["name"]}: {old_status} → {payload["status"]} (checklist revision {updated["revision"]}).',
                        'deliveryStatus': 'applied',
                        'linkedProject': {'projectId': proj['id'], 'projectName': proj['name'], 'projectPath': proj['path'], 'threadId': resolve_project_thread(chat.store, proj['id'], project_threads)},
                        'undoAction': {'kind': 'checklist', 'projectId': proj['id'], 'revision': updated['revision'], 'label': 'Undo checklist change'},
                        'coordination': {'mode': 'checklist_updated', 'projectId': proj['id'], 'taskId': task['id'], 'oldStatus': old_status, 'newStatus': payload['status'], 'revision': updated['revision']},
                    }

                return _apply_scoped_action_with_transition(
                    work, chat.store, request, thread, proj, payload.get('question') or question,
                    'checklist_status', do_chosen_mark, is_from_general=from_general,
                    project_threads=project_threads, op_id=choice_op_id,
                )
            res = _try_scoped_project_action(
                work, chat.store, request, thread, payload.get('question') or question,
                project_id=chosen_proj_id, project_threads=project_threads,
                from_general=from_general, op_id=choice_op_id,
            )
            if res:
                return res
            raise ValueError('Could not complete the selected project action.')
        agent = route_choice.get('agent') or payload.get('agent') or 'hermes'
        chosen_project = route_choice.get('projectId') or project_id
        route_status = inspect_agent_route(work.store, work.routing, agent, project=chosen_project, sessions=sessions, preferences=preferences, source_key=payload.get('sourceKey'))
        if not route_status['reachable']:
            return {
                'text': route_status['blocker'],
                'deliveryStatus': 'blocked',
                'coordination': {'mode': 'blocked', 'agent': agent, 'routeStatus': route_status, 'originalQuestion': payload.get('question')},
            }
        chosen_text = payload.get('question') or question
        if route_choice.get('qualifier'):
            chosen_text = f"{chosen_text} (Calendar scope: {route_choice['qualifier']})"
        with chat_store_connect(chat.store) as db:
            db.execute("UPDATE chat_coordination_pending SET status='confirmed' WHERE token=?", (pending['token'],))
        if route_choice.get('kind') == 'native':
            native_res = _dispatch_native_handoff(
                work, request, agent, chosen_text,
                project_id=chosen_project, route_status=route_status,
                session_id=route_choice.get('destinationId') or (route_status.get('session') or {}).get('id'),
                coordination={'mode': 'specialist_handoff', 'agent': agent, 'confidence': payload.get('confidence'), 'sourceKey': payload.get('sourceKey'), 'originalQuestion': chosen_text},
                auto_dispatch=True,
            )
            if native_res is not None:
                return native_res
        return _dispatch_mailbox_handoff(
            work,
            chat.store,
            request,
            thread,
            agent,
            chosen_text,
            project_id=chosen_project,
            route_status=route_status,
            preferences={**preferences, 'autoDispatchTasks': True},
            read_source_mode=read_source_mode,
            target_mailbox_id=route_choice.get('mailboxId') or (route_choice.get('destinationId') if route_choice.get('kind') == 'mailbox' else None),
            route_kind_hint=route_choice.get('kind'),
            coordination={'mode': 'specialist_handoff', 'agent': agent, 'confidence': payload.get('confidence'), 'sourceKey': payload.get('sourceKey'), 'originalQuestion': chosen_text},
        )

    if not question or bundle.get('images'):
        return None

    # 3. Check natural-language response to pending folder or route confirmation.
    pending_folder = _latest_pending(chat.store, thread, kinds=('folder',))
    if pending_folder and time.time() <= pending_folder['expires']:
        if CONFIRM_RE.match(question) or CANCEL_RE.match(question):
            action = 'cancel' if CANCEL_RE.match(question) else 'confirm'
            result = confirm_or_cancel_folder(work.store, chat.store, thread, token=pending_folder['token'], action=action, choice_text=question)
            coord = {
                'mode': 'folder_created' if result['status'] == 'confirmed' else 'folder_cancelled',
                'token': result.get('token'),
                'projectId': result.get('projectId'),
                'projectName': result.get('projectName'),
                'projectPath': result.get('projectPath'),
                'rootPath': result.get('rootPath'),
                'idempotentReplay': bool(result.get('idempotentReplay')),
            }
            if result['status'] == 'confirmed' and result.get('followupTask'):
                coord['followupTask'] = result['followupTask']
            return {
                'text': result['text'],
                'deliveryStatus': 'confirmed' if result['status'] == 'confirmed' else 'cancelled',
                'projectId': result.get('projectId'),
                'projectName': result.get('projectName'),
                'projectPath': result.get('projectPath'),
                'coordination': coord,
            }

    pending_route = _latest_pending(chat.store, thread, kinds=('route', 'calendar', 'draft_confirm'))
    if pending_route and time.time() <= pending_route['expires']:
        payload = json.loads(pending_route['payload'])
        if CANCEL_RE.match(question):
            with chat_store_connect(chat.store) as db:
                db.execute("UPDATE chat_coordination_pending SET status='cancelled' WHERE token=?", (pending_route['token'],))
            return {'text': 'Cancelled. Nothing was sent to any agent.', 'deliveryStatus': 'cancelled'}
        if CODEX_FALLBACK_RE.match(question):
            with chat_store_connect(chat.store) as db:
                db.execute("UPDATE chat_coordination_pending SET status='confirmed' WHERE token=?", (pending_route['token'],))
            return {'_overrideQuestion': payload.get('question') or question}
        if pending_route['kind'] == 'calendar':
            cal_choice = re.search(r'\b(work|personal|private|home|school\s*42)\b|工作|个人|私人', question, re.I)
            if cal_choice or CONFIRM_RE.match(question):
                qualifier = cal_choice[0] if cal_choice else question
                agent = payload.get('agent') or 'hermes'
                route_status = inspect_agent_route(work.store, work.routing, agent, project=project_id, sessions=sessions, preferences=preferences, source_key='calendar')
                if not route_status['reachable'] or not route_status['authorized']:
                    with chat_store_connect(chat.store) as db:
                        db.execute("UPDATE chat_coordination_pending SET status='cancelled' WHERE token=?", (pending_route['token'],))
                    reason = route_status['blocker'] or f'{agent} is not authorized for calendar reads.'
                    return {'text': reason, 'deliveryStatus': 'blocked', 'coordination': {'mode': 'blocked', 'agent': agent, 'routeStatus': route_status}}
                with chat_store_connect(chat.store) as db:
                    db.execute("UPDATE chat_coordination_pending SET status='confirmed' WHERE token=?", (pending_route['token'],))
                scoped_q = f'{payload["question"]} (Calendar: {qualifier})'
                return _dispatch_mailbox_handoff(work, chat.store, request, thread, agent, scoped_q, project_id=project_id, route_status=route_status, preferences={**preferences, 'autoDispatchTasks': True}, read_source_mode=read_source_mode, coordination={'mode': 'specialist_handoff', 'agent': agent, 'confidence': 0.95, 'sourceKey': 'calendar'})
        elif CONFIRM_RE.match(question) or re.search(rf'\b{re.escape(payload.get("agent", "hermes"))}\b', question, re.I):
            agent = payload.get('agent') or 'hermes'
            route_status = inspect_agent_route(work.store, work.routing, agent, project=project_id, sessions=sessions, preferences=preferences, source_key=payload.get('sourceKey'))
            if not route_status['reachable']:
                reason = route_status['blocker']
                return {'text': reason, 'deliveryStatus': 'blocked', 'coordination': {'mode': 'blocked', 'agent': agent, 'routeStatus': route_status, 'originalQuestion': payload.get('question')}}
            with chat_store_connect(chat.store) as db:
                db.execute("UPDATE chat_coordination_pending SET status='confirmed' WHERE token=?", (pending_route['token'],))
            return _dispatch_mailbox_handoff(work, chat.store, request, thread, agent, payload['question'], project_id=project_id, route_status=route_status, preferences={**preferences, 'autoDispatchTasks': True}, read_source_mode=read_source_mode, coordination={'mode': 'specialist_handoff', 'agent': agent, 'confidence': payload.get('confidence'), 'sourceKey': payload.get('sourceKey')})

    # 4. Controlled project folder request (ALWAYS ask + preview before any mkdir).
    folder_req = _extract_folder_request(question)
    if folder_req is not None:
        try:
            candidate, root, registered_same_path = validate_folder_candidate(work.store, folder_req['name'])
        except ValueError as err:
            return {
                'text': str(err),
                'deliveryStatus': 'blocked',
                'coordination': {'mode': 'folder_blocked', 'reason': str(err)},
            }
        if not candidate:
            return {
                'text': f'What subfolder name would you like under `{root}`? No folder has been created yet.',
                'awaitingAnswer': True,
                'coordination': {'mode': 'folder_needs_name', 'rootPath': str(root)},
            }
        target_path = str(root / candidate)
        token = _save_pending(
            chat.store,
            thread,
            'folder',
            question,
            {'name': candidate, 'rootPath': str(root), 'targetPath': target_path, 'followupTask': folder_req.get('followupTask')},
        )
        preview = (
            f'Confirm reusing existing project folder “{candidate}” inside `{root}` (`{target_path}`)?'
            if registered_same_path
            else f'Create new project folder “{candidate}” inside shared root `{root}`?\nFull path: `{target_path}`\nReply yes/confirm or click Confirm below — nothing was created yet.'
        )
        return {
            'text': preview,
            'awaitingAnswer': True,
            'deliveryStatus': 'awaiting_confirmation',
            'pendingFolder': {
                'token': token,
                'name': candidate,
                'rootPath': str(root),
                'targetPath': target_path,
                'reused': bool(registered_same_path),
                'followupTask': folder_req.get('followupTask'),
            },
            'coordination': {
                'mode': 'folder_confirmation',
                'token': token,
                'name': candidate,
                'rootPath': str(root),
                'targetPath': target_path,
            },
        }

    # 5. Follow-up status / link check (e.g. "link to Hermes right now?").
    followup_match = LINK_FOLLOWUP_RE.match(question)
    if followup_match:
        agent = _normalize_agent_name(followup_match[1] or followup_match[2] or followup_match[3])
        route_status = inspect_agent_route(work.store, work.routing, agent, project=project_id, sessions=sessions, preferences=preferences)
        status_summary = (
            f'{agent.title()} status — discovered: {"yes" if route_status["discovered"] else "no"}, '
            f'reachable: {"yes" if route_status["reachable"] else "no"} ({route_status["routeKind"]}), '
            f'authorized: {"yes" if route_status["authorized"] else "no"}.'
        )
        if not route_status['reachable']:
            return {
                'text': f'{status_summary}\n\n{route_status["blocker"]}',
                'deliveryStatus': 'blocked',
                'coordination': {'mode': 'link_status', 'agent': agent, 'routeStatus': route_status},
            }
        prev_question, prev_coord = _find_recent_enquiry_context(chat.store, thread)
        if prev_question and route_status['authorized']:
            if not auto_dispatch:
                token = _save_pending(chat.store, thread, 'route', prev_question, {'agent': agent, 'question': prev_question, 'confidence': 0.95, 'sourceKey': prev_coord.get('sourceKey')})
                return {
                    'text': f'{status_summary}\n\nReady to continue your previous question through {agent.title()}: “{prev_question}”. Confirm sending?',
                    'awaitingAnswer': True,
                    'deliveryStatus': 'awaiting_confirmation',
                    'pendingRoute': {'token': token, 'agent': agent, 'question': prev_question, 'confidence': 0.95},
                    'coordination': {'mode': 'link_ready', 'agent': agent, 'routeStatus': route_status, 'originalQuestion': prev_question},
                }
            sent = _dispatch_mailbox_handoff(
                work,
                chat.store,
                request,
                thread,
                agent,
                prev_question,
                project_id=project_id,
                route_status=route_status,
                preferences=preferences,
                read_source_mode=read_source_mode,
                coordination={'mode': 'link_followup_dispatched', 'agent': agent, 'routeStatus': route_status, 'originalQuestion': prev_question},
            )
            if sent:
                return sent
        return {
            'text': f'{status_summary} It is ready via {route_status["routeKind"]}. Tell me what you want {agent.title()} to check.',
            'deliveryStatus': 'ready',
            'coordination': {'mode': 'link_status', 'agent': agent, 'routeStatus': route_status},
        }

    # 5b. Explicit reversible scoped project actions (checklist status, checklist undo, private comment).
    explicit_op = args.get('operationId') or request.get('operationId')
    scoped_action = _try_scoped_project_action(
        work,
        chat.store,
        request,
        thread,
        question,
        project_id=project_id,
        project_threads=project_threads,
        op_id=explicit_op,
    )
    if scoped_action is not None:
        return scoped_action

    # 5c. Explicit edit or continue working on a project from General Chat (durable one-time transition).
    transition_req = {**request, 'operationId': explicit_op} if explicit_op else request
    transition = _try_general_project_transition(
        work,
        chat.store,
        transition_req,
        thread,
        question,
        dispatch_text,
        project_id=project_id,
        sessions=sessions,
        preferences=preferences,
        auto_dispatch=auto_dispatch,
        project_threads=project_threads,
    )
    if transition is not None:
        return transition

    # 6. Orchestra multi-role workflow in conversation (or explicit @team).
    orchestra_match = None
    if not bundle.get('items'):
        try:
            if ORCHESTRA_HINT_RE.search(question):
                orchestra_match = True
            elif project_id and discussion.work_request(question):
                orchestra_match = bool(work.orchestra.select(project_id, question, explicit=bool(explicit_agents(question)))[0])
        except ValueError as exc:
            return {'text': str(exc), 'deliveryStatus': 'blocked', 'coordination': {'mode': 'blocked', 'reason': str(exc)}}
    if orchestra_match:
        return _dispatch_orchestra_or_workflow(
            work,
            chat.store,
            turn_id,
            project_id,
            dispatch_text or question,
            sessions=sessions,
            preferences=preferences,
        )

    # 7. Calibrated specialist read & explicit addressee routing.
    cal = _calibrate_specialist_confidence(question, settings, None)
    agent = cal['candidateAgent']
    route_status = inspect_agent_route(work.store, work.routing, agent, project=project_id, sessions=sessions, preferences=preferences, source_key=cal.get('sourceKey'))
    cal = _calibrate_specialist_confidence(question, settings, route_status)

    # 7a. Ask-which-calendar rule.
    if cal.get('calendarAmbiguous'):
        token = _save_pending(chat.store, thread, 'calendar', question, {'agent': agent, 'question': question, 'sourceKey': 'calendar', 'confidence': cal['confidence']})
        return {
            'text': 'Which calendar do you mean — work calendar or personal calendar?',
            'awaitingAnswer': True,
            'deliveryStatus': 'awaiting_confirmation',
            'pendingRoute': {
                'token': token,
                'kind': 'calendar',
                'agent': agent,
                'question': question,
                'confidence': cal['confidence'],
                'choices': [{'label': 'Personal calendar', 'qualifier': 'personal'}, {'label': 'Work calendar', 'qualifier': 'work'}],
            },
            'coordination': {'mode': 'ask_which_calendar', 'confidence': cal['confidence'], 'signals': cal['signals'], 'routeStatus': route_status},
        }

    # 7b. Explicit recipient (`Ask Hermes ...`, `@codex`, etc.).
    named = explicit_agents(question, set(settings['roles'].values()))
    if named:
        if len(named) == 1:
            explicit_agent = next(iter(named))
            explicit_status = inspect_agent_route(work.store, work.routing, explicit_agent, project=project_id, sessions=sessions, preferences=preferences, source_key=cal.get('sourceKey'))
            if not explicit_status['reachable']:
                return {
                    'text': explicit_status['blocker'],
                    'deliveryStatus': 'blocked',
                    'coordination': {'mode': 'blocked', 'agent': explicit_agent, 'confidence': 0.98, 'routeStatus': explicit_status, 'sourceKey': cal.get('sourceKey'), 'originalQuestion': question},
                }
            if explicit_agent == 'claude' and explicit_status.get('routeKind') == 'claude_cli':
                proj_path = None
                if project_id:
                    try:
                        proj_path = work.store.project(project_id).get('path')
                    except ValueError:
                        proj_path = None
                cli_res = _run_claude_cli(work, dispatch_text or question, project_path=proj_path, route_status=explicit_status)
                if cli_res is not None:
                    return cli_res
            sent = _dispatch_mailbox_handoff(
                work,
                chat.store,
                request,
                thread,
                explicit_agent,
                dispatch_text or question,
                project_id=project_id,
                route_status=explicit_status,
                preferences=preferences,
                read_source_mode=read_source_mode,
                coordination={'mode': 'explicit_handoff', 'agent': explicit_agent, 'confidence': 0.98, 'routeStatus': explicit_status, 'sourceKey': cal.get('sourceKey'), 'originalQuestion': question},
            )
            if sent:
                return sent
        # Fallback to chat_handoff's exact multi/unknown error semantics when needed
        from chat_handoff import send
        return send(work.store, chat.store, dict(request, text=dispatch_text or question), named, project=project_id, preferences=preferences)

    # 7c. Implicit personal/external source read (e.g. School 42): Hermes first ONLY when >=90% + authorized + sourceCapable + reachable!
    if cal.get('sourceKey') or cal['confidence'] > 0:
        if cal['confidence'] >= CONFIDENCE_THRESHOLD and route_status['authorized'] and route_status['sourceCapable'] and route_status['reachable']:
            if not auto_dispatch:
                token = _save_pending(chat.store, thread, 'route', question, {'agent': agent, 'question': dispatch_text or question, 'confidence': cal['confidence'], 'sourceKey': cal.get('sourceKey')})
                return {
                    'text': f'I matched {cal["sourceLabel"]} ({int(round(cal["confidence"] * 100))}% confidence). Consult {agent.title()} via {route_status["routeKind"]}?',
                    'awaitingAnswer': True,
                    'deliveryStatus': 'awaiting_confirmation',
                    'pendingRoute': {'token': token, 'kind': 'route', 'agent': agent, 'question': question, 'confidence': cal['confidence']},
                    'coordination': {'mode': 'awaiting_dispatch_approval', 'agent': agent, 'confidence': cal['confidence'], 'routeStatus': route_status, 'originalQuestion': question},
                }
            sent = _dispatch_mailbox_handoff(
                work,
                chat.store,
                request,
                thread,
                agent,
                dispatch_text or question,
                project_id=project_id,
                route_status=route_status,
                preferences=preferences,
                read_source_mode=read_source_mode,
                coordination={
                    'mode': 'specialist_handoff',
                    'agent': agent,
                    'confidence': cal['confidence'],
                    'signals': cal['signals'],
                    'sourceKey': cal.get('sourceKey'),
                    'sourceLabel': cal.get('sourceLabel'),
                    'originalQuestion': question,
                },
            )
            if sent:
                return sent

        # Below confidence OR missing source capability OR unreachable route: NEVER silently fall back to read-only Codex!
        if cal['confidence'] < CONFIDENCE_THRESHOLD or not (route_status['authorized'] and route_status['sourceCapable']):
            pct = int(round(cal['confidence'] * 100))
            why = (
                f'Confidence is {pct}% (below the 90% auto-route threshold).'
                if cal['confidence'] < CONFIDENCE_THRESHOLD
                else f'{agent.title()} is not authorized/configured for {cal.get("sourceLabel") or "this source"} (route authorization is never inferred from confidence or UI status).'
            )
            token = _save_pending(chat.store, thread, 'route', question, {'agent': agent, 'question': dispatch_text or question, 'confidence': cal['confidence'], 'sourceKey': cal.get('sourceKey')})
            return {
                'text': f'{why} Would you like me to ask {agent.title()} directly (or answer from local context with Codex instead)?',
                'awaitingAnswer': True,
                'deliveryStatus': 'needs_choice',
                'pendingRoute': {
                    'token': token,
                    'kind': 'route',
                    'agent': agent,
                    'question': question,
                    'confidence': cal['confidence'],
                    'choices': [
                        {'label': f'Ask {agent.title()}', 'action': 'confirm', 'agent': agent},
                        {'label': 'Answer with Codex instead', 'action': 'fallback_codex'},
                    ],
                },
                'coordination': {
                    'mode': 'needs_choice',
                    'agent': agent,
                    'confidence': cal['confidence'],
                    'signals': cal['signals'],
                    'sourceKey': cal.get('sourceKey'),
                    'routeStatus': route_status,
                    'originalQuestion': question,
                },
            }

        # High confidence & authorized & sourceCapable, but unreachable right now: report exact blocker!
        return {
            'text': f'I matched {cal["sourceLabel"]} for {agent.title()}, but cannot auto-route right now.\n\n{route_status["blocker"]}',
            'deliveryStatus': 'blocked',
            'coordination': {
                'mode': 'blocked',
                'agent': agent,
                'confidence': cal['confidence'],
                'signals': cal['signals'],
                'sourceKey': cal.get('sourceKey'),
                'routeStatus': route_status,
                'originalQuestion': question,
            },
        }

    return None


def chat_store_connect(chat_store):
    return chat_store.connect()
