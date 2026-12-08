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
            '''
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
    agent_mailboxes_all = [m for m in all_mailboxes if m['agent'] == agent]
    if project:
        scoped_mailboxes = [m for m in agent_mailboxes_all if m['project'] == project]
    else:
        scoped_mailboxes = list(agent_mailboxes_all)

    caps = wake_capabilities({'sessions': sessions}, mailboxes=all_mailboxes)
    cap = next((c for c in caps if c['agent'] == agent), None)

    if cap and cap.get('wakeSupported'):
        seen_ids = {m['id'] for m in scoped_mailboxes}
        enrolled_projects = [project] if project else [p['id'] for p in projects]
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

    matching_sessions = []
    for row in sessions or ():
        if not isinstance(row, dict):
            continue
        client = _normalize_agent_name(row.get('client') or row.get('source') or '')
        if client != agent:
            continue
        if row.get('reachable') is False or str(row.get('state', '')).lower() in ('offline', 'disconnected', 'retired'):
            continue
        if project_path:
            folder = row.get('project') or row.get('cwd')
            if not isinstance(folder, str):
                continue
            try:
                if os.path.normcase(str(Path(folder).expanduser().resolve())) != project_path:
                    continue
            except OSError:
                continue
        matching_sessions.append(row)

    local_exec = local_hermes.executable() if agent == 'hermes' else None
    local_ok = local_hermes.available({**preferences, 'agentRoles': legacy}) if agent == 'hermes' else False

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
    reachable = bool((native_ready or cooperative_ready) and not disabled)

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

    route_kind = 'native' if (native_ready and not disabled) else 'mailbox' if cooperative_ready else ('local_hermes' if local_ok else 'none')
    selected_mailbox = scoped_mailboxes[0] if scoped_mailboxes else None
    selected_session = matching_sessions[0] if (native_ready and matching_sessions) else None

    blocker = None
    if disabled:
        blocker = f'{agent} is disabled in settings.'
    elif not reachable:
        if agent == 'hermes':
            if agent_mailboxes_all and project:
                blocker = f'Hermes has a mailbox in another project, not in the current project ({project}). Open a Hermes Paper Plane mailbox for this project first.'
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
        'localLaunchAvailable': bool(local_ok),
        'authorized': authorized,
        'sourceCapable': source_capable,
        'disabled': disabled,
        'routeKind': route_kind,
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
    general_path = store.folder.parent / 'Projects' / 'General tasks'
    with store.connect() as db:
        registered = db.execute('SELECT id FROM projects WHERE path=?', (str(general_path.resolve()),)).fetchone() if general_path.exists() else None
    general_id = registered['id'] if registered else None
    if general_id and any(m['project'] == general_id for m in mailboxes):
        return general_id, None
    distinct_projects = list(dict.fromkeys(m['project'] for m in mailboxes))
    if len(distinct_projects) == 1:
        return distinct_projects[0], None
    if len(distinct_projects) > 1:
        return None, mailboxes
    if general_id:
        return general_id, None
    projects = store.list_projects()
    return (projects[0]['id'], None) if projects else (None, None)


def _dispatch_mailbox_handoff(work, chat_store, request, thread, agent, text, *, project_id=None, route_status=None, coordination=None, preferences=None, read_source_mode='fixture'):
    from chat_handoff import send

    generation = request['_generationId']
    matching_mailboxes = [m for m in ((route_status or {}).get('allAgentMailboxes') or []) if (not project_id or m['project'] == project_id)]
    if not matching_mailboxes and (route_status or {}).get('mailbox'):
        matching_mailboxes = [route_status['mailbox']]
    resolved_project, ambiguous_mailboxes = _resolve_project_for_handoff(work.store, project_id, matching_mailboxes)
    if ambiguous_mailboxes:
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
    sent = send(work.store, chat_store, req, {agent}, project=resolved_project, preferences=preferences)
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
    team, clean_text = work.orchestra.select(
        project_id,
        text,
        explicit=False,
    )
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
    """Decide whether a conversation turn is folder confirmation, specialist routing, follow-up, Orchestra, or read-only Codex."""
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
    read_source_mode = args.get('readSourceMode') or 'fixture'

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

    # 2. Explicit UI action for pending route / calendar / confidence confirmation.
    route_choice = args.get('routeChoice')
    if isinstance(route_choice, dict) and route_choice.get('token'):
        pending = _latest_pending(chat.store, thread, token=route_choice['token'], kinds=('route', 'calendar', 'draft_confirm'))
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
            return None  # Let read-only Codex answer the original question cleanly.
        agent = route_choice.get('agent') or payload.get('agent') or 'hermes'
        route_status = inspect_agent_route(work.store, work.routing, agent, project=project_id, sessions=sessions, preferences=preferences, source_key=payload.get('sourceKey'))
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
        chosen_project = route_choice.get('projectId') or project_id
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

    # 6. Orchestra multi-role workflow in conversation (or explicit @team).
    if not bundle.get('items') and (
        ORCHESTRA_HINT_RE.search(question)
        or (project_id and discussion.work_request(question) and work.orchestra.select(project_id, question, explicit=bool(explicit_agents(question)))[0])
    ):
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
            if not auto_dispatch:
                token = _save_pending(chat.store, thread, 'route', question, {'agent': explicit_agent, 'question': dispatch_text or question, 'confidence': 0.98, 'sourceKey': cal.get('sourceKey')})
                return {
                    'text': f'Send this request to {explicit_agent}?',
                    'awaitingAnswer': True,
                    'deliveryStatus': 'awaiting_confirmation',
                    'pendingRoute': {'token': token, 'kind': 'route', 'agent': explicit_agent, 'question': question, 'confidence': 0.98},
                    'coordination': {'mode': 'awaiting_dispatch_approval', 'agent': explicit_agent, 'confidence': 0.98, 'routeStatus': explicit_status},
                }
            if not explicit_status['reachable']:
                return {
                    'text': explicit_status['blocker'],
                    'deliveryStatus': 'blocked',
                    'coordination': {'mode': 'blocked', 'agent': explicit_agent, 'confidence': 0.98, 'routeStatus': explicit_status, 'sourceKey': cal.get('sourceKey'), 'originalQuestion': question},
                }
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
