"""Native Motchi Hub slash actions (/btw, /compact, /plan, /grill-me, /goal, /teamwork, /learn, /boost)."""
import json
import re
import uuid
from pathlib import Path

CORE_SLASH_ACTIONS = (
    'btw',
    'compact',
    'plan',
    'grill-me',
    'goal',
    'teamwork',
    'learn',
    'boost',
    'research',
    'parallel',
)
CORE_SLASH_SET = frozenset(CORE_SLASH_ACTIONS)

_SLASH_RE = re.compile(r'^\s*/([a-z0-9-]+)(?:\s+(.*))?$', re.IGNORECASE | re.DOTALL)
_STEP_RE = re.compile(r'^\s*(?:[-*]|\d+[.)])\s+(?:\[[ xX]\]\s+)?(.+?)\s*$')
_SLUG_RE = re.compile(r'[^a-z0-9-]+')


def parse_slash_command(text):
    """Return (command, rest) for a recognized Motchi slash action, else (None, text)."""
    if not isinstance(text, str):
        return None, ''
    match = _SLASH_RE.match(text.strip())
    if not match:
        return None, text
    cmd = match.group(1).lower()
    if cmd not in CORE_SLASH_SET:
        return None, text
    return cmd, (match.group(2) or '').strip()


def slugify_skill_name(name):
    raw = _SLUG_RE.sub('-', (name or '').strip().lower()).strip('-')
    return (raw[:48].strip('-')) or 'motchi-learned-skill'


def extract_plan_steps(text, limit=12):
    """Extract numbered or bulleted actionable steps from a /plan or /goal reply."""
    steps = []
    seen = set()
    for line in (text or '').splitlines():
        m = _STEP_RE.match(line)
        if not m:
            continue
        cleaned = re.sub(r'\*\*([^*]+)\*\*', r'\1', m.group(1)).strip()
        cleaned = re.sub(r'^Step\s+\d+[:.\-\s]+', '', cleaned, flags=re.IGNORECASE).strip()
        if len(cleaned) < 4 or cleaned.lower() in seen:
            continue
        seen.add(cleaned.lower())
        steps.append(cleaned[:240])
        if len(steps) >= limit:
            break
    return steps


def extract_learned_skill(text, fallback_topic=''):
    """Parse a /learn reply into {skillName, description, content} for SKILL.md."""
    body = (text or '').strip()
    name_m = re.search(r'(?im)^(?:name|skill(?:\s+name)?)\s*:\s*`?([a-z0-9][a-z0-9 _-]{1,60})`?\s*$', body)
    desc_m = re.search(r'(?im)^description\s*:\s*(.+)$', body)
    raw_name = name_m.group(1).strip() if name_m else (fallback_topic or 'motchi-learned-skill')
    skill_name = slugify_skill_name(raw_name)
    description = (desc_m.group(1).strip()[:220] if desc_m else f'Reusable workflow learned via Motchi: {fallback_topic[:140] or skill_name}')
    # Ensure valid YAML frontmatter for SKILL.md
    if body.startswith('---') and '\n---' in body[3:]:
        content = body
    else:
        safe_desc = description.replace('"', "'")
        content = f'---\nname: {skill_name}\ndescription: "{safe_desc}"\n---\n\n{body}\n'
    return {
        'skillName': skill_name,
        'description': description,
        'content': content,
    }


def collect_agent_availability(work, project=None, sessions=()):
    """Inspect real live reachability of all known agents for /teamwork."""
    from chat_coordination import inspect_agent_route
    routing_data = work.routing.settings()
    project_id = project['id'] if isinstance(project, dict) else project
    result = []
    for agent in ('codex', 'hermes', 'claude', 'antigravity', 'cursor', 'opencode'):
        try:
            info = inspect_agent_route(
                work.store,
                work.routing,
                agent,
                project=project_id,
                sessions=sessions,
            )
        except Exception:
            info = {'reachable': False, 'routeKind': 'none', 'discovered': False}
        roles_map = routing_data.get('roles') or {}
        assigned_role = next((r for r, a in roles_map.items() if isinstance(a, str) and a.lower() == agent), '')
        result.append({
            'agent': agent,
            'reachable': bool(info.get('reachable')),
            'routeKind': info.get('routeKind') or 'none',
            'discovered': bool(info.get('discovered')),
            'role': assigned_role,
        })
    return result


