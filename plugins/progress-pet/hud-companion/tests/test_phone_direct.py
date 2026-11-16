"""Pairing must not depend on, or reconfigure, a third-party VPN."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'))
from phone_status import PhoneStatus


class DirectPairingTests(unittest.TestCase):
    def test_pairing_supplies_a_pinned_encrypted_invitation_without_calling_vpn(self):
        calls = []
        def old_runner(*args):
            calls.append(args)
            return json.dumps({'BackendState': 'Running', 'Self': {'DNSName': 'fixture.example.ts.net'}} if args[0] == 'status' else {})
        with tempfile.TemporaryDirectory() as root:
            phone = PhoneStatus(root, lambda: {'projects': []}, old_runner, port=0)
            try:
                invitation = phone.connect()
                self.assertEqual(calls, [], 'New phone pairing must not call or change Tailscale')
                self.assertEqual(len(invitation['certificateSHA256']), 64)
                self.assertTrue(invitation['pairingLink'].startswith('motchi://pair#'))
                self.assertEqual(invitation['pairingScope'], 'status')
            finally:
                phone.close()


if __name__ == '__main__':
    unittest.main()
