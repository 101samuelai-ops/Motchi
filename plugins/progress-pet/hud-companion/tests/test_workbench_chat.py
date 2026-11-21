import json
from pathlib import Path
import sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from agent_store import AgentStore
from workbench import Workbench

class WorkbenchChatTests(unittest.TestCase):
    def test_stream_is_persisted_and_cancel_retains_partial_for_regeneration(self):
        with tempfile.TemporaryDirectory() as d:
            work=Workbench(AgentStore(Path(d)));seen=[];events=[]
            class Session:
                def __init__(self,*args,**kw):pass
                def close(self):pass
                def answer(self,*args,**kw):
                    selftest.assertIn('on_delta',kw,'Workbench still waits for whole answer')
                    kw['on_delta']('Partial text')
                    seen.extend(Workbench(work.store).snapshot()['enquiries'])
                    started=events[0]
                    with selftest.assertRaises(ValueError):
                        work.call('cancel_enquiry',{'id':started['generationId'],'thread':'another'})
                    work.call('cancel_enquiry',{'id':started['generationId'],'thread':'general'})
                    kw['permitted']()
            selftest=self
            with patch('shutil.which',return_value='/fixture/codex'),patch('discussion_session.DiscussionSessions',Session):
                result=work.enquire({'id':'q1','thread':'general','text':'Explain'},events.append)
            self.assertTrue(any(row['answer']=='Partial text' for row in seen))
            self.assertEqual(result['status'],'cancelled');self.assertEqual(result['answer'],'Partial text')
            self.assertTrue(result['regenerable'])
            self.assertEqual([event['event'] for event in events],['start','status','delta','cancelled'])
            self.assertEqual([event['sequence'] for event in events],[1,2,3,4])
            self.assertTrue(all(event['requestId']=='q1' and event['thread']=='general' and
                                event['generationId']==result['id'] for event in events))
            self.assertEqual(events[1]['phase'],'checking_context')
            self.assertEqual(events[2]['text'],'Partial text')
            self.assertEqual(events[-1]['row'],result)
            self.assertNotIn('replay',events[-1]['row'])
