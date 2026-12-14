"""Shared capability matrix and durable idle-agent wake coordinator for Paper Planes.

When user-authorized work is queued in `paper_planes` for an idle connected agent
mailbox, this module matches the exact (project/linked-repo-worktree, agent,
conversation, run) target without substituting another chat or model, verifies
native approvals, live session state, and account limits, and plans or records a
minimal native wake instruction through Motchi's supported adapter
(`motchi_message:send_message`).

Routine wakes never mutate `paper_planes.status` or auto-retry uncertain claims.
Separated wake states (`queued`, `waiting_idle`, `wake_requested`,
`agent_acknowledged`, `result`, `failure`) live in `paper_plane_wakes`.
Automatic wakes are restricted to explicit user-authorized launch provenance
(`native_workbench`, `named_agent_chat`, `authorized_workflow`, or
`explicit_enrollment`) recorded in `paper_plane_wake_grants`.
"""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import threading
import time
import uuid

from agent_store import state

_PROCESS_BOOT_ID = uuid.uuid4().hex
BOOT_TOKEN = f'pid:{os.getpid()}:{_PROCESS_BOOT_ID}'
CLAIM_LEASE_SECONDS = 30.0
_CLAIM_LOCK = threading.Lock()

SEPARATED_STATES = (
    'queued',
    'waiting_idle',
    'wake_requested',
    'agent_acknowledged',
    'result',
    'failure',
)

ALLOWED_PROVENANCES = frozenset((
    'native_workbench',
    'named_agent_chat',
    'authorized_workflow',
    'explicit_enrollment',
))

_ACTIVE_STATES = frozenset(('running', 'active', 'working', 'thinking', 'streaming'))
_APPROVAL_STATES = frozenset(('waiting', 'waitingforapproval', 'waitingoninput', 'approval', 'approval_required'))
_OFFLINE_STATES = frozenset(('offline', 'disconnected', 'retired', 'closed', 'unavailable'))

CAPABILITY_MATRIX = {
    'antigravity': {
        'agent': 'antigravity',
        'name': 'Antigravity',
        'wakeSupported': True,
        'wakeMechanism': 'native_local_service',
        'qualificationStatus': 'live_verified_macos',
        'needsSeparateAdapter': False,
        'preservesModelAndApprovals': True,
        'supportedPlatforms': ('darwin', 'linux'),
        'liveVerifiedPlatforms': ('darwin',),
        'verificationLevel': 'live_verified',
        'requiresPluginCheckin': False,
        'notes': (
            'Live-verified on macOS against local LanguageServerService '
            '(SendUserCascadeMessage WHEN_IDLE, omitting stale cascadeConfig so the '
            'active cascade model and native approvals stay intact without GUI injection). '
            'Linux LanguageServerService discovery is upstream-unverified; Windows local-service '
            'discovery is unsupported in the pinned host.'
        ),
    },
    'codex': {
        'agent': 'codex',
        'name': 'Codex',
        'wakeSupported': True,
        'wakeMechanism': 'native_desktop_ipc_or_daemon_queue',
        'qualificationStatus': 'host_contract_only',
        'needsSeparateAdapter': False,
        'preservesModelAndApprovals': True,
        'supportedPlatforms': ('darwin', 'linux', 'win32'),
        'liveVerifiedPlatforms': (),
        'verificationLevel': 'host_contract_only',
        'requiresPluginCheckin': False,
        'notes': (
            'Host contract queues/wakes an idle Codex thread via Desktop owner IPC, shared '
            'daemon socket, or thread/queue/add + codex://threads/wake/ without interrupting '
            'an active turn; live idle-wake round trip still requires verification.'
        ),
    },
    'claude': {
        'agent': 'claude',
        'name': 'Claude Code',
        'wakeSupported': True,
        'wakeMechanism': 'native_channel_plugin',
        'qualificationStatus': 'plugin_contract_conditional',
        'needsSeparateAdapter': False,
        'preservesModelAndApprovals': True,
        'supportedPlatforms': ('darwin', 'linux', 'win32'),
        'liveVerifiedPlatforms': (),
        'verificationLevel': 'plugin_contract_only',
        'requiresPluginCheckin': True,
        'notes': (
            'Plugin contract submits once the session is idle through Agent HUD Claude Code '
            'plugin when checked in (`reachable: true`); refuses when plugin check-in is '
            'expired or messaging is disabled. Live idle-wake round trip not yet verified.'
        ),
    },
    'deepseek': {
        'agent': 'deepseek',
        'name': 'DeepSeek Harness',
        'wakeSupported': True,
        'wakeMechanism': 'native_channel_plugin',
        'qualificationStatus': 'plugin_contract_conditional',
        'needsSeparateAdapter': False,
        'preservesModelAndApprovals': True,
        'supportedPlatforms': ('darwin', 'linux', 'win32'),
        'liveVerifiedPlatforms': (),
        'verificationLevel': 'plugin_contract_only',
        'requiresPluginCheckin': True,
        'notes': (
            'Plugin contract queues a message in the exact DeepSeek Harness session when its '
            'plugin is loaded and checked in (`reachable: true`). Live idle-wake round trip '
            'not yet verified.'
        ),
    },
    'hermes': {
        'agent': 'hermes',
        'name': 'Hermes',
        'wakeSupported': False,
        'wakeMechanism': 'cooperative_polling_only',
        'qualificationStatus': 'unavailable_needs_adapter',
        'needsSeparateAdapter': True,
        'preservesModelAndApprovals': True,
        'supportedPlatforms': ('darwin', 'linux', 'win32'),
        'liveVerifiedPlatforms': (),
        'verificationLevel': 'cooperative_only',
        'requiresPluginCheckin': False,
        'notes': (
            'Reads Motchi Link Paper Planes cooperatively during active turns '
            '(docs/PAPER_PLANE_ROUTES.md). local_hermes launches new Terminal tasks '
            'only; waking an idle open Hermes chat requires a separate qualified '
            'Hermes session-wake/gateway adapter.'
        ),
    },
    'opencode': {
        'agent': 'opencode',
        'name': 'OpenCode',
        'wakeSupported': False,
        'wakeMechanism': 'cooperative_polling_only',
        'qualificationStatus': 'unverified_observer_only',
        'needsSeparateAdapter': True,
        'preservesModelAndApprovals': True,
        'supportedPlatforms': ('darwin', 'linux', 'win32'),
        'liveVerifiedPlatforms': (),
        'verificationLevel': 'observer_only',
        'requiresPluginCheckin': False,
        'notes': (
            'Pinned host includes turn observers only; upstream OpenCode 1/2 observer '
            'prompt/promptAsync wake lacks qualification in Motchi and needs a separate '
            'verified adapter.'
        ),
    },
    'pi': {
        'agent': 'pi',
        'name': 'Pi',
        'wakeSupported': False,
        'wakeMechanism': 'cooperative_polling_only',
        'qualificationStatus': 'unverified_observer_only',
        'needsSeparateAdapter': True,
        'preservesModelAndApprovals': True,
        'supportedPlatforms': ('darwin', 'linux', 'win32'),
        'liveVerifiedPlatforms': (),
        'verificationLevel': 'observer_only',
        'requiresPluginCheckin': False,
        'notes': (
            'Pinned host includes extension turn observer only; idle submission adapter '
            'needs separate qualification in Motchi.'
        ),
    },
}