def extract_teamwork_dispatches(text, availability):
    """Extract per-agent assignments from a /teamwork reply, keeping real reachability flags."""
    avail_map = {a['agent']: a for a in availability}
    dispatches = []
    seen = set()
    aliases = {
        'codex': 'codex',
        'hermes': 'hermes',
        'claude': 'claude',
        'claude code': 'claude',
        'antigravity': 'antigravity',
        'cursor': 'cursor',
        'opencode': 'opencode',
    }
    pattern = re.compile(
        r'^\s*(?:[-*]|\d+[.)])?\s*\*?\*?(Codex|Hermes|Claude Code|Claude|Antigravity|Cursor|OpenCode)\*?\*?\s*[:\-–—]\s*(.+)$',
        re.IGNORECASE,
    )
    for line in (text or '').splitlines():
        m = pattern.match(line.strip())
        if not m:
            continue
        agent = aliases.get(m.group(1).strip().lower())
        task = m.group(2).strip()
        if not agent or not task or agent in seen:
            continue
        seen.add(agent)
        info = avail_map.get(agent, {})
        dispatches.append({
            'agent': agent,
            'task': task[:800],
            'reachable': bool(info.get('reachable')),
            'routeKind': info.get('routeKind') or 'none',
        })
    return dispatches


def build_slash_prompt(command, rest, *, availability=None, direct_agent=None):
    """Build structured system guidance for a recognized Motchi slash action."""
    topic = rest or '(continue from recent conversation context)'
    if command == 'btw':
        return (
            'EPHEMERAL SIDE QUESTION (/btw): Answer briefly and directly without altering or derailing the main task. '
            'This turn is intentionally excluded from main conversation memory.\n\n'
            f'SIDE QUESTION: {topic}'
        )
    if command == 'plan':
        return (
            'STRUCTURED PLANNING MODE (/plan): Do not execute changes yet. '
            'List key assumptions briefly, then provide a clear numbered step-by-step plan (1., 2., 3., ...) '
            'with concrete verification criteria for each step.\n\n'
            f'PLAN REQUEST: {topic}'
        )
    if command == 'grill-me':
        return (
            'INTERACTIVE INTERVIEW MODE (/grill-me): Interview the user to resolve design and scope decisions before acting. '
            'Ask EXACTLY ONE focused question right now, provide 2-3 concrete options with the best option marked (Recommended), '
            'and wait for the user to answer before moving to the next decision.\n\n'
            f'TOPIC: {topic}'
        )
    if command == 'goal':
        return (
            'END-TO-END GOAL MODE (/goal): Break this objective into concrete, verifiable milestones (numbered 1., 2., 3., ...). '
            'For each milestone, state the exact acceptance/verification check required before it can be marked done.\n\n'
            f'GOAL: {topic}'
        )
    if command == 'teamwork':
        if direct_agent:
            return (
                f'MULTI-AGENT TEAMWORK MODE (/teamwork): Coordinate clearly on your part of this task as {direct_agent}, '
                'noting any handoffs needed for other agents.\n\n'
                f'TASK: {topic}'
            )
        live = [a['agent'] for a in (availability or []) if a.get('reachable')]
        live_text = ', '.join(live) if live else 'none currently reachable'
        return (
            'MULTI-AGENT TEAMWORK MODE (/teamwork): Split this task cleanly across agents. '
            f'Currently reachable agents in Motchi Hub: {live_text}. '
            'Format each assignment on its own line as "- AgentName: exact task to execute" '
            '(preferring currently reachable agents, and noting if an offline agent needs check-in first).\n\n'
            f'TASK: {topic}'
        )
    if command == 'learn':
        return (
            'SKILL CAPTURE MODE (/learn): Distill a reusable skill from the request and recent conversation. '
            'Start with lines:\n'
            'name: <kebab-case-skill-name>\n'
            'description: <one-line trigger description>\n\n'
            'Then write concise, actionable instructions that can be saved directly as a SKILL.md.\n\n'
            f'LESSON / WORKFLOW: {topic}'
        )
    if command == 'boost':
        return (
            'DEEP ANALYSIS PASS 1 (/boost): Analyze the request deeply from multiple angles, propose the strongest solution, '
            'and explicitly list edge cases, hidden assumptions, and failure modes.\n\n'
            f'REQUEST: {topic}'
        )
    if command in ('research', 'parallel'):
        return (
            f'PARALLEL RESEARCH MODE (/{command}): Split the question into 2-3 independent sub-tasks, '
            'investigate each carefully, and synthesize one clear numbered answer grounded in the findings.\n\n'
            f'RESEARCH QUESTION: {topic}'
        )
    return topic


def build_boost_critique_prompt(original_topic, pass1_text):
    return (
        'DEEP VERIFICATION PASS 2 (/boost): Critically review Pass 1 below. '
        'Catch any bugs, missing edge cases, or over-engineering, fix them, and produce a single clear, verified final answer.\n\n'
        f'ORIGINAL REQUEST: {original_topic or "(from context)"}\n\n'
        f'PASS 1 DRAFT:\n{pass1_text}'
    )


def _resolve_target_project(work, project_id=None):
    projects = work.store.list_projects()
    if project_id:
        for p in projects:
            if p['id'] == project_id:
                return p
    for p in projects:
        if (p.get('name') or '').strip().lower() == 'general tasks':
            return p
    return projects[0] if projects else None


