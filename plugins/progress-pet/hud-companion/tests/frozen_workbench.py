"""Run on the recipient OS against the pure-Rust motchi-workbench sidecar, with no account/network."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

binary = Path(sys.argv[1]).resolve()
expected_tools = {
    'list_projects',
    'open_mailbox',
    'list_mailboxes',
    'send_paper_plane',
    'group_room_snapshot',
    'group_room_post',
    'group_room_decide',
    'orch_map_snapshot',
}


def mcp_check(root):
    state = str(root / 'mcp-state')
    env = {
        **os.environ,
        'MOTCHI_AGENTS_DIR': state,
        'MOTCHI_WORKBENCH_TEST_ROOT': state,
    }
    requests = [
        {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {}},
        {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list', 'params': {}},
        {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'list_projects', 'arguments': {}}},
    ]
    payload = ''.join(json.dumps(r) + '\n' for r in requests)
    proc = subprocess.Popen(
        [str(binary), '--mcp'],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    stdout, stderr = proc.communicate(payload, timeout=30)
    assert proc.returncode == 0, stderr
    responses = {}
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        responses[msg['id']] = msg

    init = responses[1]['result']
    assert init['serverInfo']['name'] == 'motchi-core', init
    tools = responses[2]['result']['tools']
    names = {tool['name'] for tool in tools}
    assert expected_tools <= names, f'Missing MCP tools: {expected_tools - names}'
    call_res = responses[3]['result']
    assert not call_res.get('isError'), call_res
    return len(names)


with tempfile.TemporaryDirectory(prefix='Motchi smoke ü ') as d:
    root = Path(d)
    state = str(root / 'state')
    env = {
        **os.environ,
        'MOTCHI_AGENTS_DIR': state,
        'MOTCHI_WORKBENCH_TEST_ROOT': state,
    }

    def call(method, args):
        p = subprocess.run(
            [str(binary)],
            input=json.dumps({'method': method, 'params': args}) + '\n',
            text=True,
            capture_output=True,
            env=env,
            timeout=30,
        )
        assert p.returncode == 0, p.stderr
        data = json.loads(p.stdout)
        assert 'error' not in data, data
        return data['result']

    proj = call('register', {'path': str(root)})
    draft = call('draft', {
        'id': 'smoke-1',
        'text': 'Keep this editable',
        'target': {'kind': 'native', 'id': 'fixture', 'label': 'Fixture only'},
    })
    edited = call('edit', {'id': draft['id'], 'revision': draft['revision'], 'text': 'Revised instruction'})
    snap = call('snapshot', {})
    assert snap['engine'] == 'motchi-core-rust', snap
    assert snap['queue'][0]['text'] == 'Revised instruction', snap['queue']
    call('cancel', {'id': edited['id'], 'revision': edited['revision']})
    assert call('snapshot', {})['queue'][0]['status'] == 'cancelled'
    call('unregister', {'id': proj['id']})
    count = mcp_check(root)
    Path('test-results').mkdir(exist_ok=True)
    Path('test-results/frozen-workbench.json').write_text(json.dumps({
        'platform': sys.platform,
        'engine': 'motchi-core-rust',
        'mcpTools': count,
        'unicodePaths': True,
        'draftEditCancelRestart': True,
    }))
    print('Frozen workbench/MCP passed:', sys.platform, count, 'tools')
