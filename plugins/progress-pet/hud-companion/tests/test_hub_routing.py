"""Role policy and observed lifecycle; isolated stores, no provider or live sends."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from agent_store import AgentStore
from workbench import Workbench
from agent_mcp import Connection


class HubRoutingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = AgentStore(Path(self.tmp.name)/'state')
        self.w = Workbench(self.store)
        self.project = self.w.call('register', {'path': self.tmp.name})['id']
        self.sessions = [dict(id='code', client='codex', project=self.tmp.name, reachable=True, title='Coding'),
                         dict(id='review', client='copilot', project=self.tmp.name, reachable=True, title='Review')]
    def tearDown(self): self.tmp.cleanup()
    def configure(self, **changes):
        return self.w.call('configure_routing', dict(coordinator='codex', model='', setupComplete=True,
            roles=dict(coding='codex', review='copilot'), notifyMonitoring=True, notifyTaskDone=True,
            sessions=self.sessions, **changes))
    def route(self, **changes):
        return self.w.call('route_task', dict(id='task', project=self.project, text='Review the patch',
            sessions=self.sessions, **changes))
    def test_role_assignment_wins_over_selected_codex_and_coordinator(self):
        self.configure()
        row=self.route()
        self.assertEqual((row['status'], row['agent'], row['draft']['target']['id']), ('ready', 'copilot', 'review'))
        self.assertEqual(row['draft']['status'], 'draft')
        self.assertEqual(row['draft']['task']['purpose'], 'review')
    def test_explicit_agent_overrides_role(self):
        self.configure()
        self.assertEqual(self.route(agent='codex')['draft']['target']['id'], 'code')
    def test_literal_recipient_overrides_role(self):
        self.configure()
        row=self.w.call('route_task', dict(id='literal',project=self.project,text='Codex, review the patch',sessions=self.sessions))
        self.assertEqual(row['agent'], 'codex')
    def test_unassigned_role_never_falls_back_to_coordinator(self):
        self.configure()
        result=self.w.call('route_task', dict(id='unassigned',project=self.project,text='Research the protocol',sessions=self.sessions))
        self.assertEqual(result['status'], 'needs_choice')
        self.assertEqual(self.w.snapshot()['queue'], [])
    def test_offline_role_does_not_fall_back(self):
        self.configure()
        result=self.w.call('route_task', dict(id='offline',project=self.project,text='Review the patch',sessions=self.sessions[:1]))
        self.assertEqual(result['status'], 'unavailable')
        self.assertEqual(self.w.snapshot()['queue'], [])
    def test_ambiguous_exact_chat_requires_choice(self):
        self.configure()
        result=self.w.call('route_task',dict(id='ambiguous',project=self.project,text='Review the patch',sessions=self.sessions+[dict(self.sessions[1],id='second')]))
        self.assertEqual(result['status'], 'needs_choice')
        self.assertEqual(len(result['choices']), 2)
    def test_exact_target_is_validated_against_project_and_role(self):
        self.configure()
        self.assertEqual(self.route(target={'kind':'native','id':'code'})['agent'], 'codex')
        result=self.w.call('route_task',dict(id='unknown',project=self.project,text='Review the patch',sessions=self.sessions,target={'kind':'native','id':'forged'}))
        self.assertEqual(result['status'],'unavailable')
    def test_configuration_rejects_unconnected_and_preserves_legacy(self):
        self.store.setting('workbench_roles', {'Reviewer':'copilot','Custom legacy':'offline'})
        self.configure()
        self.assertEqual(self.store.setting('workbench_roles'), {'Reviewer':'copilot','Custom legacy':'offline'})
        with self.assertRaises(ValueError):
            self.w.call('configure_routing',dict(coordinator='unknown',roles={},sessions=self.sessions))
    def test_disabled_legacy_assignment_is_not_available(self):
        self.configure()
        from hub_routing import Routing
        result=Routing(self.store).resolve(self.project, 'Review the patch', sessions=self.sessions,
            legacy={'copilot': {'enabled':False}}, role='review')
        self.assertEqual(result['status'], 'unavailable')
    def test_roles_seed_without_overwriting_legacy_or_confirming_setup(self):
        self.store.setting('workbench_roles',{'Reviewer':'copilot', 'Developer':'codex', 'Custom':'offline'})
        snap=self.w.call('snapshot',{'sessions':self.sessions})['routing']
        self.assertEqual(snap['roles']['review'],'copilot')
        self.assertEqual(snap['roles']['coding'],'codex')
        self.assertFalse(snap['setupComplete'])
        self.assertEqual(self.store.setting('workbench_roles')['Custom'],'offline')
    def test_native_and_mailbox_match_is_ambiguous_not_inference(self):
        self.configure()
        self.w.mail.open(dict(project_id=self.project,agent_id='copilot',conversation_id='r',run_id='1'))
        self.assertEqual(self.route()['status'],'needs_choice')
    def test_no_task_execution_or_enquiry_during_resolution(self):
        self.configure()
        with patch.object(self.w, 'enquire', side_effect=AssertionError('inference fallback')):
            self.route()
        with self.store.connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM paper_planes').fetchone()[0],0)
    def test_monitor_send_done_notices_are_persisted_once_and_reply_is_not_done(self):
        self.configure()
        draft=self.route()['draft']
        self.w.call('claim',{'id':draft['id'],'revision':draft['revision'],'sessions':self.sessions})
        self.w.call('receipt',{'id':draft['id'],'receipt':{'id':'delivery','state':'queued'}})
        queued=self.w.snapshot()['messages']
        self.assertTrue(any('sent to copilot for review' in m['message'] for m in queued))
        self.assertFalse(any('is finished' in m['message'] for m in queued))
        self.w.call('receipt',{'id':draft['id'],'receipt':{'id':'delivery','state':'replied','answer':'Looks good'}})
        self.assertFalse(any('is finished' in m['message'] for m in self.w.snapshot()['messages']))
        self.w.call('receipt',{'id':draft['id'],'receipt':{'id':'delivery','state':'started','turnId':'exact-turn'}})
        receipt={'id':'delivery','state':'done','turnId':'exact-turn','completionEvidence':{'kind':'turn/completed','status':'completed'}}
        self.w.call('receipt',{'id':draft['id'],'receipt':receipt})
        notices=self.w.snapshot()['messages']
        self.assertEqual(sum('is finished' in m['message'] for m in notices),1)
        restarted=Workbench(AgentStore(self.store.folder))
        self.assertEqual(restarted.snapshot()['messages'],notices)
        self.assertTrue(all(m.get('evidence') for m in notices if m.get('kind')=='hub-lifecycle'))
    def test_done_without_completion_evidence_does_not_announce_finished(self):
        self.configure();d=self.route()['draft'];self.w.call('claim',{'id':d['id'],'revision':1,'sessions':self.sessions})
        self.w.call('receipt',{'id':d['id'],'receipt':{'state':'done'}})
        self.assertFalse(any('is finished' in m['message'] for m in self.w.snapshot()['messages']))
    def test_notifications_disabled_do_not_reappear_on_enable(self):
        self.configure();self.w.call('configure_routing',dict(coordinator='codex',roles={'review':'copilot'},notifyMonitoring=False,notifyTaskDone=False,sessions=self.sessions))
        draft=self.route()['draft']
        self.w.call('claim',dict(id=draft['id'],revision=1,sessions=self.sessions))
        self.w.call('receipt',dict(id=draft['id'],receipt={'id':'quiet-task','state':'started','turnId':'quiet-turn'}))
        self.configure()
        self.assertTrue(self.w.snapshot()['messages'])
        self.assertTrue(all(not m['islandAlert'] for m in self.w.snapshot()['messages']))
    def test_mcp_delegation_uses_role_and_keeps_original_question_owner(self):
        self.configure()
        c=Connection(self.store,'coordinator',[self.tmp.name]);peer=Connection(self.store,'copilot',[self.tmp.name])
        context=dict(project_id=self.project,conversation_id='review-chat',run_id='review-run')
        target=peer.call('open_mailbox',context)['id']
        q=peer.call('ask_user',dict(context,operation_id='q',question='Scope?'))
        args=dict(project_id=self.project,conversation_id='hub-chat',run_id='hub-run',operation_id='delegate',text='Review the patch')
        plane=c.call('delegate_task',args)
        self.assertEqual(plane['recipient'],target)
        self.assertEqual(c.call('delegate_task',args)['id'],plane['id'])
        self.assertEqual(self.store.question_route(q['question_id'])['agent'],'copilot')
        self.assertEqual(c.call('get_context',{'project_id':self.project})['routing']['roles']['review'],'copilot')
    def test_dispatch_rechecks_role_and_offline_target_without_claiming(self):
        self.configure();d=self.route()['draft']
        self.w.call('configure_routing',dict(coordinator='codex',roles={'review':'codex'},sessions=self.sessions))
        with self.assertRaisesRegex(ValueError,'changed'):
            self.w.call('claim',dict(id=d['id'],revision=d['revision'],sessions=self.sessions))
        self.assertEqual(self.w.snapshot()['queue'][0]['status'],'draft')
    def test_explicit_task_target_survives_role_change_but_not_disconnect(self):
        self.configure();d=self.route(agent='codex')['draft']
        self.w.call('configure_routing',dict(coordinator='codex',roles={},sessions=self.sessions))
        self.assertEqual(self.w.call('claim',dict(id=d['id'],revision=d['revision'],sessions=self.sessions))['status'],'dispatching')
    def test_topic_agent_name_does_not_override_research_role(self):
        self.configure()
        self.w.call('configure_routing',dict(coordinator='codex',roles={'research':'copilot'},sessions=self.sessions))
        result=self.w.call('route_task',dict(id='research',project=self.project,text='Research Codex pricing',sessions=self.sessions))
        self.assertEqual(result['agent'],'copilot')
    def test_first_use_presets_are_suggestions_without_execution_assignments(self):
        snap=self.w.call('snapshot',{'sessions':self.sessions})['routing']
        self.assertTrue(snap['suggestedRoles']['coding'])
        self.assertEqual({role:agent for role,agent in snap['roles'].items() if agent},
                         {'personal_assistant':'hermes'})
        self.assertTrue(snap['roleProfiles']['personal_assistant']['promptEnabled'])
        self.assertFalse(snap['setupComplete'])

    def test_custom_role_draft_toggle_and_exact_delivery(self):
        role='custom-18d77331-c786-4bba-a3a0-24236b894cbf'
        brief=dict(name='Visual Reviewer',purpose='Check a screenshot',duties='Report clipping and viewport size')
        profile={**brief,**self.w.call('generate_role_prompt',brief),'promptEnabled':True}
        self.configure(roleProfiles={role:profile})
        self.w.call('configure_routing',dict(roles={role:'copilot'},sessions=self.sessions))
        draft=self.w.call('route_task',dict(id='visual',project=self.project,text='For Visual Reviewer: Check the mockup',
                     sessions=self.sessions))['draft']
        self.assertEqual(draft['task']['purpose'],role)
        self.assertEqual(draft['text'],'For Visual Reviewer: Check the mockup')
        claimed=self.w.call('claim',dict(id='visual',revision=1,sessions=self.sessions))
        self.assertEqual(claimed['target']['id'],'review')
        self.assertIn(profile['prompt'],claimed['text'])
        self.w.call('configure_routing',dict(roleProfiles={role:{'promptEnabled':False}},sessions=self.sessions))
        second=self.w.call('route_task',dict(id='visual-two',project=self.project,text='Check the next mockup',
                      role=role,sessions=self.sessions))['draft']
        body=self.w.call('claim',dict(id=second['id'],revision=1,sessions=self.sessions))['text']
        self.assertTrue(body.startswith('Check the next mockup\n'))
        self.assertIn('publish_plan',body)
        self.assertNotIn(profile['prompt'],body)
        self.assertEqual(self.w.routing.settings()['roles']['review'],'copilot')

    def test_personal_assistant_draft_uses_original_desktop_hermes_launcher(self):
        with patch('local_hermes.available',return_value=True), patch(
            'local_hermes.start',return_value={'deliveryStatus':'launched','text':'Opened Hermes'}
        ) as launch:
            req=dict(id='hermes-personal-fixture',project=self.project,text='Show my calendar today')
            draft=self.w.call('coordinate_task',req)['draft']
            self.assertEqual(draft['target']['kind'],'local_hermes')
            self.assertEqual(draft['task']['purpose'],'personal_assistant')
            launch.assert_not_called()
            claim=self.w.call('claim',dict(id=draft['id'],revision=draft['revision']))
            result=self.w.call('send_local_hermes',{'draft':claim})
            final=self.w.call('receipt',{'id':draft['id'],'receipt':result})
            self.assertEqual(final['status'],'launched')
            self.assertIn('second brain',launch.call_args.args[3])
            self.assertIn(req['text'],launch.call_args.args[3])
    def test_native_notification_controls_share_canonical_preferences(self):
        from hub_routing import Routing
        self.configure();r=Routing(self.store)
        values=r.notifications({'notifyMonitoring':True,'notifyTaskDone':True},{'notifyTaskDone':False})
        self.assertFalse(values['notifyTaskDone'])
        self.assertFalse(self.w.snapshot()['routing']['notifyTaskDone'])
    def test_legacy_native_notification_flags_are_first_use_defaults(self):
        snap=self.w.call('snapshot',{'sessions':self.sessions,'legacySettings':{'notifyTaskDone':False,'notifyMonitoring':False}})
        self.assertFalse(snap['routing']['notifyTaskDone'])
        self.assertFalse(snap['routing']['notifyMonitoring'])
    def test_mcp_plan_announcements_require_observed_nonempty_completed_plan(self):
        c=Connection(self.store,'worker',[self.tmp.name])
        context=dict(project_id=self.project,conversation_id='c',run_id='r')
        active=dict(context,event_id='active',sequence=0,steps=[dict(id='s',title='Real scoped task',status='in_progress')])
        c.call('publish_plan',active);c.call('publish_plan',active)
        self.assertEqual(sum('monitoring Real scoped task' in m['message'] for m in self.w.snapshot()['messages']),1)
        c.call('record_update',dict(context,event_id='reply',messages=[dict(id='m',role='assistant',text='Task done')]))
        self.assertFalse(any('is finished' in m['message'] for m in self.w.snapshot()['messages']))
        final=dict(context,event_id='finished',sequence=1,status='finished',steps=[dict(id='s',title='Real scoped task',status='completed')])
        c.call('publish_plan',final);c.call('publish_plan',final)
        self.assertEqual(sum('Real scoped task is finished' in m['message'] for m in self.w.snapshot()['messages']),1)
    def test_mcp_disabled_legacy_agent_cannot_receive_role_task(self):
        self.configure()
        self.w.call('snapshot',dict(legacySettings={'agentRoles':{'copilot':{'enabled':False,'tasks':['review']}}}))
        c=Connection(self.store,'coordinator',[self.tmp.name]);peer=Connection(self.store,'copilot',[self.tmp.name])
        route=dict(project_id=self.project,conversation_id='c',run_id='r')
        peer.call('open_mailbox',route)
        result=c.call('delegate_task',dict(route,operation_id='off',text='Review the patch'))
        self.assertEqual(result['status'],'unavailable')
    def test_mcp_retry_after_expiry_returns_original_receipt_without_replay(self):
        self.configure();c=Connection(self.store,'coordinator',[self.tmp.name]);peer=Connection(self.store,'copilot',[self.tmp.name])
        route=dict(project_id=self.project,conversation_id='peer',run_id='r')
        peer.call('open_mailbox',route)
        args=dict(project_id=self.project,conversation_id='coordinator',run_id='r',operation_id='same',text='Review the patch')
        first=c.call('delegate_task',args)
        with self.store.connect() as db: db.execute('UPDATE agent_mailboxes SET expires=0')
        self.assertEqual(c.call('delegate_task',args)['id'],first['id'])
        with self.store.connect() as db:self.assertEqual(db.execute('SELECT count(*) FROM paper_planes').fetchone()[0],1)
    def test_exact_target_with_other_project_identity_is_rejected(self):
        self.configure()
        result=self.route(target=dict(kind='native',id='code',project='another-project'))
        self.assertEqual(result['status'],'unavailable')
    def test_native_only_first_use_suggests_connected_coordinator_without_saving(self):
        snap=self.w.call('snapshot',dict(sessions=self.sessions))['routing']
        self.assertIn(snap['coordinator'],snap['connectedAgents'])
        self.assertIsNone(self.store.setting('hub_routing'))
        self.configure()
        self.assertEqual(self.w.call('snapshot',dict(sessions=self.sessions[::-1]))['routing']['coordinator'],'codex')
    def test_route_and_claim_without_legacy_payload_preserve_disabled_owner(self):
        self.configure();d=self.route()['draft']
        self.w.call('snapshot',dict(legacySettings={'agentRoles':{'copilot':{'enabled':False,'tasks':['review']}}}))
        self.assertEqual(self.w.call('route_task',dict(id='blocked',project=self.project,text='Review again',sessions=self.sessions))['status'],'unavailable')
        with self.assertRaises(ValueError):self.w.call('claim',dict(id=d['id'],revision=d['revision'],sessions=self.sessions))
    def test_finish_must_match_accepted_message_and_original_started_turn(self):
        self.configure();d=self.route()['draft'];self.w.call('claim',dict(id=d['id'],revision=1,sessions=self.sessions))
        self.w.call('receipt',dict(id=d['id'],receipt={'id':'accepted','state':'started','turnId':'original-turn'}))
        done={'id':'unrelated','state':'done','turnId':'another-turn','completionEvidence':{'kind':'turn/completed','status':'completed'}}
        try:self.w.call('receipt',dict(id=d['id'],receipt=done))
        except ValueError:pass
        self.assertFalse(any('is finished' in m['message'] for m in self.w.snapshot()['messages']))
        try:self.w.call('receipt',dict(id=d['id'],receipt=dict(done,id='accepted')))
        except ValueError:pass
        self.assertFalse(any('is finished' in m['message'] for m in self.w.snapshot()['messages']))
        self.w.call('receipt',dict(id=d['id'],receipt=dict(done,id='accepted',turnId='original-turn')))
        self.assertEqual(sum('is finished' in m['message'] for m in self.w.snapshot()['messages']),1)
    def test_native_manual_send_preference_migrates_without_forced_enable(self):
        self.w.call('snapshot',dict(sessions=self.sessions,legacySettings={'autoDispatchTasks':False}))
        result=self.configure()
        self.assertFalse(result['autoDispatchTasks'])
        self.assertFalse(self.w.snapshot()['routing']['autoDispatchTasks'])
        self.w.routing.notifications({'autoDispatchTasks':False},{'autoDispatchTasks':True})
        self.assertTrue(self.w.snapshot()['routing']['autoDispatchTasks'])
    def test_owner_attested_fast_turn_end_is_distinct_from_task_finished(self):
        self.configure();d=self.route()['draft'];self.w.call('claim',dict(id=d['id'],revision=1,sessions=self.sessions))
        receipt=dict(id='accepted',state='done',turnId='fast-turn',to={'client':'copilot','sessionId':'review'},
            turnEvidence={'kind':'transcript/turn-ended','messageId':'accepted','turnId':'fast-turn','to':{'client':'copilot','sessionId':'review'}})
        self.w.call('receipt',dict(id=d['id'],receipt=receipt))
        messages=self.w.snapshot()['messages']
        self.assertTrue(any('agent turn ended' in m['message'] for m in messages))
        self.assertFalse(any('is finished' in m['message'] for m in messages))
        restarted=Workbench(AgentStore(self.store.folder))
        self.assertEqual(restarted.snapshot()['messages'],messages)
    def test_native_turn_attestation_must_match_exact_recipient(self):
        self.configure();d=self.route()['draft'];self.w.call('claim',dict(id=d['id'],revision=1,sessions=self.sessions))
        receipt=dict(id='accepted',state='done',turnId='other',to={'client':'copilot','sessionId':'wrong-chat'},
            turnEvidence={'kind':'transcript/turn-ended','messageId':'accepted','turnId':'other','to':{'client':'copilot','sessionId':'wrong-chat'}})
        try:self.w.call('receipt',dict(id=d['id'],receipt=receipt))
        except ValueError:pass
        self.assertFalse(any('agent turn ended' in m['message'] for m in self.w.snapshot()['messages']))
    def test_passive_snapshot_keeps_history_when_project_muted_or_globally_off(self):
        import hashlib
        self.configure();d=self.route()['draft'];self.w.call('claim',dict(id=d['id'],revision=1,sessions=self.sessions))
        self.w.call('receipt',dict(id=d['id'],receipt={'id':'accepted','state':'started','turnId':'one'}))
        muted=hashlib.sha256(str(Path(self.tmp.name).resolve()).encode()).hexdigest()[:24]
        snap=self.w.call('snapshot',dict(notificationPolicy={'mutedProjects':[muted]}))
        self.assertTrue(snap['messages'])
        self.assertTrue(all(m['islandAlert'] is False for m in snap['messages']))
        snap=self.w.call('snapshot',dict(legacySettings={'notificationMode':'off'}))
        self.assertTrue(all(m['islandAlert'] is False for m in snap['messages']))
    def test_coordinator_model_is_applied_to_standalone_enquiry(self):
        self.configure();self.w.call('configure_routing',dict(coordinator='codex',model='supported-model',roles={'review':'copilot'},sessions=self.sessions))
        class Session:
            def __init__(self,command,*args,**kwargs): self.command=command
            def answer(inner,*args,**kwargs):
                self.assertIn('model="supported-model"',inner.command)
                return json.dumps({'text':'Actual answer'})
            def close(self): pass
        with patch('shutil.which',return_value='/not-executed/codex'), patch('discussion_session.DiscussionSessions',Session):
            self.assertEqual(self.w.call('enquire',dict(id='q',thread='t',text='Why?'))['answer'],'Actual answer')
    def test_other_coordinator_does_not_run_codex_inference(self):
        self.w.call('configure_routing',dict(coordinator='copilot',model='',roles={},sessions=self.sessions))
        with patch('discussion_session.DiscussionSessions',side_effect=AssertionError('wrong provider')):
            result=self.w.call('enquire',dict(id='q',thread='t',text='Why?'))
        self.assertEqual(result['status'],'failed')
        self.assertIn('Motchi Brain',result['answer'])

if __name__=='__main__': unittest.main()
