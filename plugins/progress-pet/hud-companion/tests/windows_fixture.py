"""Synthetic installed-Windows MCP peer. No inference, accounts or permissions."""
import asyncio
import json
from pathlib import Path
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    binary, project, action=sys.argv[1:]
    root=Path(project);root.mkdir(exist_ok=True)
    params=StdioServerParameters(command=binary,args=['--mcp','--agent','windows-fixture','--project',str(root)])
    async with stdio_client(params) as (read,write):
        async with ClientSession(read,write) as client:
            await client.initialize()
            async def call(name,args):
                result=await client.call_tool(name,args)
                assert not result.isError,result
                return json.loads(result.content[0].text)
            state_file=root/'fixture.json'
            if action=='seed':
                registered=await call('register_project',{'project_path':str(root),'project_name':'Windows test project'})
                route={'project_id':registered['id'],'conversation_id':'test-chat','run_id':'test-run'}
                mailbox=await call('open_mailbox',route)
                question=await call('ask_user',{**route,'operation_id':'windows-question','question':'Choose a verification option','options':['Keep working','Review first']})
                state={'route':route,'mailbox':mailbox['id'],'question':question['question_id']}
                state_file.write_text(json.dumps(state),encoding='utf-8')
                print(json.dumps(state))
            else:
                state=json.loads(state_file.read_text(encoding='utf-8'));route=state['route']
                if action=='answer':
                    answer=await call('wait_for_reply',{**route,'question_id':state['question']})
                    assert answer['answer']=='Keep working',answer
                    print(json.dumps({'originalQuestionAnswered':True}))
                elif action=='return':
                    incoming=await call('read_paper_planes',route)
                    assert len(incoming)==1 and incoming[0]['text']=='Add keyboard navigation',incoming
                    await call('acknowledge_paper_plane',{**route,'message_id':incoming[0]['id']})
                    reply=await call('send_paper_plane',{**route,'operation_id':'windows-reply','reply_to':incoming[0]['id'],'text':'Windows fixture received the instruction'})
                    print(json.dumps({'reply':reply['id']}))
                else: raise ValueError('Unknown fixture action')

asyncio.run(main())
