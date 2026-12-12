"""Open an exact scoped Antigravity native session interactively for a slash command.

Uses only trusted native host sessions and the installed documented `agy` CLI
via `--conversation <ID> --prompt-interactive <raw command>` in Terminal on macOS.
Never uses `--print`, never overrides model or permissions, never injects normal
text, and never modifies settings or Antigravity history.
"""
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys

ALLOWED_COMMANDS = (
    '/btw',
    '/goal',
    '/compact',
    '/schedule',
    '/browser',
    '/plan',
    '/grill-me',
    '/teamwork',
    '/learn',
    '/boost',
)
ALLOWED_COMMAND_SET = frozenset(ALLOWED_COMMANDS)

_DISABLED_PROVIDER_KEYS = ('antigravity', 'antigravity-cli', 'gemini-agy')
_INACTIVE_STATES = frozenset(('offline', 'disconnected', 'retired', 'closed', 'unavailable'))
_OPERATION_RE = re.compile(r'[a-zA-Z0-9-]{8,100}')
_SESSION_ID_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}')
_MAX_TEXT_LENGTH = 8000


def executable():
    """Return an installed executable `agy` path without probing or modifying state."""
    candidates = [
        shutil.which('agy'),
        str(Path.home() / '.antigravity/antigravity/bin/agy'),
        str(Path.home() / '.local/bin/agy'),
        '/opt/homebrew/bin/agy',
        '/usr/local/bin/agy',
        '/Applications/Antigravity.app/Contents/Resources/app/bin/agy',
    ]
    for path in candidates:
        if not path or any(ch in path for ch in ('\x00', '\n', '\r')):
            continue
        candidate = Path(path)
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate.absolute())
    return None


def _parse_slash_command(text):
    if not isinstance(text, str) or '\x00' in text:
        return None, None
    raw = text.strip()
    if not 1 <= len(raw) <= _MAX_TEXT_LENGTH:
        return None, None
    command = raw.split(None, 1)[0]
    if command not in ALLOWED_COMMAND_SET:
        return None, None
    return command, raw


def _bare_antigravity_id(session_id):
    if not isinstance(session_id, str) or not session_id or session_id != session_id.strip():
        return None
    if '\x00' in session_id:
        return None
    bare = session_id[len('antigravity:'):] if session_id.startswith('antigravity:') else session_id
    if not _SESSION_ID_RE.fullmatch(bare) or '..' in bare:
        return None
    return bare


def _is_antigravity_disabled(store, routing, args):
    legacy_settings = args.get('legacySettings')
    explicit_roles = legacy_settings.get('agentRoles') if isinstance(legacy_settings, dict) else None
    for roles in (routing.legacy_roles(explicit_roles), store.setting('agent_roles')):
        if isinstance(roles, dict):
            for key in _DISABLED_PROVIDER_KEYS:
                entry = roles.get(key)
                if isinstance(entry, dict) and entry.get('enabled') is False:
                    return True
    providers = args.get('providers')
    if isinstance(providers, (list, tuple)):
        for provider in providers:
            if (isinstance(provider, dict)
                    and provider.get('id') in _DISABLED_PROVIDER_KEYS
                    and provider.get('enabled') is False):
                return True
    return False


def _is_browser_row(row):
    if not isinstance(row, dict):
        return False
    if row.get('browser') is True:
        return True
    for field in ('surface', 'transport', 'kind'):
        if str(row.get(field) or '').strip().lower() == 'browser':
            return True
    return False


def _safe_resolved_dir(folder):
    if not isinstance(folder, str) or not folder.strip():
        return None
    if any(ch in folder for ch in ('\x00', '\n', '\r')):
        return None
    raw_path = Path(folder).expanduser()
    if not raw_path.is_absolute() or '..' in raw_path.parts:
        return None
    try:
        resolved = raw_path.resolve()
    except OSError:
        return None
    return resolved if resolved.is_dir() else None


def _blocked(reason, **extra):
    return {'status': 'blocked', 'reason': reason, **extra}


def build_command(program, session_id, raw_command):
    """Build the exact safe argument list for `agy` without overriding model or permissions."""
    bare_id = _bare_antigravity_id(session_id)
    if not bare_id:
        raise ValueError('Invalid Antigravity session ID.')
    command, validated_raw = _parse_slash_command(raw_command)
    if not command:
        raise ValueError('Unsupported Antigravity slash command.')
    if not isinstance(program, str) or not program or any(ch in program for ch in ('\x00', '\n', '\r')):
        raise ValueError('Invalid Antigravity executable path.')
    argv = [program, '--conversation', bare_id]
    if command != '/btw':
        argv.extend(('--prompt-interactive', validated_raw))
    return argv


def build_launch_script(cwd, command_args):
    """Render a zsh .command script that sets exact cwd and execs `agy` without shell expansion."""
    return (
        '#!/bin/zsh\n'
        f'cd -- {shlex.quote(str(cwd))} || exit 1\n'
        f'exec {shlex.join(command_args)}\n'
    )


