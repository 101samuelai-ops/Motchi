import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('agent_package',ROOT/'package.py')
package=importlib.util.module_from_spec(spec);spec.loader.exec_module(package)
sys.path.insert(0,str(package.PLUGIN/'skills/completion-pet/scripts'))
from agent_mcp import TOOLS
import completion_pet


class PackageTests(unittest.TestCase):
    def test_repository_native_build_inputs_resolve(self):
        source=package.PLUGIN/'skills/completion-pet/scripts/CompletionPet.swift'
        for name in completion_pet.RUNTIME_ASSETS:
            self.assertTrue(completion_pet.runtime_source(source,name).is_file(),name)
        self.assertEqual(completion_pet.runtime_source(source,'agent_state.py').read_bytes(),
                         (package.PLUGIN/'desktop/service/store.py').read_bytes())

    def test_paid_files_are_only_canonical_text_and_resolve_references(self):
        files=package.members('agensi')
        self.assertEqual(len(files),6)
        self.assertEqual(sum(n.endswith('/SKILL.md') for n in files),1)
        self.assertTrue(all(Path(n).suffix in ('.md','.txt') for n in files))
        self.assertFalse(any('/runtime/' in n or '/scripts/' in n or '/agents/' in n for n in files))
        for name,data in files.items():
            self.assertNotIn(b'\0',data)
            for link in re.findall(r'\]\(([^)]+)\)',data.decode()):
                if '://' not in link:self.assertIn(str(Path(name).parent/link),files)
        text=files[package.NAME+'/references/tools.md'].decode()
        self.assertEqual(set(re.findall(r'\| `([a-z_]+)` \|',text)),{t['name'] for t in TOOLS})

    def test_deterministic_exports_and_excludes_unlisted_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            for fmt in ('agensi','source'):
                package.package(root/'a.zip',fmt);package.package(root/'b.zip',fmt)
                self.assertEqual((root/'a.zip').read_bytes(),(root/'b.zip').read_bytes())
        with self.assertRaises(ValueError):package.package(package.SKILL/'bad.zip')
        with self.assertRaises(ValueError):package.members('plugin')

    def test_unlisted_and_symlinked_text_not_exported(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            for name in package.TEXT:
                dest=root/name;dest.parent.mkdir(parents=True,exist_ok=True)
                dest.write_bytes((package.SKILL/name).read_bytes())
            (root/'secret.json').write_text('private')
            with patch.object(package,'SKILL',root):
                self.assertEqual(len(package.members()),6)
                (root/'LICENSE.txt').unlink();(root/'LICENSE.txt').symlink_to(ROOT/'package.py')
                with self.assertRaises(ValueError):package.members()

    def test_extracted_runtime_and_launcher_are_independent(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);zip_path=root/'source.zip';package.package(zip_path,'source')
            with zipfile.ZipFile(zip_path) as archive:archive.extractall(root/'unpacked')
            skill=root/'unpacked'/package.NAME
            self.assertTrue((skill/'runtime/agent_state.py').is_file())
            result=subprocess.run([sys.executable,'-c',
                "import runpy,sys;sys.path.insert(0,'runtime');import agent_adapter,agent_mcp,dog_bridge; m=runpy.run_path('scripts/motchi.py'); assert m['runtime_dir']().is_dir(); assert m['native_launcher']().is_file()"],
                cwd=skill,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            # Launcher must fail safely without scoped connection arguments.
            result=subprocess.run([sys.executable,str(skill/'scripts/motchi.py'),'mcp'],cwd=root,capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0)
            self.assertIn('--agent',result.stderr)
            self.assertFalse(any(p.suffix in ('.apk','.exe','.dmg') for p in skill.rglob('*')))


if __name__=='__main__':unittest.main()
