import base64
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import publish_desktop


class DesktopReleaseTests(unittest.TestCase):
    def test_manifest_requires_and_pins_all_three_signed_packages(self):
        version = '0.23.3'
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            files = [f'Motchi-Hub-{version}-macOS-arm64.zip']
            for suffix in publish_desktop.TARGETS.values():
                name = f'Motchi-Hub-{version}-{suffix}'
                files.extend((name, name + '.sig'))
            with self.assertRaisesRegex(ValueError, 'Missing or empty release asset'):
                publish_desktop.prepare(f'v{version}', directory)
            signature = base64.b64encode(b'fixture').decode()
            for name in files:
                (directory / name).write_text(signature, encoding='ascii')
            with patch.dict(os.environ, {'MOTCHI_UPDATER_PUBLIC_KEY': signature}), \
                    patch.object(publish_desktop.subprocess, 'run') as verify:
                assets, names, signatures = publish_desktop.prepare(f'v{version}', directory)
            self.assertEqual(verify.call_count, 3)
            uploaded = {'assets': [
                {'name': path.name, 'size': path.stat().st_size, 'state': 'uploaded',
                 'apiUrl': f'https://api.github.com/repos/example/repo/releases/assets/{index}'}
                for index, path in enumerate(assets, 1)
            ]}
            manifests = []
            def github(*args):
                if args[:2] == ('release', 'view'):
                    return json.dumps(uploaded)
                if args[:2] == ('release', 'upload'):
                    manifests.append(json.loads(Path(args[-1]).read_text(encoding='utf-8')))
                return ''
            with patch.object(publish_desktop, 'gh', side_effect=github) as gh:
                publish_desktop.publish(f'v{version}', assets, names, signatures)
            self.assertEqual(gh.call_args_list[-1].args[:2], ('release', 'edit'))
            manifest, = manifests
            self.assertEqual(manifest['version'], version)
            self.assertEqual(set(manifest['platforms']), set(publish_desktop.TARGETS))
            for index, platform in enumerate(publish_desktop.TARGETS, 2):
                self.assertEqual(manifest['platforms'][platform], {
                    'url': f'{publish_desktop.ASSETS}/{index}',
                    'signature': signature,
                })
