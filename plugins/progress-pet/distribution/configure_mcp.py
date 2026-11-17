#!/usr/bin/env python3
"""Generate scoped MCP settings for an extracted Motchi runtime; never edit a client."""
import argparse
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import re
import sys


def configure(agent, projects, output=None):
    if sys.version_info < (3, 12):
        raise ValueError('Use Python 3.12 or newer for this distribution.')
    if not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{0,63}', agent):
        raise ValueError('Use a lowercase agent ID, up to 64 characters.')
    try:
        installed = version('mcp')
    except PackageNotFoundError:
        raise ValueError('Install requirements.txt in your virtual environment first.') from None
    if installed != '1.26.0':
        raise ValueError('Use the tested mcp==1.26.0 from requirements.txt in a dedicated environment.')
    script = Path(__file__).resolve().parent / 'runtime' / 'agent_mcp.py'
    if not script.is_file():
        raise ValueError('Run this script from the extracted motchi-mcp-runtime folder.')
    roots = []
    for value in projects:
        root = Path(value).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise ValueError('Choose an existing project directory.')
        if root == Path(root.anchor) or root == Path.home().resolve():
            raise ValueError('Choose a project folder, not your whole home or disk.')
        if root not in roots:
            roots.append(root)
    args = [str(script), '--agent', agent]
    for root in roots:
        args.extend(['--project', str(root)])
    command = sys.executable
    config = {'command': command, 'args': args}
    target = (output or script.parent.parent / ('config-' + agent)).resolve()
    target.mkdir(parents=True, exist_ok=False)
    # JSON string/array quoting also yields valid TOML basic strings for these paths.
    (target / 'mcp.json').write_text(json.dumps({'mcpServers': {'motchi': config}}, indent=2) + '\n')
    (target / 'codex.toml').write_text('[mcp_servers.motchi]\ncommand = ' + json.dumps(command) + '\nargs = ' + json.dumps(args) + '\n')
    (target / 'README.txt').write_text(
        'Merge the motchi entry into your client\'s supported MCP settings.\n'
        'These files do not replace your complete settings or configure another client.\n'
        'Reload the connection, then call get_capabilities and get_companion_status.\n'
        'No app, sign-in, microphone, hook or agent task was started.\n'
        'Keep this runtime folder and its virtual environment at these paths.\n'
    )
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--agent', required=True)
    parser.add_argument('--project', type=Path, required=True, action='append')
    parser.add_argument('--output', type=Path, help='New directory; existing directories are never overwritten.')
    args = parser.parse_args()
    try:
        target = configure(args.agent, args.project, args.output)
    except (ValueError, OSError) as exc:
        parser.exit(1, str(exc) + '\n')
    print('Generated MCP settings: ' + str(target))
    print('Merge the appropriate entry into your client, then reload its MCP connection.')


if __name__ == '__main__':
    main()
