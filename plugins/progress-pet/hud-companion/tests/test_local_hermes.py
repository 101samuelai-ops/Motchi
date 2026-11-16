"""Hermes startup consent stays in Hermes and is visible in the launch receipt."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'))
import local_hermes


class HermesStartup(unittest.TestCase):
    def launch(self, listing):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        launches = []
        inspections = []
        def run(command, **kwargs):
            if command == ['/fixture/hermes', 'hooks', 'list']:
                inspections.append(kwargs)
                if isinstance(listing, Exception):
                    raise listing
                return subprocess.CompletedProcess(command, 0, listing)
            self.assertEqual(command[:3], ['/usr/bin/open', '-a', 'Terminal'])
            launches.append(command)
            return subprocess.CompletedProcess(command, 0)
        with patch.object(local_hermes, 'executable', return_value='/fixture/hermes'):
            result = local_hermes.start(root, 'hermes-startup-123', root, 'Return a marker', run)
            repeated = local_hermes.start(root, 'hermes-startup-123', root, 'Return a marker', run)
        self.assertEqual(repeated, result)
        self.assertEqual(len(launches), 1)
        return result, inspections

    def test_unapproved_hooks_explain_native_startup_wait_without_relaunch(self):
        result, inspections = self.launch(
            'Configured shell hooks (2 total):\n'
            '  [on_session_end]\n'
            '    - /fixture/hud --completion-hook hermes (timeout=5s, ✗ not allowlisted)\n'
            '  [pre_llm_call]\n'
            '    - /fixture/hud --completion-hook hermes (timeout=5s, ✓ allowed)\n')
        self.assertIn('1 hook', result['text'])
        self.assertIn('permission prompts in Terminal', result['text'])
        self.assertEqual(result['deliveryStatus'], 'launched')
        self.assertEqual(len(inspections), 1)
        self.assertEqual(inspections[0]['stdin'], subprocess.DEVNULL)
        self.assertLessEqual(inspections[0]['timeout'], 5)

    def test_allowed_hooks_do_not_claim_startup_is_waiting_for_consent(self):
        result, _ = self.launch(
            'Configured shell hooks (1 total):\n'
            '  [on_session_end]\n'
            '    - /fixture/hud --completion-hook hermes (timeout=5s, ✓ allowed)\n')
        self.assertNotIn('without saved consent', result['text'])
        self.assertEqual(result['deliveryStatus'], 'launched')

    def test_failed_or_unsupported_hook_inspection_does_not_prevent_native_launch(self):
        for failure in [subprocess.TimeoutExpired('hermes hooks list', 5),
                        subprocess.CalledProcessError(2, 'hermes hooks list'),
                        FileNotFoundError('unavailable'), 'Older CLI output']:
            with self.subTest(failure=type(failure).__name__):
                result, _ = self.launch(failure)
                self.assertNotIn('without saved consent', result['text'])
                self.assertEqual(result['deliveryStatus'], 'launched')


if __name__ == '__main__':
    unittest.main()
