"""Exercise original-question routing with a fake owner, never a live chat."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from hud_conversation import Conversation, stamp
from companion_settings import Settings
from discussion_session import prompt_context

class ConversationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.now=100.;self.calls=[];self.error=None
        self.card={'id':'original','kind':'question','answersQuestion':True,'source':'codex','sessionId':'chat',
            'cwd':str(self.root),'createdAt':'1970-01-01T00:01:41Z','questions':[
                {'answerKey':'first','question':'Which theme?','options':[{'label':'Ocean'}]},
                {'answerKey':'second','question':'Any constraints?','options':[]}]}
        self.data={'questions':[self.card],'sessions':[{'id':'chat','source':'codex','cwd':str(self.root),'title':'Project'}],
                   'replies':[],'completions':[],'deliveries':[]}
        self.adapter=Conversation(self.root,self.transport,lambda:self.now)
        self.adapter.refresh()
    def transport(self,body):
        if body['action']=='snapshot':return copy.deepcopy(self.data)
        self.calls.append(body)
        if self.error:raise self.error
        return {'accepted':True}
    def items(self):
        items={};self.adapter.merge(items);return items
    def question(self,n=0):return self.items()['chat']['questions'][n]['id']
    def test_notices_survive_restart_and_require_ui_acknowledgement(self):
        self.data['notices']=[{'id':'quota1','source':'claude','kind':'quota-exhaustion','at':'1970-01-01T00:01:41Z','message':'Allowance is low'}]
        self.adapter.refresh();self.adapter.refresh();self.assertEqual(len(self.adapter.notices),1)
        self.adapter.ready([],[],['invented']);self.assertEqual(json.loads((self.root/'motchi-conversation-owner.json').read_text())['notices'],[])
        self.adapter.ready([],[],['quota1']);self.assertEqual(json.loads((self.root/'motchi-conversation-owner.json').read_text())['notices'],['quota1'])
        restored=Conversation(self.root,self.transport,lambda:self.now);self.assertEqual(restored.notices[0]['message'],'Allowance is low')
        self.assertFalse(self.calls)

    def test_history_only_notices_keep_their_quiet_policy_across_restart(self):
        self.data['notices']=[
            {'id':'reset','source':'claude','kind':'quota-reset','at':'1970-01-01T00:01:41Z','islandAlert':True},
            {'id':'exhausted','source':'claude','kind':'quota-exhaustion','at':'1970-01-01T00:01:41Z','islandAlert':False}]
        self.adapter.refresh()
        notices={n['id']:n for n in self.adapter.notices}
        self.assertIs(notices['exhausted'].get('islandAlert'),False)
        self.assertIs(notices['reset'].get('islandAlert'),True)
        restored=Conversation(self.root,self.transport,lambda:self.now)
        self.assertIs({n['id']:n for n in restored.notices}['exhausted'].get('islandAlert'),False)
        self.adapter.ready([],[],['reset','exhausted'])
        self.assertEqual(set(json.loads((self.root/'motchi-conversation-owner.json').read_text())['notices']),{'exhausted','reset'})
        self.assertFalse(self.calls)

    def test_all_subquestions_keep_owner_and_full_wording(self):
        first,second=self.question(),self.question(1)
        text=self.adapter.reply('chat',first,'Ocean')
        self.assertIn('remaining',text);self.assertFalse(self.calls)
        self.assertEqual(len(self.items()['chat']['questions']),1)
        text=self.adapter.reply('chat',second,'Keep dark text, with Chinese examples.')
        self.assertIn('Waiting',text);self.assertEqual(len(self.calls),1)
        self.assertEqual(self.calls[0]['expected'],self.card)
        self.assertEqual(self.calls[0]['answers'],{'first':{'selected':['Ocean']},'second':{'custom':'Keep dark text, with Chinese examples.'}})
        self.data['questions']=[]
        self.data['deliveries']=[{'id':'original','source':'codex','sessionId':'chat','state':'confirmed'}]
        self.adapter.refresh();self.assertEqual(self.items()['chat']['agentReceipts'][0]['status'],'sent')
    def test_wrong_chat_changed_or_cancelled_card_never_sends(self):
        first=self.question()
        with self.assertRaises(ValueError):self.adapter.reply('different',first,'Ocean')
        self.data['questions'][0]['questions'][0]['question']='Changed?'
        with self.assertRaises(ValueError):self.adapter.reply('chat',first,'Ocean')
        self.data['questions']=[]
        with self.assertRaises(ValueError):self.adapter.reply('chat',first,'Ocean')
        self.assertFalse(self.calls)
    def test_uncertain_and_queued_survive_restart_without_replay(self):
        first,second=self.question(),self.question(1)
        self.adapter.reply('chat',first,'Ocean');self.error=OSError('timeout')
        with self.assertRaises(OSError):self.adapter.reply('chat',second,'Keep text dark')
        restored=Conversation(self.root,self.transport,lambda:self.now)
        with self.assertRaises(ValueError):restored.reply('chat',second,'Keep text dark')
        self.assertEqual(len(self.calls),1)
        saved=json.loads((self.root/'motchi-question-receipts.json').read_text());saved['receipts'][stamp(self.card)]='sending'
        (self.root/'motchi-question-receipts.json').write_text(json.dumps(saved))
        restored=Conversation(self.root,self.transport,lambda:self.now)
        self.assertEqual(restored.receipts[stamp(self.card)],'uncertain')
    def test_receipt_binds_source_and_chat_as_well_as_id(self):
        key=stamp(self.card);self.adapter.receipts[key]='queued';self.adapter.receipt_targets[key]=self.card
        self.data['deliveries']=[{'id':'original','source':'claude','sessionId':'chat','state':'confirmed'}]
        self.adapter.refresh();self.assertEqual(self.adapter.receipts[key],'queued')
    def test_uncertain_wording_survives_missing_card_and_restart_until_confirmed(self):
        first,second=self.question(),self.question(1)
        self.adapter.reply('chat',first,'Ocean');self.error=OSError('timeout')
        with self.assertRaises(OSError):self.adapter.reply('chat',second,'Which universities? 哪个学校？')
        self.data['questions']=[];self.adapter.refresh()
        restored=Conversation(self.root,self.transport,lambda:self.now);restored.refresh()
        items={};restored.merge(items);receipt=items['chat']['agentReceipts'][0]
        self.assertEqual(receipt['status'],'uncertain')
        self.assertEqual(receipt['kind'],'question')
        self.assertEqual(receipt['drafts'][1]['question'],'Any constraints?')
        self.assertNotIn('Check the original',receipt['text'])
        self.assertIn('Motchi',receipt['text'])
        self.assertEqual([d['text'] for d in receipt['drafts']],['Ocean','Which universities? 哪个学校？'])
        self.assertEqual(len(self.calls),1)
        self.data['deliveries']=[{'id':'original','source':'codex','sessionId':'chat','state':'confirmed'}]
        restored.refresh();self.assertNotIn(stamp(self.card),restored.answers)
        self.assertFalse(json.loads((self.root/'motchi-question-receipts.json').read_text())['answers'])
    def test_failed_reason_and_saved_wording_are_available_after_card_disappears(self):
        first,second=self.question(),self.question(1)
        self.adapter.reply('chat',first,'Ocean');self.error=ValueError('The exact question expired.')
        with self.assertRaises(ValueError):self.adapter.reply('chat',second,'Both universities')
        self.data['questions']=[];self.adapter.refresh()
        receipt=self.items()['chat']['agentReceipts'][0]
        self.assertEqual(receipt['status'],'failed');self.assertIn('expired',receipt['text'])
        self.assertEqual(receipt['drafts'][1]['text'],'Both universities')
    def test_codex_delivery_failure_reason_is_preserved_and_does_not_resend(self):
        self.adapter.reply('chat',self.question(),'Ocean');self.adapter.reply('chat',self.question(),'Full answer?')
        self.data['questions']=[];self.data['deliveries']=[{'id':'original','source':'codex','sessionId':'chat','state':'failed','reason':'Desktop owner disconnected.'}]
        self.adapter.refresh();self.adapter.refresh()
        receipt=self.items()['chat']['agentReceipts'][0]
        self.assertEqual(receipt['status'],'delivery-failed');self.assertIn('owner disconnected',receipt['text'])
        self.assertEqual(receipt['drafts'][1]['text'],'Full answer?');self.assertEqual(len(self.calls),1)
    def test_bridge_dispatches_literal_question_reply_to_the_hud_owner(self):
        from dog_bridge import DogBridge
        bridge=DogBridge.__new__(DogBridge);bridge.hud_conversation=self.adapter;bridge.inbox=None
        bridge.resolve=lambda selection:self.items()[selection]
        bridge.reply_question('chat',self.question(),'Ocean')
        bridge.reply_question('chat',self.question(),'Could you compare both?')
        self.assertEqual(self.calls[0]['expected'],self.card)
        self.assertEqual(self.calls[0]['answers']['second'],{'custom':'Could you compare both?'})
    def test_only_loaded_supported_questions_hide_in_hud(self):
        self.items();self.adapter.ready([],[])
        owner=json.loads((self.root/'motchi-conversation-owner.json').read_text());self.assertEqual(owner['requests'],[])
        self.adapter.ready(['original','invented'],[])
        owner=json.loads((self.root/'motchi-conversation-owner.json').read_text());self.assertEqual(owner['requests'],['original'])
        self.card['answersQuestion']=False;self.adapter.refresh();self.items();self.adapter.ready(['original'],[])
        self.assertEqual(json.loads((self.root/'motchi-conversation-owner.json').read_text())['requests'],[])
        self.now=104;self.assertFalse(self.items())
    def test_permission_and_malformed_requests_are_not_imported(self):
        self.data['questions']=[dict(self.card,kind='permission'),dict(self.card,questions=[]),dict(self.card,questions=[None])]
        self.adapter.refresh();items=self.items()
        self.assertTrue(items['chat']['hudMessageTarget'])
        self.assertFalse(items['chat']['questions']);self.assertFalse(items['chat']['approvals'])
    def test_only_identical_observer_is_replaced(self):
        permission={'id':'permission','kind':'permission'}
        items={'chat':{'id':'chat','cwd':str(self.root),'questions':[
            {'id':'old','question':'Which theme?','source':'local','canReply':False},
            {'id':'keep','question':'Unrelated?','source':'mochi','canReply':True}], 'approvals':[permission]}}
        self.adapter.merge(items)
        self.assertNotIn('old',[q['id'] for q in items['chat']['questions']])
        self.assertIn('keep',[q['id'] for q in items['chat']['questions']]);self.assertEqual(items['chat']['approvals'],[permission])
    def test_historical_replies_do_not_pop_up_and_new_replies_are_attributed(self):
        self.data['questions']=[];self.data['replies']=[{'key':'r','session':'chat','source':'codex','text':'Done','at':99}]
        self.adapter.refresh();item=self.items()['chat'];self.assertEqual(item['agentReply']['agentName'],'Codex');self.assertNotIn('managedReplyKey',item)
        self.data['replies'][0]['at']=101;self.adapter.refresh();self.assertEqual(self.items()['chat']['managedReplyKey'],'hud-reply:r')
    def test_older_completion_never_overwrites_latest_literal_hermes_result(self):
        self.data['questions']=[]
        self.data['sessions']=[{'id':'hermes:chat','source':'hermes','cwd':str(self.root),'vendorName':'Hermes'}]
        exact={'key':'hermes:hermes:chat:new','session':'hermes:chat','source':'hermes','turn':'new','text':'EXACT LATEST RESULT','at':104.2}
        self.data['replies']=[exact]
        events=[{'source':'hermes','sessionId':'hermes:chat','turnId':'old','at':'1970-01-01T00:01:41Z'},
                {'source':'hermes','sessionId':'hermes:chat','turnId':'new','at':'1970-01-01T00:01:45Z'}]
        for ordered in [events,list(reversed(events)),events]:
            self.data['completions']=ordered;self.adapter.refresh()
            item=self.items()['hud:hermes:hermes:chat']
            self.assertEqual(item['agentReply']['text'],'EXACT LATEST RESULT')
            self.assertEqual(item['agentReply']['at'],104.2)
            self.assertEqual(item['managedReplyKey'],'hud-reply:hermes:hermes:chat:new')
            self.assertEqual(self.adapter.completed,[exact['key']])
        self.assertFalse(self.calls)
    def test_same_turn_literal_wins_over_later_generic_completion_with_different_key(self):
        self.data['questions']=[]
        self.data['replies']=[{'key':'literal-original','session':'chat','source':'codex','turn':'turn','text':'Actual answer','at':101}]
        self.data['completions']=[{'source':'codex','sessionId':'chat','turnId':'turn','at':'1970-01-01T00:01:42Z'}]
        self.adapter.refresh();item=self.items()['chat']
        self.assertEqual(item['agentReply']['text'],'Actual answer')
        self.assertEqual(item['managedReplyKey'],'hud-reply:literal-original')
        self.assertEqual(item['agentReply']['at'],101)
    def test_newer_turn_fallback_wins_over_previous_turn_literal(self):
        self.data['questions']=[]
        self.data['replies']=[{'key':'old-literal','session':'chat','source':'codex','turn':'old','text':'Previous answer','at':101}]
        self.data['completions']=[{'source':'codex','sessionId':'chat','turnId':'new','at':'1970-01-01T00:01:45Z'}]
        self.adapter.refresh();item=self.items()['chat']
        self.assertEqual(item['agentReply']['turn'],'new')
        self.assertEqual(item['agentReply']['at'],105)
        self.assertNotEqual(item['agentReply']['text'],'Previous answer')
    def test_latest_result_is_scoped_to_source_and_session(self):
        self.data['questions']=[]
        self.data['sessions'].append({'id':'chat','source':'hermes','cwd':str(self.root),'vendorName':'Hermes'})
        self.data['replies']=[{'key':'codex','session':'chat','source':'codex','text':'Codex answer','at':104},
                              {'key':'hermes','session':'chat','source':'hermes','text':'Hermes answer','at':102}]
        self.adapter.refresh();items=self.items()
        self.assertEqual(items['chat']['agentReply']['text'],'Codex answer')
        self.assertEqual(items['hud:hermes:chat']['agentReply']['text'],'Hermes answer')
    def test_disconnected_owner_cannot_hide_native_hud(self):
        self.items();self.now=104;self.adapter.ready(['original'],[])
        self.assertFalse((self.root/'motchi-conversation-owner.json').exists())

class RoleTests(unittest.TestCase):
    def test_roles_persist_and_reach_discussion_without_dispatch(self):
        with tempfile.TemporaryDirectory() as d:
            role={'name':'Developer','responsibilities':'Implement and test requested changes.','enabled':True,'tasks':['coding','testing']}
            patch={'agentRoles':{'codex':role}};settings=Settings(d);settings.update(patch)
            role['name']='mutated'
            self.assertEqual(Settings(d).read()['agentRoles']['codex']['name'],'Developer')
            copy=settings.read();copy['agentRoles'].clear();self.assertTrue(settings.read()['agentRoles'])
            self.assertEqual(prompt_context({'agentRoles':settings.read()['agentRoles']})['agentRoles']['codex']['tasks'],['coding','testing'])
    def test_malformed_roles_reject_without_losing_other_preferences(self):
        with tempfile.TemporaryDirectory() as d:
            settings=Settings(d);settings.update({'voiceSpeed':1.25})
            for tasks in ([{}],['coding','coding'],['unknown']):
                with self.assertRaises(ValueError):settings.update({'agentRoles':{'codex':{'name':'Dev','responsibilities':'','tasks':tasks,'enabled':True}}})
            self.assertEqual(Settings(d).read()['voiceSpeed'],1.25)

if __name__=='__main__':unittest.main()
