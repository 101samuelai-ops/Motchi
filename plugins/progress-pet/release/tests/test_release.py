import importlib.util
import json
from pathlib import Path
import plistlib
import tempfile
import unittest

spec=importlib.util.spec_from_file_location('native_release',Path(__file__).resolve().parents[1]/'package_native.py')
release=importlib.util.module_from_spec(spec);spec.loader.exec_module(release)

class ReleaseTests(unittest.TestCase):
    def test_rejects_mixed_versions_and_personal_launch_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            app=Path(tmp)/'Motchi.app'; (app/'Contents/MacOS').mkdir(parents=True)
            (app/'Contents/Resources').mkdir()
            info=app/'Contents/Info.plist'
            info.write_bytes(plistlib.dumps({'CFBundleShortVersionString':'0.19.0','CFBundleExecutable':'Motchi'}))
            (app/'Contents/MacOS/Motchi').write_bytes(b'fixture')
            with self.assertRaisesRegex(ValueError,'Both apps'):release.inspect_bundle(app,'0.20.0')
            info.write_bytes(plistlib.dumps({'CFBundleShortVersionString':'0.20.0','CFBundleExecutable':'Motchi'}))
            (app/'Contents/Resources/launch.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'Personal launch'):release.inspect_bundle(app,'0.20.0')
            (app/'Contents/Resources/launch.json').unlink()
            (app/'Contents/Resources/link').symlink_to(Path(tmp))
            with self.assertRaisesRegex(ValueError,'External symlink'):release.inspect_bundle(app,'0.20.0')

    def test_companion_and_plugin_versions_match(self):
        p=release.PLUGIN
        versions=[json.loads((p/name).read_text())['version'] for name in ['plugin.json','.codex-plugin/plugin.json']]
        namespace={};exec((p/'skills/completion-pet/scripts/release_version.py').read_text(),namespace)
        self.assertEqual(set(versions+[namespace['VERSION']]),{'0.20.0'})

if __name__=='__main__':unittest.main()
