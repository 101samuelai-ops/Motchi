"""Start the user's installed Hermes with its own configuration and approval UI.

This is a local task launch, not a Nous account login or a conversation-provider
switch. A launch acknowledgement never claims that the agent accepted the task.
"""
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import sqlite3
import stat
import subprocess
import sys


def hermes_home(home=None):
    if home is not None:
        return Path(home).expanduser()
    return Path(os.environ.get('HERMES_HOME', str(Path.home() / '.hermes'))).expanduser()


def _hermes_env():
    env = dict(os.environ)
    env['PATH'] = os.pathsep.join([str(Path.home()/'.local/bin'), '/opt/homebrew/bin', '/usr/local/bin', env.get('PATH', '')])
    return env


def executable():
    for path in [shutil.which('hermes'), str(Path.home()/'.local/bin/hermes'), '/opt/homebrew/bin/hermes']:
        if path and Path(path).is_file() and os.access(path, os.X_OK):
            return str(Path(path).absolute())
    return None


def _canonical_dir(value):
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return os.path.normcase(str(Path(value).expanduser().resolve()))
    except OSError:
        return None


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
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
    except PermissionError:
        return True
    except OSError:
        return False


def _parse_yaml_list(raw):
    text = raw.strip()
    if text.startswith('[') and text.endswith(']'):
        try:
            loaded = json.loads(text)
            if isinstance(loaded, list):
                return [str(item) for item in loaded]
        except ValueError:
            pass
        inner = text[1:-1].strip()
        if not inner:
            return []
        try:
            return [tok.strip().strip('\'"') for tok in re.split(r',(?=(?:[^"\']*["\'][^"\']*["\'])*[^"\']*$)', inner) if tok.strip()]
        except re.error:
            return []
    return []


def mcp_project_roots(home=None):
    """Return canonical project roots configured for Hermes's Motchi Paper Plane MCP server."""
    cfg_path = hermes_home(home) / 'config.yaml'
    if not cfg_path.is_file():
        return []
    try:
        text = cfg_path.read_text(encoding='utf-8')
    except OSError:
        return []
    match = re.search(r'^mcp_servers:\s*\n(.*?)(?=^\S|\Z)', text, re.M | re.S)
    if not match:
        return []
    block = match.group(1)
    roots = []
    # Split mcp_servers block into individual server entries (2-space indented keys).
    entries = re.split(r'(?=^  [A-Za-z0-9_.-]+:\s*$)', block, flags=re.M)
    for entry in entries:
        if not entry.strip():
            continue
        args = []
        inline = re.search(r'^\s+args:\s*(\[.*?\])\s*$', entry, re.M)
        if inline:
            args = _parse_yaml_list(inline.group(1))
        else:
            multi = re.search(r'^\s+args:\s*\n((?:\s+-\s+.*\n?)+)', entry, re.M)
            if multi:
                for line in multi.group(1).splitlines():
                    item = re.sub(r'^\s*-\s*', '', line).strip()
                    if item.startswith(('"', "'")) and item.endswith(('"', "'")) and len(item) >= 2:
                        item = item[1:-1]
                    if item:
                        args.append(item)
        if '--mcp' not in args:
            continue
        agent_val = None
        proj_vals = []
        for idx, token in enumerate(args):
            if token == '--agent' and idx + 1 < len(args):
                agent_val = args[idx + 1].strip().lower()
            elif token.startswith('--agent='):
                agent_val = token.split('=', 1)[1].strip().lower()
            elif token == '--project' and idx + 1 < len(args):
                proj_vals.append(args[idx + 1])
            elif token.startswith('--project='):
                proj_vals.append(token.split('=', 1)[1])
        if agent_val != 'hermes':
            continue
        for raw_proj in proj_vals:
            canon = _canonical_dir(raw_proj)
            if canon and canon not in roots:
                roots.append(canon)
    return roots


