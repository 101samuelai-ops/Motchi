import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from hud_context import project_activity


class ContextTests(unittest.TestCase):
    def test_scope_freshness_and_redaction(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'snapshot.json'
            source={'protocol':1,'at':100,'snapshot':{'schemaVersion':1,'mode':'live','sessions':[
                {'id':'one','cwd':directory,'state':'idle','tokens':12,'cost':None,'logPath':'private','title':'private conversation'},
                {'id':'other','cwd':directory+'/other','tokens':99}],
                'accounts':[{'label':'private email'}],'totals':{'tokens':111}}}
            path.write_text(json.dumps(source))
            result=project_activity(directory,path,101)
            self.assertEqual([s['id'] for s in result['sessions']],['one'])
            self.assertNotIn('private',json.dumps(result))
            self.assertNotIn('totals',result)
            self.assertIsNone(result['sessions'][0]['cost'])
            self.assertIn('does not prove',result['interpretation'])
            self.assertFalse(project_activity(directory,path,221)['available'])
            self.assertFalse(project_activity(directory,path,90)['available'])
            source['snapshot']['mode']='demo';path.write_text(json.dumps(source))
            self.assertFalse(project_activity(directory,path,101)['available'])

    def test_missing_malformed_and_oversize(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'snapshot.json'
            self.assertFalse(project_activity(directory,path)['available'])
            for text in ('{}','[]','broken','x'*4_000_001):
                path.write_text(text)
                self.assertFalse(project_activity(directory,path)['available'])

if __name__=='__main__': unittest.main()
