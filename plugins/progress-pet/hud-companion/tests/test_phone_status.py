import http.client
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from phone_status import PhoneStatus, project_status

class PhoneTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.calls=[];self.config={}
        def runner(*args):
            self.calls.append(args)
            return json.dumps({'BackendState':'Running','Self':{'DNSName':'demo.private.ts.net.'}} if args[0]=='status' else self.config if args[1]=='status' else {})
        self.phone=PhoneStatus(self.directory.name,lambda:{'projects':[],'updatedAt':100},runner,port=0)
    def tearDown(self):self.phone.close();self.directory.cleanup()
    def request(self,path,method='GET',body=None,cookie=None,origin=None):
        c=http.client.HTTPConnection('127.0.0.1',self.phone.port)
        headers={'Host':'demo.private.ts.net:8443','X-Motchi-Phone':'1'}
        if cookie:headers['Cookie']=cookie
        if origin:headers['Origin']=origin
        if body is not None:headers['Content-Type']='application/json'
        c.request(method,path,json.dumps(body) if body is not None else None,headers)
        r=c.getresponse();out=(r.status,r.getheaders(),r.read());c.close();return out
    def test_pair_revoke_and_forbid_work(self):
        data=self.phone.connect();self.assertEqual(self.phone.server.server_address[0],'127.0.0.1')
        self.assertNotIn(data['code'],data['url'])
        self.assertEqual(self.request('/api/status')[0],401)
        result=self.request('/api/pair','POST',{'code':data['code']},origin=data['url'])
        self.assertEqual(result[0],200)
        cookie=dict(result[1])['Set-Cookie'];self.assertIn('Secure; HttpOnly; SameSite=Strict',cookie)
        self.assertEqual(self.request('/api/status',cookie=cookie)[0],200)
        self.assertEqual(self.request('/api/pair','POST',{'code':data['code']},origin=data['url'])[0],400)
        self.assertEqual(self.request('/api/operations','POST',{},cookie=cookie,origin=data['url'])[0],404)
        self.assertEqual(self.request('/api/pair','POST',{'code':data['code']},origin='https://evil.example')[0],403)
        self.phone.revoke(self.phone.info()['devices'][0]['id'])
        self.assertEqual(self.request('/api/status',cookie=cookie)[0],401)
    def test_expiry_and_durable_revocation(self):
        data=self.phone.connect()
        with patch('phone_status.time.time',return_value=10**12):
            with self.assertRaises(ValueError):self.phone.pair(data['code'],'phone')
        self.assertEqual(self.phone.info()['devices'],[])
    def test_preserves_existing_tunnel_and_rejects_funnel(self):
        for config in ({'AllowFunnel':{'demo.private.ts.net:443':True}},
                       {'Web':{'demo.private.ts.net:8443':{'Handlers':{'/':{'Proxy':'http://127.0.0.1:9000'}}}}}):
            self.config=config
            with self.assertRaises(ValueError):self.phone.connect()
            self.assertFalse(self.phone.server)
            self.assertFalse(any('--bg' in c for c in self.calls))
    def test_projection_does_not_disclose_paths_history_or_permissions(self):
        p={'id':'p','name':'Demo','cwd':'/private','chats':[{'text':'private transcript'}],
           'attention':[{'reason':'private approval'}],'comments':['private'],
           'progress':{'total':0,'completed':0},'overallProgress':{'total':2,'completed':1,
           'tasks':[{'title':'Remaining','done':False,'evidence':'private quote'}]}}
        result=project_status({'projects':[p]});encoded=json.dumps(result)
        self.assertNotIn('private',encoded);self.assertFalse(result['projects'][0]['progress']['known'])
        self.assertTrue(result['projects'][0]['overall']['known'])
    def test_restarts_only_previously_enabled_listener(self):
        self.phone.resume();self.assertFalse(self.phone.server)
        self.phone.connect();self.phone.close()
        self.phone=PhoneStatus(self.directory.name,lambda:{'projects':[]},port=0)
        self.phone.resume();self.assertTrue(self.phone.server)

if __name__=='__main__':unittest.main()