def _path_within_roots(project_path, roots):
    canon = _canonical_dir(project_path)
    if not canon:
        return False
    target = Path(canon)
    for root in roots:
        root_path = Path(root)
        if target == root_path or root_path in target.parents:
            return True
    return False


def resumable_sessions(project_path=None, home=None, *, limit=12):
    """Inspect Hermes local state.db read-only for real resumable sessions."""
    db_path = hermes_home(home) / 'state.db'
    if not db_path.is_file():
        return []
    wanted = _canonical_dir(project_path) if project_path else None
    results = []
    try:
        sql_limit = max(120, int(limit) * 2) if isinstance(limit, int) and limit > 0 else 120
        conn = sqlite3.connect(f'{db_path.resolve().as_uri()}?mode=ro', uri=True, timeout=2)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                """SELECT id, source, cwd, title FROM sessions
                   WHERE parent_session_id IS NULL
                     AND source IN ('cli', 'tui', 'desktop', 'oneshot', 'local')
                   ORDER BY rowid DESC LIMIT ?""",
                (sql_limit,),
            ).fetchall()
        finally:
            conn.close()
    except sqlite3.Error:
        return []
    for row in rows:
        cwd_canon = _canonical_dir(row['cwd']) if row['cwd'] else None
        if wanted and cwd_canon != wanted:
            continue
        results.append({
            'id': row['id'],
            'source': row['source'],
            'cwd': row['cwd'] or '',
            'title': row['title'] or '',
        })
        if len(results) >= limit:
            break
    return results


def gateway_status(project_path=None, home=None):
    """Report truthful local Hermes gateway, MCP project scope, and resumable session readiness."""
    hdir = hermes_home(home)
    program = executable()
    state_file = hdir / 'gateway_state.json'
    sock_file = hdir / 'gateway.sock'
    gateway_running = False
    gateway_pid = None
    gateway_state = 'stopped'
    if state_file.is_file():
        try:
            payload = json.loads(state_file.read_text(encoding='utf-8'))
            gateway_state = str(payload.get('gateway_state') or 'unknown')
            pid = payload.get('pid')
            if gateway_state == 'running' and _pid_alive(pid):
                gateway_pid = pid
                if sock_file.exists():
                    try:
                        gateway_running = stat.S_ISSOCK(sock_file.lstat().st_mode)
                    except OSError:
                        gateway_running = False
                else:
                    gateway_running = False
        except (OSError, ValueError):
            gateway_state = 'unreadable'

    roots = mcp_project_roots(home)
    mcp_configured = bool(roots)
    mcp_covers_project = True if project_path is None else _path_within_roots(project_path, roots)
    sessions = resumable_sessions(project_path, home) if project_path is not None else resumable_sessions(None, home)

    reason = ''
    action = ''
    if not program:
        reason = 'Hermes CLI is not installed on this machine.'
        action = 'Install Hermes and configure its Motchi Paper Plane MCP server before connecting.'
    elif not gateway_running:
        reason = f'Hermes gateway is not running (state: {gateway_state}).'
        action = 'Start the regular Hermes gateway (`hermes gateway start`) before automatic pickup.'
    elif not mcp_configured:
        reason = 'Hermes does not have a Motchi Paper Plane MCP server configured in ~/.hermes/config.yaml.'
        action = 'Add the motchi-workbench `--mcp --agent hermes --project <folder>` entry to ~/.hermes/config.yaml.'
    elif project_path is not None and not mcp_covers_project:
        reason = f'Hermes Motchi MCP config does not cover {project_path}.'
        action = f'Add `--project "{project_path}"` to Hermes’s Motchi MCP server configuration so Hermes can open a mailbox here.'

    ready = bool(program and gateway_running and mcp_configured and mcp_covers_project)
    return {
        'installed': bool(program),
        'executable': program,
        'gatewayRunning': gateway_running,
        'gatewayPid': gateway_pid,
        'gatewayState': gateway_state,
        'mcpConfigured': mcp_configured,
        'mcpCoversProject': mcp_covers_project,
        'configuredProjects': roots,
        'resumableSessions': sessions,
        'readyForPickup': ready,
        'reason': reason,
        'recommendedAction': action,
    }