_COOPERATIVE_CLIENTS = (
    ('claude-desktop', 'Claude Desktop'),
    ('copilot', 'GitHub Copilot'),
    ('cursor', 'Cursor'),
    ('kimi-desktop', 'Kimi Desktop'),
    ('kimi', 'Kimi Code'),
    ('trae', 'TRAE'),
    ('qoder', 'Qoder'),
    ('zcode', 'ZCode'),
    ('qwen', 'Qwen Code'),
    ('kilo', 'Kilo Code'),
    ('mimo', 'MiMo Code'),
    ('omp', 'Oh My Pi'),
    ('cline', 'Cline'),
    ('devin', 'Devin'),
    ('droid', 'Droid'),
    ('goose', 'Goose'),
    ('grok', 'Grok'),
    ('minimax', 'MiniMax'),
    ('openclaw', 'OpenClaw'),
    ('buddy', 'CodeBuddy'),
)

for _slug, _label in _COOPERATIVE_CLIENTS:
    _observer_only = _slug in ('kilo', 'mimo', 'omp')
    CAPABILITY_MATRIX[_slug] = {
        'agent': _slug,
        'name': _label,
        'wakeSupported': False,
        'wakeMechanism': 'cooperative_polling_only',
        'qualificationStatus': 'unverified_observer_only' if _observer_only else 'unavailable_needs_adapter',
        'needsSeparateAdapter': True,
        'preservesModelAndApprovals': True,
        'supportedPlatforms': ('darwin', 'linux', 'win32'),
        'liveVerifiedPlatforms': (),
        'verificationLevel': 'observer_only' if _observer_only else 'cooperative_only',
        'requiresPluginCheckin': False,
        'notes': (
            'Uses cooperative Motchi Link polling during an active turn '
            '(docs/PAPER_PLANE_ROUTES.md); no native idle-session wake adapter is '
            'present in the pinned Motchi host.'
        ),
    }


def _bare_session_id(agent, session_id):
    raw = str(session_id or '').strip()
    if not raw:
        return ''
    if agent == 'antigravity' and raw.startswith('antigravity:'):
        return raw[len('antigravity:'):]
    if agent == 'deepseek' and raw.startswith('deepseek:'):
        return raw[len('deepseek:'):]
    for prefix in ('antigravity:', 'deepseek:'):
        if raw.startswith(prefix):
            return raw[len(prefix):]
    return raw


def _canonical_path(value):
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return os.path.normcase(str(Path(value).expanduser().resolve()))
    except OSError:
        return os.path.normcase(value.strip())


