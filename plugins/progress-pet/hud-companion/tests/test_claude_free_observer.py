import importlib.util,json,tempfile,unittest
from pathlib import Path
path=Path(__file__).resolve().parents[1]/'claude-free-observer/native_host.py'
spec=importlib.util.spec_from_file_location('quota_host',path);host=importlib.util.module_from_spec(spec);spec.loader.exec_module(host)
class QuotaTests(unittest.TestCase):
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
