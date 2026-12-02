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
                assets = publish_desktop.prepare(f'v{version}', directory)
            self.assertEqual(verify.call_count, 3)
            manifest = json.loads(assets[-1].read_text(encoding='utf-8'))
            self.assertEqual(manifest['version'], version)
            self.assertEqual(set(manifest['platforms']), set(publish_desktop.TARGETS))
            for platform, suffix in publish_desktop.TARGETS.items():
                self.assertEqual(manifest['platforms'][platform], {
                    'url': f'{publish_desktop.RELEASES}/download/v{version}/Motchi-Hub-{version}-{suffix}',
                    'signature': signature,
                })
