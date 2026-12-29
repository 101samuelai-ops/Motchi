import json
from pathlib import Path
import sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from agent_store import AgentStore
from chat_runtime import ChatStore, GENERAL_CHAT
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
            core_events=[event['event'] for event in events if event['event']!='run_event']
            self.assertEqual(core_events,['start','status','delta','cancelled'])
            self.assertEqual([event['sequence'] for event in events],list(range(1,len(events)+1)))
            run_kinds=[event['runEvent']['kind'] for event in events if event['event']=='run_event']
            self.assertIn('run_start',run_kinds)
            self.assertIn('answer_delta',run_kinds)
            self.assertTrue(all(event['requestId']=='q1' and event['thread']==GENERAL_CHAT and
                                event['generationId']==result['id'] for event in events))
            self.assertEqual(events[1]['phase'],'checking_context')
            delta_event=next(event for event in events if event['event']=='delta')
            self.assertEqual(delta_event['text'],'Partial text')
            self.assertEqual(events[-1]['row'],result)
            self.assertNotIn('replay',events[-1]['row'])

    def test_shared_general_and_clear_does_not_restore_legacy_rows(self):
        with tempfile.TemporaryDirectory() as d:
            work=Workbench(AgentStore(d))
            path=Path(d)/'conversations.sqlite3'
            old=ChatStore(path)
            for thread in ('general',GENERAL_CHAT,'another'):
                turn=old.begin(thread,'same-request',thread+' question')
                old.finish(turn['id'],{'text':'Answer'})
            with work.store.connect() as c:
                c.execute('INSERT INTO workbench_enquiries VALUES(?,?,?,?,?,?)',
                          ('old',GENERAL_CHAT,'Legacy question','Legacy answer','answered',1))
            bubble=ChatStore(path,shared_general=True)
            self.assertEqual([r['question'] for r in bubble.archive('general')],
                             ['general question',GENERAL_CHAT+' question'])
            self.assertEqual(len(work.snapshot()['chatViews'][GENERAL_CHAT]['turns']),2)
            active=bubble.begin(GENERAL_CHAT,'active','Before clear')
            with self.assertRaisesRegex(ValueError,'current answer'):
                work.call('chat_clear',{'thread':GENERAL_CHAT})
            bubble.finish(active['id'],{'text':'Done'})
            cleared=work.call('chat_clear',{'thread':GENERAL_CHAT})
            self.assertEqual(cleared['historyVersion'],1)
            bubble.import_legacy(GENERAL_CHAT,work.store.db)
            reopened=ChatStore(path,shared_general=True)
            self.assertEqual(reopened.archive('general'),[])
            self.assertEqual(reopened.view('general')['memo'],'')
            self.assertEqual(len(reopened.archive('another')),1)
            with work.store.connect() as c:
                self.assertIsNone(c.execute("SELECT 1 FROM workbench_enquiries WHERE id='old'").fetchone())
