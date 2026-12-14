import json,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from phone_status import PhoneStatus
from phone_control import PhoneControl
from test_phone_status import PhoneTests

class ScopeTests(PhoneTests):
 def test_status_credentials_cannot_gain_control(self):
  self.phone.control=Mock();first=self.phone.connect('status');token=self.phone.pair(first['code'],'old')
  self.assertIsNone(self.phone.control_identity(token))
  new=self.phone.connect('control');other=self.phone.pair(new['code'],'new')
  self.assertIsNotNone(self.phone.control_identity(other));self.assertIsNone(self.phone.control_identity(token))
  self.assertEqual(self.request('/api/control',cookie='motchi_phone='+token)[0],401)
  self.phone.revoke(self.phone.control_identity(other));self.assertIsNone(self.phone.control_identity(other))
 def test_control_requires_explicit_scope_and_fresh_code(self):
  with self.assertRaises(ValueError):self.phone.connect('control')

class OperationsTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.bridge=Mock();self.bridge.hud_conversation=Mock();self.bridge.ask.return_value='Fixture discussion'
  self.control=PhoneControl(self.bridge,self.tmp.name);self.addCleanup(self.control.db.close)
 def body(self):return {'operation':'operation-123','kind':'discuss','selection':'chat','text':'Explain this'}
 def finish(self):
  for _ in range(100):
   row=self.control.result('phone','operation-123')
   if row['state']!='working':return row
   time.sleep(.01)
  self.fail('worker timed out')
 def test_duplicate_and_changed_body_and_device(self):
  self.control.submit('phone',self.body(),lambda:None);self.assertEqual(self.finish()['state'],'done')
  self.control.submit('phone',self.body(),lambda:None);self.assertEqual(self.bridge.ask.call_count,1)
  for identity,body in [('other',self.body()),('phone',dict(self.body(),text='different'))]:
   with self.assertRaises(ValueError):self.control.submit(identity,body,lambda:None)
  with self.assertRaises(ValueError):self.control.result('other','operation-123')
 def test_missing_delivery_is_closed_before_a_late_post_can_send(self):
  self.assertEqual(self.control.result('phone','operation-123',seal_missing=True)['state'],'not-submitted')
  with self.assertRaises(ValueError):self.control.submit('phone',self.body(),lambda:None)
  self.bridge.ask.assert_not_called()
 def test_revocation_blocks_action(self):
  def refused():raise ValueError('revoked')
  self.control.submit('phone',self.body(),refused);self.assertEqual(self.finish()['state'],'failed');self.bridge.ask.assert_not_called()
 def test_unknown_delivery_is_never_replayed(self):
  self.bridge.ask.side_effect=OSError('lost connection');self.control.submit('phone',self.body(),lambda:None)
  self.assertEqual(self.finish()['state'],'uncertain');self.control.submit('phone',self.body(),lambda:None);self.assertEqual(self.bridge.ask.call_count,1)
 def test_approvals_not_exposed_as_control_actions(self):
  with self.assertRaises(ValueError):self.control.submit('phone',dict(self.body(),kind='approve'),lambda:None)
 def test_restart_retains_uncertain_operation(self):
  self.control.db.execute('INSERT INTO operations VALUES (?,?,?,?,?,?)',('old-op-123','phone','hash','working',None,time.time()));self.control.db.commit()
  other=PhoneControl(self.bridge,self.tmp.name)
  try:self.assertEqual(other.result('phone','old-op-123')['state'],'uncertain')
  finally:other.db.close()
if __name__=='__main__':unittest.main()