def _git_common_dir(canon_path, cache=None):
    if not canon_path:
        return None
    if cache is not None and canon_path in cache:
        return cache[canon_path]
    result = None
    path_obj = Path(canon_path)
    if path_obj.is_dir():
        env = {k: v for k, v in os.environ.items()
               if k not in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE')}
        try:
            proc = subprocess.run(
                ['git', '-C', str(path_obj), 'rev-parse', '--git-common-dir'],
                capture_output=True, text=True, timeout=3, env=env,
            )
            if proc.returncode == 0:
                raw = proc.stdout.strip()
                if raw:
                    common = Path(raw)
                    if not common.is_absolute():
                        common = path_obj / common
                    result = _canonical_path(str(common))
        except (OSError, subprocess.SubprocessError):
            result = None
    if cache is not None:
        cache[canon_path] = result
    return result


def _projects_match(wanted_project, session_project, cache=None):
    """Match exact paths or confirmed linked Git checkouts sharing a common .git dir."""
    wanted = _canonical_path(wanted_project)
    actual = _canonical_path(session_project)
    if not wanted or not actual:
        return False
    if wanted == actual:
        return True
    common_wanted = _git_common_dir(wanted, cache=cache)
    common_actual = _git_common_dir(actual, cache=cache)
    return bool(common_wanted and common_actual and common_wanted == common_actual)


def _owner_is_alive(claim_owner, current_owner=None):
    if not claim_owner:
        return False
    if current_owner and claim_owner == current_owner:
        return True
    if claim_owner.startswith('pid:'):
        parts = claim_owner.split(':', 2)
        if len(parts) >= 2:
            try:
                pid = int(parts[1])
            except ValueError:
                return False
            if pid <= 0:
                return False
            if pid == os.getpid():
                # Same Python process only if current_owner didn't mismatch? Even across two instances in one test process, pid==os.getpid() is alive.
                return True
            if sys.platform == 'win32':
                import ctypes
                handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
                if handle:
                    ctypes.windll.kernel32.CloseHandle(handle)
                    return True
                return False
            try:
                os.kill(pid, 0)
                return True
            except ProcessLookupError:
                return False
            except PermissionError:
                return True
            except OSError:
                return False
    return True


def capability_for(agent, *, platform=None):
    plat = platform or sys.platform
    slug = str(agent or '').strip().lower()
    base = CAPABILITY_MATRIX.get(slug)
    if not base:
        return {
            'agent': slug or 'unknown',
            'name': (slug or 'Unknown').replace('-', ' ').title(),
            'wakeSupported': False,
            'wakeMechanism': 'cooperative_polling_only',
            'qualificationStatus': 'unavailable_needs_adapter',
            'needsSeparateAdapter': True,
            'preservesModelAndApprovals': True,
            'supportedPlatforms': ['darwin', 'linux', 'win32'],
            'liveVerifiedPlatforms': [],
            'liveVerified': False,
            'verificationLevel': 'cooperative_only',
            'requiresPluginCheckin': False,
            'platformSupported': False,
            'notes': 'Agent has no verified idle-session wake adapter; use cooperative Motchi Link pickup.',
        }
    plat_ok = plat in base.get('supportedPlatforms', ())
    live_plats = list(base.get('liveVerifiedPlatforms', ()))
    live_verified = bool(plat_ok and plat in live_plats)
    qual = base['qualificationStatus']
    if slug == 'antigravity':
        if plat == 'darwin':
            qual = 'live_verified_macos'
        elif plat in base['supportedPlatforms']:
            qual = 'host_contract_unverified_linux'
        else:
            qual = 'unavailable_platform'
    elif not plat_ok and base['wakeSupported']:
        qual = 'unavailable_platform'
    return {
        **base,
        'qualificationStatus': qual,
        'supportedPlatforms': list(base.get('supportedPlatforms', ())),
        'liveVerifiedPlatforms': live_plats,
        'liveVerified': live_verified,
        'requiresPluginCheckin': bool(base.get('requiresPluginCheckin', False)),
        'platformSupported': plat_ok,
        'wakeSupported': bool(base['wakeSupported'] and plat_ok),
    }


def _merge_sessions(sessions, observed_sessions):
    merged = {}
    order = []
    for row in observed_sessions or ():
        if not isinstance(row, dict):
            continue
        sid = row.get('id')
        src = str(row.get('client') or row.get('source') or '').strip().lower()
        if not sid or not src:
            continue
        raw_state = str(row.get('state') or '').strip()
        entry = {
            'id': str(sid),
            'client': src,
            'title': row.get('title') or '',
            'project': row.get('project') or row.get('cwd'),
            'state': raw_state,
            'reachable': row.get('reachable'),
            'reason': row.get('reason') or '',
            'parentId': row.get('parentId'),
            'model': row.get('model'),
        }
        key = (src, _bare_session_id(src, sid))
        merged[key] = entry
        order.append(key)
    for row in sessions or ():
        if not isinstance(row, dict):
            continue
        sid = row.get('id')
        src = str(row.get('client') or row.get('source') or '').strip().lower()
        if not sid or not src:
            continue
        key = (src, _bare_session_id(src, sid))
        prev = merged.get(key, {})
        raw_state = str(row.get('state') or '').strip()
        prev_state = str(prev.get('state') or '').strip()
        # Preserve explicit unverified/unknown states if observedSessions had one and list_sessions normalized it.
        if prev_state and prev_state.lower() in ('unknown', 'unverified') and raw_state.lower() in ('', 'idle'):
            chosen_state = prev_state
        else:
            chosen_state = raw_state or prev_state
        entry = {
            **prev,
            'id': str(sid),
            'client': src,
            'title': row.get('title') or prev.get('title') or '',
            'project': row.get('project') or row.get('cwd') or prev.get('project'),
            'state': chosen_state,
            'reachable': row['reachable'] if 'reachable' in row else prev.get('reachable'),
            'reason': row.get('reason') or prev.get('reason') or '',
            'parentId': row.get('parentId') if 'parentId' in row else prev.get('parentId'),
            'model': row.get('model') or prev.get('model'),
        }
        if key not in merged:
            order.append(key)
        merged[key] = entry
    return [merged[k] for k in order]


def _approval_sessions(approvals):
    waiting = set()
    for card in approvals or ():
        if not isinstance(card, dict):
            continue
        kind = str(card.get('kind') or '').lower()
        if kind and kind not in ('permission', 'approval', 'question', 'elicitation'):
            continue
        for key in ('sessionId', 'session_id', 'cascadeId'):
            val = card.get(key)
            if isinstance(val, str) and val.strip():
                waiting.add(_bare_session_id('', val))
                waiting.add(val.strip())
    return waiting


def _account_limit_agents(providers=None, quotas=None):
    limited = {}
    for row in providers or ():
        if not isinstance(row, dict):
            continue
        pid = str(row.get('id') or '').strip().lower()
        if not pid:
            continue
        status = str(row.get('quotaStatus') or row.get('status') or '').lower()
        if row.get('quotaExhausted') is True or row.get('limitReached') is True or status in ('exhausted', 'limit_reached', 'rate_limited'):
            limited[pid] = str(row.get('limitReason') or row.get('notice') or f'{pid} account quota/limit reached.').strip()
    for row in quotas or ():
        if not isinstance(row, dict):
            continue
        vid = str(row.get('vendor') or row.get('provider') or '').strip().lower()
        if not vid:
            continue
        status = str(row.get('status') or '').lower()
        pct = row.get('usedPercent')
        if status == 'exhausted' or (isinstance(pct, (int, float)) and pct >= 100):
            limited.setdefault(vid, f'{vid} quota is at 100% ({row.get("name") or "limit"}). Review native account limits before waking.')
    return limited


def capabilities(args=None, *, mailboxes=None, platform=None):
    args = args or {}
    merged = _merge_sessions(args.get('sessions'), args.get('observedSessions'))
    legacy_roles = (args.get('legacySettings') or {}).get('agentRoles') or {}
    providers_by_id = {
        str(p.get('id') or '').lower(): p
        for p in (args.get('providers') or ())
        if isinstance(p, dict) and p.get('id')
    }
    limited = _account_limit_agents(args.get('providers'), args.get('quotas'))
    box_counts = {}
    for row in mailboxes or ():
        if not isinstance(row, dict):
            continue
        ag = str(row.get('agent') or '').lower()
        if ag and ag != 'motchi':
            box_counts[ag] = box_counts.get(ag, 0) + 1

    all_agents = list(CAPABILITY_MATRIX.keys())
    for row in merged:
        if row['client'] not in CAPABILITY_MATRIX and row['client'] != 'motchi' and row['client'] not in all_agents:
            all_agents.append(row['client'])
    for ag in box_counts:
        if ag not in all_agents and ag != 'motchi':
            all_agents.append(ag)

    matrix = []
    for ag in all_agents:
        cap = capability_for(ag, platform=platform)
        agent_sessions = [s for s in merged if s['client'] == ag and s.get('parentId') is None]
        disabled = (
            legacy_roles.get(ag, {}).get('enabled') is False
            or providers_by_id.get(ag, {}).get('enabled') is False
        )
        reachable_count = sum(
            1 for s in agent_sessions
            if (s.get('reachable') is True or (ag in ('antigravity', 'codex') and s.get('reachable') is None))
            and str(s.get('state') or '').strip().lower() not in _OFFLINE_STATES
            and str(s.get('state') or '').strip().lower() not in ('', 'unknown', 'unverified')
        )
        matrix.append({
            **cap,
            'sessionCount': len(agent_sessions),
            'reachableCount': reachable_count,
            'mailboxCount': box_counts.get(ag, 0),
            'disabled': disabled,
            'accountLimitIssue': limited.get(ag, ''),
        })
    return matrix


def build_wake_instruction(project_id, conversation_id, run_id, plane_id):
    """Build a minimal, non-duplicating wake prompt pointing to the Motchi Link receipt."""
    return (
        '[Motchi Paper Plane Wake]\n'
        f'Read your Motchi Link mailbox for project {project_id}, conversation {conversation_id}, '
        f'run {run_id} (receipt {plane_id}).\n'
        f'Acknowledge only {plane_id} with acknowledge_paper_plane, complete the queued task '
        f'preserving your current model and native approvals, and return the result or blocker via '
        f'send_paper_plane with reply_to={plane_id}.'
    )


def _recommended_action(agent, failure_kind, *, project_id='', conversation_id='', run_id='', plane_id=''):
    label = CAPABILITY_MATRIX.get(agent, {}).get('name', agent.capitalize())
    loc = f'project {project_id}, conversation {conversation_id}, run {run_id}, receipt {plane_id}'.strip()
    if failure_kind == 'unsupported_provider':
        return f'Open the intended {label} chat ({loc}) and ask it to read its Motchi Link mailbox. No automatic wake adapter is available.'
    if failure_kind == 'offline':
        return f'Open/reconnect the exact {label} session ({conversation_id}) or check its plugin status, then retry once connected.'
    if failure_kind == 'unknown_state':
        return f'Confirm the live status of {label} session ({conversation_id}) before waking {plane_id}; unknown session status never wakes automatically.'
    if failure_kind == 'ambiguous_session':
        return f'Close duplicate {label} windows or choose the exact session manually before waking {plane_id}.'
    if failure_kind == 'approval_required':
        return f'Resolve the pending native approval or question inside {label} first; queued work is preserved.'
    if failure_kind == 'account_limit':
        return f'Check your {label} account quota/plan limits before continuing {plane_id}.'
    if failure_kind == 'provider_disabled':
        return f'Enable {label} in Motchi Hub Settings → Agents & roles if you want automatic wakes.'
    if failure_kind == 'expired_mailbox':
        return f'Have the target {label} session call open_mailbox/read_paper_planes to renew its lease for {conversation_id}.'
    if failure_kind == 'uncertain':
        return f'Check the target {label} chat before sending another wake; Motchi will not auto-replay unconfirmed deliveries.'
    if failure_kind == 'turn_ended_without_ack':
        return f'The {label} wake turn ended without acknowledging {plane_id}. Check that chat before resending.'
    return f'Inspect {label} ({conversation_id}) and trigger manual pickup for {plane_id}.'


class AgentWake:
    def __init__(self, store, *, boot_token=None, claim_lease=CLAIM_LEASE_SECONDS):
        self.store = store
        self.boot_token = boot_token or os.environ.get('MOTCHI_HOST_OWNER') or BOOT_TOKEN
        self.claim_lease = float(claim_lease)
        with store.connect() as c:
            c.executescript('''
            CREATE TABLE IF NOT EXISTS paper_plane_wakes(
                plane_id TEXT PRIMARY KEY,
                project TEXT NOT NULL,
                agent TEXT NOT NULL,
                conversation TEXT NOT NULL,
                run TEXT NOT NULL,
                recipient TEXT NOT NULL,
                sender TEXT NOT NULL,
                operation TEXT NOT NULL,
                target_session TEXT,
                adapter TEXT,
                status TEXT NOT NULL,
                wake_message_id TEXT,
                wake_receipt TEXT NOT NULL DEFAULT '{}',
                failure_kind TEXT,
                reason TEXT,
                recommended_action TEXT,
                reply_plane_id TEXT,
                reply_body TEXT,
                attempts INTEGER NOT NULL DEFAULT 0,
                claim_owner TEXT,
                claim_expires REAL,
                created REAL NOT NULL,
                updated REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS paper_plane_wake_grants(
                plane_id TEXT PRIMARY KEY,
                project TEXT NOT NULL,
                provenance TEXT NOT NULL,
                authorized_by TEXT NOT NULL DEFAULT '',
                enrolled_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS paper_plane_wake_sessions(
                mailbox_id TEXT PRIMARY KEY,
                project TEXT NOT NULL,
                agent TEXT NOT NULL,
                conversation TEXT NOT NULL,
                run TEXT NOT NULL,
                provenance TEXT NOT NULL,
                enrolled_by TEXT NOT NULL DEFAULT '',
                enrolled_at REAL NOT NULL,
                revoked_at REAL
            );
            CREATE INDEX IF NOT EXISTS paper_plane_wakes_status_idx
                ON paper_plane_wakes(status, updated DESC);
            ''')
            cols = {row['name'] for row in c.execute('PRAGMA table_info(paper_plane_wakes)').fetchall()}
            if 'claim_expires' not in cols:
                c.execute('ALTER TABLE paper_plane_wakes ADD COLUMN claim_expires REAL')

    def _owner_for(self, owner=None, args=None):
        return (
            owner
            or ((args or {}).get('hostOwner') if isinstance(args, dict) else None)
            or os.environ.get('MOTCHI_HOST_OWNER')
            or self.boot_token
        )

    def enroll_session(self, target, *, provenance='explicit_session', enrolled_by='user', now=None):
        """Durably enroll an exact native-wake mailbox for long-idle wakes beyond 5 minutes.

        Never creates a synthetic mailbox and never extends `agent_mailboxes.expires`.
        """
        ts = float(now if now is not None else time.time())
        if isinstance(target, dict):
            from agent_mailbox import Mailbox
            mailbox_id = Mailbox.identity(target)[0]
        else:
            mailbox_id = state.text(target, 'mailbox_id', 200)
        with self.store.connect() as c:
            box = c.execute('SELECT * FROM agent_mailboxes WHERE id=?', (mailbox_id,)).fetchone()
            if not box:
                raise ValueError('Mailbox does not exist for durable wake enrollment.')
            if box['agent'] == 'motchi':
                raise ValueError('Motchi user destination cannot be enrolled as a woken agent.')
            cap = capability_for(box['agent'])
            if not cap['wakeSupported']:
                raise ValueError(f'{cap["name"]} uses cooperative polling only and cannot bypass the 5-minute mailbox lease.')
            c.execute('''
                INSERT INTO paper_plane_wake_sessions(mailbox_id, project, agent, conversation, run, provenance, enrolled_by, enrolled_at, revoked_at)
                VALUES(?,?,?,?,?,?,?,?,NULL)
                ON CONFLICT(mailbox_id) DO UPDATE SET
                    project=excluded.project,
                    agent=excluded.agent,
                    conversation=excluded.conversation,
                    run=excluded.run,
                    provenance=excluded.provenance,
                    enrolled_by=excluded.enrolled_by,
                    enrolled_at=excluded.enrolled_at,
                    revoked_at=NULL
            ''', (mailbox_id, box['project'], box['agent'], box['conversation'], box['run'],
                  str(provenance or 'explicit_session')[:80], str(enrolled_by or '')[:200], ts))
            saved = c.execute('SELECT * FROM paper_plane_wake_sessions WHERE mailbox_id=?', (mailbox_id,)).fetchone()
        return dict(saved)

    def revoke_session(self, target, *, now=None):
        """Revoke durable long-idle wake enrollment without deleting mailbox history."""
        ts = float(now if now is not None else time.time())
        if isinstance(target, dict):
            from agent_mailbox import Mailbox
            mailbox_id = Mailbox.identity(target)[0]
        else:
            mailbox_id = state.text(target, 'mailbox_id', 200)
        with self.store.connect() as c:
            c.execute('UPDATE paper_plane_wake_sessions SET revoked_at=? WHERE mailbox_id=?', (ts, mailbox_id))
            row = c.execute('SELECT * FROM paper_plane_wake_sessions WHERE mailbox_id=?', (mailbox_id,)).fetchone()
        return dict(row) if row else None

    def enrolled_sessions(self, project=None):
        with self.store.connect() as c:
            if project:
                rows = c.execute(
                    'SELECT * FROM paper_plane_wake_sessions WHERE project=? AND revoked_at IS NULL ORDER BY enrolled_at DESC',
                    (project,),
                ).fetchall()
            else:
                rows = c.execute(
                    'SELECT * FROM paper_plane_wake_sessions WHERE revoked_at IS NULL ORDER BY enrolled_at DESC'
                ).fetchall()
        return [dict(r) for r in rows]

    def enroll(self, plane_id, provenance, *, authorized_by='', now=None):
        """Record user-authorized launch provenance allowing idle wake for `plane_id`."""
        pid = state.text(plane_id, 'plane_id', 200)
        prov = str(provenance or '').strip()
        if prov not in ALLOWED_PROVENANCES:
            raise ValueError('Unsupported wake provenance.')
        ts = float(now if now is not None else time.time())
        with self.store.connect() as c:
            plane = c.execute('''
                SELECT p.id, p.project, p.status, p.recipient,
                       m.agent, m.conversation, m.run
                FROM paper_planes p
                JOIN agent_mailboxes m ON m.id=p.recipient AND m.project=p.project
                WHERE p.id=?
            ''', (pid,)).fetchone()
            if not plane:
                raise ValueError('Unknown Paper Plane for wake enrollment.')
            if plane['status'] != 'queued':
                raise ValueError('Only queued Paper Planes can be enrolled for idle wake.')
            c.execute('''
                INSERT INTO paper_plane_wake_grants(plane_id, project, provenance, authorized_by, enrolled_at)
                VALUES(?,?,?,?,?)
                ON CONFLICT(plane_id) DO NOTHING
            ''', (pid, plane['project'], prov, str(authorized_by or '')[:200], ts))
            if plane['agent'] != 'motchi' and capability_for(plane['agent'])['wakeSupported']:
                # Record durable exact-session enrollment for genuine long-idle wake (>5 min),
                # never altering `agent_mailboxes.expires`.
                c.execute('''
                    INSERT INTO paper_plane_wake_sessions(mailbox_id, project, agent, conversation, run, provenance, enrolled_by, enrolled_at, revoked_at)
                    VALUES(?,?,?,?,?,?,?,?,NULL)
                    ON CONFLICT(mailbox_id) DO NOTHING
                ''', (plane['recipient'], plane['project'], plane['agent'], plane['conversation'], plane['run'],
                      prov, str(authorized_by or '')[:200], ts))
            row = c.execute('SELECT * FROM paper_plane_wake_grants WHERE plane_id=?', (pid,)).fetchone()
        return dict(row)

    def _public_row(self, row, *, provenance=None):
        if row is None:
            return None
        d = dict(row)
        try:
            d['wakeReceipt'] = json.loads(d.pop('wake_receipt') or '{}')
        except (TypeError, ValueError):
            d['wakeReceipt'] = {}
        return {
            'planeId': d['plane_id'],
            'plane_id': d['plane_id'],
            'project': d['project'],
            'agent': d['agent'],
            'conversation': d['conversation'],
            'run': d['run'],
            'recipient': d['recipient'],
            'sender': d['sender'],
            'operation': d['operation'],
            'targetSession': d['target_session'],
            'adapter': d['adapter'],
            'status': d['status'],
            'wakeMessageId': d['wake_message_id'],
            'wakeReceipt': d['wakeReceipt'],
            'failureKind': d['failure_kind'],
            'reason': d['reason'] or '',
            'recommendedAction': d['recommended_action'] or '',
            'replyPlaneId': d['reply_plane_id'],
            'replyBody': d['reply_body'],
            'attempts': d['attempts'],
            'provenance': provenance,
            'created': d['created'],
            'updated': d['updated'],
        }

    def get(self, plane_id):
        with self.store.connect() as c:
            row = c.execute('SELECT * FROM paper_plane_wakes WHERE plane_id=?', (plane_id,)).fetchone()
            grant = c.execute('SELECT provenance FROM paper_plane_wake_grants WHERE plane_id=?', (plane_id,)).fetchone() if row else None
        return self._public_row(row, provenance=grant['provenance'] if grant else None)

    def _resolve_target(self, plane_row, project_path, args, merged_sessions, approval_ids, limited_agents, now, *, platform=None, git_cache=None):
        agent = str(plane_row['agent'] or '').lower()
        conversation = str(plane_row['conversation'] or '')
        project_id = str(plane_row['project'] or '')
        run_id = str(plane_row['run'] or '')
        plane_id = str(plane_row['id'] or '')
        legacy_roles = (args.get('legacySettings') or {}).get('agentRoles') or {}
        providers_by_id = {
            str(p.get('id') or '').lower(): p
            for p in (args.get('providers') or ())
            if isinstance(p, dict) and p.get('id')
        }

        cap = capability_for(agent, platform=platform)
        if not cap['wakeSupported']:
            kind = 'unsupported_provider'
            why = (f'{cap["name"]} does not support automatic idle-session wake on this platform.'
                   if cap.get('supportedPlatforms') and not cap['platformSupported']
                   else f'{cap["name"]} uses cooperative Motchi Link polling only; automatic idle-session wake is unavailable.')
            return ('failure', None, cap['wakeMechanism'], kind, why,
                    _recommended_action(agent, kind, project_id=project_id, conversation_id=conversation, run_id=run_id, plane_id=plane_id))

        lease_expired = float(plane_row['mailbox_expires'] or 0) <= now
        durable_session = False
        try:
            durable_session = bool(plane_row['durable_session'])
        except (KeyError, IndexError):
            durable_session = False
        if lease_expired and not durable_session:
            kind = 'expired_mailbox'
            return ('failure', None, cap['wakeMechanism'], kind,
                    f'{cap["name"]} mailbox lease expired and exact session is not durably enrolled; wake withheld without renewing its lease.',
                    _recommended_action(agent, kind, project_id=project_id, conversation_id=conversation, run_id=run_id, plane_id=plane_id))

        if legacy_roles.get(agent, {}).get('enabled') is False or providers_by_id.get(agent, {}).get('enabled') is False:
            kind = 'provider_disabled'
            return ('failure', None, cap['wakeMechanism'], kind,
                    f'{cap["name"]} is disabled in Motchi Hub settings. Queue preserved.',
                    _recommended_action(agent, kind, project_id=project_id, conversation_id=conversation, run_id=run_id, plane_id=plane_id))

        if agent in limited_agents:
            kind = 'account_limit'
            return ('failure', None, cap['wakeMechanism'], kind,
                    limited_agents[agent],
                    _recommended_action(agent, kind, project_id=project_id, conversation_id=conversation, run_id=run_id, plane_id=plane_id))

        wanted_bare = _bare_session_id(agent, conversation)
        if not _canonical_path(project_path):
            kind = 'offline'
            return ('failure', None, cap['wakeMechanism'], kind,
                    f'Authorized project provenance missing for {plane_id}; wake withheld.',
                    _recommended_action(agent, kind, project_id=project_id, conversation_id=conversation, run_id=run_id, plane_id=plane_id))

        exact_matches = []
        mismatched_project = False
        for row in merged_sessions:
            if row.get('parentId') is not None:
                continue
            if row['client'] != agent:
                continue
            if _bare_session_id(agent, row['id']) != wanted_bare:
                continue
            if not _projects_match(project_path, row.get('project'), cache=git_cache):
                mismatched_project = True
                continue
            exact_matches.append(row)

        if not exact_matches:
            kind = 'offline'
            reason = (
                f'Exact {cap["name"]} session ({conversation}) project provenance is missing or belongs to an unrelated repository.'
                if mismatched_project else
                f'Exact {cap["name"]} session ({conversation}) is not open or reachable right now. No substitute chat will be used.'
            )
            return ('failure', None, cap['wakeMechanism'], kind, reason,
                    _recommended_action(agent, kind, project_id=project_id, conversation_id=conversation, run_id=run_id, plane_id=plane_id))

        if len(exact_matches) > 1:
            kind = 'ambiguous_session'
            return ('failure', None, cap['wakeMechanism'], kind,
                    f'Multiple active windows match {cap["name"]} session {conversation}. Choose manually.',
                    _recommended_action(agent, kind, project_id=project_id, conversation_id=conversation, run_id=run_id, plane_id=plane_id))

        sess = exact_matches[0]
        sess_state = str(sess.get('state') or '').strip().lower()
        sess_id = sess['id']

        if sess_state in _APPROVAL_STATES or sess_id in approval_ids or _bare_session_id(agent, sess_id) in approval_ids:
            kind = 'approval_required'
            return ('failure', sess_id, cap['wakeMechanism'], kind,
                    f'{cap["name"]} is waiting on a native approval or user question.',
                    _recommended_action(agent, kind, project_id=project_id, conversation_id=conversation, run_id=run_id, plane_id=plane_id))

        if sess_state in _OFFLINE_STATES:
            kind = 'offline'
            return ('failure', sess_id, cap['wakeMechanism'], kind,
                    f'{cap["name"]} session ({conversation}) is {sess_state}.',
                    _recommended_action(agent, kind, project_id=project_id, conversation_id=conversation, run_id=run_id, plane_id=plane_id))

        if sess_state in _ACTIVE_STATES:
            return ('waiting_idle', sess_id, cap['wakeMechanism'], None,
                    f'{cap["name"]} session is active; waiting for idle or existing turn pickup without interrupting.',
                    '')

        if sess_state != 'idle':
            kind = 'unknown_state'
            label_state = sess_state or 'missing'
            return ('failure', sess_id, cap['wakeMechanism'], kind,
                    f'{cap["name"]} session ({conversation}) state is {label_state}; unknown session status does not wake.',
                    _recommended_action(agent, kind, project_id=project_id, conversation_id=conversation, run_id=run_id, plane_id=plane_id))

        reachable = sess.get('reachable')
        if reachable is False:
            kind = 'offline'
            reason = sess.get('reason') or f'{cap["name"]} exact session cannot accept wakes right now.'
            return ('failure', sess_id, cap['wakeMechanism'], kind, reason,
                    _recommended_action(agent, kind, project_id=project_id, conversation_id=conversation, run_id=run_id, plane_id=plane_id))

        if cap['requiresPluginCheckin'] and reachable is not True:
            kind = 'offline'
            reason = sess.get('reason') or f'{cap["name"]} plugin check-in is missing or expired.'
            return ('failure', sess_id, cap['wakeMechanism'], kind, reason,
                    _recommended_action(agent, kind, project_id=project_id, conversation_id=conversation, run_id=run_id, plane_id=plane_id))

        return ('ready', sess_id, cap['wakeMechanism'], None,
                f'Ready to wake idle {cap["name"]} session {conversation}.', '')

    def reconcile(self, args=None, *, now=None, platform=None, owner=None):
        """Reconcile user-authorized Paper Planes against native sessions without mutating `paper_planes`."""
        args = args or {}
        ts = float(now if now is not None else time.time())
        active_owner = self._owner_for(owner, args)
        merged_sessions = _merge_sessions(args.get('sessions'), args.get('observedSessions'))
        approval_ids = _approval_sessions(args.get('approvals') or args.get('nativeApprovals'))
        limited_agents = _account_limit_agents(args.get('providers'), args.get('quotas'))
        git_cache = {}
        wakes = []
        actions = []

        with self.store.connect() as c:
            has_planes = c.execute("SELECT 1 FROM sqlite_master WHERE name='paper_planes'").fetchone()
            if not has_planes:
                return {'wakes': [], 'wakeActions': []}
            # Actionable enrolled or active tracked rows first so older actionable items
            # are never starved behind 200+ newest historical settled rows.
            actionable_rows = c.execute('''
                SELECT p.*, m.agent AS agent, m.conversation AS conversation,
                       m.run AS run, m.expires AS mailbox_expires, pr.path AS project_path,
                       g.provenance AS wake_provenance,
                       (s.mailbox_id IS NOT NULL AND s.revoked_at IS NULL
                        AND s.project = p.project AND s.agent = m.agent
                        AND s.conversation = m.conversation AND s.run = m.run) AS durable_session
                FROM paper_planes p
                JOIN agent_mailboxes m ON m.id = p.recipient AND m.project = p.project
                JOIN projects pr ON pr.id = p.project
                LEFT JOIN paper_plane_wake_grants g ON g.plane_id = p.id
                LEFT JOIN paper_plane_wakes w ON w.plane_id = p.id
                LEFT JOIN paper_plane_wake_sessions s ON s.mailbox_id = p.recipient
                WHERE m.agent != 'motchi'
                  AND (g.plane_id IS NOT NULL OR w.plane_id IS NOT NULL)
                  AND (
                      p.status IN ('queued', 'received')
                      OR w.status IN ('queued', 'waiting_idle', 'claiming', 'wake_requested', 'agent_acknowledged')
                      OR w.plane_id IS NULL
                  )
                ORDER BY p.created ASC, p.id ASC
                LIMIT 500
            ''').fetchall()
            settled_rows = c.execute('''
                SELECT p.*, m.agent AS agent, m.conversation AS conversation,
                       m.run AS run, m.expires AS mailbox_expires, pr.path AS project_path,
                       g.provenance AS wake_provenance,
                       (s.mailbox_id IS NOT NULL AND s.revoked_at IS NULL
                        AND s.project = p.project AND s.agent = m.agent
                        AND s.conversation = m.conversation AND s.run = m.run) AS durable_session
                FROM paper_planes p
                JOIN agent_mailboxes m ON m.id = p.recipient AND m.project = p.project
                JOIN projects pr ON pr.id = p.project
                LEFT JOIN paper_plane_wake_grants g ON g.plane_id = p.id
                JOIN paper_plane_wakes w ON w.plane_id = p.id
                LEFT JOIN paper_plane_wake_sessions s ON s.mailbox_id = p.recipient
                WHERE m.agent != 'motchi'
                  AND p.status = 'replied'
                  AND w.status IN ('result', 'failure')
                ORDER BY p.created DESC, p.id DESC
                LIMIT 100
            ''').fetchall()
            seen_ids = set()
            rows = []
            for row in list(actionable_rows) + list(settled_rows):
                if row['id'] not in seen_ids:
                    seen_ids.add(row['id'])
                    rows.append(row)

            for p in rows:
                plane_id = p['id']
                provenance = p['wake_provenance']
                existing = c.execute('SELECT * FROM paper_plane_wakes WHERE plane_id=?', (plane_id,)).fetchone()
                if not provenance and not existing:
                    continue
                p_status = p['status']

                # 1. Reply arrived -> latest linked reply wins (so an updated result overrides an earlier blocker).
                if p_status == 'replied':
                    reply = c.execute('''
                        SELECT id, body FROM paper_planes
                        WHERE reply_to=? AND project=? AND sender=? AND recipient=?
                        ORDER BY created DESC, id DESC LIMIT 1
                    ''', (plane_id, p['project'], p['recipient'], p['sender'])).fetchone()
                    reply_id = reply['id'] if reply else None
                    reply_body = reply['body'] if reply else None
                    if not existing:
                        c.execute('''INSERT INTO paper_plane_wakes VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                                  (plane_id, p['project'], p['agent'], p['conversation'], p['run'], p['recipient'], p['sender'],
                                   p['operation'], None, None, 'result', None, '{}', None,
                                   '', '', reply_id, reply_body, 0, None, None, p['created'], ts))
                    elif existing['status'] != 'result' or existing['reply_plane_id'] != reply_id or existing['failure_kind'] or existing['reason'] or existing['recommended_action']:
                        c.execute('''UPDATE paper_plane_wakes
                                     SET status='result', reply_plane_id=?, reply_body=?, reason='', failure_kind=NULL,
                                         recommended_action='', claim_owner=NULL, claim_expires=NULL, updated=?
                                     WHERE plane_id=?''',
                                  (reply_id, reply_body, ts, plane_id))
                    wakes.append(self._public_row(c.execute('SELECT * FROM paper_plane_wakes WHERE plane_id=?', (plane_id,)).fetchone(), provenance=provenance))
                    continue

                # 2. Recipient acknowledged -> `agent_acknowledged`, clearing transient failures/reasons.
                if p_status == 'received':
                    if not existing:
                        c.execute('''INSERT INTO paper_plane_wakes VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                                  (plane_id, p['project'], p['agent'], p['conversation'], p['run'], p['recipient'], p['sender'],
                                   p['operation'], None, None, 'agent_acknowledged', None, '{}', None,
                                   '', '', None, None, 0, None, None, p['created'], ts))
                    elif existing['status'] != 'agent_acknowledged' or existing['failure_kind'] or existing['reason'] or existing['recommended_action']:
                        c.execute('''UPDATE paper_plane_wakes
                                     SET status='agent_acknowledged', reason='', failure_kind=NULL,
                                         recommended_action='', claim_owner=NULL, claim_expires=NULL, updated=?
                                     WHERE plane_id=?''',
                                  (ts, plane_id))
                    wakes.append(self._public_row(c.execute('SELECT * FROM paper_plane_wakes WHERE plane_id=?', (plane_id,)).fetchone(), provenance=provenance))
                    continue

                # 3. Crash / lease recovery for unconfirmed in-flight `claiming` row.
                if existing and existing['status'] == 'claiming':
                    lease_expired = existing['claim_expires'] is None or ts >= float(existing['claim_expires'])
                    owner_dead = not _owner_is_alive(existing['claim_owner'], current_owner=active_owner)
                    if lease_expired or owner_dead:
                        action_hint = _recommended_action(p['agent'], 'uncertain', project_id=p['project'],
                                                          conversation_id=p['conversation'], run_id=p['run'], plane_id=plane_id)
                        c.execute('''UPDATE paper_plane_wakes
                                     SET status='failure', failure_kind='uncertain', reason=?, recommended_action=?,
                                         claim_owner=NULL, claim_expires=NULL, updated=?
                                     WHERE plane_id=? AND status='claiming' ''',
                                  ('Wake claim expired or host exited before delivery confirmation; queue preserved without auto-replay.',
                                   action_hint, ts, plane_id))
                        wakes.append(self._public_row(c.execute('SELECT * FROM paper_plane_wakes WHERE plane_id=?', (plane_id,)).fetchone(), provenance=provenance))
                        continue
                    wakes.append(self._public_row(existing, provenance=provenance))
                    continue

                # 4. Already woken (`wake_requested`) or terminal `failure` stays sticky unless agent acks/replies.
                if existing and (existing['status'] == 'wake_requested' or
                                 (existing['status'] == 'failure' and (
                                     existing['attempts'] > 0 or existing['failure_kind'] in ('uncertain', 'refused', 'unsupported_provider')))):
                    wakes.append(self._public_row(existing, provenance=provenance))
                    continue

                if not provenance:
                    # Un-enrolled existing wake row never plans a new wake action.
                    if existing:
                        wakes.append(self._public_row(existing, provenance=provenance))
                    continue

                # 5. Evaluate current native eligibility for enrolled queued/waiting_idle/transient-blocked planes.
                status, sess_id, adapter, failure_kind, reason, action_hint = self._resolve_target(
                    p, p['project_path'], args, merged_sessions, approval_ids, limited_agents, ts,
                    platform=platform, git_cache=git_cache,
                )
                persisted_status = 'queued' if status == 'ready' else status
                persisted_reason = '' if status == 'ready' else reason
                if not existing:
                    c.execute('''INSERT INTO paper_plane_wakes VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                              (plane_id, p['project'], p['agent'], p['conversation'], p['run'], p['recipient'], p['sender'],
                               p['operation'], sess_id, adapter, persisted_status, None, '{}', failure_kind,
                               persisted_reason, action_hint, None, None, 0, None, None, p['created'], ts))
                elif (existing['status'], existing['target_session'], existing['failure_kind'], existing['reason'] or '') != (persisted_status, sess_id, failure_kind, persisted_reason):
                    c.execute('''UPDATE paper_plane_wakes
                                 SET target_session=?, adapter=?, status=?, failure_kind=?, reason=?,
                                     recommended_action=?, updated=?
                                 WHERE plane_id=? AND status IN ('queued','waiting_idle','failure') AND attempts=0''',
                              (sess_id, adapter, persisted_status, failure_kind, persisted_reason, action_hint, ts, plane_id))

                row_dict = self._public_row(c.execute('SELECT * FROM paper_plane_wakes WHERE plane_id=?', (plane_id,)).fetchone(), provenance=provenance)
                wakes.append(row_dict)

                if status == 'ready' and row_dict['attempts'] == 0 and row_dict['status'] in ('queued', 'waiting_idle'):
                    actions.append({
                        'plane_id': plane_id,
                        'project': p['project'],
                        'agent': p['agent'],
                        'conversation': p['conversation'],
                        'run': p['run'],
                        'session_id': sess_id,
                        'adapter': adapter,
                        'provenance': provenance,
                        'longIdleEnrolled': bool(p['durable_session'] and float(p['mailbox_expires'] or 0) <= ts),
                        'text': build_wake_instruction(p['project'], p['conversation'], p['run'], plane_id),
                    })

        return {'wakes': wakes, 'wakeActions': actions}

    def claim(self, plane_id, session_id, adapter, args=None, *, now=None, platform=None, owner=None, claim_lease=None):
        """Atomically claim one enrolled queued Paper Plane after rechecking live eligibility."""
        pid = state.text(plane_id, 'plane_id', 200)
        sid = state.text(session_id, 'session_id', 200)
        adp = state.text(adapter, 'adapter', 120)
        ts = float(now if now is not None else time.time())
        active_owner = self._owner_for(owner, args)
        lease = float(self.claim_lease if claim_lease is None else claim_lease)
        expires_at = ts + lease
        has_live_context = isinstance(args, dict) and ('sessions' in args or 'observedSessions' in args)
        merged_sessions = _merge_sessions(args.get('sessions'), args.get('observedSessions')) if has_live_context else ()
        approval_ids = _approval_sessions(args.get('approvals') or args.get('nativeApprovals')) if has_live_context else set()
        limited_agents = _account_limit_agents(args.get('providers'), args.get('quotas')) if has_live_context else {}

        with _CLAIM_LOCK, self.store.connect() as c:
            p = c.execute('''
                SELECT p.*, m.agent AS agent, m.conversation AS conversation,
                       m.run AS run, m.expires AS mailbox_expires, pr.path AS project_path,
                       g.provenance AS wake_provenance,
                       (s.mailbox_id IS NOT NULL AND s.revoked_at IS NULL
                        AND s.project = p.project AND s.agent = m.agent
                        AND s.conversation = m.conversation AND s.run = m.run) AS durable_session
                FROM paper_planes p
                JOIN agent_mailboxes m ON m.id = p.recipient AND m.project = p.project
                JOIN projects pr ON pr.id = p.project
                LEFT JOIN paper_plane_wake_grants g ON g.plane_id = p.id
                LEFT JOIN paper_plane_wake_sessions s ON s.mailbox_id = p.recipient
                WHERE p.id = ?
            ''', (pid,)).fetchone()
            if not p or p['status'] != 'queued':
                raise ValueError('Paper plane is no longer queued; wake aborted without send.')
            if not p['wake_provenance']:
                raise ValueError('Paper plane lacks user-authorized wake provenance.')
            agent = str(p['agent'] or '').lower()
            cap = capability_for(agent, platform=platform)
            if not cap['wakeSupported'] or adp != cap['wakeMechanism']:
                raise ValueError('Wake adapter does not match provider capability.')
            durable_allowed = bool(p['durable_session'] and cap['wakeSupported'])
            lease_valid = float(p['mailbox_expires'] or 0) > ts
            if agent == 'motchi' or (not lease_valid and not durable_allowed):
                raise ValueError('Target mailbox is invalid or expired without durable wake enrollment; wake aborted without send.')

            row = c.execute('SELECT * FROM paper_plane_wakes WHERE plane_id=?', (pid,)).fetchone()
            if not row or row['status'] not in ('queued', 'waiting_idle') or row['attempts'] != 0:
                raise ValueError('Wake already claimed, requested, acknowledged, or blocked.')
            if (row['recipient'], row['project'], row['agent'], row['conversation'], row['run']) != (
                p['recipient'], p['project'], p['agent'], p['conversation'], p['run']
            ):
                raise ValueError('Paper plane routing identity changed; stale wake claim rejected.')

            if _bare_session_id(agent, sid) != _bare_session_id(agent, p['conversation']):
                raise ValueError('Target session identity does not match exact mailbox conversation.')
            if row['target_session'] and _bare_session_id(agent, row['target_session']) != _bare_session_id(agent, sid):
                raise ValueError('Claim session identity does not match reconciled target session.')
            if row['adapter'] and row['adapter'] != adp:
                raise ValueError('Claim adapter does not match reconciled target adapter.')

            if has_live_context:
                status, resolved_sid, resolved_adp, failure_kind, reason, action_hint = self._resolve_target(
                    p, p['project_path'], args, merged_sessions, approval_ids, limited_agents, ts,
                    platform=platform,
                )
                if status != 'ready':
                    raise ValueError(f'Live wake eligibility changed before claim: {reason}')
                if _bare_session_id(agent, resolved_sid) != _bare_session_id(agent, sid) or resolved_adp != adp:
                    raise ValueError('Live wake target redirected; claim rejected.')
                sid = resolved_sid

            updated = c.execute('''
                UPDATE paper_plane_wakes
                SET status='claiming', target_session=?, adapter=?, attempts=attempts+1,
                    claim_owner=?, claim_expires=?, reason='Claimed for native idle wake.', updated=?
                WHERE plane_id=? AND status IN ('queued','waiting_idle') AND attempts=0
                  AND recipient=? AND project=? AND agent=? AND conversation=? AND run=?
                  AND EXISTS (
                      SELECT 1 FROM paper_planes pp
                      JOIN agent_mailboxes m ON m.id=pp.recipient AND m.project=pp.project
                      JOIN paper_plane_wake_grants g ON g.plane_id=pp.id
                      LEFT JOIN paper_plane_wake_sessions s ON s.mailbox_id=pp.recipient
                      WHERE pp.id=? AND pp.status='queued' AND pp.recipient=? AND pp.project=?
                        AND (m.expires>? OR (s.mailbox_id IS NOT NULL AND s.revoked_at IS NULL
                             AND s.project=pp.project AND s.agent=m.agent AND s.conversation=m.conversation AND s.run=m.run))
                  )
            ''', (sid, adp, active_owner, expires_at, ts, pid,
                  p['recipient'], p['project'], p['agent'], p['conversation'], p['run'],
                  pid, p['recipient'], p['project'], ts)).rowcount
            if updated != 1:
                raise ValueError('Concurrent or stale wake claim rejected.')
            saved = c.execute('SELECT * FROM paper_plane_wakes WHERE plane_id=?', (pid,)).fetchone()
        return self._public_row(saved, provenance=p['wake_provenance'])

    def record_receipt(self, plane_id, receipt, *, now=None, owner=None, session_id=None, adapter=None, args=None):
        """Record native wake receipt, rejecting un-claimed, stale, or mismatched identities."""
        pid = state.text(plane_id, 'plane_id', 200)
        if not isinstance(receipt, dict):
            raise ValueError('Invalid wake receipt.')
        ts = float(now if now is not None else time.time())
        active_owner = self._owner_for(owner, args)
        r_state = str(receipt.get('state') or 'uncertain').strip().lower()
        r_id = receipt.get('id') if isinstance(receipt.get('id'), str) and receipt.get('id') else None
        r_reason = str(receipt.get('reason') or '').strip()
        r_session = (
            receipt.get('sessionId')
            or receipt.get('session_id')
            or ((receipt.get('to') or {}).get('sessionId') if isinstance(receipt.get('to'), dict) else None)
        )

        with _CLAIM_LOCK, self.store.connect() as c:
            existing = c.execute('SELECT * FROM paper_plane_wakes WHERE plane_id=?', (pid,)).fetchone()
            if not existing:
                raise ValueError('Unknown wake plane_id.')
            grant = c.execute('SELECT provenance FROM paper_plane_wake_grants WHERE plane_id=?', (pid,)).fetchone()
            provenance = grant['provenance'] if grant else None
            if existing['attempts'] <= 0 or existing['status'] in ('queued', 'waiting_idle'):
                raise ValueError('Wake has not been claimed; receipt rejected.')
            if existing['status'] in ('failure', 'result'):
                raise ValueError('Stale wake claim or settled wake cannot accept receipts.')

            agent = str(existing['agent'] or '').lower()
            expected_bare = _bare_session_id(agent, existing['target_session'])
            for supplied_sid in (session_id, r_session):
                if isinstance(supplied_sid, str) and supplied_sid.strip():
                    if not expected_bare or _bare_session_id(agent, supplied_sid) != expected_bare:
                        raise ValueError('Wake receipt session identity mismatch.')
            if adapter and existing['adapter'] and adapter != existing['adapter']:
                raise ValueError('Wake receipt adapter mismatch.')
            if existing['wake_message_id']:
                if not r_id or r_id != existing['wake_message_id']:
                    raise ValueError('Wake receipt identity mismatch.')

            if existing['status'] == 'claiming':
                if existing['claim_owner'] and existing['claim_owner'] != active_owner:
                    raise ValueError('Wake receipt owner does not match active claim owner.')
                if existing['claim_expires'] is not None and ts >= float(existing['claim_expires']):
                    raise ValueError('Wake claim lease expired before receipt confirmation.')

            plane = c.execute('SELECT status FROM paper_planes WHERE id=?', (pid,)).fetchone()
            if existing['status'] == 'agent_acknowledged' or (plane and plane['status'] == 'received'):
                return self._public_row(existing, provenance=provenance)
            if plane and plane['status'] == 'replied':
                return self._public_row(existing, provenance=provenance)

            msg_id = r_id or existing['wake_message_id']
            receipt_json = json.dumps(receipt, ensure_ascii=False)
            current_status = existing['status']

            if r_state in ('queued', 'taken', 'started', 'steered', 'waiting', 'replied'):
                updated = c.execute('''
                    UPDATE paper_plane_wakes
                    SET status='wake_requested', wake_message_id=?, wake_receipt=?, failure_kind=NULL,
                        reason=?, recommended_action='', claim_owner=NULL, claim_expires=NULL, updated=?
                    WHERE plane_id=? AND status=?
                ''', (msg_id, receipt_json,
                      r_reason or f'Wake requested ({r_state}) via native adapter.', ts, pid, current_status)).rowcount
            elif r_state == 'done':
                updated = c.execute('''
                    UPDATE paper_plane_wakes
                    SET status='failure', wake_message_id=?, wake_receipt=?, failure_kind='turn_ended_without_ack',
                        reason=?, recommended_action=?, claim_owner=NULL, claim_expires=NULL, updated=?
                    WHERE plane_id=? AND status=?
                ''', (msg_id, receipt_json,
                      'Wake turn ended before the agent acknowledged the Paper Plane receipt.',
                      _recommended_action(agent, 'turn_ended_without_ack', project_id=existing['project'],
                                          conversation_id=existing['conversation'], run_id=existing['run'], plane_id=pid),
                      ts, pid, current_status)).rowcount
            elif r_state in ('refused', 'failed', 'expired'):
                low = r_reason.lower()
                if 'acceptanceuncertain' in low or 'uncertain' in low:
                    kind = 'uncertain'
                elif 'approval' in low or 'question' in low:
                    kind = 'approval_required'
                elif 'limit' in low or 'quota' in low:
                    kind = 'account_limit'
                else:
                    kind = 'refused'
                updated = c.execute('''
                    UPDATE paper_plane_wakes
                    SET status='failure', wake_message_id=?, wake_receipt=?, failure_kind=?,
                        reason=?, recommended_action=?, claim_owner=NULL, claim_expires=NULL, updated=?
                    WHERE plane_id=? AND status=?
                ''', (msg_id, receipt_json, kind,
                      r_reason or f'Native wake refused ({r_state}).',
                      _recommended_action(agent, kind if kind != 'refused' else 'uncertain',
                                          project_id=existing['project'], conversation_id=existing['conversation'],
                                          run_id=existing['run'], plane_id=pid),
                      ts, pid, current_status)).rowcount
            else:
                updated = c.execute('''
                    UPDATE paper_plane_wakes
                    SET status='failure', wake_message_id=?, wake_receipt=?, failure_kind='uncertain',
                        reason=?, recommended_action=?, claim_owner=NULL, claim_expires=NULL, updated=?
                    WHERE plane_id=? AND status=?
                ''', (msg_id, receipt_json,
                      r_reason or 'Wake delivery could not be confirmed; queue preserved without auto-replay.',
                      _recommended_action(agent, 'uncertain', project_id=existing['project'],
                                          conversation_id=existing['conversation'], run_id=existing['run'], plane_id=pid),
                      ts, pid, current_status)).rowcount
            if updated != 1:
                raise ValueError('Stale wake state prevented receipt update.')
            saved = c.execute('SELECT * FROM paper_plane_wakes WHERE plane_id=?', (pid,)).fetchone()
        return self._public_row(saved, provenance=provenance)
