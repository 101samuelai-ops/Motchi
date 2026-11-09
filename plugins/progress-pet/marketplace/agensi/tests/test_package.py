"""Verify that the seller ZIP cannot accidentally include private app material."""
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('agensi_package', ROOT/'package.py')
package = importlib.util.module_from_spec(spec)
spec.loader.exec_module(package)


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.skill = self.root/'skill'
        shutil.copytree(package.SKILL, self.skill)
        self.patch = patch.object(package, 'SKILL', self.skill)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_deterministic_and_excludes_private_or_executable_extras(self):
        (self.skill/'.env').write_text('PRIVATE_FAKE_SECRET=do-not-package')
        (self.skill/'other').mkdir()
        (self.skill/'other/SKILL.md').write_text('Unrelated entrypoint')
        (self.skill/'companion.exe').write_bytes(b'MZ\0fake')
        first, second = self.root/'one.zip', self.root/'two.zip'
        a, b = package.package(first), package.package(second)
        self.assertEqual(first.read_bytes(), second.read_bytes())
        self.assertEqual(a, b)
        with zipfile.ZipFile(first) as archive:
            self.assertEqual(archive.namelist(), ['motchi-project-companion/'+p for p in package.FILES])
            self.assertEqual(1, sum(p.endswith('/SKILL.md') for p in archive.namelist()))
            self.assertNotIn(b'PRIVATE_FAKE_SECRET', b''.join(archive.read(p) for p in archive.namelist()))
        self.assertEqual(json.loads(first.with_suffix('.manifest.json').read_text()), a)

    def test_version_is_derived_from_skill_not_hardcoded(self):
        entry = self.skill/'SKILL.md'
        entry.write_text(entry.read_text().replace('version: "0.1.1"', 'version: "0.2.0"'))
        self.assertEqual('0.2.0', package.package(self.root/'skill.zip')['skill_version'])

    def test_missing_link_target_rejected_without_replacing_existing_archive(self):
        output = self.root/'skill.zip'
        output.write_bytes(b'original archive')
        with (self.skill/'SKILL.md').open('a') as entry:
            entry.write('\n[Missing reference](references/private.md)\n')
        with self.assertRaisesRegex(ValueError, 'Reference is not in the package'):
            package.package(output)
        self.assertEqual(output.read_bytes(), b'original archive')

    def test_symlinked_reference_directory_rejected(self):
        external = self.root/'private'
        shutil.move(self.skill/'references', external)
        (self.skill/'references').symlink_to(external, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'unsafe package member'):
            package.package(self.root/'skill.zip')

    def test_binary_content_rejected_even_with_text_extension(self):
        (self.skill/'references/tools.md').write_bytes(b'not text\0binary')
        with self.assertRaisesRegex(ValueError, 'bounded text'):
            package.package(self.root/'skill.zip')

    def test_output_cannot_overwrite_skill_source(self):
        with self.assertRaisesRegex(ValueError, 'outside the skill source'):
            package.package(self.skill/'new.zip')
        with self.assertRaisesRegex(ValueError, 'outside the skill source'):
            package.package(self.skill/'SKILL.md')

    def test_missing_required_file_rejected(self):
        (self.skill/'LICENSE.txt').unlink()
        with self.assertRaisesRegex(ValueError, 'Missing or unsafe'):
            package.package(self.root/'skill.zip')


if __name__ == '__main__':
    unittest.main()
