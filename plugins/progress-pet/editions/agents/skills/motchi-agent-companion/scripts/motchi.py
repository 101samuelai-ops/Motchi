#!/usr/bin/env python3
"""Local creator/runtime launcher; excluded from the paid Agensi text export."""
import argparse
import json
from pathlib import Path
import runpy
import sys


def runtime_dir():
    here = Path(__file__).resolve()
    bundled = here.parents[1] / 'runtime'
    source = here.parents[5] / 'skills/completion-pet/scripts' if len(here.parents) > 5 else None
    for path in (bundled, source):
        if path and (path / 'agent_mcp.py').is_file():
            return path
    raise ValueError('Use the complete Motchi agent source/runtime export.')


def native_launcher():
    here = Path(__file__).resolve()
    bundled = here.with_name('native.py')
    return bundled if bundled.is_file() else here.parents[4] / 'codex/skills/motchi-codex/scripts/motchi.py'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('mcp', 'doctor', 'prepare', 'open', 'show', 'snapshot'))
    parser.add_argument('--agent')
    parser.add_argument('--project', action='append', type=Path)
    parser.add_argument('--state', type=Path)
    args = parser.parse_args()
    runtime = runtime_dir()
    if args.action == 'mcp':
        if not args.agent or not args.project:
            parser.error('mcp needs --agent and at least one explicit --project root.')
        sys.path.insert(0, str(runtime))
        sys.argv = [str(runtime/'agent_mcp.py'), '--agent', args.agent]
        for project in args.project:
            sys.argv += ['--project', str(project)]
        if args.state:
            sys.argv += ['--state', str(args.state)]
        runpy.run_path(str(runtime/'agent_mcp.py'), run_name='__main__')
        return
    if args.state:
        parser.error('--state selects the MCP store only; the native helper uses its private default state.')
    if args.action == 'doctor':
        sys.path.insert(0, str(runtime))
        from agent_store import AgentStore
        native = runpy.run_path(str(native_launcher()))
        print(json.dumps({**native['diagnostics'](), 'skill': 'motchi-agent-companion', 'protocol': 2,
                          'companion': AgentStore().native_status(),
                          'voiceAnswerProvider': 'Existing configured Codex connection'}, indent=2))
        return
    if len(args.project or []) != 1:
        parser.error('Native helper actions require exactly one --project.')
    sys.argv = [str(native_launcher()), args.action, '--project', str(args.project[0])]
    runpy.run_path(str(native_launcher()), run_name='__main__')


if __name__ == '__main__':
    main()