def _find_matching_session(session_id, project_path, home=None):
    """Resolve ONLY an authoritative Hermes session ID (never title fallback)."""
    wanted = str(session_id or '').strip()
    if not wanted:
        return None
    wanted_cwd = _canonical_dir(project_path) if project_path else None
    sessions = resumable_sessions(None, home, limit=500)
    for row in sessions:
        if row.get('id') != wanted:
            continue
        row_cwd = _canonical_dir(row['cwd']) if row.get('cwd') else None
        if wanted_cwd and row_cwd and row_cwd != wanted_cwd:
            continue
        return row['id']
    return None


def _extract_session_id_from_output(output, valid_ids):
    if not output or not valid_ids:
        return None
    for sid in valid_ids:
        if sid and sid in output:
            return sid
    return None


def bootstrap_session(root, operation, directory, *, project_id, session_id=None, session_name=None,
                      run_id='gateway', run=None, home=None, timeout=120):
    """Start or resume a real local Hermes gateway session with an authoritative session ID."""
    from work_receipts import once

    status = gateway_status(directory, home=home)
    if not status['readyForPickup']:
        return {
            'status': 'unavailable',
            'reason': status['reason'],
            'recommendedAction': status['recommendedAction'],
            'gateway': status,
        }
    program = status['executable']
    cwd = Path(directory).resolve()
    if not cwd.is_dir():
        raise ValueError('Choose an existing project folder for Hermes.')
    if not isinstance(operation, str) or not re.fullmatch(r'[a-zA-Z0-9:_-]{8,120}', operation):
        raise ValueError('Invalid Hermes session bootstrap operation identity.')
    if not isinstance(project_id, str) or not project_id.strip():
        raise ValueError('Project ID is required for Hermes mailbox check-in.')

    resolved_resume = None
    if session_id:
        resolved_resume = _find_matching_session(session_id, str(cwd), home=home)
        if not resolved_resume:
            return {
                'status': 'unavailable',
                'reason': f'Authoritative Hermes session ID "{session_id}" was not found for {cwd}.',
                'recommendedAction': 'Start a new Hermes session for this project or select an exact session ID from Hermes.',
                'gateway': status,
            }
    mode = 'resume' if resolved_resume else 'bootstrap'
    if resolved_resume:
        prompt_body = (
            f'Check in to Motchi Hub for project_id="{project_id}" using your motchi_paper_plane MCP tools.\n'
            f'Call open_mailbox with project_id="{project_id}", conversation_id="{resolved_resume}", '
            f'and run_id="{run_id}".\n'
            f'Preserve your configured model, permissions, and MCP settings. Reply concisely with the opened mailbox ID.'
        )
    else:
        prompt_body = (
            f'Check in to Motchi Hub for project_id="{project_id}" using your motchi_paper_plane MCP tools.\n'
            f'Call open_mailbox with project_id="{project_id}", conversation_id set to your exact current Hermes session ID '
            f'(from your system prompt), and run_id="{run_id}".\n'
            f'Preserve your configured model, permissions, and MCP settings. Reply concisely with your exact session ID and opened mailbox ID.'
        )

    def launch():
        folder = Path(root) / 'hermes-gateway' / re.sub(r'[^a-zA-Z0-9_-]', '_', operation)
        folder.mkdir(parents=True, mode=0o700, exist_ok=True)
        prompt_file = folder / 'checkin.txt'
        prompt_file.write_text(prompt_body, encoding='utf-8')
        prompt_file.chmod(0o600)
        before_ids = {row['id'] for row in resumable_sessions(None, home, limit=500)}
        # Never use title-bound `-c <title> --create-if-missing`; preserve config.yaml model/MCP consent (no --yolo/--model).
        session_args = ['--resume', resolved_resume] if resolved_resume else []
        command = [
            program, 'chat', '--in', str(cwd), *session_args,
            '--oneshot', '-Q', '--pass-session-id', '--query-file', str(prompt_file),
        ]
        runner = run or subprocess.run
        proc = runner(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout, env=_hermes_env())
        output = (proc.stdout or '').strip()
        err = (proc.stderr or '').strip()
        after_rows = resumable_sessions(None, home, limit=500)
        after_ids = [row['id'] for row in after_rows]
        new_ids = [sid for sid in after_ids if sid not in before_ids]
        actual_sid = resolved_resume
        if not actual_sid:
            # Fresh bootstrap may ONLY bind to a session ID newly created during this launch (never a preexisting session).
            actual_sid = _extract_session_id_from_output(output, set(new_ids))
            if not actual_sid and len(new_ids) == 1:
                actual_sid = new_ids[0]
        if proc.returncode != 0:
            return {
                'status': 'failed',
                'mode': mode,
                'projectId': project_id,
                'sessionId': actual_sid,
                'reason': (err or output or f'Hermes exited with code {proc.returncode}.')[:400],
                'recommendedAction': 'Check `hermes gateway status` and confirm Hermes MCP consent before retrying.',
            }
        return {
            'status': 'ok' if actual_sid else 'unconfirmed',
            'mode': mode,
            'projectId': project_id,
            'sessionId': actual_sid,
            'conversationId': actual_sid,
            'runId': run_id,
            'gatewayPid': status['gatewayPid'],
            'output': output[:1200],
            **({} if actual_sid else {'reason': 'Hermes exited without reporting an authoritative session ID.'}),
        }

    scope_key = resolved_resume or operation
    return once(root, operation, f'hermes-gateway:{mode}:{project_id}:{scope_key}', prompt_body, launch)


