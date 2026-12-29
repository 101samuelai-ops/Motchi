"""Contract tests keeping Workbench UI RPC payloads aligned with Rust & Python handlers."""
import pathlib
import re
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
OVERLAY = ROOT / "hud-companion" / "upstream-overlay"
SCRIPTS = ROOT / "skills" / "completion-pet" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


class WorkbenchRpcContractTests(unittest.TestCase):
    def test_all_ui_actions_allowlisted_in_rust(self):
        rust_src = (OVERLAY / "motchi_workbench.rs").read_text(encoding="utf-8")
        allowlisted = set(re.findall(r'"([a-z0-9_]+)"', rust_src))

        ui_actions = set()
        for fname in ("Workbench.tsx", "MrtAgentMap.tsx", "CodeGraph3D.tsx"):
            src = (OVERLAY / fname).read_text(encoding="utf-8")
            ui_actions.update(re.findall(r'\bwb\(\s*"([a-z0-9_]+)"', src))
            ui_actions.update(re.findall(r'action:\s*"([a-z0-9_]+)"', src))

        self.assertIn("enquire", ui_actions)
        self.assertIn("reply", ui_actions)
        missing = sorted(ui_actions - allowlisted)
        self.assertEqual(missing, [], f"Actions not allowlisted in motchi_workbench.rs: {missing}")

    def test_enquire_and_reply_use_text_field(self):
        src = (OVERLAY / "Workbench.tsx").read_text(encoding="utf-8")

        enquire_m = re.search(r'wb\(\s*"enquire"\s*,\s*\{(.*?)\}\s*\)', src, re.S)
        self.assertIsNotNone(enquire_m, "Missing wb('enquire', ...) call")
        enquire_body = enquire_m.group(1)
        self.assertRegex(enquire_body, r"\btext\s*:", "enquire payload must send `text`")
        self.assertNotRegex(enquire_body, r"\bquestion\s*:", "enquire payload must not send `question`")

        reply_m = re.search(r'wb\(\s*"reply"\s*,\s*\{(.*?)\}\s*\)', src, re.S)
        self.assertIsNotNone(reply_m, "Missing wb('reply', ...) call")
        reply_body = reply_m.group(1)
        self.assertRegex(reply_body, r"\btext\s*:", "reply payload must send `text`")
        self.assertNotRegex(reply_body, r"\banswer\s*:", "reply payload must not send `answer`")

    def test_chat_workbench_enquiry_requires_text_key(self):
        import chat_workbench
        from agent_store import AgentStore
        from workbench import Workbench

        with tempfile.TemporaryDirectory(prefix="motchi-rpc-contract-") as tmp:
            work = Workbench(AgentStore(pathlib.Path(tmp) / "agents"))
            # Missing `text` (e.g. mistakenly passing `question`) must fail validation.
            with self.assertRaises(ValueError):
                chat_workbench.enquiry(work, {"id": "req-1", "thread": "general", "question": "hello"})

            # Passing `text` passes input validation (compact command returns cleanly without needing a live CLI).
            res = chat_workbench.enquiry(work, {"id": "req-2", "thread": "general", "text": "/compact"})
            self.assertIsInstance(res, dict)


if __name__ == "__main__":
    unittest.main()
