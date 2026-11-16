import importlib.util
import json
from pathlib import Path
import plistlib
import shutil
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('native_release',Path(__file__).resolve().parents[1]/'package_native.py')
release=importlib.util.module_from_spec(spec);spec.loader.exec_module(release)

class ReleaseTests(unittest.TestCase):
    def fixture_app(self, root, name, identifier):
        app=root/name;(app/'Contents/MacOS').mkdir(parents=True)
        (app/'Contents/Resources').mkdir()
        (app/'Contents/Info.plist').write_bytes(plistlib.dumps({
            'CFBundleShortVersionString':json.loads((release.PLUGIN/'plugin.json').read_text())['version'],
            'CFBundleExecutable':'Motchi',
            'CFBundleIdentifier':identifier}))
        (app/'Contents/MacOS/Motchi').write_bytes(b'fixture')
        return app

    def test_fingerprint_binds_resources_modes_and_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);app=self.fixture_app(root,'Motchi.app','io.motchi.companion')
            asset=app/'Contents/Resources/asset.txt';asset.write_text('first')
            original=release.bundle_fingerprint(app)
            self.assertEqual(original,release.bundle_fingerprint(app))
            asset.write_text('second');self.assertNotEqual(original,release.bundle_fingerprint(app))
            asset.write_text('first');self.assertEqual(original,release.bundle_fingerprint(app))
            asset.chmod(0o755);self.assertNotEqual(original,release.bundle_fingerprint(app))
            link=app/'Contents/Resources/current';link.symlink_to('asset.txt')
            linked=release.bundle_fingerprint(app);link.unlink();link.symlink_to('../MacOS/Motchi')
            self.assertNotEqual(linked,release.bundle_fingerprint(app))

    def test_existing_sidecar_prevents_packaging(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'release.zip';sidecar=out.with_suffix('.manifest.json')
            sidecar.write_text('preserved')
            with self.assertRaisesRegex(ValueError,'new .zip'):
                release.package('unused','unused',out)
            self.assertEqual(sidecar.read_text(),'preserved');self.assertFalse(out.exists())

    def test_rejects_changed_staged_bundle_before_archive_creation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            companion=self.fixture_app(root,'Mochi.app','io.motchi.companion')
            hud=self.fixture_app(root,'Motchi HUD.app','io.motchi.hud')
            out=root/'release.zip'
            def copy_then_change(args, **kwargs):
                self.assertEqual(args[0],'ditto')
                self.assertNotIn('-c',args,'Do not archive changed staged content')
                shutil.copytree(args[1],args[2])
                (Path(args[2])/'Contents/Resources/changed.txt').write_text('changed during copy')
            with patch.object(release,'production_signature',return_value='TEAM'), \
                    patch.object(release.subprocess,'check_output',return_value='arm64'), \
                    patch.object(release.subprocess,'run',side_effect=copy_then_change):
                with self.assertRaisesRegex(ValueError,'changed during packaging'):
                    release.package(companion,hud,out)
            self.assertFalse(out.exists());self.assertFalse(out.with_suffix('.manifest.json').exists())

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
        self.assertEqual(versions,[namespace['VERSION']]*2)

if __name__=='__main__':unittest.main()