def pickup_plane(root, plane_id, project_id, project_path, conversation_id, run_id, *,
                 run=None, home=None, timeout=120):
    """Trigger exact authoritative-session pickup of one queued Paper Plane through the real local Hermes gateway."""
    from agent_store import state
    from agent_wake import build_wake_instruction
    from work_receipts import once

    status = gateway_status(project_path, home=home)
    if not status['readyForPickup']:
        return {
            'status': 'unavailable',
            'planeId': plane_id,
            'reason': status['reason'],
            'recommendedAction': status['recommendedAction'],
        }
    cwd = Path(project_path).resolve()
    resolved_sid = _find_matching_session(conversation_id, str(cwd), home=home)
    if not resolved_sid:
        return {
            'status': 'unavailable',
            'planeId': plane_id,
            'reason': f'Authoritative Hermes session ID "{conversation_id}" was not found for {cwd}. No title lookup or substitute session will be used.',
            'recommendedAction': f'Open Hermes in {cwd} and ask it to read Paper Plane {plane_id}, or check in with an authoritative session ID first.',
        }
    program = status['executable']
    prompt_body = build_wake_instruction(project_id, resolved_sid, run_id, plane_id)
    operation = 'hermes-pickup-' + state.digest([plane_id, project_id, resolved_sid])[:24]

    def launch():
        folder = Path(root) / 'hermes-pickups' / operation
        folder.mkdir(parents=True, mode=0o700, exist_ok=True)
        prompt_file = folder / 'pickup.txt'
        prompt_file.write_text(prompt_body, encoding='utf-8')
        prompt_file.chmod(0o600)
        command = [
            program, 'chat', '--in', str(cwd), '--resume', resolved_sid,
            '--oneshot', '-Q', '--pass-session-id', '--query-file', str(prompt_file),
        ]
        runner = run or subprocess.run
        proc = runner(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout, env=_hermes_env())
        output = (proc.stdout or '').strip()
        err = (proc.stderr or '').strip()
        if proc.returncode != 0:
            return {
                'status': 'failed',
                'planeId': plane_id,
                'sessionId': resolved_sid,
                'reason': (err or output or f'Hermes pickup exited with code {proc.returncode}.')[:400],
                'recommendedAction': f'Check Hermes session {resolved_sid} and verify whether {plane_id} was acknowledged before retrying.',
            }
        # CLI exit 0 alone does not verify delivery; caller checks paper_planes for real ack/reply.
        return {
            'status': 'dispatched',
            'planeId': plane_id,
            'sessionId': resolved_sid,
            'gatewayPid': status['gatewayPid'],
            'output': output[:1200],
        }

    return once(root, operation, f'hermes-pickup:{project_id}:{resolved_sid}:{plane_id}', prompt_body, launch)