def _active_antigravity_rows(sessions):
    rows = []
    for row in sessions or ():
        if not isinstance(row, dict):
            continue
        if row.get('reachable') is False:
            continue
        if str(row.get('state', '')).strip().lower() in _INACTIVE_STATES:
            continue
        agent = row.get('client') or row.get('source')
        if agent != 'antigravity':
            continue
        rows.append(row)
    return rows


def run_slash_action(store, routing, args, *, run=None, platform=None, agy_executable=None):
    """Validate scoped Antigravity native target and launch an interactive Terminal session."""
    from work_receipts import once

    args = args if isinstance(args, dict) else {}
    command, raw_command = _parse_slash_command(args.get('text'))
    if not command:
        return _blocked(
            'Unsupported Antigravity slash command. Supported commands: '
            + ', '.join(ALLOWED_COMMANDS) + '.'
        )

    operation_id = args.get('id')
    if not isinstance(operation_id, str) or not _OPERATION_RE.fullmatch(operation_id):
        return _blocked('Invalid slash action request ID.', command=command)

    thread = args.get('thread')
    if thread is not None:
        if not isinstance(thread, str) or len(thread) > 200 or '\x00' in thread:
            return _blocked('Invalid chat thread identity.', command=command)

    plat = sys.platform if platform is None else platform
    if plat != 'darwin':
        return _blocked(
            'Interactive Antigravity slash launch is currently supported on macOS only.',
            command=command,
        )

    if _is_antigravity_disabled(store, routing, args):
        return _blocked(
            'Antigravity is disabled in Motchi Hub settings. Enable Antigravity before running slash commands.',
            command=command,
        )

    project_id = args.get('project')
    if not isinstance(project_id, str) or not project_id.strip():
        return _blocked(
            'Choose a registered project before running an Antigravity slash command.',
            command=command,
        )
    try:
        project_record = store.project(project_id)
    except ValueError:
        return _blocked(
            'Choose an available registered project before running an Antigravity slash command.',
            command=command,
        )

    project_cwd = _safe_resolved_dir(project_record.get('path'))
    if not project_cwd:
        return _blocked(
            'The selected project folder is missing or unsafe. Nothing was opened.',
            command=command,
        )

    raw_sessions = args.get('sessions')
    sessions = list(raw_sessions) if isinstance(raw_sessions, (list, tuple)) else []
    legacy_settings = args.get('legacySettings')
    explicit_roles = legacy_settings.get('agentRoles') if isinstance(legacy_settings, dict) else None

    # Use the existing Routing.destinations scope helper against trusted advertised sessions only.
    eligible_dests = [
        dest for dest in routing.destinations(project_id, sessions, legacy=explicit_roles)
        if dest.get('kind') == 'native' and dest.get('agent') == 'antigravity'
    ]
    active_ag_rows = _active_antigravity_rows(sessions)

    target = args.get('targetDestination')
    if target is not None:
        if not isinstance(target, dict):
            return _blocked('Choose an exact Antigravity native session target.', command=command)
        if target.get('newSession') is True:
            return _blocked(
                'Antigravity slash commands require an active connected session, not a new chat.',
                command=command,
            )
        if target.get('kind') != 'native':
            return _blocked(
                'Antigravity slash commands require an Antigravity native session destination.',
                command=command,
            )
        for agent_key in ('agent', 'client', 'source'):
            if target.get(agent_key) is not None and target.get(agent_key) != 'antigravity':
                return _blocked(
                    'Selected destination is not an Antigravity native session.',
                    command=command,
                )
        if _is_browser_row(target):
            return _blocked(
                'Browser-matched targets are not eligible for Antigravity slash commands.',
                command=command,
            )
        if target.get('project') is not None and target.get('project') != project_id:
            return _blocked(
                'Selected Antigravity session belongs to another project. Nothing was opened.',
                command=command,
            )
        target_id = target.get('id')
        if not isinstance(target_id, str) or not target_id.strip():
            return _blocked(
                'Missing exact Antigravity session ID; title matching is not allowed.',
                command=command,
            )
        matched_dests = [dest for dest in eligible_dests if dest['id'] == target_id]
        if not matched_dests:
            other_scope = any(row.get('id') == target_id for row in active_ag_rows)
            reason = (
                'Selected Antigravity session does not belong to this project folder. Nothing was opened.'
                if other_scope else
                'Selected Antigravity session is offline, ineligible, or not advertised for this project.'
            )
            return _blocked(reason, command=command)
        if len(matched_dests) > 1:
            return _blocked(
                'Multiple Antigravity sessions match this target. Choose one exact session.',
                command=command,
            )
        chosen_dest = matched_dests[0]
    else:
        if not eligible_dests:
            return _blocked(
                'No eligible Antigravity native session is advertised for this project.',
                command=command,
            )
        if len(eligible_dests) > 1:
            return _blocked(
                'Multiple Antigravity sessions are open for this project. Choose the exact Antigravity chat first.',
                command=command,
            )
        chosen_dest = eligible_dests[0]

    bare_id = _bare_antigravity_id(chosen_dest['id'])
    if not bare_id:
        return _blocked(
            'Authoritative Antigravity session ID is invalid or unsafe. Nothing was opened.',
            command=command,
        )

    # Reject duplicate or cross-scope active rows for the same authoritative session ID.
    matching_rows = [
        row for row in active_ag_rows
        if row.get('id') == chosen_dest['id'] or _bare_antigravity_id(row.get('id')) == bare_id
    ]
    if len(matching_rows) != 1:
        return _blocked(
            'Multiple or conflicting Antigravity sessions match this conversation ID. Nothing was opened.',
            command=command,
        )
    session_row = matching_rows[0]
    if _is_browser_row(session_row):
        return _blocked(
            'Browser-matched Antigravity sessions are not eligible for slash commands.',
            command=command,
        )
    if session_row.get('parentId'):
        return _blocked(
            'Subagent sessions cannot receive Antigravity slash commands directly.',
            command=command,
        )

    raw_cwd = session_row.get('cwd')
    raw_project_dir = session_row.get('project')
    session_cwd = _safe_resolved_dir(raw_cwd if raw_cwd is not None else raw_project_dir)
    if not session_cwd or session_cwd != project_cwd:
        return _blocked(
            'Trusted Antigravity session working directory does not match the selected project scope.',
            command=command,
        )
    if raw_cwd is not None and raw_project_dir is not None:
        session_project_dir = _safe_resolved_dir(raw_project_dir)
        if not session_project_dir or session_project_dir != project_cwd:
            return _blocked(
                'Trusted Antigravity session project scope is inconsistent with the selected project.',
                command=command,
            )

    session_state = str(session_row.get('state') or '').strip().lower()
    if session_state != 'idle':
        if command == '/btw':
            return {
                'status': 'interactive',
                'text': 'Copy this action and send it in the active Antigravity conversation.',
            }
        return _blocked('Wait for the selected Antigravity conversation to become idle.', command=command)

    program = executable() if agy_executable is None else agy_executable
    if not program or any(ch in program for ch in ('\x00', '\n', '\r')):
        return _blocked(
            'Antigravity CLI (`agy`) is not installed or unavailable on this Mac.',
            command=command,
        )

    command_args = build_command(program, bare_id, raw_command)
    script_body = build_launch_script(session_cwd, command_args)
    root = store.folder.parent

    if command == '/btw':
        status_text = (
            'Antigravity opened in Terminal. Copy the draft and send it in that conversation.'
        )
    else:
        status_text = (
            f'Opened Antigravity in Terminal with {command}. Check the conversation for the result.'
        )

    result_payload = {
        'status': 'interactive' if command == '/btw' else 'opened',
        'interactive': True,
        'executed': False,
        'command': command,
        'sessionId': bare_id,
        'targetId': chosen_dest['id'],
        'project': project_id,
        'cwd': str(session_cwd),
        'draft': raw_command,
        'text': status_text,
        **({'thread': thread} if thread else {}),
    }

    def launch():
        folder = Path(root) / 'antigravity-slash' / operation_id
        folder.mkdir(parents=True, mode=0o700, exist_ok=True)
        script = folder / 'Open Antigravity.command'
        script.write_text(script_body, encoding='utf-8')
        script.chmod(0o700)
        runner = subprocess.run if run is None else run
        runner(
            ['/usr/bin/open', '-a', 'Terminal', str(script)],
            check=True,
            timeout=15,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return result_payload

    selection = f'antigravity-slash:{project_id}:{thread or ""}:{bare_id}:{session_cwd}'
    try:
        return once(root, operation_id, selection, raw_command, launch)
    except ValueError as error:
        if 'unconfirmed' in str(error).lower():
            return {
                'status': 'uncertain',
                'interactive': True,
                'executed': False,
                'command': command,
                'sessionId': bare_id,
                'targetId': chosen_dest['id'],
                'project': project_id,
                'cwd': str(session_cwd),
                'draft': raw_command,
                'reason': (
                    'Antigravity launch is unconfirmed for this request ID. '
                    'Check Terminal and Antigravity before starting a new request; nothing was replayed.'
                ),
            }
        return _blocked(
            'This request ID was already used for a different slash command or target. Start a new request instead.',
            command=command,
        )
    except (OSError, subprocess.SubprocessError):
        return {
            'status': 'uncertain',
            'interactive': True,
            'executed': False,
            'command': command,
            'sessionId': bare_id,
            'targetId': chosen_dest['id'],
            'project': project_id,
            'cwd': str(session_cwd),
            'draft': raw_command,
            'reason': (
                'Could not confirm that Antigravity opened in Terminal. '
                'Check Terminal and Antigravity before retrying; nothing was replayed.'
            ),
        }
