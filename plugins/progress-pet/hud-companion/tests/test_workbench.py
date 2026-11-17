import tempfile
import unittest
from pathlib import Path
import sys
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from agent_store import AgentStore
from workbench import Workbench, enquiry_flags

class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.store=AgentStore(Path(self.temp.name)/'state')
        self.w=Workbench(self.store)
    def tearDown(self): self.temp.cleanup()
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

    def test_missing_provider_retains_enquiry_and_does_not_touch_task(self):
        d=self.draft()
        answer=self.w.call('enquire',{'id':'q-1','thread':'side-1','text':'Why is this task slow?','provider':'none'})
        self.assertEqual(answer['status'],'failed')
        snap=self.w.call('snapshot',{})
        self.assertEqual(snap['enquiries'][0]['question'],'Why is this task slow?')
        self.assertEqual(snap['queue'][0],d)

if __name__=='__main__':unittest.main()