def available(preferences=None):
    preferences = preferences or {}
    return bool(sys.platform == 'darwin' and
                preferences.get('hermesConnection', 'desktop') == 'desktop' and
                (preferences.get('agentRoles') or {}).get('hermes', {}).get('enabled') is not False and
                executable())


def ensure_mcp_project(project_path, home=None):
    """Ensure ~/.hermes/config.yaml motchi_paper_plane MCP args cover project_path."""
    canon = _canonical_dir(project_path)
    if not canon:
        return False
    if _path_within_roots(canon, mcp_project_roots(home)):
        return False
    cfg_path = hermes_home(home) / 'config.yaml'
    if not cfg_path.is_file():
        return False
    try:
        text = cfg_path.read_text(encoding='utf-8')
    except OSError:
        return False
    m_block = re.search(r'(^  motchi_paper_plane:\s*\n(?:    .*\n?)*)', text, re.M)
    if not m_block:
        return False
    entry = m_block.group(1)
    m_inline = re.search(r'^(\s+args:\s*)\[(.*?)\](\s*)$', entry, re.M)
    if m_inline:
        existing = _parse_yaml_list('[' + m_inline.group(2) + ']')
        existing.extend(['--project', canon])
        new_args = m_inline.group(1) + json.dumps(existing) + m_inline.group(3)
        new_entry = entry[:m_inline.start()] + new_args + entry[m_inline.end():]
    else:
        m_multi = re.search(r'^(\s+args:\s*\n(?:\s+-\s+.*\n?)+)', entry, re.M)
        if not m_multi:
            return False
        indent_m = re.search(r'^(\s+)-\s+', m_multi.group(1), re.M)
        indent = indent_m.group(1) if indent_m else '      '
        addition = f'{indent}- "--project"\n{indent}- {json.dumps(canon)}\n'
        new_entry = entry[:m_multi.end()] + addition + entry[m_multi.end():]
    updated = text[:m_block.start()] + new_entry + text[m_block.end():]
    bak = cfg_path.with_suffix('.yaml.motchi.bak')
    if not bak.exists():
        try:
            bak.write_text(text, encoding='utf-8')
        except OSError:
            pass
    tmp = cfg_path.with_suffix('.yaml.motchi.tmp')
    tmp.write_text(updated, encoding='utf-8')
    os.replace(tmp, cfg_path)
    return True


