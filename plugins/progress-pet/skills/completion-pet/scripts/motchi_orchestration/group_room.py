"""Append-only Group Chat room store, Decision Ledger, 3-tier token-saving context
compiler, and MRT Map projection (Option 1).

Single SQLite event log (`group_room_events`) feeds both:
- Clean chat projection (user messages, final replies, Decision Ledger with struck-off/final)
- Agent MRT Map projection (tracks, stations, handoffs, blocking gates, token-savings telemetry)
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import re
import time
import uuid
from typing import Any, Callable

from .babeltele_envelope import default_tokenizers, encode_envelope
from .contracts import CorrelationIds

MAX_AGENT_HOPS = 3
DEFAULT_TOKEN_BUDGET = 1800
DECISION_DIFF_THRESHOLD = 10
SUMMARY_KEEP_RECENT = 6

_MENTION_RE = re.compile(r'@([a-z][a-z0-9_-]{1,31})\b', re.I)
_DECISION_RE = re.compile(r'^\s*\[(DECISION|FINAL\s+DECISION|STRIKE)\s*:\s*([^\]]+)\]', re.I | re.M)
_GATE_RE = re.compile(r'^\s*\[GATE\s*:\s*([^\]]+)\]', re.I | re.M)


def _hash_body(text: str) -> str:
    return hashlib.sha256((text or '').encode('utf-8')).hexdigest()[:16]


def _count_tokens(text: str) -> int:
    if not text:
        return 0
    tokenizers = default_tokenizers()
    for _name, _is_exact, fn in tokenizers:
        try:
            return int(fn(text))
        except Exception:
            continue
    return max(1, len(text.encode('utf-8')) // 4)


def parse_explicit_mentions(text: str, known_agents: set[str] | tuple[str, ...] = ()) -> list[str]:
    """Extract explicit @mentions (or leading 'agent,' address) in appearance order."""
    known = {a.strip().lower() for a in known_agents if a and a.strip()}
    found: list[str] = []
    for match in _MENTION_RE.finditer(text or ''):
        agent = match.group(1).strip().lower()
        if agent == 'motchi':
            continue
        if (not known or agent in known) and agent not in found:
            found.append(agent)
    if not found and known:
        lead = re.match(r'^\s*(?:please\s+)?([a-z][a-z0-9_-]{1,31})\s*[,，:：]', text or '', re.I)
        if lead:
            cand = lead.group(1).strip().lower()
            if cand in known and cand != 'motchi':
                found.append(cand)
    return found


def extract_decision_directives(text: str) -> list[dict[str, str]]:
    """Parse [DECISION: ...], [STRIKE: title | reason], and [FINAL DECISION: ...] tags."""
    out: list[dict[str, str]] = []
    for match in _DECISION_RE.finditer(text or ''):
        tag = re.sub(r'\s+', ' ', match.group(1).strip().upper())
        raw = match.group(2).strip()
        if not raw:
            continue
        title, sep, detail = raw.partition('|')
        title = title.strip()[:140]
        detail = detail.strip()[:300] if sep else ''
        if not title:
            continue
        if tag == 'STRIKE':
            out.append({'action': 'strike', 'title': title, 'reason': detail or 'Superseded during group discussion'})
        elif tag == 'FINAL DECISION':
            out.append({'action': 'final', 'title': title, 'body': detail})
        else:
            out.append({'action': 'propose', 'title': title, 'body': detail})
    return out


def extract_gate_directive(text: str) -> str | None:
    match = _GATE_RE.search(text or '')
    return match.group(1).strip()[:240] if match else None


class GroupRoomStore:
    """Append-only SQLite store for group chat rooms, decisions, cursors, summaries, and gates."""

    def __init__(self, store):
        self.store = store
        with self.store.connect() as c:
            c.executescript(
                '''
                CREATE TABLE IF NOT EXISTS group_room_events(
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT UNIQUE NOT NULL,
                    room_id TEXT NOT NULL,
                    project_id TEXT NOT NULL DEFAULT '',
                    parent_id TEXT,
                    reply_to TEXT,
                    speaker TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    visibility TEXT NOT NULL DEFAULT 'chat',
                    body TEXT NOT NULL DEFAULT '',
                    content_hash TEXT NOT NULL,
                    hop INTEGER NOT NULL DEFAULT 0,
                    meta TEXT NOT NULL DEFAULT '{}',
                    created_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_gre_room_seq ON group_room_events(room_id, seq);
                CREATE INDEX IF NOT EXISTS idx_gre_project ON group_room_events(project_id, seq);

                CREATE TABLE IF NOT EXISTS group_room_decisions(
                    decision_id TEXT PRIMARY KEY,
                    room_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    body TEXT NOT NULL DEFAULT '',
                    proposed_by TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'proposed',
                    superseded_by TEXT,
                    reason TEXT NOT NULL DEFAULT '',
                    station_event_id TEXT NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_grd_room ON group_room_decisions(room_id, updated_at);

                CREATE TABLE IF NOT EXISTS group_room_cursors(
                    room_id TEXT NOT NULL,
                    agent TEXT NOT NULL,
                    last_seen_seq INTEGER NOT NULL DEFAULT 0,
                    summary_through_seq INTEGER NOT NULL DEFAULT 0,
                    updated_at REAL NOT NULL,
                    PRIMARY KEY(room_id, agent)
                );

                CREATE TABLE IF NOT EXISTS group_room_summaries(
                    room_id TEXT NOT NULL,
                    level INTEGER NOT NULL DEFAULT 1,
                    through_seq INTEGER NOT NULL DEFAULT 0,
                    summary_text TEXT NOT NULL DEFAULT '',
                    token_count INTEGER NOT NULL DEFAULT 0,
                    updated_at REAL NOT NULL,
                    PRIMARY KEY(room_id, level)
                );

                CREATE TABLE IF NOT EXISTS group_room_gates(
                    gate_id TEXT PRIMARY KEY,
                    room_id TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    agent TEXT NOT NULL,
                    action_summary TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    answer TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL,
                    resolved_at REAL
                );
                CREATE INDEX IF NOT EXISTS idx_grg_room ON group_room_gates(room_id, status);
                '''
            )

    def append_event(
        self,
        room_id: str,
        speaker: str,
        kind: str,
        body: str,
        *,
        project_id: str = '',
        parent_id: str | None = None,
        reply_to: str | None = None,
        visibility: str = 'chat',
        hop: int = 0,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        event_id = f'evt-{uuid.uuid4().hex[:16]}'
        now = time.time()
        digest = _hash_body(body)
        meta_json = json.dumps(meta or {}, ensure_ascii=False)
        with self.store.connect() as c:
            cur = c.execute(
                '''INSERT INTO group_room_events
                   (event_id, room_id, project_id, parent_id, reply_to, speaker, kind, visibility, body, content_hash, hop, meta, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                (event_id, room_id, project_id or '', parent_id, reply_to, speaker, kind, visibility, body or '', digest, int(hop), meta_json, now),
            )
            seq = cur.lastrowid
        return {
            'seq': seq,
            'event_id': event_id,
            'room_id': room_id,
            'project_id': project_id or '',
            'parent_id': parent_id,
            'reply_to': reply_to,
            'speaker': speaker,
            'kind': kind,
            'visibility': visibility,
            'body': body or '',
            'content_hash': digest,
            'hop': int(hop),
            'meta': meta or {},
            'created_at': now,
        }

    def get_event(self, event_id: str) -> dict[str, Any] | None:
        with self.store.connect() as c:
            row = c.execute('SELECT * FROM group_room_events WHERE event_id=?', (event_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d['meta'] = json.loads(d.get('meta') or '{}')
        return d

    def record_decision(
        self,
        room_id: str,
        title: str,
        *,
        proposed_by: str,
        station_event_id: str,
        status: str = 'proposed',
        body: str = '',
        reason: str = '',
        superseded_by: str | None = None,
    ) -> dict[str, Any]:
        clean_title = title.strip()[:140]
        now = time.time()
        with self.store.connect() as c:
            existing = c.execute(
                'SELECT * FROM group_room_decisions WHERE room_id=? AND lower(title)=lower(?)',
                (room_id, clean_title),
            ).fetchone()
            if existing:
                did = existing['decision_id']
                c.execute(
                    '''UPDATE group_room_decisions
                       SET status=?, body=CASE WHEN ?<>'' THEN ? ELSE body END,
                           reason=CASE WHEN ?<>'' THEN ? ELSE reason END,
                           superseded_by=COALESCE(?, superseded_by),
                           station_event_id=?, updated_at=?
                       WHERE decision_id=?''',
                    (status, body, body, reason, reason, superseded_by, station_event_id, now, did),
                )
            else:
                did = f'dec-{uuid.uuid4().hex[:12]}'
                c.execute(
                    '''INSERT INTO group_room_decisions
                       (decision_id, room_id, title, body, proposed_by, status, superseded_by, reason, station_event_id, updated_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?)''',
                    (did, room_id, clean_title, body, proposed_by, status, superseded_by, reason, station_event_id, now),
                )
            row = c.execute('SELECT * FROM group_room_decisions WHERE decision_id=?', (did,)).fetchone()
        result = dict(row)
        # Automatically promote sub-group FINAL decisions into the project's Main Group Chat.
        if status == 'final':
            m = re.match(r'^group:project:([^:]+):([^:]+)$', room_id or '')
            if m and m.group(2) != 'general':
                proj_id, team_id = m.group(1), m.group(2)
                main_room = f'group:project:{proj_id}:general'
                summary_line = f'[{team_id}] FINAL DECISION: {clean_title}' + (f' — {body}' if body else '')
                promo_evt = self.append_event(
                    main_room,
                    f'team:{team_id}',
                    'decision',
                    summary_line,
                    project_id=proj_id,
                    parent_id=station_event_id,
                    visibility='chat',
                    hop=0,
                    meta={
                        'promotedFrom': room_id,
                        'teamId': team_id,
                        'leaderAgent': proposed_by,
                        'sourceStationEventId': station_event_id,
                        'sourceDecisionId': did,
                    },
                )
                self.record_decision(
                    main_room,
                    clean_title,
                    proposed_by=f'team:{team_id}',
                    station_event_id=promo_evt['event_id'],
                    status='final',
                    body=body or f'Promoted from {team_id} sub-group (leader: {proposed_by})',
                )
                result['promotedTo'] = main_room
                result['promotedEventId'] = promo_evt['event_id']
        return result

    def list_decisions(self, room_id: str) -> list[dict[str, Any]]:
        with self.store.connect() as c:
            rows = c.execute(
                'SELECT * FROM group_room_decisions WHERE room_id=? ORDER BY updated_at ASC',
                (room_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def open_gate(self, room_id: str, event_id: str, agent: str, action_summary: str) -> dict[str, Any]:
        gid = f'gate-{uuid.uuid4().hex[:12]}'
        now = time.time()
        with self.store.connect() as c:
            c.execute(
                'INSERT INTO group_room_gates VALUES(?,?,?,?,?,?,?,?,?)',
                (gid, room_id, event_id, agent, action_summary[:240], 'open', '', now, None),
            )
        return {
            'gate_id': gid,
            'room_id': room_id,
            'event_id': event_id,
            'agent': agent,
            'action_summary': action_summary[:240],
            'status': 'open',
            'answer': '',
            'created_at': now,
            'resolved_at': None,
        }

    def resolve_gate(self, gate_id: str, answer: str) -> dict[str, Any]:
        decision = 'approved' if str(answer or '').strip().lower() in ('approve', 'approved', 'yes', 'allow', 'ok') else 'rejected'
        now = time.time()
        with self.store.connect() as c:
            c.execute(
                'UPDATE group_room_gates SET status=?, answer=?, resolved_at=? WHERE gate_id=?',
                (decision, str(answer or ''), now, gate_id),
            )
            row = c.execute('SELECT * FROM group_room_gates WHERE gate_id=?', (gate_id,)).fetchone()
        if not row:
            raise ValueError(f'Unknown room gate: {gate_id}')
        return dict(row)

    def _refresh_summary(self, room_id: str) -> dict[str, Any]:
        """Compact older completed room events into a single cached rolling summary."""
        with self.store.connect() as c:
            rows = c.execute(
                "SELECT seq, event_id, speaker, kind, body FROM group_room_events WHERE room_id=? AND visibility='chat' ORDER BY seq ASC",
                (room_id,),
            ).fetchall()
            if len(rows) <= SUMMARY_KEEP_RECENT:
                existing = c.execute('SELECT * FROM group_room_summaries WHERE room_id=? AND level=1', (room_id,)).fetchone()
                return dict(existing) if existing else {'through_seq': 0, 'summary_text': '', 'token_count': 0}
            older = rows[:-SUMMARY_KEEP_RECENT]
            target_seq = older[-1]['seq']
            existing = c.execute('SELECT * FROM group_room_summaries WHERE room_id=? AND level=1', (room_id,)).fetchone()
            if existing and existing['through_seq'] >= target_seq:
                return dict(existing)
            lines = []
            for r in older[-24:]:
                snippet = re.sub(r'\s+', ' ', r['body'] or '').strip()[:140]
                lines.append(f"[{r['event_id']}] {r['speaker']}: {snippet}")
            summary_text = '\n'.join(lines)
            toks = _count_tokens(summary_text)
            now = time.time()
            c.execute(
                '''INSERT INTO group_room_summaries(room_id, level, through_seq, summary_text, token_count, updated_at)
                   VALUES(?,1,?,?,?,?)
                   ON CONFLICT(room_id, level) DO UPDATE SET through_seq=excluded.through_seq,
                   summary_text=excluded.summary_text, token_count=excluded.token_count, updated_at=excluded.updated_at''',
                (room_id, target_seq, summary_text, toks, now),
            )
            return {'through_seq': target_seq, 'summary_text': summary_text, 'token_count': toks}

    def advance_cursor(self, room_id: str, agent: str, seq: int, summary_seq: int = 0) -> None:
        now = time.time()
        with self.store.connect() as c:
            c.execute(
                '''INSERT INTO group_room_cursors(room_id, agent, last_seen_seq, summary_through_seq, updated_at)
                   VALUES(?,?,?,?,?)
                   ON CONFLICT(room_id, agent) DO UPDATE SET
                     last_seen_seq=MAX(group_room_cursors.last_seen_seq, excluded.last_seen_seq),
                     summary_through_seq=MAX(group_room_cursors.summary_through_seq, excluded.summary_through_seq),
                     updated_at=excluded.updated_at''',
                (room_id, agent.lower(), int(seq), int(summary_seq), now),
            )

    def build_agent_context(self, room_id: str, agent: str, *, budget_tokens: int = DEFAULT_TOKEN_BUDGET) -> dict[str, Any]:
        """Compile 3-tier token-saving context bundle with Decision-Diff & BabelTele compression."""
        agent_key = agent.strip().lower()
        summary = self._refresh_summary(room_id)
        decisions = self.list_decisions(room_id)
        with self.store.connect() as c:
            cur_row = c.execute(
                'SELECT last_seen_seq, summary_through_seq FROM group_room_cursors WHERE room_id=? AND agent=?',
                (room_id, agent_key),
            ).fetchone()
            last_seen = int(cur_row['last_seen_seq']) if cur_row else 0
            all_chat = c.execute(
                "SELECT seq, event_id, speaker, kind, body, content_hash FROM group_room_events WHERE room_id=? AND visibility='chat' ORDER BY seq ASC",
                (room_id,),
            ).fetchall()
            delta_rows = [r for r in all_chat if r['seq'] > last_seen]

        # Raw full-history baseline for real o200k token-savings telemetry (Idea #2).
        raw_full = '\n'.join(f"{r['speaker']}: {r['body']}" for r in all_chat)
        raw_tokens = _count_tokens(raw_full)

        # Tier 1: Decision-Diff Injection (Idea #1).
        tier1_lines: list[str] = []
        active_decs = [d for d in decisions if d['status'] in ('final', 'agreed', 'proposed')]
        struck_decs = [d for d in decisions if d['status'] == 'struck_off']
        if active_decs:
            tier1_lines.append('DECISIONS:')
            for d in active_decs:
                tag = d['status'].upper()
                extra = f" — {d['body']}" if d.get('body') else ''
                tier1_lines.append(f"- [{tag}] {d['title']}{extra} (station:{d['station_event_id']})")
        if struck_decs:
            if len(decisions) > DECISION_DIFF_THRESHOLD:
                titles = '; '.join(d['title'] for d in struck_decs)
                tier1_lines.append(f'DO NOT REVISIT (struck-off): {titles}')
            else:
                tier1_lines.append('STRUCK-OFF DECISIONS:')
                for d in struck_decs:
                    tier1_lines.append(f"- ~~{d['title']}~~ ({d['reason']}) (station:{d['station_event_id']})")
        tier1 = '\n'.join(tier1_lines)

        # Tier 2: Rolling hierarchical summary (only when agent hasn't seen past it or first join).
        tier2 = ''
        if summary.get('summary_text') and last_seen <= int(summary.get('through_seq') or 0):
            tier2 = 'ROOM SUMMARY (older turns; call get_room_event(event_id) for verbatim):\n' + summary['summary_text']

        # Tier 3: Per-agent delta since last_seen_seq, compressed with BabelTeleEnvelope.
        delta_lines = []
        for r in delta_rows:
            body = (r['body'] or '').strip()
            if len(body) > 600:
                body = body[:600] + f'… [verbatim:{r["event_id"]}#{r["content_hash"]}]'
            delta_lines.append(f"[{r['event_id']}] {r['speaker']}: {body}")
        delta_semantic = '\n'.join(delta_lines)
        tier3 = ''
        if delta_semantic:
            corr = CorrelationIds(
                project_id=str(delta_rows[-1]['project_id'] or room_id) if 'project_id' in delta_rows[-1].keys() else room_id,
                chat_id=room_id,
                run_id=room_id,
                task_id=agent_key,
                dispatch_id=f'seq-{delta_rows[-1]["seq"]}',
                operation_id=f'{room_id}:{agent_key}:{delta_rows[-1]["seq"]}',
            )
            env = encode_envelope(
                corr,
                {'room_id': room_id, 'agent': agent_key, 'since_seq': last_seen, 'through_seq': delta_rows[-1]['seq']},
                delta_semantic,
                prefer_babeltele=True,
            )
            tier3 = f'NEW DELTA ({len(delta_rows)} msgs since seq {last_seen}, wire={env.encoding}):\n{env.semantic_payload}'

        parts = [p for p in (tier1, tier2, tier3) if p]
        bundle_text = '\n\n'.join(parts)
        # Hard o200k budget cap
        if budget_tokens > 0 and _count_tokens(bundle_text) > budget_tokens:
            max_chars = max(400, budget_tokens * 3)
            bundle_text = bundle_text[:max_chars] + '\n…(budget-capped; use get_room_event(event_id))'

        bundle_tokens = _count_tokens(bundle_text)
        saved_tokens = max(0, raw_tokens - bundle_tokens)
        saved_pct = round((saved_tokens / raw_tokens) * 100, 1) if raw_tokens > 0 else 0.0
        latest_seq = all_chat[-1]['seq'] if all_chat else last_seen

        return {
            'room_id': room_id,
            'agent': agent_key,
            'prompt_context': bundle_text,
            'latest_seq': latest_seq,
            'summary_through_seq': int(summary.get('through_seq') or 0),
            'delta_count': len(delta_rows),
            'telemetry': {
                'raw_tokens': raw_tokens,
                'bundle_tokens': bundle_tokens,
                'saved_tokens': saved_tokens,
                'saved_pct': saved_pct,
                'budget_tokens': budget_tokens,
            },
        }

    def chat_projection(self, room_id: str) -> dict[str, Any]:
        """Clean chat view: user messages, final replies, Decision Ledger, and open gates."""
        with self.store.connect() as c:
            msgs = [
                dict(r)
                for r in c.execute(
                    "SELECT seq, event_id, parent_id, reply_to, speaker, kind, body, content_hash, hop, meta, created_at FROM group_room_events WHERE room_id=? AND visibility='chat' ORDER BY seq ASC LIMIT 120",
                    (room_id,),
                )
            ]
            gates = [
                dict(r)
                for r in c.execute(
                    'SELECT * FROM group_room_gates WHERE room_id=? ORDER BY created_at DESC LIMIT 20',
                    (room_id,),
                )
            ]
        for m in msgs:
            m['meta'] = json.loads(m.get('meta') or '{}')
        return {
            'room_id': room_id,
            'messages': msgs,
            'decisions': self.list_decisions(room_id),
            'gates': gates,
        }

    def mrt_map_projection(self, *, room_id: str | None = None, project_id: str | None = None) -> dict[str, Any]:
        """Project append-only room events into Agent MRT Map tracks, stations, decisions, and gates."""
        room_ids: list[str] = []
        with self.store.connect() as c:
            if room_id:
                rows = c.execute(
                    'SELECT * FROM group_room_events WHERE room_id=? ORDER BY seq ASC LIMIT 200',
                    (room_id,),
                ).fetchall()
                gates = [dict(r) for r in c.execute('SELECT * FROM group_room_gates WHERE room_id=? ORDER BY created_at DESC LIMIT 20', (room_id,))]
                room_ids = [room_id]
            elif project_id:
                rows = c.execute(
                    'SELECT * FROM group_room_events WHERE project_id=? ORDER BY seq ASC LIMIT 200',
                    (project_id,),
                ).fetchall()
                room_ids = list(dict.fromkeys(r['room_id'] for r in rows))[-6:]
                gates = []
                for rid in room_ids:
                    gates.extend(dict(r) for r in c.execute('SELECT * FROM group_room_gates WHERE room_id=? ORDER BY created_at DESC LIMIT 10', (rid,)))
            else:
                rows = []
                gates = []
        decisions: list[dict[str, Any]] = []
        for rid in room_ids:
            decisions.extend(self.list_decisions(rid))

        tracks_seen: list[str] = []
        stations: list[dict[str, Any]] = []
        for idx, row in enumerate(rows):
            speaker = row['speaker']
            if speaker not in tracks_seen:
                tracks_seen.append(speaker)
            meta = json.loads(row['meta'] or '{}')
            is_recent = idx >= max(0, len(rows) - 12)
            stations.append({
                'station_id': row['event_id'],
                'event_id': row['event_id'],
                'room_id': row['room_id'],
                'track': speaker,
                'kind': row['kind'],
                'parent_id': row['parent_id'],
                'reply_to': row['reply_to'],
                'hop': row['hop'],
                'collapsed': not is_recent and row['kind'] not in ('gate', 'decision'),
                'summary': re.sub(r'\s+', ' ', row['body'] or '').strip()[:120],
                'tokenTelemetry': meta.get('tokenTelemetry'),
                'created_at': row['created_at'],
            })
        open_gates_by_room: dict[str, int] = {}
        for g in gates:
            if g.get('status') == 'open':
                rid = g.get('room_id') or ''
                open_gates_by_room[rid] = open_gates_by_room.get(rid, 0) + 1
        return {
            'tracks': [{'id': t, 'label': t} for t in tracks_seen],
            'stations': stations,
            'decisions': decisions,
            'gates': gates,
            'openGateCountsByRoom': open_gates_by_room,
        }


def dispatch_group_turn(
    room_store: GroupRoomStore,
    room_id: str,
    user_text: str,
    *,
    project_id: str = '',
    members: list[str] | tuple[str, ...] = (),
    invoke_agent: Callable[..., dict[str, Any]],
    budget_tokens: int = DEFAULT_TOKEN_BUDGET,
    max_hops: int = MAX_AGENT_HOPS,
    on_run_event: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Execute one Group Chat user turn with explicit @mention fan-out, hop cap, gates, and Decision Ledger."""
    import inspect
    from agent_run_stream import AgentRunTracker

    known = {m.strip().lower() for m in members if m and m.strip()} | {'hermes', 'claude', 'codex', 'antigravity'}
    user_evt = room_store.append_event(
        room_id, 'user', 'user_msg', user_text, project_id=project_id, visibility='chat', hop=0,
    )
    targets = parse_explicit_mentions(user_text, known)
    if not targets:
        return {
            'room_id': room_id,
            'user_event': user_evt,
            'replies': [],
            'agentRuns': [],
            'decisions': room_store.list_decisions(room_id),
            'gates': [],
            'note': 'Mention an agent with @hermes, @claude, or @codex to address them in this group chat.',
        }

    # Preserve backward compatibility with 3-arg invoke_agent(agent, prompt, ctx) callbacks.
    try:
        sig_params = inspect.signature(invoke_agent).parameters
        accepts_tracker = (
            'tracker' in sig_params
            or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig_params.values())
        )
    except (TypeError, ValueError):
        accepts_tracker = False

    replies: list[dict[str, Any]] = []
    agent_runs: list[dict[str, Any]] = []
    opened_gates: list[dict[str, Any]] = []
    frontier: list[tuple[str, str, int, str]] = [(agent, user_text, 0, user_evt['event_id']) for agent in targets]

    while frontier:
        batch = frontier
        frontier = []

        def _run_one(item: tuple[str, str, int, str]):
            agent, prompt_msg, hop, parent_evt_id = item
            ctx = room_store.build_agent_context(room_id, agent, budget_tokens=budget_tokens)
            full_prompt = (
                f"{ctx['prompt_context']}\n\n"
                f"CURRENT GROUP MESSAGE (room={room_id}, hop={hop}/{max_hops}):\n{prompt_msg}\n\n"
                "Optional tags you may emit on their own line:\n"
                "- [DECISION: <title> | <short rationale>]\n"
                "- [STRIKE: <title> | <why superseded>]\n"
                "- [FINAL DECISION: <title> | <summary>]\n"
                "- [GATE: <external/destructive action needing user approval>]"
            ).strip()
            tracker = AgentRunTracker(
                agent=agent,
                title=f'{agent.capitalize()} run',
                subtitle=f'Group · hop {hop}',
                prompt=prompt_msg,
                on_event=on_run_event,
            )
            if accepts_tracker:
                res = invoke_agent(agent, full_prompt, ctx, tracker=tracker) or {}
            else:
                tracker.emit('run_start', title=f'{agent.capitalize()} run', subtitle=f'Group · hop {hop}', prompt=prompt_msg)
                res = invoke_agent(agent, full_prompt, ctx) or {}
                txt = str(res.get('text') or '').strip()
                if txt:
                    tracker.emit('answer_start')
                    tracker.emit('answer_delta', text=txt)
                tracker.emit('run_done', status='done' if (res.get('deliveryStatus') or ('answered' if txt else 'blocked')) == 'answered' else 'failed')
            return agent, hop, parent_evt_id, ctx, res, tracker

        if len(batch) > 1:
            with ThreadPoolExecutor(max_workers=min(4, len(batch))) as pool:
                outcomes = list(pool.map(_run_one, batch))
        else:
            outcomes = [_run_one(batch[0])]

        for agent, hop, parent_evt_id, ctx, res, tracker in outcomes:
            text = str(res.get('text') or '').strip()
            status = str(res.get('deliveryStatus') or ('answered' if text else 'blocked'))
            telemetry = ctx['telemetry']
            run_snap = res.get('agentRun') if isinstance(res.get('agentRun'), dict) else tracker.snapshot()
            agent_runs.append(run_snap)

            gate_summary = extract_gate_directive(text)
            if gate_summary:
                gate_evt = room_store.append_event(
                    room_id, agent, 'gate', gate_summary,
                    project_id=project_id, parent_id=parent_evt_id, reply_to=parent_evt_id,
                    visibility='map', hop=hop, meta={'tokenTelemetry': telemetry},
                )
                gate = room_store.open_gate(room_id, gate_evt['event_id'], agent, gate_summary)
                opened_gates.append(gate)

            reply_evt = room_store.append_event(
                room_id, agent, 'agent_reply', text or f'{agent} returned no reply.',
                project_id=project_id, parent_id=parent_evt_id, reply_to=parent_evt_id,
                visibility='chat', hop=hop,
                meta={
                    'deliveryStatus': status,
                    'routeKind': (res.get('coordination') or {}).get('routeKind'),
                    'tokenTelemetry': telemetry,
                    'agentRun': run_snap,
                },
            )
            if status == 'answered':
                room_store.advance_cursor(room_id, agent, reply_evt['seq'], ctx['summary_through_seq'])

            for d in extract_decision_directives(text):
                if d['action'] == 'strike':
                    room_store.record_decision(
                        room_id, d['title'], proposed_by=agent, station_event_id=reply_evt['event_id'],
                        status='struck_off', reason=d['reason'],
                    )
                elif d['action'] == 'final':
                    room_store.record_decision(
                        room_id, d['title'], proposed_by=agent, station_event_id=reply_evt['event_id'],
                        status='final', body=d.get('body', ''),
                    )
                else:
                    room_store.record_decision(
                        room_id, d['title'], proposed_by=agent, station_event_id=reply_evt['event_id'],
                        status='proposed', body=d.get('body', ''),
                    )

            replies.append({
                'agent': agent,
                'event_id': reply_evt['event_id'],
                'text': reply_evt['body'],
                'deliveryStatus': status,
                'hop': hop,
                'tokenTelemetry': telemetry,
                'agentRun': run_snap,
            })

            # Agent-to-agent handoff if reply explicitly @mentions another agent, no gate is open, and hop < max_hops
            if status == 'answered' and not gate_summary and hop < max_hops:
                next_agents = [a for a in parse_explicit_mentions(text, known) if a != agent]
                for nxt in next_agents:
                    room_store.append_event(
                        room_id, agent, 'handoff', f'{agent} → @{nxt}',
                        project_id=project_id, parent_id=reply_evt['event_id'], reply_to=reply_evt['event_id'],
                        visibility='map', hop=hop + 1, meta={'to': nxt},
                    )
                    frontier.append((nxt, f'From @{agent}: {text}', hop + 1, reply_evt['event_id']))

    return {
        'room_id': room_id,
        'user_event': user_evt,
        'replies': replies,
        'agentRuns': agent_runs,
        'decisions': room_store.list_decisions(room_id),
        'gates': opened_gates,
        'mrt_map': room_store.mrt_map_projection(room_id=room_id),
    }
