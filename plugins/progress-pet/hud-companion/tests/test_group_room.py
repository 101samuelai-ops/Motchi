"""Tests for Option 1 Group Chat room backend, Decision Ledger, 3-tier token reduction, and MRT Map projection."""
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[2] / 'skills' / 'completion-pet' / 'scripts'
sys.path.insert(0, str(SCRIPTS))

from agent_state import Store  # noqa: E402
from motchi_orchestration.group_room import (  # noqa: E402
    GroupRoomStore,
    dispatch_group_turn,
    parse_explicit_mentions,
)


class GroupRoomTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self._tmp.name) / 'store')
        self.rooms = GroupRoomStore(self.store)

    def tearDown(self):
        self._tmp.cleanup()

    def test_no_speaker_selector_when_unmentioned(self):
        called = []
        res = dispatch_group_turn(
            self.rooms, 'group:project:p1:general', 'Just thinking aloud without mentioning anyone',
            project_id='p1', members=['hermes', 'claude'],
            invoke_agent=lambda a, p, c: called.append(a) or {'text': 'nope'},
        )
        self.assertEqual(called, [])
        self.assertEqual(res['replies'], [])
        self.assertIn('@hermes', res['note'])

    def test_parallel_mention_decisions_strikeoff_and_mrt_station_link(self):
        def fake_agent(agent, _prompt, _ctx):
            if agent == 'hermes':
                return {
                    'text': '[DECISION: Use SQLite event log | Zero extra daemons]\nLet us use SQLite.',
                    'deliveryStatus': 'answered',
                }
            return {
                'text': '[STRIKE: Use Redis pubsub | Unnecessary daemon overhead]\n[FINAL DECISION: Use SQLite event log | Confirmed by both agents]',
                'deliveryStatus': 'answered',
            }

        res = dispatch_group_turn(
            self.rooms, 'group:project:p1:core', '@hermes @claude agree on room storage',
            project_id='p1', members=['hermes', 'claude'], invoke_agent=fake_agent,
        )
        self.assertEqual({r['agent'] for r in res['replies']}, {'hermes', 'claude'})
        by_title = {d['title']: d for d in res['decisions']}
        self.assertEqual(by_title['Use SQLite event log']['status'], 'final')
        self.assertEqual(by_title['Use Redis pubsub']['status'], 'struck_off')
        self.assertIn('Unnecessary daemon', by_title['Use Redis pubsub']['reason'])
        # Idea #3: struck-off decision links directly to MRT Map station event_id
        station_ids = {s['station_id'] for s in res['mrt_map']['stations']}
        self.assertIn(by_title['Use Redis pubsub']['station_event_id'], station_ids)
        # Verbatim retrieval by event_id
        ev = self.rooms.get_event(by_title['Use Redis pubsub']['station_event_id'])
        self.assertIsNotNone(ev)
        self.assertEqual(ev['speaker'], 'claude')
        # Automatic promotion of FINAL DECISION from sub-group ('core') into Main Group ('general')
        main_chat = self.rooms.chat_projection('group:project:p1:general')
        self.assertTrue(any(d['title'] == 'Use SQLite event log' and d['status'] == 'final' for d in main_chat['decisions']))
        promoted_msgs = [m for m in main_chat['messages'] if m['kind'] == 'decision' and m['meta'].get('promotedFrom') == 'group:project:p1:core']
        self.assertEqual(len(promoted_msgs), 1)
        self.assertEqual(promoted_msgs[0]['speaker'], 'team:core')

    def test_hard_3_hop_cap_and_blocking_gate(self):
        hops_seen = []

        def ping_pong(agent, _prompt, _ctx):
            hops_seen.append(agent)
            other = 'claude' if agent == 'hermes' else 'hermes'
            return {'text': f'@{other} please verify step {len(hops_seen)}', 'deliveryStatus': 'answered'}

        res = dispatch_group_turn(
            self.rooms, 'group:project:p1:hops', '@hermes start ping pong',
            project_id='p1', members=['hermes', 'claude'], invoke_agent=ping_pong, max_hops=3,
        )
        # Initial hop 0 + 3 handoffs = 4 replies max (never loops forever)
        self.assertEqual(len(res['replies']), 4)
        self.assertEqual(max(r['hop'] for r in res['replies']), 3)

        # Blocking gate halts handoff even if agent mentions another agent
        def gated_agent(agent, _prompt, _ctx):
            return {
                'text': '[GATE: Delete production table]\n@codex run DROP TABLE',
                'deliveryStatus': 'answered',
            }

        gres = dispatch_group_turn(
            self.rooms, 'group:project:p1:gate', '@hermes clean db',
            project_id='p1', members=['hermes', 'codex'], invoke_agent=gated_agent,
        )
        self.assertEqual(len(gres['replies']), 1)  # codex NOT invoked because gate blocked it
        self.assertEqual(len(gres['gates']), 1)
        resolved = self.rooms.resolve_gate(gres['gates'][0]['gate_id'], 'rejected')
        self.assertEqual(resolved['status'], 'rejected')

    def test_three_tier_token_savings_and_decision_diff_injection(self):
        rid = 'group:project:p1:tokens'
        # Populate 12 long turns so rolling summary + delta cursor save substantial tokens
        for i in range(12):
            ev = self.rooms.append_event(
                rid, 'user' if i % 2 == 0 else 'hermes', 'user_msg' if i % 2 == 0 else 'agent_reply',
                f'Turn {i}: ' + ('detailed architectural discussion about caching and event projections ' * 12),
                project_id='p1', visibility='chat',
            )
            if i == 10:
                self.rooms.advance_cursor(rid, 'claude', ev['seq'], 0)

        # Add >10 decisions so Idea #1 (Decision-Diff Injection) compresses struck-off decisions to 1 line
        anchor = self.rooms.append_event(rid, 'hermes', 'decision', 'anchor', project_id='p1', visibility='map')
        for idx in range(11):
            self.rooms.record_decision(
                rid, f'Old Idea {idx}', proposed_by='hermes', station_event_id=anchor['event_id'],
                status='struck_off' if idx < 9 else 'final', reason='Too heavy',
            )

        ctx = self.rooms.build_agent_context(rid, 'claude')
        # Idea #1 check: struck-off decisions collapsed into 1-line DO NOT REVISIT
        self.assertIn('DO NOT REVISIT (struck-off):', ctx['prompt_context'])
        # Idea #2 check: real token telemetry shows substantial savings (>50%)
        tel = ctx['telemetry']
        self.assertGreater(tel['raw_tokens'], tel['bundle_tokens'])
        self.assertGreater(tel['saved_pct'], 50.0)


if __name__ == '__main__':
    unittest.main()
