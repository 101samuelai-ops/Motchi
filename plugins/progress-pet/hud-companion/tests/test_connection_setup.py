import json
from pathlib import Path
import sys
import tempfile
import unittest
from datetime import datetime, timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from hud_context import agent_connections, require_role_connections, limits_answer

class ConnectionSetupTests(unittest.TestCase):
    def test_roles_preserve_saved_assignments_but_reject_new_unconnected_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'snapshot.json'
            role={'name':'Writer','responsibilities':'','tasks':['writing'],'enabled':True}
            prior={'agentRoles':{'codex':role}}
            require_role_connections(prior,prior,path)
            require_role_connections({'agentRoles':{'codex':dict(role,enabled=False)}},prior,path)
            with self.assertRaises(ValueError):
                require_role_connections({'agentRoles':{'claude':role}},prior,path)
            path.write_text(json.dumps({'protocol':1,'at':100,'snapshot':{'mode':'live','providers':[{'id':'claude','discovery':{'configured':True}}]}}))
            require_role_connections({'agentRoles':{'claude':role}},prior,path,100)
            self.assertEqual(agent_connections(path,100)['claude']['method'],'configured')
            self.assertEqual(agent_connections(path,230),{})

    def test_conversation_rejects_retired_stale_expired_and_signed_out_quotas(self):
        now=1800000000
        stamp=lambda t:datetime.fromtimestamp(t,timezone.utc).isoformat()
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'snapshot.json'
            source={'id':'codex','detected':True,'enabled':True,'accountStatus':{'status':'ready'}}
            account={'id':'a','provider':'codex','current':True,'stale':False,'checkedAt':stamp(now)}
            quota={'vendor':'codex','accountId':'a','usedPercent':25,'observedAt':stamp(now),'resetAt':stamp(now+100)}
            def answer():
                path.write_text(json.dumps({'protocol':1,'at':now,'snapshot':{'mode':'live','providers':[source],'accounts':[account],'quotas':[quota]}}))
                return limits_answer('What quota is left?',path,now)['text']
            self.assertIn('75% remaining',answer())
            for obj,key,bad in [(source['accountStatus'],'failure','signedOut'),(account,'current',False),(account,'stale',True),(quota,'status','stale'),(quota,'resetAt',stamp(now-1))]:
                old=obj.get(key);obj[key]=bad
                self.assertNotIn('75%',answer())
                if old is None:obj.pop(key)
                else:obj[key]=old
            quota['usedPercent']=100
            self.assertIn('0% remaining',answer())

    def test_hermes_desktop_role_survives_separate_portal_sign_out(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'snapshot.json'
            source={'id':'hermes','discovery':{'configured':True},'accountStatus':{'failure':'signedOut'}}
            path.write_text(json.dumps({'protocol':1,'at':100,'snapshot':{'mode':'live','providers':[source]}}))
            connection=agent_connections(path,100)['hermes']
            self.assertTrue(connection['ready'])
            self.assertEqual(connection['method'],'configured')
            self.assertIn('desktop',connection['notice'].lower())
            self.assertNotIn('before editing',connection['notice'])
            role={'name':'Researcher','responsibilities':'Research requested topics','tasks':['research'],'enabled':True}
            require_role_connections({'agentRoles':{'hermes':role}},{},path,100)
            source['discovery']['configured']=False
            path.write_text(json.dumps({'protocol':1,'at':100,'snapshot':{'mode':'live','providers':[source]}}))
            self.assertFalse(agent_connections(path,100)['hermes']['ready'])
            with self.assertRaises(ValueError):require_role_connections({'agentRoles':{'hermes':role}},{},path,100)

if __name__=='__main__':unittest.main()