def apply_slash_action(work, args):
    """Execute a user-confirmed 1-click slash action (save_checklist, save_skill, dispatch_paper_plane)."""
    action = (args.get('action') or '').strip().lower()
    if action == 'save_checklist':
        raw_steps = args.get('steps')
        if not isinstance(raw_steps, list) or not raw_steps:
            raise ValueError('Provide at least one step to save to the checklist.')
        project = _resolve_target_project(work, args.get('projectId'))
        if not project:
            raise ValueError('Register a project folder before saving checklist items.')
        pid = project['id']
        source_cmd = (args.get('command') or 'plan').strip().lower()
        reason = f'Saved from /{source_cmd} in Motchi chat'
        added = []
        with work.store.connect() as c:
            before = work.store._tasks(c, pid)
            existing_titles = {(t.get('title') or '').strip().lower() for t in before}
            for step in raw_steps[:25]:
                title = str(step or '').strip()[:240]
                if not title or title.lower() in existing_titles:
                    continue
                existing_titles.add(title.lower())
                tid = f'slash-{uuid.uuid4().hex[:10]}'
                task = {
                    'project': pid,
                    'id': tid,
                    'title': title,
                    'acceptance': f'Verified for /{source_cmd} step: {title}',
                    'status': 'pending',
                    'priority': 'normal',
                    'dependencies': '[]',
                    'evidence': json.dumps({'source': f'/{source_cmd}', 'confirmed_by': 'user'}),
                    'manual': 1,
                }
                work.store._save_task(c, task)
                added.append({'id': tid, 'title': title, 'status': 'pending'})
            if added:
                work.store._change(c, pid, before, reason)
        return {
            'status': 'ok',
            'action': 'save_checklist',
            'projectId': pid,
            'projectName': project.get('name') or pid,
            'addedCount': len(added),
            'tasks': added,
        }

    if action == 'save_skill':
        skill_name = slugify_skill_name(args.get('skillName') or args.get('name') or '')
        content = str(args.get('content') or '').strip()
        if not content:
            raise ValueError('Skill content is empty.')
        skills_root = Path(args.get('skillsRoot') or (Path.home() / '.agents' / 'skills')).expanduser().resolve()
        target_dir = (skills_root / skill_name).resolve()
        # Prevent path traversal outside skills_root
        if target_dir.parent != skills_root:
            raise ValueError('Invalid skill name.')
        target_dir.mkdir(parents=True, exist_ok=True)
        skill_file = target_dir / 'SKILL.md'
        skill_file.write_text(content + ('\n' if not content.endswith('\n') else ''), encoding='utf-8')
        return {
            'status': 'ok',
            'action': 'save_skill',
            'skillName': skill_name,
            'path': str(skill_file),
        }

    if action == 'dispatch_paper_plane':
        agent = (args.get('agent') or '').strip().lower()
        task_text = str(args.get('text') or '').strip()
        if not agent or not task_text:
            raise ValueError('Target agent and task text are required.')
        project = _resolve_target_project(work, args.get('projectId'))
        if not project:
            raise ValueError('No registered project is available for Paper Plane routing.')
        pid = project['id']
        enrolled_boxes = [e for e in work.wake.enrolled_sessions(pid) if (e.get('agent') or '').lower() == agent]
        enrolled_ids = {e['mailbox_id'] for e in enrolled_boxes}
        mailboxes = [m for m in work.mail.list(pid) if (m.get('agent') or '').lower() == agent]
        for e in enrolled_boxes:
            if not any(m['id'] == e['mailbox_id'] for m in mailboxes):
                mailboxes.append({'id': e['mailbox_id'], 'project': e['project'], 'agent': e['agent'], 'conversation': e['conversation'], 'run': e['run'], 'expires': 0})
        if not mailboxes:
            # Fail closed: never invent or substitute an unavailable mailbox
            return {
                'status': 'unsent',
                'action': 'dispatch_paper_plane',
                'agent': agent,
                'projectId': pid,
                'reason': f'{agent} has no active Paper Plane mailbox in {project.get("name") or pid}. Have it check in first; nothing was sent.',
            }
        mailboxes.sort(key=lambda m: (m.get('id') in enrolled_ids, float(m.get('expires') or 0)), reverse=True)
        mb = mailboxes[0]
        sender_args = {
            'project_id': pid,
            'agent_id': 'motchi',
            'conversation_id': 'workbench-user',
            'run_id': 'user',
        }
        work.mail.open(sender_args)
        plane = work.mail.send({
            **sender_args,
            'operation_id': f'slash-tw-{uuid.uuid4().hex[:12]}',
            'to': mb['id'],
            'text': task_text[:4000],
        })
        try:
            work.wake.enroll(plane['id'], user_explicit=True, provenance='slash_teamwork')
        except Exception:
            pass
        return {
            'status': 'sent',
            'action': 'dispatch_paper_plane',
            'agent': agent,
            'projectId': pid,
            'planeId': plane.get('id'),
            'mailboxId': mb.get('id'),
            'conversation': mb.get('conversation'),
        }

    raise ValueError(f'Unknown slash action: {action}')
