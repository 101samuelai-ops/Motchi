"""Run on the recipient OS against the frozen sidecar, with no account/network."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
import motchi_prompt

binary=Path(sys.argv[1]).resolve()
async def mcp_check(root):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params=StdioServerParameters(command=str(binary),args=['--mcp','--agent','windows-smoke','--project',str(root),'--state',str(root/'mcp-state')])
    async with stdio_client(params) as (read,write):
        async with ClientSession(read,write) as session:
            initialized=await session.initialize()
            assert initialized.instructions==motchi_prompt.instructions('agent')
            tools=await session.list_tools()
            names={tool.name for tool in tools.tools}
            assert {'open_mailbox','send_paper_plane','delegate_task','wait_for_reply','get_progress','get_motchi_instructions'}<=names
            policy=await session.call_tool('get_motchi_instructions',{})
            assert not policy.isError,policy
            assert json.loads(policy.content[0].text)==motchi_prompt.snapshot('agent')
            result=await session.call_tool('register_project',{'project_path':str(root)})
            assert not result.isError,result
            return len(names)
with tempfile.TemporaryDirectory(prefix='Motchi smoke ü ') as d:
    root=Path(d)
    def call(method,args):
        p=subprocess.run([str(binary),'--test'],input=json.dumps({'method':method,'params':args})+'\n',text=True,capture_output=True,env={**os.environ,'MOTCHI_WORKBENCH_TEST_ROOT':str(root/'state')},timeout=30)
        assert p.returncode==0,p.stderr
        data=json.loads(p.stdout);assert 'error' not in data,data
        return data['result']
    call('register',{'path':str(root)})
    draft=call('draft',{'id':'smoke-1','text':'Keep this editable','target':{'kind':'native','id':'fixture','label':'Fixture only'}})
    edited=call('edit',{'id':draft['id'],'revision':draft['revision'],'text':'Revised instruction'})
    assert call('snapshot',{})['queue'][0]['text']=='Revised instruction'
    call('cancel',{'id':edited['id'],'revision':edited['revision']})
    assert call('snapshot',{})['queue'][0]['status']=='cancelled'
    slash = call('enquire', {
        'id': 'slash-import-smoke',
        'thread': 'slash-import-thread',
        'text': '/btw verify frozen slash module',
    })
    assert slash.get('localCommand') == '/btw', slash
    assert slash.get('slashResult', {}).get('command') == 'btw', slash
    count=asyncio.run(mcp_check(root))
    Path('test-results').mkdir(exist_ok=True)
    Path('test-results/frozen-workbench.json').write_text(json.dumps({'platform':sys.platform,'mcpTools':count,'unicodePaths':True,'draftEditCancelRestart':True}))
    print('Frozen workbench/MCP passed:',sys.platform,count,'tools')
