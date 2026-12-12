import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from account_connections import AccountConnections,account_environment,quota_windows
from hud_settings import SettingsServer

class Fake:
    instances=[]
    def __init__(self,command,event,disconnected,**kw):
        self.command,self.event,self.kw=command,event,kw;self.closed=False;self.calls=[];self.signed=False;Fake.instances.append(self)
    def call(self,name,params,**kw):
        self.calls.append((name,params))
        if name=='account/login/start': return {'loginId':'fixture-login','authUrl':'https://auth.openai.com/authorize?state=fixture'}
        if name=='account/logout':self.signed=False;return {}
        if name=='account/read':return {'account':{'type':'chatgpt','planType':'free','email':'fixture@example.invalid'} if self.signed else None}
        if name=='account/rateLimits/read': return {'rateLimits':{'primary':{'usedPercent':25,'windowDurationMins':300,'resetsAt':12345}}}
        return {}
    def close(self):self.closed=True

class AccountsTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.manager=AccountConnections('/fixture/codex',self.root,Fake)
    def tearDown(self):self.manager.close();self.temp.cleanup()
    def settle(self):
        until=time.monotonic()+2
        while self.manager.busy and time.monotonic()<until:time.sleep(.005)
        self.assertFalse(self.manager.busy);return self.manager.snapshot()
    def login(self):
        self.manager.start_login();self.settle();conn=self.manager.connection;conn.signed=True
        conn.event({'method':'account/login/completed','params':{'loginId':'fixture-login','success':True}})
        return self.settle()
    def test_inspecting_does_not_create_auth_or_launch(self):
        self.manager.refresh();self.assertFalse(self.manager.home.exists());self.assertIsNone(self.manager.connection)
    def test_isolated_login_free_quota_and_persistence(self):
        state=self.login();self.assertEqual(state['status'],'connected');self.assertEqual(state['plan'],'free')
        self.assertEqual(state['windows'][0]['remainingPercent'],75);self.assertNotIn('authUrl',state)
        self.assertEqual(self.manager.connection.kw['environment']['CODEX_HOME'],str(self.manager.home))
        self.manager.select('account');self.assertEqual(json.loads(self.manager.path.read_text()),{'mode':'account'})
        self.assertEqual(self.manager.path.stat().st_mode&0o777,0o600)
        self.assertEqual(self.manager.home.stat().st_mode&0o777,0o700)
        self.assertEqual(self.manager.home.joinpath('config.toml').stat().st_mode&0o777,0o600)
        self.assertFalse(any(n.startswith(('thread/','turn/')) for n,p in self.manager.connection.calls))
    def test_unmatched_completion_does_not_select_account(self):
        self.manager.start_login();self.settle()
        self.manager._event({'method':'account/login/completed','params':{'loginId':'other','success':True}})
        self.assertEqual(self.manager.snapshot()['status'],'awaitingSignIn')
        with self.assertRaises(ValueError):self.manager.select('account')
    def test_cancel_keeps_api_mode_and_clears_url(self):
        self.manager.start_login();self.settle();self.manager.cancel();state=self.settle()
        self.assertEqual(state['mode'],'configured');self.assertNotIn('authUrl',state)
        self.assertIn(('account/login/cancel',{'loginId':'fixture-login'}),self.manager.connection.calls)
    def test_expired_login_does_not_fall_back_to_paid_api(self):
        self.login();self.manager.select('account');self.manager.connection.signed=False;self.manager.refresh();state=self.settle()
        self.assertEqual(state['status'],'notConnected');self.assertEqual(state['mode'],'account')
    def test_logout_uses_the_isolated_account_connection(self):
        self.login();self.manager.select('account')
        state=self.manager.logout()
        self.assertEqual(state['status'],'notConnected');self.assertEqual(state['mode'],'account')
        self.assertIn(('account/logout',{}),self.manager.connection.calls)
    def test_account_environment_removes_api_overrides(self):
        with patch.dict(os.environ,{'OPENAI_API_KEY':'secret','CODEX_ACCESS_TOKEN':'secret','OPENAI_BASE_URL':'https://fixture.invalid','CODEX_HOME':'/other'}):
            env=account_environment(self.manager.home)
        self.assertNotIn('OPENAI_API_KEY',env);self.assertNotIn('CODEX_ACCESS_TOKEN',env);self.assertNotIn('OPENAI_BASE_URL',env)
        self.assertEqual(env['CODEX_HOME'],str(self.manager.home))
    def test_unknown_is_not_zero_or_unlimited(self):
        for bad in (None,True,float('nan'),float('inf'),-1,101,'20'):
            q=quota_windows({'rateLimits':{'primary':{'usedPercent':bad}}})
            self.assertIsNone(q[0]['remainingPercent'])
        self.assertEqual(quota_windows({}),[])
    def test_multiple_limit_pools_not_combined(self):
        q=quota_windows({'rateLimitsByLimitId':{'a':{'primary':{'usedPercent':100}},'b':{'secondary':{'usedPercent':0}}}})
        self.assertEqual([w['remainingPercent'] for w in q],[0,100])
    def test_untrusted_login_url_never_leaves_service(self):
        class Malicious(Fake):
            def call(self,name,params,**kw):return {'loginId':'fixture','authUrl':'https://auth.openai.com.evil.invalid/?credential=secret'}
        self.manager.factory=Malicious;self.manager.start_login();state=self.settle()
        self.assertEqual(state['status'],'error');self.assertNotIn('authUrl',state);self.assertNotIn('secret',str(state))
    def test_switch_refuses_an_active_answer(self):
        serial=threading.Lock();serial.acquire();closed=[]
        session=SimpleNamespace(serial=serial,close=lambda:closed.append(True))
        bridge=SimpleNamespace(discussion_init_lock=threading.Lock(),discussion_sessions=session)
        desktop=SimpleNamespace(portal=SimpleNamespace(root=self.root/'android'))
        server=SettingsServer(bridge,desktop,lambda _:None);server.accounts=self.manager
        with self.assertRaises(ValueError):server.request({'action':'accountConnection','operation':'select','mode':'configured'})
        self.assertEqual(closed,[]);self.assertIs(bridge.discussion_sessions,session);serial.release()

    def test_switch_closes_only_idle_discussion(self):
        closed=[];owner=object()
        session=SimpleNamespace(serial=threading.Lock(),close=lambda:closed.append(True))
        bridge=SimpleNamespace(discussion_init_lock=threading.Lock(),discussion_sessions=session,control=owner)
        server=SettingsServer(bridge,SimpleNamespace(portal=SimpleNamespace(root=self.root/'android')),lambda _:None);server.accounts=self.manager
        server.request({'action':'accountConnection','operation':'select','mode':'configured'})
        self.assertEqual(closed,[True]);self.assertIsNone(bridge.discussion_sessions);self.assertIs(bridge.control,owner)

    def test_closed_service_cannot_launch_late_connection(self):
        self.manager.close()
        with self.assertRaises(RuntimeError):self.manager._connection()
        self.assertIsNone(self.manager.connection)

    def test_reader_callback_defers_rpc_while_start_is_busy(self):
        self.manager.start_login();self.settle();self.manager.busy=True;self.manager.connection.signed=True
        self.manager._event({'method':'account/login/completed','params':{'loginId':'fixture-login','success':True}})
        self.assertTrue(self.manager.read_after);self.manager.busy=False

if __name__=='__main__':unittest.main()