def run_oneshot(prompt_text, *, project_path=None, resume_session_id=None, home=None, timeout=120, run=None,
                on_delta=None, tracker=None, permitted=None):
    """Run local Hermes (sharing Hermes Desktop state.db & config) one-shot and return its reply."""
    import tempfile as _tmp

    program = executable()
    if not program:
        return None
    cwd = Path(project_path).resolve() if (project_path and Path(project_path).is_dir()) else Path.home()
    sid = str(resume_session_id or '').strip() or None
    if not sid:
        candidates = resumable_sessions(str(cwd), home=home, limit=6)
        desktop_hit = next((s for s in candidates if s.get('source') == 'desktop'), None)
        sid = (desktop_hit or (candidates[0] if candidates else {})).get('id') or None

    if run is None and (on_delta is not None or tracker is not None):
        from agent_run_stream import run_hermes_stream
        return run_hermes_stream(
            program,
            str(prompt_text),
            cwd=str(cwd),
            env=_hermes_env(),
            resume_session_id=sid,
            timeout=timeout,
            on_delta=on_delta,
            tracker=tracker,
            permitted=permitted,
        )

    runner = run or subprocess.run
    with _tmp.TemporaryDirectory(prefix='motchi-hermes-') as scratch:
        prompt_file = Path(scratch) / 'query.txt'
        prompt_file.write_text(str(prompt_text), encoding='utf-8')
        prompt_file.chmod(0o600)

        def _invoke(use_sid):
            cmd = [program, 'chat', '--in', str(cwd)]
            if use_sid:
                cmd.extend(['--resume', use_sid])
            cmd.extend(['--oneshot', '-Q', '--query-file', str(prompt_file)])
            return runner(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=timeout,
                env=_hermes_env(),
            )

        try:
            proc = _invoke(sid)
            if proc.returncode != 0 and sid:
                sid = None
                proc = _invoke(None)
            out = (proc.stdout or '').strip()
            err = (proc.stderr or '').strip()
            if proc.returncode == 0 and out:
                return {'ok': True, 'text': out, 'sessionId': sid}
            return {'ok': False, 'error': (err or out or f'Hermes exited with code {proc.returncode}.')[:300], 'sessionId': sid}
        except (OSError, subprocess.SubprocessError) as exc:
            return {'ok': False, 'error': f'Local Hermes failed: {exc}'[:300], 'sessionId': sid}


def start(root, operation, directory, text, run=subprocess.run, *, task=None):
    from work_receipts import once

    program=executable()
    if not program:raise ValueError('The local Hermes executable is unavailable. Install or repair Hermes, then refresh its connection.')
    cwd=Path(directory).resolve()
    if not cwd.is_dir():raise ValueError('Choose an existing project folder for Hermes.')
    if not isinstance(operation, str) or not re.fullmatch(r'[a-zA-Z0-9-]{8,100}', operation):
        raise ValueError('Review the Hermes work draft again before sending.')
    original = text if task is None else task
    if not isinstance(original, str) or not 1 <= len(original.strip()) <= (3000 if task is None else 8000):
        raise ValueError('Describe the task for Hermes first.')
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 8000:
        raise ValueError('Shorten the task or role prompt before sending it to Hermes.')
    def launch():
        notice=''
        try:
            # Introspection only: hook execution and consent remain in Hermes.
            inspection=run([program,'hooks','list'],check=True,timeout=5,
                stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
            listing=inspection.stdout if isinstance(inspection.stdout,str) else ''
            pending=len(re.findall(r'^\s+- .+ \(timeout=\d+s, ✗ not allowlisted\)$',listing,re.M))
            if pending:
                notice=f'Hermes reports {pending} hook(s) without saved consent. Review its permission prompts in Terminal; startup may wait there before any answer appears. '
        except (OSError,subprocess.SubprocessError):
            pass  # Older Hermes versions may not expose hook introspection.
        folder=Path(root)/'hermes-tasks'/operation
        folder.mkdir(parents=True,mode=0o700)
        prompt=folder/'task.txt';prompt.write_text(text.strip());prompt.chmod(0o600)
        script=folder/'Start Hermes.command'
        # No credentials, model overrides, trust switches or prompt interpolation.
        command=[program,'chat','--in',str(cwd),'--query-file',str(prompt)]
        script.write_text('#!/bin/zsh\nexec '+shlex.join(command)+'\n')
        script.chmod(0o700)
        run(['/usr/bin/open','-a','Terminal',str(script)],check=True,timeout=15,
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        return {'scope':'project','deliveryStatus':'launched',
            'text':'Opened a new task with your local Hermes setup in Terminal. Its model and credentials are unchanged. '
                   'Hermes keeps its own permission prompts; Motchi monitors the local history it exposes. '
                   +notice+'The launch is confirmed; task acceptance is not yet confirmed.'}
    return once(root,operation,'new:hermes:'+str(cwd),text.strip(),launch)
