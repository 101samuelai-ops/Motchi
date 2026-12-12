"""Durable chat behavior: no lost originals, repeated actions or late deltas."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))

class ChatRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec('chat_runtime'),'Durable conversation runtime is missing')
        from chat_runtime import ChatStore
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'chat.sqlite3';self.store=ChatStore(self.path)

    def turn(self,n,text=None):
        row=self.store.begin('general',str(n),text or ('Question '+str(n)))
        self.store.finish(row['id'],{'text':'Answer '+str(n)},replay={'question':row['question'],'context':{'scope':'general'}})
        return row

    def test_compaction_merges_previous_memo_keeps_four_rounds_and_archives_originals(self):
        for n in range(6):self.turn(n,'Keep requirement '+str(n)+' '+('中英文 ' * 350))
        calls=[]
        def summarize(old,rows):
            calls.append((old,rows));return 'Requirements: keep 0 and 1. Done: answers. Remaining: implementation.'
        self.store.compact('general',summarize)
        view=self.store.view('general')
        self.assertEqual([r['question'].split()[2] for r in view['turns']],['2','3','4','5'])
        self.assertIn('keep 0 and 1',view['memo'])
        self.assertEqual(len(self.store.archive('general')),6)
        self.assertIn('Keep requirement 0',calls[0][1][0]['question'])
        self.turn(6,'Next '+('数据 '*1000));self.store.compact('general',summarize)
        self.assertIn('keep 0 and 1',calls[-1][0])
        self.assertEqual(len(self.store.archive('general')),7)

    def test_failed_summary_keeps_prior_memo_and_all_originals(self):
        for n in range(6):self.turn(n,'要求 '*1000)
        def fail(*_):raise TimeoutError()
        self.store.compact('general',fail)
        self.assertEqual(self.store.view('general')['memo'],'')
        self.assertEqual(len(self.store.archive('general')),6)
        self.assertTrue(self.store.context('general')['compressionIssue'])

    def test_automatic_compaction_runs_during_the_answer_that_requested_it(self):
        for n in range(6):
            self.turn(n, 'Previous requirement ' + ('中英文 ' * 350))
        active = self.store.begin('general', 'active', 'Explain the remaining work')
        manual = self.store.compact('general', self.fail, force=True)
        self.assertEqual(manual['status'], 'nothing_eligible')
        automatic = self.store.compact('general', lambda old, rows: 'Previous requirements')
        self.assertEqual(automatic['status'], 'compacted')
        self.assertEqual(self.store.view('general')['turns'][-1]['id'], active['id'])

    def test_stop_preserves_partial_and_rejects_late_output_or_other_thread(self):
        from chat_runtime import GenerationStopped
        row=self.store.begin('general','first','Explain')
        self.store.delta(row['id'],'Partial answer')
        with self.assertRaises(ValueError):self.store.stop('other',row['id'])
        self.store.stop('general',row['id'])
        with self.assertRaises(GenerationStopped):self.store.delta(row['id'],' late')
        self.store.finish(row['id'],{'text':'late whole answer'})
        actual=self.store.view('general')['turns'][-1]
        self.assertEqual(actual['answer'],'Partial answer');self.assertEqual(actual['status'],'stopped')

    def test_regenerate_is_exact_latest_read_only_answer_and_original_stays_archived(self):
        first=self.turn(1)
        second=self.store.begin('general','2','Send this task')
        self.store.finish(second['id'],{'text':'Queued','deliveryStatus':'queued'})
        with self.assertRaises(ValueError):self.store.begin('general','3','Question 1',regenerate=first['id'])
        with self.assertRaises(ValueError):self.store.begin('general','3','Send this task',regenerate=second['id'])
        last=self.turn(4)
        new=self.store.begin('general','5','Question 4',regenerate=last['id'])
        self.assertEqual(new['replay']['question'],'Question 4')
        self.store.finish(new['id'],{'text':'New answer'},replay=new['replay'])
        self.assertEqual(self.store.view('general')['turns'][-1]['answer'],'New answer')
        self.assertEqual(len(self.store.archive('general')),4)

    def test_restart_recovers_stale_generation_without_replaying(self):
        from chat_runtime import ChatStore
        row=self.store.begin('general','1','Explain')
        self.store.delta(row['id'],'Saved partial')
        with self.store.connect() as c:c.execute('UPDATE chat_turns SET heartbeat=0')
        fresh=ChatStore(self.path)
        saved=fresh.view('general')['turns'][-1]
        self.assertEqual(saved['status'],'interrupted');self.assertEqual(saved['answer'],'Saved partial')
        self.assertEqual(fresh.begin('general','1','Explain')['id'],row['id'])

class StreamingTextTests(unittest.TestCase):
    def test_provider_streams_only_body_and_cancellation_interrupts_exact_answer(self):
        from discussion_session import DiscussionSessions
        from test_discussion import FakeConnection
        class StreamConnection(FakeConnection):
            def call(self,method,params,**kw):
                if method=='turn/start':
                    self.calls.append((method,params))
                    for text in ['{"text":"First', ' second","hidden":"secret"}']:
                        self.event({'method':'item/agentMessage/delta','params':{'threadId':params['threadId'],'turnId':'stream-turn','itemId':'message','delta':text}})
                    return {'turn':{'id':'stream-turn'}}
                return super().call(method,params,**kw)
        session=DiscussionSessions(['unused'],'/fixture',StreamConnection);self.addCleanup(session.close)
        received=[];connection=[]
        def delta(text):
            received.append(text);connection.append(session.connection)
            from chat_runtime import GenerationStopped
            raise GenerationStopped('User stopped')
        from chat_runtime import GenerationStopped
        with self.assertRaises(GenerationStopped):session.answer('a','Explain',{'projects':[]},{},on_delta=delta)
        self.assertEqual(received,['First'])
        interrupt=[p for m,p in connection[0].calls if m=='turn/interrupt']
        self.assertEqual(interrupt,[{'threadId':'thread-1','turnId':'stream-turn'}])

    def test_only_top_level_body_is_streamed_across_json_escape_boundaries(self):
        self.assertIsNotNone(importlib.util.find_spec('chat_runtime'))
        from chat_runtime import TextDelta
        parser=TextDelta();body='你好\nquoted "text" 😀'
        wire=json.dumps({'details':['hidden'], 'text':body,'intent':'answer'},ensure_ascii=True)
        output=''.join(parser.feed(ch) for ch in wire)
        self.assertEqual(output,body)
        self.assertNotIn('hidden',output)

class ChatControllerTests(unittest.TestCase):
    def test_regeneration_calls_only_read_only_answer_path(self):
        self.assertIsNotNone(importlib.util.find_spec('chat_controller'))
        from chat_controller import ChatController
        class Bridge:
            def ask(self,selection,question,discussion_context=None,**kwargs):
                return json.dumps({'text':'Regenerated explanation','intent':'answer','scope':'general','projectId':None,'details':'','nextStep':'','caveat':'','evidence':[],'priorities':[]})
        with tempfile.TemporaryDirectory() as d:
            bridge=Bridge();chat=ChatController(bridge,Path(d)/'chat.db');events=[]
            def initial(req):
                chat.capture({'scope':'general','projects':[],'historyKey':'general'},None,'Explain')
                chat.delta('First explanation')
                return {'text':'First explanation'}
            first=chat.run({'text':'Explain','operationId':'1','conversationScope':'open','_emit':events.append},initial)
            def forbidden(_):self.fail('Regeneration repeated routing/action controller')
            final=chat.run({'text':'Explain','operationId':'2','conversationScope':'open','regenerate':first['generationId'],'_emit':events.append},forbidden)
            self.assertEqual(final['text'],'Regenerated explanation')
            self.assertEqual(len(final['chat']['turns']),1)
            self.assertTrue(any(e['event']=='delta' for e in events))

    def test_cancel_is_durable_and_never_completes_late_result(self):
        self.assertIsNotNone(importlib.util.find_spec('chat_controller'))
        from chat_controller import ChatController
        with tempfile.TemporaryDirectory() as d:
            chat=ChatController(object(),Path(d)/'chat.db')
            def action(req):
                chat.delta('Already received')
                chat.stop({'thread':'general','generationId':chat.local.turn['id']})
                req['_permitted']()
                return {'text':'Must not arrive'}
            result=chat.run({'text':'Explain','operationId':'1','conversationScope':'open'},action)
            self.assertTrue(result['stopped']);self.assertEqual(result['text'],'Already received')

if __name__=='__main__':unittest.main()

class ChatAdditionalTests(unittest.TestCase):
    def test_tokenizer_accepts_windows_checkout_line_endings(self):
        import chat_tokens
        vocabulary = Path(chat_tokens.__file__).with_name('o200k_base.tiktoken').read_bytes()
        vocabulary = vocabulary.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
        chat_tokens.encoding.cache_clear()
        self.addCleanup(chat_tokens.encoding.cache_clear)
        with patch.object(Path, 'read_bytes', return_value=vocabulary):
            self.assertEqual(chat_tokens.count('hello world'), 2)

    def test_token_threshold_uses_bpe_instead_of_bytes(self):
        from chat_runtime import token_count
        self.assertLess(token_count('hello world '*400),1000)
        self.assertGreater(token_count('hello world '*1100),2000)
    def test_stopping_a_sent_action_preserves_its_receipt(self):
        from chat_controller import ChatController
        with tempfile.TemporaryDirectory() as d:
            chat=ChatController(object(),Path(d)/'chat.db')
            def route(req):
                chat.stop({'thread':'general','generationId':chat.local.turn['id']})
                return {'text':'Task queued; original task continues.','deliveryStatus':'queued','agentMessageId':'real-receipt'}
            result=chat.run({'text':'Do task','conversationScope':'open'},route)
            self.assertEqual(result.get('agentMessageId'),'real-receipt')
            self.assertFalse(result['chat']['turns'][-1]['regenerable'])
