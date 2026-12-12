import http.client
import hashlib
import json
from pathlib import Path
import ssl
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from phone_status import ANDROID_APK_URL, PhoneStatus, project_status

def tls_context(root):
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cafile=str(Path(root)/'phone-tls.pem'))
    # The fixture connects over loopback but trusts only this server's exact
    # private certificate, matching the paired client's certificate pin.
    context.check_hostname=False
    return context

class PhoneTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.calls=[]
        def runner(*args):
            self.calls.append(args)
            raise AssertionError('Direct phone pairing must not call a tunnel command')
        self.phone=PhoneStatus(self.directory.name,lambda:{'projects':[],'updatedAt':100},runner,port=0)
    def tearDown(self):self.phone.close();self.directory.cleanup()
    def request(self,path,method='GET',body=None,cookie=None,origin=None):
        c=http.client.HTTPSConnection('127.0.0.1',self.phone.port,timeout=5,context=tls_context(self.directory.name))
        headers={'Host':self.phone.origin[8:],'X-Motchi-Phone':'1'}
        if cookie:headers['Cookie']=cookie
        if origin:headers['Origin']=origin
        if body is not None:headers['Content-Type']='application/json'
        c.request(method,path,json.dumps(body) if body is not None else None,headers)
        r=c.getresponse();out=(r.status,r.getheaders(),r.read());c.close();return out
    def test_pair_revoke_and_forbid_work(self):
        data=self.phone.connect();self.assertEqual(self.phone.server.server_address[0],'0.0.0.0')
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
    def test_direct_tls_has_a_private_certificate_without_a_tunnel_command(self):
        data=self.phone.connect();root=Path(self.directory.name)
        certificate=ssl.PEM_cert_to_DER_cert((root/'phone-tls.pem').read_text())
        self.assertEqual(data['certificateSHA256'],hashlib.sha256(certificate).hexdigest())
        self.assertEqual((root/'phone-tls.pem').stat().st_mode&0o777,0o600)
        self.assertEqual((root/'phone-tls.key').stat().st_mode&0o777,0o600)
        self.assertEqual(self.request('/api/status')[0],401)
        self.assertEqual(self.calls,[])
    def test_untrusted_certificate_and_plaintext_requests_are_rejected(self):
        self.phone.connect()
        untrusted=http.client.HTTPSConnection('127.0.0.1',self.phone.port,timeout=5,context=ssl.create_default_context())
        try:
            with self.assertRaises(ssl.SSLCertVerificationError):untrusted.request('GET','/api/status')
        finally:untrusted.close()
        plain=http.client.HTTPConnection('127.0.0.1',self.phone.port,timeout=5)
        try:
            with self.assertRaises((ConnectionResetError,http.client.RemoteDisconnected,BrokenPipeError)):
                plain.request('GET','/api/status',headers={'Host':self.phone.origin[8:]});plain.getresponse()
        finally:plain.close()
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
        data=self.phone.connect();fingerprint=data['certificateSHA256'];token=self.phone.pair(data['code'],'retained status phone');identity=self.phone.info()['devices'][0]['id'];self.phone.close()
        self.phone=PhoneStatus(self.directory.name,lambda:{'projects':[]},port=0)
        self.phone.resume();self.assertTrue(self.phone.server);self.assertEqual(self.phone.info()['certificateSHA256'],fingerprint)
        self.assertTrue(self.phone.authenticated(token));self.assertIsNone(self.phone.control_identity(token))
        self.phone.revoke(identity);self.phone.close()
        self.phone=PhoneStatus(self.directory.name,lambda:{'projects':[]},port=0)
        self.phone.resume();self.assertFalse(self.phone.authenticated(token));self.assertEqual(self.phone.info()['certificateSHA256'],fingerprint)

    def test_distribution_metadata_exposes_public_install_and_separates_it_from_secret_invites(self):
        initial=self.phone.info()
        self.assertTrue(initial['distribution']['android']['configured'])
        self.assertEqual(initial['distribution']['android']['downloadUrl'],ANDROID_APK_URL)
        self.assertEqual(initial['distribution']['android']['installUrl'],ANDROID_APK_URL)
        self.assertIsNone(initial['distribution']['android']['installQR'])
        self.assertFalse(initial['distribution']['apple']['nativeConfigured'])
        self.assertFalse(initial['distribution']['apple']['webInstallAvailable'])
        self.assertIsNone(initial['distribution']['apple']['webInstallUrl'])
        self.assertEqual(initial['distribution']['apple']['sourceUrl'],'https://github.com/101samuelai-ops/Motchi')
        for bad in ('http://example.com/app.apk','https://localhost/app.apk','https://127.0.0.1/app.apk','https://example.com/app.apk#secret','https://example.com/app.apk?token=1','https://user:pass@example.com/app.apk','https://example.com'):
            with self.assertRaises(ValueError):self.phone.configure_distribution(bad)
        apk_url=ANDROID_APK_URL
        configured=self.phone.configure_distribution(apk_url)
        self.assertTrue(configured['distribution']['android']['configured'])
        self.assertEqual(configured['distribution']['android']['downloadUrl'],apk_url)
        self.assertFalse(configured['distribution']['android']['requiresRepoSignIn'])
        self.assertNotIn('#',configured['distribution']['android']['downloadUrl'])
        self.phone.close()
        self.phone=PhoneStatus(self.directory.name,lambda:{'projects':[]},port=0)
        reloaded=self.phone.info()
        self.assertEqual(reloaded['distribution']['android']['downloadUrl'],apk_url)
        cleared=self.phone.configure_distribution('')
        self.assertTrue(cleared['distribution']['android']['configured'])
        self.assertEqual(cleared['distribution']['android']['downloadUrl'],ANDROID_APK_URL)

    def test_relay_config_exposes_secret_free_safari_install_url_and_device_expiry(self):
        relay_info=self.phone.configure_relay('https://relay.example.com','e'*40)
        self.assertTrue(relay_info['distribution']['apple']['webInstallAvailable'])
        self.assertEqual(relay_info['distribution']['apple']['webInstallUrl'],'https://relay.example.com/phone/')
        self.assertNotIn('#',relay_info['distribution']['apple']['webInstallUrl'])
        self.assertFalse(relay_info['distribution']['apple']['nativeConfigured'])
        self.phone.control=Mock()
        with patch('phone_relay.RelayConnection'):
            data=self.phone.connect('control')
        self.assertTrue(data['pairingLink'].startswith('motchi://pair#'))
        self.assertTrue(data['webPairingLink'].startswith('https://relay.example.com/phone/#'))
        self.phone.pair(data['code'],'My iPad')
        devices=self.phone.info()['devices']
        self.assertEqual(len(devices),1)
        self.assertEqual(devices[0]['scope'],'control')
        self.assertGreater(devices[0]['expires'],1000)

if __name__=='__main__':unittest.main()
