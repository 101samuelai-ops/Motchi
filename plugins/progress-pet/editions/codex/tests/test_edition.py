"""Codex distribution and transport boundaries; no live microphone or user state."""
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT.parents[1]
spec = importlib.util.spec_from_file_location('codex_package', ROOT / 'package.py')
package = importlib.util.module_from_spec(spec)
spec.loader.exec_module(package)
sys.path.insert(0, str(PLUGIN / 'skills/completion-pet/scripts'))
from codex_service import create_service
from desktop_voice import DesktopVoice
import android_host
import codex_service
import dog_bridge
import agent_adapter


class Bridge:
    def snapshot(self):
        return {'items': []}


class EditionTests(unittest.TestCase):
    def test_bridge_routes_codex_locally_and_rejects_calendar_pairing(self):
        bridge = SimpleNamespace(android_portal=None, edition='codex', close=lambda: None)
        with patch.object(sys, 'argv', ['dog_bridge.py', '--edition', 'codex']), \
                patch.object(dog_bridge, 'DogBridge', return_value=bridge), \
                patch.object(agent_adapter, 'AgentAdapter'), \
                patch.object(codex_service, 'create_service', return_value='local-service') as create, \
                patch.object(android_host, 'from_config', side_effect=AssertionError('Calendar startup')), \
                patch.object(dog_bridge, 'serve_stdio') as serve:
            dog_bridge.main()
            create.assert_called_once_with(bridge)
            serve.assert_called_once_with(bridge)
            self.assertEqual(bridge.android_portal, 'local-service')
        bridge.android_portal = None
        output = io.StringIO()
        with patch.object(sys, 'stdin', io.StringIO('{"action":"androidPairing"}\n')), \
                patch.object(sys, 'stdout', output), \
                patch.object(android_host, 'AndroidPortal', side_effect=AssertionError('Pairing started')):
            dog_bridge.serve_stdio(bridge)
        response = json.loads(output.getvalue())
        self.assertEqual(response['type'], 'error')
        self.assertIn('separate calendar edition', response['error'])

    def test_codex_service_has_no_calendar_transport_and_keeps_pause(self):
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(android_host, 'lan_address', side_effect=AssertionError('LAN discovery')), \
                patch.object(android_host, 'certificate', side_effect=AssertionError('Certificate creation')), \
                patch.object(android_host, 'ThreadingHTTPServer', side_effect=AssertionError('Network listener')):
            root = Path(directory)
            (root / 'config.json').write_text(json.dumps({'enabled': True, 'host': '192.168.1.9'}))
            for _ in range(2):
                service = create_service(Bridge(), root)
                try:
                    desktop = DesktopVoice(service, lambda event: None)
                    desktop.tick()
                    self.assertFalse(desktop.enabled)
                    self.assertIsNone(service.mac_voice.process)
                    self.assertIsNone(service.server)
                    self.assertIsNone(service.thread)
                    self.assertEqual(service.snapshot()['projects'], [])
                    self.assertFalse(service.device_permitted('old-calendar'))
                    with self.assertRaises(ValueError):
                        service.pairing()
                    service.update_settings({'answerStyle': 'balanced'})
                    self.assertEqual(service.settings.read()['answerStyle'], 'balanced')
                    desktop.set_enabled(False)
                finally:
                    service.close()
            self.assertFalse((root / 'server.key').exists())
            self.assertEqual(json.loads((root / 'config.json').read_text())['host'], '192.168.1.9')

    def test_source_package_contains_runtime_not_calendar_or_electron(self):
        files = package.members('skill')
        self.assertEqual(sum(n.endswith('/SKILL.md') for n in files), 1)
        self.assertIn('motchi-codex/runtime/CompletionPet.swift', files)
        self.assertIn('motchi-codex/runtime/codex_service.py', files)
        self.assertIn('motchi-codex/runtime/progress_pet.py', files)
        for asset in ('hud-agents.js','hud-agent-artwork.js','HUD-THIRD-PARTY-NOTICES.txt','AgentHUD-LICENSE.txt'):
            self.assertIn('motchi-codex/runtime/'+asset,files)
        self.assertIn(b'd14bc43',files['motchi-codex/runtime/HUD-THIRD-PARTY-NOTICES.txt'])
        self.assertFalse(any('/android/' in n or '/desktop/' in n or n.endswith('.apk') for n in files))
        self.assertTrue(all(b'\0' not in data for name,data in files.items()
                            if Path(name).name not in package.PNG_ASSETS))
        for name in package.PNG_ASSETS:
            self.assertTrue(files['motchi-codex/runtime/'+name].startswith(b'\x89PNG\r\n\x1a\n'))

    def test_extracted_skill_resolves_without_repository(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'source.zip'
            package.package(output)
            with zipfile.ZipFile(output) as archive:
                archive.extractall(Path(directory) / 'unpacked')
            skill = Path(directory) / 'unpacked/motchi-codex'
            result = subprocess.run([sys.executable, str(skill / 'scripts/motchi.py'), 'doctor'],
                                    cwd=directory, check=True, text=True, capture_output=True)
            self.assertEqual(json.loads(result.stdout)['runtime'], str((skill / 'runtime').resolve()))
            subprocess.run([sys.executable, '-c', 'import dog_bridge, codex_service, mochi_mcp'],
                           cwd=skill / 'runtime', check=True, capture_output=True)

    def test_agensi_contains_only_the_canonical_text(self):
        files = package.members('agensi')
        self.assertEqual(set(files), {'motchi-codex/' + n for n in package.TEXT})
        self.assertFalse(any('/runtime/' in n or '/scripts/' in n or n.endswith('.json') for n in files))
        self.assertEqual(files['motchi-codex/SKILL.md'], package.members()['motchi-codex/SKILL.md'])

    def test_plugin_mcp_points_at_a_bundled_script(self):
        files = package.members('plugin')
        mcp = json.loads(files['motchi-codex/.mcp.json'])
        script = mcp['mcpServers']['mochi']['args'][0].replace('${PLUGIN_ROOT}', 'motchi-codex')
        self.assertIn(script, files)
        self.assertFalse(any('/hooks/' in n for n in files))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, data in files.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            requests = [{'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
                         'params': {'protocolVersion': '2024-11-05'}},
                        {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'}]
            run = subprocess.run([sys.executable, str(root / script)],
                input=''.join(json.dumps(r)+'\n' for r in requests), text=True,
                capture_output=True, check=True, timeout=10,
                env={**os.environ, 'TMPDIR': directory})
            replies = [json.loads(line) for line in run.stdout.splitlines()]
            self.assertEqual(replies[0]['result']['serverInfo']['name'], 'mochi')
            self.assertEqual({t['name'] for t in replies[1]['result']['tools']},
                             {'ask_user', 'wait_for_reply'})

    def test_deterministic_package_and_safe_output(self):
        with tempfile.TemporaryDirectory() as directory:
            a, b = Path(directory) / 'a.zip', Path(directory) / 'b.zip'
            package.package(a); package.package(b)
            self.assertEqual(a.read_bytes(), b.read_bytes())
        with self.assertRaises(ValueError):
            package.package(package.SKILL / 'export.zip')

    def test_unlisted_and_symlinked_sources_are_not_exported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / 'skill'
            source.mkdir()
            for name in package.TEXT:
                target = source / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((package.SKILL / name).read_bytes())
            (source / 'secret.json').write_text('not for distribution')
            with patch.object(package, 'SKILL', source):
                self.assertEqual(len(package.members('agensi')), 5)
                (source / 'LICENSE.txt').unlink()
                (source / 'LICENSE.txt').symlink_to(package.ROOT / 'README.md')
                with self.assertRaises(ValueError):
                    package.members('agensi')


if __name__ == '__main__':
    unittest.main()
