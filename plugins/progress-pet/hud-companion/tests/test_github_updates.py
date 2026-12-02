from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'))
from github_updates import select_release


class GithubUpdatesTests(unittest.TestCase):
    @staticmethod
    def release(version, names, **kwargs):
        return dict(tag_name=f'v{version}', assets=[
            dict(name=name, id=number, state='uploaded') for number, name in enumerate(names, 1)
        ], **kwargs)

    def test_installers_need_a_manifest_for_each_platform(self):
        names = [
            'Motchi-Hub-0.23.2-macOS-arm64.app.tar.gz',
            'Motchi-Hub-0.23.2-windows-x64.exe',
            'Motchi-Hub-0.23.2-linux-x64.AppImage',
        ]
        devices = [('Darwin', 'aarch64'), ('Windows', 'amd64'), ('Linux', 'x86_64')]
        for index, (system, machine) in enumerate(devices):
            with self.subTest(system=system):
                pending = select_release([self.release('0.23.2', names)], '0.23.1', system, machine)
                self.assertEqual(pending['status'], 'no_installer')
                ready = select_release([self.release('0.23.2', [*names, 'updates.json'])], '0.23.1', system, machine)
                self.assertEqual((ready['status'], ready['assetId'], ready['manifestId']), ('available', index + 1, 4))

    def test_drafts_and_other_architectures_cannot_trigger_an_update(self):
        release = self.release('0.23.2', ['Motchi-Hub-0.23.2-linux-x64.AppImage', 'updates.json'])
        self.assertEqual(select_release([release], '0.23.1', 'Linux', 'arm64')['status'], 'no_installer')
        self.assertEqual(select_release([{**release, 'draft': True}], '0.23.1', 'Linux', 'x64')['status'], 'current')
        self.assertEqual(select_release([release], '0.23.10', 'Linux', 'x64')['status'], 'current')

    def test_a_newer_preview_does_not_hide_an_installable_release(self):
        installer = self.release('0.23.2', ['Motchi-Hub-0.23.2-windows-x64.exe', 'updates.json'])
        preview = self.release('0.23.10', ['github-preview.zip'], prerelease=True)
        selected = select_release([preview, installer], '0.23.1', 'Windows', 'x64')
        self.assertEqual(selected['version'], '0.23.2')
