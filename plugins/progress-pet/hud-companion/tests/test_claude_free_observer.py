import importlib.util,json,tempfile,unittest
from pathlib import Path
path=Path(__file__).resolve().parents[1]/'claude-free-observer/native_host.py'
spec=importlib.util.spec_from_file_location('quota_host',path);host=importlib.util.module_from_spec(spec);spec.loader.exec_module(host)
class QuotaTests(unittest.TestCase):
 def test_region_availability_keeps_identity_and_numeric_observation_intact(self):
  with tempfile.TemporaryDirectory() as folder:
   body=self.browser();body.update(quotaStatus='reported',windows={'5h':{'usedPercent':42,'resetAt':200}})
   host.store(body,folder,100)
   account_path=Path(folder)/'claude-browser-account.json';before=account_path.read_bytes()
   host.store({'version':3,'status':'region-blocked','observedAt':101,'prompt':'private','account':'private'},folder,101)
   self.assertEqual(account_path.read_bytes(),before)
   path=Path(folder)/'claude-browser-availability.json';saved=json.loads(path.read_text())
   self.assertEqual(saved,{'version':3,'status':'region-blocked','observedAt':101,'receivedAt':101})
   self.assertEqual(path.stat().st_mode&0o777,0o600)
   host.store({'version':3,'status':'region-blocked','observedAt':100},folder,102)
   self.assertEqual(json.loads(path.read_text())['observedAt'],101)
 def test_region_availability_rejects_stale_future_and_unknown_status(self):
  with tempfile.TemporaryDirectory() as folder:
   for observed,status in [(69,'region-blocked'),(106,'region-blocked'),(float('nan'),'region-blocked'),(100,'connected'),(True,'region-blocked')]:
    with self.assertRaises(ValueError):host.store({'version':3,'status':status,'observedAt':observed},folder,100)
   self.assertFalse((Path(folder)/'claude-browser-availability.json').exists())
 def browser(self,now=100,**overrides):
  return dict(version=2,status='connected',account='b'*32,organization='a'*32,plan='free',verifiedAt=now,quotaStatus='not-reported',windows={},**overrides)
 def test_browser_identity_survives_empty_limits_without_inventing_windows(self):
  with tempfile.TemporaryDirectory() as folder:
   host.store(self.browser(),folder,100)
   saved=json.loads((Path(folder)/'claude-browser-account.json').read_text())
   self.assertEqual(saved['account'],'b'*32);self.assertEqual(saved['quotaStatus'],'not-reported')
   self.assertEqual(saved['windows'],{});self.assertEqual(saved['verifiedAt'],100)
 def test_signout_and_account_rotation_do_not_revive_old_limits(self):
  with tempfile.TemporaryDirectory() as folder:
   body=self.browser();body.update(quotaStatus='reported',windows={'5h':{'usedPercent':42,'resetAt':200}})
   host.store(body,folder,100)
   host.store({'version':2,'status':'signed-out','verifiedAt':101},folder,101)
   host.store(body,folder,102)
   self.assertEqual(json.loads((Path(folder)/'claude-browser-account.json').read_text())['status'],'signed-out')
   body=self.browser(103);body['account']='c'*32
   host.store(body,folder,103)
   self.assertEqual(json.loads((Path(folder)/'claude-browser-account.json').read_text())['windows'],{})
 def test_browser_schema_rejects_stale_identity_and_drops_private_fields(self):
  with tempfile.TemporaryDirectory() as folder:
   for overrides in [{'account':'invalid'},{'verifiedAt':0},{'verifiedAt':200},{'plan':'pro'}]:
    body=self.browser();body.update(overrides)
    with self.assertRaises(ValueError):host.store(body,folder,100)
   body=self.browser();body.update(prompt='private',sessionKey='secret')
   host.store(body,folder,100)
   text=(Path(folder)/'claude-browser-account.json').read_text();self.assertNotIn('private',text);self.assertNotIn('secret',text)
 def test_same_timestamp_signout_wins_over_an_inflight_account_reply(self):
  with tempfile.TemporaryDirectory() as folder:
   host.store({'version':2,'status':'signed-out','verifiedAt':100},folder,100)
   host.store(self.browser(),folder,100)
   self.assertEqual(json.loads((Path(folder)/'claude-browser-account.json').read_text())['status'],'signed-out')
 def test_refresh_keeps_last_observation_time_but_never_carries_another_account(self):
  with tempfile.TemporaryDirectory() as folder:
   body=self.browser();body.update(quotaStatus='reported',windows={'5h':{'usedPercent':42,'resetAt':200}})
   host.store(body,folder,100);host.store(self.browser(120),folder,120)
   current=json.loads((Path(folder)/'claude-browser-account.json').read_text())
   self.assertEqual(current['windows']['5h']['observedAt'],100)
   self.assertEqual(current['verifiedAt'],120)
   changed=self.browser(130);changed['organization']='c'*32;host.store(changed,folder,130)
   self.assertEqual(json.loads((Path(folder)/'claude-browser-account.json').read_text())['windows'],{})
 def test_monotonic_within_window_new_reset_and_accounts(self):
  with tempfile.TemporaryDirectory() as folder:
   root=Path(folder);org='a'*32
   def put(used,reset=200):host.store({'plan':'free','organization':org,'windows':{'5h':{'usedPercent':used,'resetAt':reset}}},root,100)
   put(75);put(74);self.assertEqual(json.loads((root/'claude-free-observations.json').read_text())[org]['5h']['usedPercent'],75)
   put(2,300);self.assertEqual(json.loads((root/'claude-free-observations.json').read_text())[org]['5h']['usedPercent'],2)
   self.assertEqual((root/'claude-free-observations.json').stat().st_mode&0o777,0o600)
 def test_rejects_invalid_expired_and_no_content_storage(self):
  with tempfile.TemporaryDirectory() as folder:
   for used,reset in [(True,200),(-1,200),(101,200),(1,99),(float('nan'),200)]:
    with self.assertRaises(ValueError):host.store({'plan':'free','organization':'a'*32,'windows':{'5h':{'usedPercent':used,'resetAt':reset}}},folder,100)
   host.store({'plan':'free','organization':'a'*32,'prompt':'private prompt','windows':{'5h':{'usedPercent':50,'resetAt':200,'secret':'private'}}},folder,100)
   self.assertNotIn('private',(Path(folder)/'claude-free-observations.json').read_text())
if __name__=='__main__':unittest.main()
