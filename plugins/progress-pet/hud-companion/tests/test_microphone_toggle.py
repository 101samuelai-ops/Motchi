import json
from pathlib import Path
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

class MicrophoneToggle(unittest.TestCase):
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
