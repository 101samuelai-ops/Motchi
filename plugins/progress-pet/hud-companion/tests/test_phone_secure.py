import copy
import hashlib
import http.client
import json
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'
sys.path.insert(0,str(SCRIPTS))
import phone_secure as secure
from phone_status import PhoneStatus


class Control:
    voice_active=False
    def __init__(self):self.calls=[]
    def state(self):return {'chats':[],'limits':'Fixture quota unknown'}
    def submit(self,identity,body,permitted):
        permitted();self.calls.append((identity,body));return {'operation':body['operation'],'state':'working'}
    def transcribe(self,identity,audio,permitted):
        permitted();self.calls.append(len(audio));return 'Fixture transcript'


class SecurePhoneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build=tempfile.TemporaryDirectory()
        cls.helper=Path(cls.build.name)/'PhoneCrypto'
        subprocess.run(['swiftc',str(SCRIPTS/'PhoneCrypto.swift'),'-o',str(cls.helper)],check=True,capture_output=True)
        cls.crypto_patch=patch.object(secure,'HELPER',cls.helper);cls.crypto_patch.start()
    @classmethod
    def tearDownClass(cls):cls.crypto_patch.stop();cls.build.cleanup()
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.control=Control()
        self.phone=PhoneStatus(self.tmp.name,lambda:{'projects':[]},port=0,control=self.control)
        self.phone.connect('control')
    def tearDown(self):self.phone.close();self.tmp.cleanup()
    def invitation(self,scope='control'):
        return self.phone.secure.invite(scope)
    def packet(self,credentials,path='/api/pair',body=None,method='POST',identity=None):
        return secure.seal(secure.decode(credentials['key']),credentials['channel'],
            dict(id=identity or str(uuid.uuid4()),at=time.time(),method=method,path=path,body=body or {'name':'Fixture phone'}))
    def exchange(self,credentials,packet):
        reply=self.phone.secure.handle(packet)
        return secure.unseal(secure.decode(credentials['key']),reply,'response',packet['nonce'])
    def pair(self,scope='control'):
        invitation=self.invitation(scope);packet=self.packet(invitation)
        return self.exchange(invitation,packet)['body']
    def test_exact_duplicate_pair_and_action_return_receipt_without_second_device_or_dispatch(self):
        invite=self.invitation();packet=self.packet(invite)
        first=self.phone.secure.handle(packet)
        self.assertEqual(self.phone.secure.handle(packet),first)
        device=secure.unseal(secure.decode(invite['key']),first,'response',packet['nonce'])['body']
        self.assertEqual(len(self.phone.info()['devices']),1)
        with self.assertRaises(ValueError):self.phone.secure.handle(self.packet(invite))
        action=self.packet(device,'/api/control',{'operation':'operation-123','kind':'send','text':'fixture'})
        receipt=self.phone.secure.handle(action)
        self.assertEqual(self.phone.secure.handle(action),receipt)
        self.assertEqual(len(self.control.calls),1)
    def test_tamper_wrong_direction_and_response_request_binding_fail(self):
        invite=self.invitation();packet=self.packet(invite)
        tampered=copy.deepcopy(packet);raw=bytearray(secure.decode(tampered['ciphertext']));raw[3]^=1;tampered['ciphertext']=secure.encode(raw)
        with self.assertRaises(ValueError):self.phone.secure.handle(tampered)
        response=self.phone.secure.handle(packet)
        with self.assertRaises(ValueError):secure.unseal(secure.decode(invite['key']),response,'response','different-nonce')
        with self.assertRaises(ValueError):secure.unseal(secure.decode(invite['key']),response,'request')
        self.assertEqual(self.control.calls,[])
    def test_status_scope_cannot_send_and_revocation_invalidates_encrypted_device(self):
        device=self.pair('status')
        denied=self.exchange(device,self.packet(device,'/api/control',{'operation':'operation-123'}))
        self.assertEqual(denied['status'],400);self.assertEqual(self.control.calls,[])
        self.phone.revoke(device['channel'])
        with self.assertRaises(ValueError):self.phone.secure.handle(self.packet(device,'/api/status',method='GET'))
    def test_changed_content_with_same_identity_and_stale_clock_do_not_dispatch(self):
        device=self.pair();packet=self.packet(device,'/api/control',{'operation':'operation-123'},identity='stable-id-123')
        self.phone.secure.handle(packet)
        with self.assertRaises(ValueError):self.phone.secure.handle(self.packet(device,'/api/control',{'operation':'operation-456'},identity='stable-id-123'))
        with patch('phone_secure.time.time',return_value=time.time()+500):
            with self.assertRaises(ValueError):self.phone.secure.handle(packet)
        self.assertEqual(len(self.control.calls),1)
    def test_restart_keeps_device_scope_and_request_receipt(self):
        device=self.pair();packet=self.packet(device,'/api/control',{'operation':'operation-123'})
        receipt=self.phone.secure.handle(packet);self.phone.close()
        self.phone=PhoneStatus(self.tmp.name,lambda:{'projects':[]},port=0,control=self.control)
        self.assertEqual(self.phone.secure.handle(packet),receipt)
        self.assertEqual(len(self.control.calls),1)
        self.assertEqual(self.phone.info()['devices'][0]['scope'],'control')
    def test_expired_invitation_never_creates_device(self):
        invite=self.invitation();packet=self.packet(invite)
        with patch('phone_secure.time.time',return_value=time.time()+301):
            with self.assertRaises(ValueError):self.phone.secure.handle(packet)
        self.assertEqual(self.phone.info()['devices'],[])
    def test_nonfinite_timestamp_cannot_bypass_request_expiry(self):
        device=self.pair()
        for value in (float('nan'),float('inf'),-float('inf')):
            packet=secure.seal(secure.decode(device['key']),device['channel'],dict(id=str(uuid.uuid4()),at=value,
                method='POST',path='/api/control',body={'operation':'operation-123'}))
            with self.assertRaises(ValueError):self.phone.secure.handle(packet)
        self.assertEqual(self.control.calls,[])
    def test_maximum_recording_fits_the_encrypted_http_envelope(self):
        device=self.pair();audio=b'\x00'*1_920_044
        packet=self.packet(device,'/api/transcribe',{'audio':secure.encode(audio)})
        self.assertLess(len(json.dumps(packet).encode()),secure.MAX_PACKET)
        self.assertEqual(self.exchange(device,packet)['body']['text'],'Fixture transcript')
        self.assertEqual(self.control.calls,[len(audio)])
    def test_stalled_plain_tcp_client_does_not_block_a_pinned_tls_client(self):
        stalled=socket.create_connection(('127.0.0.1',self.phone.port),timeout=2)
        self.addCleanup(stalled.close)
        context=ssl.create_default_context(cafile=str(Path(self.tmp.name)/'phone-tls.pem'));context.check_hostname=False
        conn=http.client.HTTPSConnection('127.0.0.1',self.phone.port,context=context,timeout=2)
        self.addCleanup(conn.close);conn.connect()
        self.assertEqual(hashlib.sha256(conn.sock.getpeercert(binary_form=True)).hexdigest(),self.phone.fingerprint)
        invitation=self.invitation();packet=self.packet(invitation)
        conn.request('POST','/v1/phone',json.dumps(packet),{'Content-Type':'application/json'})
        response=conn.getresponse();self.assertEqual(response.status,200)
        self.assertTrue(secure.unseal(secure.decode(invitation['key']),json.loads(response.read()),'response',packet['nonce'])['body']['paired'])
    def test_native_crypto_matches_independent_android_vectors(self):
        for vector in json.loads(Path(__file__).with_name('phone-crypto-vectors.json').read_text()):
            output=secure.crypt('seal',secure.decode(vector['key']),secure.decode(vector['nonce']),
                vector['plaintext'].encode(),vector['aad'],vector['direction'])
            self.assertEqual(secure.encode(output),vector['ciphertext'])
    def test_expiry_during_decryption_cannot_consume_invitation(self):
        invitation=self.invitation();packet=self.packet(invitation);now=[time.time()]
        original=secure.unseal
        def slow(*args,**kwargs):
            value=original(*args,**kwargs);now[0]+=301;return value
        with patch('phone_secure.unseal',side_effect=slow),patch('phone_secure.time.time',side_effect=lambda:now[0]):
            response=self.phone.secure.handle(packet)
        self.assertEqual(secure.unseal(secure.decode(invitation['key']),response,'response',packet['nonce'])['status'],400)
        self.assertEqual(self.phone.info()['devices'],[])
    def test_revocation_during_read_does_not_return_chat_data(self):
        device=self.pair()
        def read():self.phone.revoke(device['channel']);return {'private':'chat words'}
        self.control.state=read
        result=self.exchange(device,self.packet(device,'/api/control',method='GET'))
        self.assertEqual(result['status'],400);self.assertNotIn('chat words',json.dumps(result))
    def test_public_install_qr_codes_exclude_pairing_secrets(self):
        saved_control=self.phone.control
        self.phone.control=None
        try:
            with patch('phone_relay.RelayConnection'):
                self.phone.configure_relay('https://relay.example.com','e'*40)
        finally:
            self.phone.control=saved_control
        self.phone.configure_distribution('https://github.com/101samuelai-ops/Motchi/releases/latest/download/motchi-phone.apk')
        info=self.phone.info()
        self.assertTrue(info['distribution']['android']['installQR'].startswith('data:image/png;base64,'))
        self.assertTrue(info['distribution']['apple']['webInstallQR'].startswith('data:image/png;base64,'))
        self.assertNotIn('#',info['distribution']['android']['downloadUrl'])
        self.assertNotIn('#',info['distribution']['apple']['webInstallUrl'])


if __name__=='__main__':unittest.main()
