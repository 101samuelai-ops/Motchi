import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'service'))
from store import Store


class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_official_client_roundtrip(self):
        from mcp import ClientSession,StdioServerParameters
        from mcp.client.stdio import stdio_client
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);project=root/'project';project.mkdir()
            Store(root/'state').allow_root(project)
            binary=os.environ.get('MOTCHI_MCP_BIN')
            params=StdioServerParameters(command=binary or sys.executable,args=([] if binary else [str(Path(__file__).resolve().parents[1]/'service/mcp_server.py')])+['--state',str(root/'state')])
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as session:
                    await session.initialize();tools=await session.list_tools()
                    self.assertIn('ask_user',[t.name for t in tools.tools]);self.assertIn('get_context',[t.name for t in tools.tools])
                    result=await session.call_tool('register_project',{'project_path':str(project)})
                    p=json.loads(result.content[0].text)
                    result=await session.call_tool('get_progress',{'project_id':p['id']})
                    self.assertIsNone(json.loads(result.content[0].text)['overall']['percent'])
                    denied=await session.call_tool('register_project',{'project_path':str(root)})
                    self.assertTrue(denied.isError)
                    q=await session.call_tool('ask_user',{'project_id':p['id'],'question':'Use green?'})
                    qid=json.loads(q.content[0].text)['question_id']
                    Store(root/'state').reply(qid,'Yes')
                    answer=await session.call_tool('wait_for_reply',{'question_id':qid})
                    self.assertEqual('Yes',json.loads(answer.content[0].text)['answer'])


if __name__=='__main__':unittest.main()
