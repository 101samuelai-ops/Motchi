import json
from io import BytesIO
import stat
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
import sys
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from agent_store import AgentStore
from workbench import Workbench, enquiry_flags

class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.store=AgentStore(Path(self.temp.name)/'state')
        self.w=Workbench(self.store)
    def tearDown(self): self.temp.cleanup()
    def test_github_skill_search_filters_files_and_keeps_public_revision_links(self):
        published = dict(repository={'full_name':'owner/library','private':False},
                         path='skills/example/SKILL.md',
                         html_url='https://github.com/owner/library/blob/' + 'a'*40 + '/skills/example/SKILL.md')
        payload = {'items': [published, published, dict(published, path='skill-notes.md'),
                             dict(published, html_url='https://other.example/SKILL.md'),
                             dict(published, repository=dict(published['repository'], private=True))],
                   'incomplete_results': True}
        with patch('github_skills.shutil.which', return_value='gh'), patch('github_skills.subprocess.run',
                return_value=CompletedProcess([], 0, json.dumps(payload), '')) as api:
            result = self.w.call('search_github_skills', {'query':'review repo:private'})
        self.assertIn('q=review repo private filename:SKILL.md', api.call_args.args[0])
        self.assertEqual(result, {'partial':True, 'items':[{'name':'example','repository':'owner/library',
            'path':'skills/example/SKILL.md','url':published['html_url'],
            'downloadUrl':f"https://raw.githubusercontent.com/owner/library/{'a'*40}/skills/example/SKILL.md"}]})

    def test_github_download_keeps_skill_folder_and_persists_library(self):
        url = f"https://github.com/owner/library/blob/{'a'*40}/skills/example/SKILL.md"
        archive = BytesIO()
        with ZipFile(archive, 'w') as bundle:
            bundle.writestr('library-rev/skills/example/SKILL.md', '# Example Skill')
            bundle.writestr('library-rev/skills/example/references/guide.txt', 'Helper file')
            bundle.writestr('library-rev/skills/other/SKILL.md', 'Unrelated')
        archive.seek(0)
        with patch('github_skills.urlopen', return_value=archive) as fetch:
            skill = self.w.call('download_github_skill', {'url': url})
        self.assertEqual(fetch.call_args.args[0], f"https://codeload.github.com/owner/library/zip/{'a'*40}")
        library = self.store.folder / 'downloaded-skills'
        self.assertEqual(sorted(file.name for file in library.rglob('*') if file.is_file()),
                         ['SKILL.md', 'guide.txt', 'source.json'])
        reloaded = Workbench(AgentStore(self.store.folder))
        self.assertEqual(reloaded.call('list_downloaded_skills', {}), [skill])
        self.assertEqual(reloaded.call('preview_downloaded_skill', {'url': url}),
                         {'body': '# Example Skill', 'truncated': False})
        with patch('github_skills.urlopen') as fetch:
            self.assertEqual(reloaded.call('download_github_skill', {'url': url}), skill)
        fetch.assert_not_called()

    def test_github_download_rejects_unsafe_archive_and_leaves_no_partial_skill(self):
        url = f"https://github.com/owner/library/blob/{'a'*40}/skills/example/SKILL.md"
        for name, mode in [('../write.txt', stat.S_IFREG), ('link', stat.S_IFLNK)]:
            with self.subTest(name=name):
                archive = BytesIO()
                with ZipFile(archive, 'w') as bundle:
                    bundle.writestr('library-rev/skills/example/SKILL.md', '# Example Skill')
                    entry = ZipInfo('library-rev/skills/example/' + name)
                    entry.external_attr = mode << 16
                    bundle.writestr(entry, 'invalid file')
                archive.seek(0)
                with patch('github_skills.urlopen', return_value=archive):
                    with self.assertRaisesRegex(ValueError, 'unsupported file'):
                        self.w.call('download_github_skill', {'url': url})
                self.assertEqual(self.w.call('list_downloaded_skills', {}), [])
                self.assertEqual(list((self.store.folder / 'downloaded-skills').iterdir()), [])

    def test_github_skill_search_reports_rate_limit(self):
        with patch('github_skills.shutil.which', return_value='gh'), patch('github_skills.subprocess.run',
                return_value=CompletedProcess([], 1, '', 'HTTP 403: API rate limit exceeded')):
            with self.assertRaisesRegex(ValueError, 'search limit'):
                self.w.call('search_github_skills', {'query':'review'})

    def draft(self):
        return self.w.call('draft', {'id':'one','text':'Add a keyboard shortcut','target':{'kind':'native','id':'chat-1','label':'Codex / project'}})
    def test_edit_cancel_and_stale_revision(self):
        first=self.draft()
        changed=self.w.call('edit',{'id':'one','revision':first['revision'],'text':'Add Escape'})
        with self.assertRaises(ValueError): self.w.call('edit',{'id':'one','revision':first['revision'],'text':'Old copy'})
        self.assertEqual(self.w.call('cancel',{'id':'one','revision':changed['revision']})['status'],'cancelled')
        with self.assertRaises(ValueError): self.w.call('claim',{'id':'one','revision':changed['revision']})
    def test_dispatch_claim_is_once_and_survives_restart(self):
        d=self.draft();sent=self.w.call('claim',{'id':'one','revision':d['revision']})
        self.assertEqual(sent['status'],'dispatching')
        w=Workbench(AgentStore(self.store.folder))
        with self.assertRaises(ValueError):w.call('claim',{'id':'one','revision':d['revision']})
        with self.assertRaises(ValueError):w.call('edit',{'id':'one','revision':sent['revision'],'text':'Rewrite in flight'})
        self.assertEqual(w.call('snapshot',{})['queue'][0]['text'],d['text'])
    def test_native_receipt_is_retained_without_replaying(self):
        d=self.draft();self.w.call('claim',{'id':'one','revision':d['revision']})
        row=self.w.call('receipt',{'id':'one','receipt':{'id':'m-1','state':'queued'}})
        self.assertEqual(row['status'],'queued');self.assertEqual(row['receipt']['id'],'m-1')
    def test_enquiry_disables_real_configured_names_without_creating_quoted_aliases(self):
        config=Path(self.temp.name)/'codex-config';config.mkdir()
        (config/'config.toml').write_text('[mcp_servers.node_repl]\ncommand="never-run"\n[plugins."a-plugin@local"]\nenabled=true\n',encoding='utf-8')
        with patch.dict('os.environ',{'CODEX_HOME':str(config)}):
            flags=enquiry_flags(self.store.folder)
        self.assertIn('mcp_servers.node_repl.enabled=false',flags)
        self.assertIn('plugins.a-plugin@local.enabled=false',flags)
        self.assertFalse(any('"node_repl"' in value for value in flags))

    def test_agent_proposal_can_be_edited_and_picked_up_without_starting_another_task(self):
        from agent_mcp import Connection
        client=Connection(self.store,'agent',[Path(self.temp.name)])
        project=client.call('register_project',{'project_path':self.temp.name})['id']
        context={'project_id':project,'conversation_id':'working-chat','run_id':'active-run'}
        client.call('publish_plan',{**context,'event_id':'plan','sequence':0,'steps':[{'id':'s','title':'Existing task','status':'in_progress'}]})
        proposed=client.call('propose_work',{**context,'operation_id':'proposal','instruction':'Original suggestion'})
        self.assertEqual(self.w.call('snapshot',{})['proposals'][0]['body'],'Original suggestion')
        self.w.call('confirm_work',{'id':proposed['id'],'digest':proposed['digest'],'text':'User edited instruction'})
        pickup=client.call('get_pending_work',context)
        self.assertEqual(pickup[0]['body'],'User edited instruction')
        self.assertEqual(client.call('get_pending_work',context),[])
        self.assertEqual(self.store.project(project)['runs'][0]['run'],'active-run')

    def test_role_can_be_unassigned(self):
        self.w.call('roles',{'roles':{'Reviewer':'agent'}})
        self.w.call('roles',{'roles':{'Reviewer':''}})
        self.assertEqual(self.w.call('snapshot',{})['roles'],{})

    def test_snapshot_renews_workbench_mailbox_only_when_due(self):
        from agent_mailbox import LEASE_SECONDS, RENEW_BEFORE_SECONDS

        project = self.w.call('register', {'path': self.temp.name})['id']
        route = self.w.user_route(project)
        mailbox, _ = self.w.mail.identity(route)
        start = 1000
        due = start + LEASE_SECONDS - RENEW_BEFORE_SECONDS

        def expires_after_snapshot(at):
            with patch('agent_mailbox.time.time', return_value=at):
                return next(row['expires'] for row in self.w.snapshot()['mailboxes']
                            if row['id'] == mailbox)

        self.assertEqual(expires_after_snapshot(start), start + LEASE_SECONDS)
        self.assertEqual(expires_after_snapshot(due - 1), start + LEASE_SECONDS)
        self.assertEqual(expires_after_snapshot(due), due + LEASE_SECONDS)
        after_expiry = due + LEASE_SECONDS + 1
        self.assertEqual(expires_after_snapshot(after_expiry), after_expiry + LEASE_SECONDS)
        with patch('agent_mailbox.time.time', return_value=after_expiry + 1):
            self.w.mail.open(route)
            self.assertEqual(self.w.mail.list(project)[0]['expires'], after_expiry + 1 + LEASE_SECONDS)

    def test_lost_mailbox_receipt_reconciles_acknowledgment_and_reply_without_resend(self):
        project=self.w.call('register',{'path':self.temp.name})['id']
        route={'project_id':project,'agent_id':'copilot','conversation_id':'task','run_id':'one'}
        target=self.w.mail.open(route)['id']
        draft=self.w.call('draft',{'id':'plane-one','text':'Check this','target':{'kind':'mailbox','id':target,'label':'Copilot','project':project}})
        claimed=self.w.call('claim',{'id':draft['id'],'revision':1})
        plane=self.w.call('send_mailbox',{'draft':claimed})
        self.w.call('receipt',{'id':draft['id'],'receipt':{'state':'uncertain'}})
        self.w.mail.acknowledge({**route,'message_id':plane['id']})
        self.assertEqual(self.w.call('refresh_receipt',{'id':draft['id']})['status'],'received')
        self.w.mail.send({**route,'operation_id':'return','reply_to':plane['id'],'text':'Checked'})
        row=self.w.snapshot()['queue'][0]
        self.assertEqual(row['status'],'replied')
        self.assertEqual(row['receipt']['answer'],'Checked')
        self.assertTrue(any(m['message']=='Checked' and m['source']=='copilot' for m in self.w.snapshot()['messages']))
        self.assertEqual([p['status'] for p in self.w.snapshot()['planes'] if p['to_agent']=='motchi'],['received'])
        with self.store.connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM paper_planes').fetchone()[0],2)

    def mailbox_claim(self, identity='claim-test'):
        project=self.w.call('register',{'path':self.temp.name})['id']
        route=dict(project_id=project,agent_id='copilot',conversation_id='original-chat',run_id='original-run')
        target=self.w.mail.open(route)['id']
        destination=dict(kind='mailbox',id=target,label='Copilot',project=project)
        draft=self.w.call('draft',dict(id=identity,text='Review the exact patch',target=destination))
        self.w.routing.remember(identity,project,draft['text'],'copilot','review',destination,explicit=True)
        return self.w.call('claim',dict(id=identity,revision=draft['revision']))

    def test_mailbox_claim_allows_one_ulp_display_timestamp_roundtrip(self):
        import json, math
        claim=self.mailbox_claim()
        self.assertEqual(self.w.snapshot()['queue'][0],claim)  # No plane exists for the observer to advance.
        transported=json.loads(json.dumps(claim))
        transported['created']=math.nextafter(transported['created'],math.inf)
        self.assertNotEqual(transported['created'],claim['created'])
        with patch.object(self.w.mail,'send',wraps=self.w.mail.send) as send:
            plane=self.w.call('send_mailbox',{'draft':transported})
        self.assertEqual(send.call_count,1)
        self.assertEqual(plane['recipient'],claim['target']['id'])
        self.assertEqual(plane['body'],claim['text'])
        self.assertEqual(self.w.snapshot()['queue'][0]['created'],claim['created'])

    def test_mailbox_claim_rejects_every_changed_delivery_field_before_send(self):
        import copy
        claim=self.mailbox_claim()
        changes=dict(id='different-operation',target={**claim['target'],'id':'another-mailbox'},
            text='A different task',revision=claim['revision']+1,status='draft',receipt={'id':'forged'},
            task={**claim['task'],'agent':'different-agent'})
        with patch.object(self.w.mail,'send',wraps=self.w.mail.send) as send:
            for key,value in changes.items():
                with self.subTest(field=key):
                    altered=copy.deepcopy(claim);altered[key]=value
                    with self.assertRaises(ValueError):self.w.call('send_mailbox',{'draft':altered})
            missing=copy.deepcopy(claim);missing.pop('task')
            with self.assertRaises(ValueError):self.w.call('send_mailbox',{'draft':missing})
        self.assertEqual(send.call_count,0)
        with self.store.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM paper_planes').fetchone()[0],0)

    def test_consumed_mailbox_claim_is_rejected_without_replay(self):
        claim=self.mailbox_claim()
        plane=self.w.call('send_mailbox',{'draft':claim})
        self.w.call('receipt',{'id':claim['id'],'receipt':{'state':'uncertain'}})
        with patch.object(self.w.mail,'send',wraps=self.w.mail.send) as send:
            with self.assertRaisesRegex(ValueError,'Draft claim changed'):
                self.w.call('send_mailbox',{'draft':claim})
        self.assertEqual(send.call_count,0)
        with self.store.connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM paper_planes').fetchone()[0],1)
            self.assertEqual(c.execute('SELECT id FROM paper_planes').fetchone()[0],plane['id'])

    def test_mailbox_refresh_never_resends_missing_delivery(self):
        project=self.w.call('register',{'path':self.temp.name})['id']
        d=self.w.call('draft',{'id':'missing','text':'Keep this','target':{'kind':'mailbox','id':'offline','label':'Agent','project':project}})
        self.w.call('claim',{'id':d['id'],'revision':1})
        self.assertEqual(self.w.call('refresh_receipt',{'id':d['id']})['status'],'dispatching')
        with self.store.connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM paper_planes').fetchone()[0],0)

    def test_display_messages_are_visible_and_stale_enquiries_recover(self):
        project=self.w.call('register',{'path':self.temp.name})['id']
        self.store.append('companion_messages',{'project_id':project,'agent_id':'agent','conversation_id':'c','run_id':'r','operation_id':'notice','text':'Finished review'})
        with self.store.connect() as c:
            c.execute('INSERT INTO workbench_enquiries VALUES(?,?,?,?,?,?)',('dead','t','My question','','thinking',0))
        snap=self.w.snapshot()
        self.assertEqual(snap['messages'][0]['message'],'Finished review')
        self.assertEqual(snap['enquiries'][0]['status'],'failed')
        self.assertEqual(snap['enquiries'][0]['question'],'My question')

    def test_pre_send_reply_rejection_is_distinct_from_uncertainty(self):
        result=self.w.call('reply',{'id':'missing','text':'Saved answer'})
        self.assertEqual(result['delivery'],'not_submitted')
        self.assertFalse(result['accepted'])

    def test_connected_agent_question_keeps_name_choices_and_reply_owner(self):
        from agent_mcp import Connection
        client=Connection(self.store,'copilot',[Path(self.temp.name)])
        project=client.call('register_project',{'project_path':self.temp.name})['id']
        route={'project_id':project,'conversation_id':'active-chat','run_id':'active-run'}
        question=client.call('ask_user',{**route,'operation_id':'ask','question':'Which approach?','options':['Small','Complete']})
        self.w.call('roles',{'roles':{'Reviewer':'copilot'}})
        self.assertEqual(client.call('get_context',{'project_id':project})['roles'],{'Reviewer':'copilot'})
        card=self.w.snapshot()['questions'][0]
        self.assertEqual(card['source'],'copilot')
        self.assertEqual(card['questions'][0]['options'][0]['label'],'Small')
        self.w.call('reply',{'id':card['id'],'text':'Small'})
        result=client.call('wait_for_reply',{**route,'question_id':question['question_id'],'timeout_seconds':0})
        self.assertEqual(result['answer'],'Small')

    def test_missing_provider_retains_enquiry_and_does_not_touch_task(self):
        d=self.draft()
        answer=self.w.call('enquire',{'id':'q-1','thread':'side-1','text':'Why is this task slow?','provider':'none','sessions':None})
        self.assertEqual(answer['status'],'failed')
        self.assertEqual(answer['answer'],'Install Codex CLI and sign in using its official login.')
        snap=self.w.call('snapshot',{})
        self.assertEqual(snap['enquiries'][0]['question'],'Why is this task slow?')
        self.assertEqual(snap['queue'][0],d)

    def test_enquiry_forwards_validated_attached_skills(self):
        captured={}
        class FakeSession:
            def __init__(self,*a,**kw): pass
            def answer(self,thread,prompt,context,schema,**kw):
                captured['context']=context
                return json.dumps({'text':'ok'})
            def close(self): pass
        with patch('chat_workbench.shutil.which', return_value='/usr/local/bin/codex'), \
             patch('discussion_session.DiscussionSessions', FakeSession):
            out=self.w.call('enquire',{'id':'q-sk','thread':'side-sk','text':'Use my skills',
                'skills':['motchi-hub','  orchestra  ','bad\nname','motchi-hub','']})
        self.assertEqual(out['status'],'answered')
        self.assertEqual(captured['context']['attachedSkills'],['motchi-hub','orchestra'])

    def test_github_repo_search_and_bundle_download(self):
        payload = {'total_count': 1, 'incomplete_results': False, 'items': [{
            'full_name': 'owner/skills-pack', 'name': 'skills-pack', 'private': False,
            'description': 'A skill pack', 'stargazers_count': 42, 'language': 'Python',
            'topics': ['skills', 'agents'], 'updated_at': '2026-12-10T00:00:00Z', 'default_branch': 'main',
        }]}
        with patch('github_skills.shutil.which', return_value='gh'), patch('github_skills.subprocess.run',
                return_value=CompletedProcess([], 0, json.dumps(payload), '')):
            res = self.w.call('search_github_repos', {'query': 'skills-pack'})
        self.assertEqual(res['items'][0]['fullName'], 'owner/skills-pack')
        self.assertEqual(res['items'][0]['stars'], 42)
        archive = BytesIO()
        with ZipFile(archive, 'w') as zf:
            zf.writestr('skills-pack-rev/skills/alpha/SKILL.md', '# Alpha')
            zf.writestr('skills-pack-rev/skills/beta/SKILL.md', '# Beta')
        class FakeResp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, n=-1): return archive.getvalue()
        sha = 'b' * 40
        with patch('github_skills.shutil.which', return_value='gh'), \
             patch('github_skills.subprocess.run', side_effect=[
                 CompletedProcess([], 0, 'main\n', ''), CompletedProcess([], 0, sha + '\n', '')]), \
             patch('github_skills.urlopen', return_value=FakeResp()):
            dl = self.w.call('download_github_repo', {'repository': 'owner/skills-pack'})
        self.assertEqual(len(dl['skills']), 2)
        self.assertEqual({s['name'] for s in dl['skills']}, {'alpha', 'beta'})

if __name__=='__main__':unittest.main()
