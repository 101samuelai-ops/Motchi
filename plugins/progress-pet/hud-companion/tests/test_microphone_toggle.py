import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from desktop_voice import DesktopVoice
from mac_voice import MacVoice
from process_shutdown import terminate
from hud_settings import SettingsServer
from hud_context import ui_preferences
import android_host

class MicrophoneToggle(unittest.TestCase):
    def test_hub_microphone_starts_without_a_calendar_listener(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as directory:
            support = Path(directory)
            root = support / 'android'
            root.mkdir()
            (root / 'desktop-voice.json').write_text('{"enabled":false}')
            (root / 'microphone-policy.json').write_text('{"paused":true}')
            bridge = SimpleNamespace()
            with patch.object(android_host, 'lan_address', side_effect=AssertionError('LAN discovery')), \
                    patch.object(android_host, 'certificate', side_effect=AssertionError('Certificate creation')), \
                    patch.object(android_host, 'ThreadingHTTPServer', side_effect=AssertionError('Network listener')):
                for config in (None, {'enabled': False}):
                    with self.subTest(config=config):
                        if config is not None:
                            (root / 'config.json').write_text(json.dumps(config))
                        self.assertIsNone(android_host.from_config(bridge,root))
                        portal = android_host.from_config(bridge,root,desktop=True)
                        try:
                            desktop = DesktopVoice(portal, lambda _: None)
                            self.assertFalse(desktop.enabled)
                            self.assertIsNone(portal.server)
                            self.assertIsNone(portal.mac_voice.process)
                            server = SettingsServer(bridge,desktop,lambda _: None).start()
                            try:
                                with patch.object(portal.mac_voice,'control',return_value={}) as capture, \
                                        socket.socket(socket.AF_UNIX) as client:
                                    client.connect(str(server.path))
                                    client.sendall(b'{"action":"desktopVoice","enabled":true,"requestId":"start"}\n')
                                    with client.makefile('rb') as response:
                                        ack = json.loads(response.readline())
                                    capture.assert_called()
                                self.assertEqual(ack['requestId'],'start')
                                self.assertTrue(ack['autoListen'])
                                desktop.set_enabled(False)
                            finally:
                                server.close()
                        finally:
                            portal.close()

    def test_pause_cuts_capture_before_detector_shutdown(self):
        order=[]
        portal=SimpleNamespace(voice=SimpleNamespace(cancel=lambda *_:None),device_permitted=lambda _:True)
        voice=MacVoice(portal)
        voice.owner='desktop'
        voice.process=SimpleNamespace(terminate=lambda:order.append('capture-signal'),wait=lambda **kw:order.append('capture-wait'))
        voice.wake_detector=SimpleNamespace(close=lambda:order.append('detector-close'))
        voice.stop()
        self.assertEqual(order,['capture-signal','capture-wait','detector-close'])
        self.assertIsNone(voice.owner);self.assertIsNone(voice.process)
        voice.wake_detector=None;voice.close()

    def test_unresponsive_helper_is_killed_without_two_second_ui_wait(self):
        calls=[];reaped=threading.Event()
        def wait(timeout):
            calls.append(('wait',timeout))
            if timeout < 1:raise subprocess.TimeoutExpired('fixture',timeout)
            reaped.set()
        process=SimpleNamespace(terminate=lambda:calls.append('terminate'),kill=lambda:calls.append('kill'),wait=wait)
        terminate(process)
        self.assertTrue(reaped.wait(1))
        self.assertEqual(calls[:3],['terminate',('wait',.12),'kill'])

    def test_explicit_toggle_ack_keeps_id_and_failed_start_stays_paused(self):
        with tempfile.TemporaryDirectory() as root:
            events=[]
            voice=SimpleNamespace(lock=threading.RLock(),snapshot=lambda:{'enabled':False,'running':False})
            portal=SimpleNamespace(root=Path(root),mac_voice=voice)
            desktop=DesktopVoice(portal,events.append)
            with patch.object(desktop,'_control',side_effect=ValueError('Permission unavailable')),patch.object(desktop,'set_enabled') as pause:
                result=desktop.control({'action':'desktopVoice','enabled':True,'requestId':'microphone-1'})
                pause.assert_called_once_with(False)
            self.assertEqual(result['requestId'],'microphone-1')
            self.assertEqual(result['error'],'Permission unavailable')
            self.assertFalse(result['state']['enabled']);self.assertEqual(events,[result])
            self.assertTrue(desktop.changed.is_set())

    def test_settings_passes_ack_without_extra_tick_or_control_privileges(self):
        with tempfile.TemporaryDirectory() as root:
            calls=[];ack={'type':'desktopVoice','requestId':'microphone-2','state':{'enabled':False},'events':[]}
            desktop=SimpleNamespace(portal=SimpleNamespace(root=Path(root)/'android'),control=lambda body:(calls.append(body),ack)[1])
            server=SettingsServer(SimpleNamespace(),desktop,lambda _:None)
            self.assertEqual(server.request({'action':'desktopVoice','enabled':False,'requestId':'microphone-2'}),ack)
            self.assertEqual(len(calls),1)
            with self.assertRaises(ValueError):server.request({'action':'desktopVoice','activate':True,'questionTarget':{'selection':'other'}})

    def test_shared_theme_reads_only_allowed_preferences(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'snapshot.json'
            path.write_text(json.dumps({'snapshot':{'settings':{'appearance':'light','animations':False,'secret':'do-not-export'}}}))
            self.assertEqual(ui_preferences(path),{'appearance':'light','animations':False})
            path.write_text('{}');self.assertIsNone(ui_preferences(path))

if __name__=='__main__':unittest.main()
