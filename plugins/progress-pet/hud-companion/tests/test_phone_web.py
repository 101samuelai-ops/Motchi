"""Phone browser trust boundary and uploaded-audio regression tests. No live agents."""
import http.client,io,json,sys,tempfile,threading,time,unittest,wave
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from phone_status import PhoneStatus
from phone_control import PhoneControl

def audio(rate=16000,frames=2000):
    out=io.BytesIO()
    with wave.open(out,'wb') as wav:
        wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(rate);wav.writeframes(b'\x01\x00'*frames)
    return out.getvalue()

class WebTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.control=Mock();self.control.state.return_value={'chats':[]};self.control.transcribe.return_value='Fixture transcript'
        def runner(*args):return json.dumps({'BackendState':'Running','Self':{'DNSName':'demo.private.ts.net.'}} if args[0]=='status' else {})
        self.phone=PhoneStatus(self.tmp.name,lambda:{'projects':[]},runner,0,self.control);self.origin=self.phone.connect('control')['url']
    def tearDown(self):self.phone.close();self.tmp.cleanup()
    def request(self,path,body=None,cookie=None,**extra):
        conn=http.client.HTTPConnection('127.0.0.1',self.phone.port,timeout=5)
        headers={'Host':self.origin[8:],'Origin':self.origin,'X-Motchi-Phone':'1'}
        if cookie:headers['Cookie']=cookie
        if body is not None:
            headers['Content-Type']='audio/wav' if isinstance(body,bytes) else 'application/json'
            if not isinstance(body,bytes):body=json.dumps(body)
        headers.update(extra);conn.request('POST' if body is not None else 'GET',path,body,headers)
        response=conn.getresponse();result=response.status,dict(response.getheaders()),response.read();conn.close();return result
    def pair(self,scope='control'):
        code=self.phone.connect(scope)['code'];return self.request('/api/pair',{'code':code,'client':'browser'})
    def test_browser_cookie_no_token_and_scope_isolation(self):
        code=self.phone.connect('status')['code'];rejected=self.request('/api/pair',{'code':code,'client':'browser'});self.assertEqual(rejected[0],400)
        token=self.phone.pair(code,'old status phone');self.assertIsNone(self.phone.control_identity(token))
        result=self.pair();self.assertEqual(result[0],200);self.assertNotIn('token',json.loads(result[2]))
        cookie=result[1]['Set-Cookie'];self.assertTrue(cookie.startswith('__Secure-motchi_control='));self.assertIn('Secure; HttpOnly; SameSite=Strict; Path=/api',cookie)
        self.assertEqual(self.request('/api/control',cookie=cookie)[0],200)
        self.assertEqual(self.request('/api/control',cookie='motchi_phone='+token)[0],401)
        self.assertEqual(self.request('/api/control',cookie=cookie,Authorization='invalid')[0],401)
        self.phone.revoke(json.loads(result[2])['device']);self.assertEqual(self.request('/api/control',cookie=cookie)[0],401)
    def test_microphone_only_on_phone_page_and_private_no_cache(self):
        for path in ['/','/phone/','/phone/app.js','/phone/voice.js','/phone/manifest.webmanifest','/phone/icon-192.png','/phone/sw.js']:
            status,headers,body=self.request(path);self.assertEqual(status,200,path);self.assertEqual(headers['Cache-Control'],'no-store');self.assertNotIn('unsafe-inline',headers['Content-Security-Policy'])
            if path=='/phone/':self.assertIn('microphone=(self)',headers['Permissions-Policy'])
            if path=='/':self.assertIn('microphone=()',headers['Permissions-Policy'])
        self.assertEqual(self.request('/phone/../phone_control.py')[0],404)
    def test_cross_origin_and_auth_fail_before_audio_is_read(self):
        cookie=self.pair()[1]['Set-Cookie']
        self.assertEqual(self.request('/api/transcribe',audio())[0],401)
        self.assertEqual(self.request('/api/transcribe',audio(),cookie,Origin='https://evil.example')[0],403)
        self.assertEqual(self.request('/api/transcribe',audio(),cookie,**{'Sec-Fetch-Site':'cross-site'})[0],403)
        self.assertEqual(self.request('/api/transcribe',audio(),cookie,**{'X-Motchi-Phone':'0'})[0],401)
        self.control.transcribe.assert_not_called()
        self.assertEqual(self.request('/api/transcribe',audio(),cookie)[0],200)
        self.assertEqual(self.control.transcribe.call_count,1);self.control.submit.assert_not_called()
    def test_revoked_upload_cannot_return_transcript(self):
        result=self.pair();cookie=result[1]['Set-Cookie'];device=json.loads(result[2])['device']
        def recognize(*args):self.phone.revoke(device);return 'private words'
        self.control.transcribe.side_effect=recognize
        status,_,body=self.request('/api/transcribe',audio(),cookie);self.assertEqual(status,400);self.assertNotIn(b'private words',body)
    def test_native_bearer_still_supported(self):
        token=self.phone.pair(self.phone.connect('control')['code'],'Android app')
        self.assertEqual(self.request('/api/control',Authorization='Bearer '+token)[0],200)

class LocalVoiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.bridge=Mock();self.portal=self.bridge.android_portal;self.portal.speech_lock=threading.Lock();self.portal.qwen.recognize.return_value=' local fixture '
        self.control=PhoneControl(self.bridge,self.tmp.name)
    def tearDown(self):self.control.db.close();self.tmp.cleanup()
    def test_local_engine_only_no_capture_dispatch_or_disk_audio(self):
        before=set(Path(self.tmp.name).iterdir());result=self.control.transcribe('phone',audio(),lambda:None)
        self.assertEqual(result,'local fixture');self.portal.local_transcribe.assert_not_called();self.portal.voice_transcribe.assert_not_called();self.bridge.ask.assert_not_called();self.bridge.handle_action.assert_not_called();self.bridge.hud_conversation.reply.assert_not_called()
        self.assertEqual(set(Path(self.tmp.name).iterdir()),before);self.assertEqual(self.control.db.execute('select count(*) from operations').fetchone()[0],0)
    def test_invalid_truncated_and_overlong_recordings_rejected(self):
        for recording in [b'bad',audio(48000),audio(frames=960001),audio()[:-10],audio(frames=5)]:
            with self.assertRaises(ValueError):self.control.transcribe('phone',recording,lambda:None)
        self.portal.qwen.recognize.assert_not_called()
    def test_revocation_and_slot_release(self):
        def refused():raise ValueError('revoked')
        with self.assertRaisesRegex(ValueError,'revoked'):self.control.transcribe('phone',audio(),refused)
        self.portal.qwen.recognize.assert_not_called()
        self.portal.qwen.recognize.side_effect=ValueError('unavailable')
        with self.assertRaisesRegex(ValueError,'unavailable'):self.control.transcribe('phone',audio(),lambda:None)
        self.assertTrue(self.control.voice_slot.acquire(False));self.control.voice_slot.release()
    def test_single_transcription_and_rate_limit(self):
        self.control.voice_slot.acquire()
        with self.assertRaisesRegex(ValueError,'Another recording'):self.control.transcribe('phone',audio(),lambda:None)
        self.control.voice_slot.release()
        for _ in range(6):self.control.transcribe('phone',audio(),lambda:None)
        with self.assertRaisesRegex(ValueError,'wait a minute'):self.control.transcribe('phone',audio(),lambda:None)

if __name__=='__main__':unittest.main()
