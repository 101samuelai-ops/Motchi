"""Verify every frontend workbench call() action is allowed in Rust and handled in Python."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
OVERLAY = ROOT / 'upstream-overlay'
SCRIPTS = ROOT.parent / 'skills' / 'completion-pet' / 'scripts'
RUST_ONLY_ACTIONS = {'send', 'open_external_url', 'kimi_desktop_setup'}


def collect_ui_actions():
    actions = {}
    for path in sorted(OVERLAY.glob('*.ts*')):
        text = path.read_text(encoding='utf-8', errors='ignore')
        for match in re.finditer(r'\bcall\(\s*["\']([a-zA-Z0-9_:-]+)["\']', text):
            actions.setdefault(match.group(1), set()).add(path.name)
    return actions


def collect_rust_actions():
    text = (OVERLAY / 'motchi_workbench.rs').read_text(encoding='utf-8', errors='ignore')
    return set(re.findall(r'["\']([a-zA-Z0-9_:-]+)["\']', text))


def collect_python_actions():
    text = (SCRIPTS / 'workbench.py').read_text(encoding='utf-8', errors='ignore')
    raw = set(re.findall(r'["\']([a-zA-Z0-9_:-]+)["\']\s*:', text))
    raw |= set(re.findall(r'method\s*==\s*["\']([a-zA-Z0-9_:-]+)["\']', text))
    for group in re.findall(r'method\s+in\s*\(([^)]+)\)', text):
        raw |= set(re.findall(r'["\']([a-zA-Z0-9_:-]+)["\']', group))
    return raw


class WorkbenchRpcContractTest(unittest.TestCase):
    def test_ui_actions_are_allowed_in_rust_and_handled_in_python(self):
        ui_actions = collect_ui_actions()
        self.assertTrue(ui_actions, 'Expected frontend call() actions')
        rust_actions = collect_rust_actions()
        python_actions = collect_python_actions()
        missing_rust = sorted(a for a in ui_actions if a not in rust_actions)
        missing_python = sorted(
            a for a in ui_actions if a not in python_actions and a not in RUST_ONLY_ACTIONS
        )
        self.assertEqual(missing_rust, [], f'UI actions missing from motchi_workbench.rs: {missing_rust}')
        self.assertEqual(missing_python, [], f'UI actions missing from workbench.py: {missing_python}')


if __name__ == '__main__':
    unittest.main()
