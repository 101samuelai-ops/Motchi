"""Real HTTP relay and outbound Mac client. Only isolated status fixtures."""
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import uuid
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'skills/completion-pet/scripts'))
spec=importlib.util.spec_from_file_location('relay_server',ROOT/'relay/server.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
from phone_relay import RelayConnection
import phone_secure as secure
from phone_status import PhoneStatus


class RelayTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.relay=module.Relay(Path(self.tmp.name)/'relay.sqlite3','e'*40,wait=.1,deadline=2)
        self.host='a'*32;self.token='t'*40
        self.relay.register({'hostId':self.host,'enrollment':'e'*40},self.token)
    def tearDown(self):self.relay.db.close();self.tmp.cleanup()
    def packet(self):return {'version':1,'channel':'b'*32,'nonce':'opaque-nonce','ciphertext':'opaque-ciphertext'}
    def test_wrong_host_cannot_poll_complete_or_replace_registration(self):
        with self.assertRaises(PermissionError):self.relay.poll(self.host,'wrong')
        with self.assertRaises(PermissionError):self.relay.complete(self.host,'wrong',{'id':'whatever'})
        with self.assertRaises(ValueError):self.relay.register({'hostId':self.host,'enrollment':'e'*40},'other-token'*4)
        with self.assertRaises(ValueError):self.relay.register({'hostId':'c'*32,'enrollment':'wrong'},self.token)
    def test_two_requests_are_polled_individually_and_completed_only_for_exact_host(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(self.relay.request,self.host,self.packet())
            second=pool.submit(self.relay.request,self.host,self.packet())
            jobs=[]
            for _ in range(20):
                response=self.relay.poll(self.host,self.token)
                self.assertLessEqual(len(response['requests']),1)
                jobs.extend(response['requests'])
                if len(jobs)==2:break
            self.assertEqual(len(jobs),2)
            for job in jobs:self.relay.complete(self.host,self.token,{'id':job['id'],'packet':self.packet()})
            self.assertEqual(first.result(),self.packet());self.assertEqual(second.result(),self.packet())
            self.assertEqual(self.relay.jobs,{})
    def test_http_bridge_delivers_only_opaque_packets_and_keeps_host_polls_unthrottled(self):
        http=module.server(self.relay,('127.0.0.1',0))
        thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
        origin='http://127.0.0.1:'+str(http.server_port)
        def post(path,body,token=None):
            headers={'Content-Type':'application/json'}
            if token:headers['Authorization']='Bearer '+token
            req=urllib.request.Request(origin+path,json.dumps(body).encode(),headers)
            with urllib.request.urlopen(req,timeout=4) as response:return json.load(response)
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                pending=pool.submit(post,'/v1/request/'+self.host,self.packet())
                for _ in range(20):
                    req=urllib.request.Request(origin+'/v1/hosts/'+self.host+'/poll',headers={'Authorization':'Bearer '+self.token})
                    with urllib.request.urlopen(req,timeout=2) as response:jobs=json.load(response)['requests']
                    if jobs:break
                self.assertEqual(jobs[0]['packet'],self.packet())
                post('/v1/hosts/'+self.host+'/complete',dict(id=jobs[0]['id'],packet=self.packet()),self.token)
                self.assertEqual(pending.result(),self.packet())
            for _ in range(180):self.relay.limited('127.0.0.1')
            req=urllib.request.Request(origin+'/v1/hosts/'+self.host+'/poll',headers={'Authorization':'Bearer '+self.token})
            with urllib.request.urlopen(req,timeout=2) as response:self.assertEqual(response.status,200)
        finally:http.shutdown();http.server_close();thread.join()


class FixtureControl:
    """Records isolated dispatches; it has no agent client or microphone."""
    voice_active=False
    def __init__(self):
        self.calls=[];self.reads=0;self.block_operation=None
        self.entered=threading.Event();self.release=threading.Event()
    def state(self):
        self.reads+=1
        return {'chats':[{'id':'chat-original','questions':[{'id':'question-original',
            'question':'Fixture question, never sent to an agent.','canReply':True}]}],
            'limits':'Fixture limit unknown','read':self.reads}
    def submit(self,identity,body,permitted):
        permitted();self.calls.append((identity,body))
        if body['operation']==self.block_operation:
            self.entered.set()
            if not self.release.wait(4):raise ValueError('Fixture dispatch was not released.')
        permitted()
        return {'operation':body['operation'],'state':'uncertain',
                'result':{'text':'Fixture receipt retained; do not replay.'}}


class SecureRelayIntegrationTests(unittest.TestCase):
    """Real outbound client, encrypted handler and loopback-only HTTP relay."""
    @classmethod
    def setUpClass(cls):
        cls.build=tempfile.TemporaryDirectory();cls.helper=Path(cls.build.name)/'PhoneCrypto'
        scripts=ROOT.parent/'skills/completion-pet/scripts'
        subprocess.run(['swiftc',str(scripts/'PhoneCrypto.swift'),'-o',str(cls.helper)],check=True,capture_output=True)
        cls.crypto_patch=patch.object(secure,'HELPER',cls.helper);cls.crypto_patch.start()
    @classmethod
    def tearDownClass(cls):cls.crypto_patch.stop();cls.build.cleanup()
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();root=Path(self.tmp.name)
        self.relay=module.Relay(root/'relay.sqlite3','e'*40,wait=.05,deadline=3)
        self.http=module.server(self.relay,('127.0.0.1',0))
        self.http_thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.http_thread.start()
        self.origin='http://127.0.0.1:'+str(self.http.server_port)
        self.control=FixtureControl()
        self.phone=PhoneStatus(root/'phone',lambda:{'projects':[]},port=0,control=self.control)
        # Only the loopback relay transport is started. No direct TLS listener,
        # real account, pairing database or deployment URL is touched.
        self.phone.relay_url=self.origin
        with self.phone.lock,self.phone.db:
            self.phone.db.execute("INSERT INTO config VALUES ('relayEnrollment',?)",('e'*40,))
        self.phone.start_remote();self.wait_connected()
    def tearDown(self):
        self.control.release.set();self.phone.close()
        self.http.shutdown();self.http.server_close();self.http_thread.join()
        self.relay.db.close();self.tmp.cleanup()
    def wait_connected(self):
        deadline=time.monotonic()+4
        while not self.phone.remote.connected and time.monotonic()<deadline:time.sleep(.01)
        self.assertTrue(self.phone.remote.connected,self.phone.remote.issue)
        self.assertIsInstance(self.phone.remote,RelayConnection)
    def packet(self,credentials,path='/api/pair',body=None,method='POST'):
        return secure.seal(secure.decode(credentials['key']),credentials['channel'],
            dict(id=str(uuid.uuid4()),at=time.time(),method=method,path=path,
                 body={'name':'Isolated relay fixture'} if path=='/api/pair' else body))
    def post(self,packet):
        raw=json.dumps(packet).encode()
        self.assertEqual(set(packet),{'version','channel','nonce','ciphertext'})
        self.assertNotIn(b'Fixture question',raw);self.assertNotIn(b'question-original',raw)
        request=urllib.request.Request(self.origin+'/v1/request/'+self.phone.secure.host_id,
            raw,{'Content-Type':'application/json'})
        with urllib.request.urlopen(request,timeout=5) as response:return json.load(response)
    def opened(self,credentials,packet,response):
        result=secure.unseal(secure.decode(credentials['key']),response,'response',packet['nonce'])
        request=secure.unseal(secure.decode(credentials['key']),packet)
        self.assertEqual(result['id'],request['id']);self.assertEqual(result['status'],200)
        return result['body']
    def pair(self):
        invitation=self.phone.secure.invite('control');packet=self.packet(invitation)
        response=self.post(packet)
        return invitation,packet,response,self.opened(invitation,packet,response)
    def reconnect(self):
        previous=self.phone.remote;token=previous.token
        previous.close();self.assertFalse(previous.thread.is_alive())
        self.phone.remote=None;self.phone.start_remote();self.wait_connected()
        self.assertIsNot(self.phone.remote,previous);self.assertEqual(self.phone.remote.token,token)
        with self.phone.lock:
            self.assertIsNone(self.phone.db.execute("SELECT value FROM config WHERE key='relayEnrollment'").fetchone())
    def test_encrypted_pair_read_and_exact_receipts_survive_reconnect_without_dispatch_replay(self):
        invitation,pair_packet,pair_response,device=self.pair()
        self.assertTrue(device['paired']);self.assertEqual(device['scope'],'control')
        self.assertEqual(self.post(pair_packet),pair_response)
        self.assertEqual(len(self.phone.info()['devices']),1)
        read=self.packet(device,'/api/control',method='GET');read_response=self.post(read)
        state=self.opened(device,read,read_response)
        self.assertEqual(state['device'],device['channel'])
        self.assertEqual(state['chats'][0]['questions'][0]['id'],'question-original')
        self.assertEqual(self.post(read),read_response);self.assertEqual(self.control.reads,1)
        body={'operation':str(uuid.uuid4()),'kind':'answer','selection':'chat-original',
              'questionId':'question-original','text':'Isolated fixture answer'}
        action=self.packet(device,'/api/control',body);response=self.post(action)
        self.assertEqual(self.opened(device,action,response)['state'],'uncertain')
        self.assertEqual(self.post(action),response)
        self.assertEqual(self.control.calls,[(device['channel'],body)])
        self.reconnect()
        # Recreate the encrypted handler as well: receipts belong to its durable
        # database, not the lifetime of a relay worker or SecurePhone object.
        self.phone.secure=secure.SecurePhone(self.phone)
        self.assertEqual(self.post(action),response)
        self.assertEqual(self.post(pair_packet),pair_response)
        self.assertEqual(self.post(read),read_response)
        self.assertEqual(self.control.calls,[(device['channel'],body)])
        self.assertEqual(self.control.reads,1);self.assertEqual(len(self.phone.info()['devices']),1)
        fresh_read=self.packet(device,'/api/control',method='GET')
        self.assertEqual(self.opened(device,fresh_read,self.post(fresh_read))['read'],2)
        with self.relay.lock:self.assertEqual(self.relay.jobs,{})
    def test_disconnect_after_dispatch_keeps_encrypted_receipt_for_exact_retry(self):
        _,_,_,device=self.pair();operation=str(uuid.uuid4());self.control.block_operation=operation
        body={'operation':operation,'kind':'send','selection':'chat-original','text':'Isolated delayed fixture'}
        action=self.packet(device,'/api/control',body)
        with ThreadPoolExecutor(max_workers=1) as clients:
            first=clients.submit(self.post,action)
            try:
                self.assertTrue(self.control.entered.wait(2),'Encrypted request did not reach the fixture dispatcher.')
                previous=self.phone.remote
                previous.close(wait=False)  # The in-flight fixture finishes and saves its response.
                self.control.release.set();previous.close()
                self.assertFalse(previous.thread.is_alive())
                request=secure.unseal(secure.decode(device['key']),action)
                with self.phone.lock:
                    saved=self.phone.db.execute('SELECT response FROM secure_receipts WHERE channel=? AND id=?',
                        (device['channel'],request['id'])).fetchone()[0]
                self.assertIsNotNone(saved,'Dispatch must retain its encrypted response even if relay completion is lost.')
                self.phone.remote=None;self.phone.start_remote();self.wait_connected()
                response=self.post(action)
                self.assertEqual(response,json.loads(saved))
                self.assertEqual(self.opened(device,action,response)['state'],'uncertain')
                self.assertEqual(self.control.calls,[(device['channel'],body)])
                with self.assertRaises(urllib.error.HTTPError) as error:first.result(timeout=4)
                self.assertEqual(error.exception.code,504)
                self.assertIn('Delivery is unconfirmed',error.exception.read().decode())
                with self.relay.lock:self.assertEqual(self.relay.jobs,{})
            finally:self.control.release.set()


if __name__=='__main__':unittest.main()
