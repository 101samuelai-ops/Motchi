"""Phase 1 backend tests: duplicate-send guard, per-agent RunTracker, CLI stream-json parsers, /research fan-out, and group rooms."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'
sys.path.insert(0, str(SCRIPTS))


class DuplicateSendPreventionTests(unittest.TestCase):
    def setUp(self):
        from chat_runtime import ChatStore
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = ChatStore(Path(self.tmp.name) / 'chat.sqlite3')

    def test_same_request_id_is_idempotent_and_flags_replay(self):
        first = self.store.begin('general', 'req-1', 'Hello Motchi')
        again = self.store.begin('general', 'req-1', 'Hello Motchi')
        self.assertEqual(again['id'], first['id'])
        self.assertTrue(again.get('existing'))
        self.assertTrue(again.get('idempotentReplay'))
        self.assertTrue(again['result'].get('idempotentReplay'))

    def test_rapid_duplicate_content_deduped_while_generating(self):
        first = self.store.begin('general', 'req-1', 'What about 3d game?')
        dup = self.store.begin('general', 'req-2', 'What  about   3d game?')
        self.assertEqual(dup['id'], first['id'])
        self.assertTrue(dup.get('idempotentReplay'))
        with self.assertRaises(ValueError):
            self.store.begin('general', 'req-3', 'A completely different question')

    def test_same_content_allowed_after_turn_finishes_with_new_request_id(self):
        first = self.store.begin('general', 'req-1', 'Check status')
        self.store.finish(first['id'], {'text': 'All good'})
        second = self.store.begin('general', 'req-2', 'Check status')
        self.assertNotEqual(second['id'], first['id'])
        self.assertFalse(second.get('existing'))

    def test_failed_or_stopped_turn_allows_immediate_retry(self):
        first = self.store.begin('general', 'req-1', 'Retry me')
        self.store.finish(first['id'], {'text': 'boom'}, status='failed')
        second = self.store.begin('general', 'req-2', 'Retry me')
        self.assertNotEqual(second['id'], first['id'])


class AgentRunStreamParserTests(unittest.TestCase):
    def test_zero_tool_reply_keeps_has_structured_work_false(self):
        from agent_run_stream import AgentRunTracker
        events = []
        tracker = AgentRunTracker(agent='claude', on_event=events.append)
        tracker.emit('run_start', title='Claude run', prompt='Hi')
        tracker.emit('answer_start')
        tracker.emit('answer_delta', text='Hello ')
        tracker.emit('answer_delta', text='there!')
        tracker.emit('run_done', status='done')
        snap = tracker.snapshot()
        self.assertFalse(snap['hasStructuredWork'])
        self.assertEqual(snap['phase'], 'done')
        self.assertEqual(snap['answer'], 'Hello there!')
        self.assertEqual(snap['branches'], [])
        self.assertTrue(all(e['runId'] == snap['runId'] and e['agent'] == 'claude' for e in events))

    def test_claude_stream_json_parses_parallel_tools_retry_deltas_and_usage(self):
        from agent_run_stream import AgentRunTracker, _new_parse_state, parse_claude_stream_line
        events = []
        deltas = []
        tracker = AgentRunTracker(agent='claude', on_event=events.append)
        state = _new_parse_state()
        lines = [
            json.dumps({
                'type': 'assistant',
                'message': {
                    'content': [
                        {'type': 'tool_use', 'id': 't1', 'name': 'WebSearch', 'input': {'query': 'ebike torque'}},
                        {'type': 'tool_use', 'id': 't2', 'name': 'WebFetch', 'input': {'url': 'https://example.com'}},
                    ],
                },
            }),
            json.dumps({
                'type': 'user',
                'message': {'content': [{'type': 'tool_result', 'tool_use_id': 't1', 'content': '3 bikes over 80 Nm'}]},
            }),
            json.dumps({
                'type': 'user',
                'message': {'content': [{'type': 'tool_result', 'tool_use_id': 't2', 'is_error': True, 'content': '429 Rate limit exceeded'}]},
            }),
            json.dumps({
                'type': 'user',
                'message': {'content': [{'type': 'tool_result', 'tool_use_id': 't2', 'is_error': False, 'content': 'Fetched range data'}]},
            }),
            json.dumps({'type': 'stream_event', 'event': {'type': 'content_block_delta', 'delta': {'type': 'text_delta', 'text': 'The Vela '}}}),
            json.dumps({'type': 'stream_event', 'event': {'type': 'content_block_delta', 'delta': {'type': 'text_delta', 'text': 'fits best.'}}}),
            json.dumps({'type': 'result', 'result': 'The Vela fits best.', 'usage': {'input_tokens': 1000, 'output_tokens': 250}}),
        ]
        for line in lines:
            parse_claude_stream_line(line, state, tracker=tracker, on_delta=deltas.append)
        tracker.emit('run_done', status='done')
        snap = tracker.snapshot()
        self.assertTrue(snap['hasStructuredWork'])
        self.assertEqual(deltas, ['The Vela ', 'fits best.'])
        self.assertEqual(len(snap['branches']), 2)
        self.assertEqual(snap['sources'], 2)
        self.assertEqual(snap['tokens'], 1250)
        b2 = next(b for b in snap['branches'] if b['id'] == 't2')
        self.assertTrue(any(s['state'] == 'retried' for s in b2['steps']))
        self.assertEqual(b2['state'], 'done')
        self.assertIn('Fetched range data', b2['summary'])

    def test_hermes_stream_json_parses_deltas_tools_and_tokens(self):
        from agent_run_stream import AgentRunTracker, _new_parse_state, parse_hermes_stream_line
        deltas = []
        tracker = AgentRunTracker(agent='hermes')
        state = _new_parse_state()
        lines = [
            json.dumps({'type': 'system', 'subtype': 'init', 'session_id': 'hermes-s1', 'model': 'm1'}),
            json.dumps({'type': 'tool_use', 'name': 'search_files', 'tool_call_id': 'hc1', 'input': {'pattern': 'TODO'}}),
            json.dumps({'type': 'tool_result', 'name': 'search_files', 'tool_call_id': 'hc1', 'output': 'Found 4 matches', 'duration_ms': 320, 'is_error': False}),
            json.dumps({'type': 'text', 'text': 'Here is '}),
            json.dumps({'type': 'text', 'text': 'the result.'}),
            json.dumps({'type': 'result', 'session_id': 'hermes-s1', 'text': 'Here is the result.', 'tokens': {'total': 840}}),
        ]
        for line in lines:
            parse_hermes_stream_line(line, state, tracker=tracker, on_delta=deltas.append)
        tracker.emit('run_done', status='done')
        snap = tracker.snapshot()
        self.assertTrue(snap['hasStructuredWork'])
        self.assertEqual(deltas, ['Here is ', 'the result.'])
        self.assertEqual(state['session_id'], 'hermes-s1')
        self.assertEqual(snap['tokens'], 840)
        self.assertEqual(snap['branches'][0]['elapsedSec'], 0.32)

    def test_codex_jsonl_parses_command_and_agent_message(self):
        from agent_run_stream import AgentRunTracker, _new_parse_state, parse_codex_stream_line
        deltas = []
        tracker = AgentRunTracker(agent='codex')
        state = _new_parse_state()
        lines = [
            json.dumps({'type': 'item.started', 'item': {'id': 'c1', 'type': 'command_execution', 'command': 'pytest -q'}}),
            json.dumps({'type': 'item.completed', 'item': {'id': 'c1', 'type': 'command_execution', 'command': 'pytest -q', 'exit_code': 0, 'aggregated_output': '12 passed'}}),
            json.dumps({'type': 'item.completed', 'item': {'id': 'm1', 'type': 'agent_message', 'text': 'All 12 tests passed.'}}),
            json.dumps({'type': 'turn.completed', 'usage': {'input_tokens': 500, 'output_tokens': 120}}),
        ]
        for line in lines:
            parse_codex_stream_line(line, state, tracker=tracker, on_delta=deltas.append)
        tracker.emit('run_done', status='done')
        snap = tracker.snapshot()
        self.assertTrue(snap['hasStructuredWork'])
        self.assertEqual(deltas, ['All 12 tests passed.'])
        self.assertEqual(snap['tokens'], 620)
        self.assertEqual(snap['branches'][0]['summary'], '12 passed')


class ParallelResearchTests(unittest.TestCase):
    def test_parallel_research_runs_branches_recovers_rate_limit_and_synthesizes(self):
        from agent_run_stream import AgentRunTracker, run_parallel_research
        events = []
        tracker = AgentRunTracker(agent='claude', on_event=events.append)
        attempts = {}
        lock = threading.Lock()

        def plan_fn(_q):
            return '["Compare torque", "Check range", "Check prices"]'

        def worker_fn(bid, title):
            with lock:
                attempts[bid] = attempts.get(bid, 0) + 1
                n = attempts[bid]
            if bid == 'p-2' and n == 1:
                return {'ok': False, 'error': 'HTTP 429 rate limit exceeded'}
            return {'ok': True, 'text': f'Finding for {title}', 'summary': f'OK: {title}', 'sources': 2, 'tokens': 150}

        def synth_fn(findings):
            out = 'Best match: ' + '; '.join(f['summary'] for f in findings)
            tracker.emit('answer_delta', text=out)
            return {'text': out, 'tokens': 1800}

        res = run_parallel_research(
            'Best e-bike under $2000?',
            agent='claude',
            plan_fn=plan_fn,
            run_worker=worker_fn,
            synthesize=synth_fn,
            tracker=tracker,
            retry_delay=0.01,
        )
        self.assertTrue(res['ok'])
        run = res['run']
        self.assertTrue(run['hasStructuredWork'])
        self.assertEqual(len(run['branches']), 3)
        self.assertEqual(run['sources'], 6)
        self.assertEqual(run['tokens'], 1800)
        self.assertEqual(attempts['p-2'], 2)
        kinds = [e['kind'] for e in events]
        self.assertIn('run_plan', kinds)
        self.assertIn('branch_retry', kinds)
        self.assertEqual(kinds[-1], 'run_done')
        p2 = next(b for b in run['branches'] if b['id'] == 'p-2')
        self.assertTrue(any(s['state'] == 'retried' for s in p2['steps']))


class GroupRoomPerAgentRunTests(unittest.TestCase):
    def test_group_turn_emits_separate_run_per_agent(self):
        from motchi_orchestration.group_room import GroupRoomStore, dispatch_group_turn
        from agent_state import Store
        with tempfile.TemporaryDirectory() as tmp:
            work_store = Store(Path(tmp) / 'store')
            room_store = GroupRoomStore(work_store)
            events = []

            def invoke(agent, _prompt, _ctx, tracker=None):
                tracker.emit('run_start', title=f'{agent} run')
                tracker.emit('branch_start', branchId=f'{agent}-b1', title=f'{agent} search')
                tracker.emit('branch_done', branchId=f'{agent}-b1', state='done', summary=f'{agent} found 1 item', sourcesDelta=1)
                tracker.emit('answer_start')
                tracker.emit('answer_delta', text=f'Reply from {agent}')
                tracker.emit('run_done', status='done')
                return {'text': f'Reply from {agent}', 'deliveryStatus': 'answered'}

            res = dispatch_group_turn(
                room_store,
                'project:p1:coding',
                '@claude @hermes compare caching',
                project_id='p1',
                members=['claude', 'hermes'],
                invoke_agent=invoke,
                on_run_event=events.append,
            )
            runs = res['agentRuns']
            self.assertEqual(len(runs), 2)
            run_ids = {r['runId'] for r in runs}
            agents = {r['agent'] for r in runs}
            self.assertEqual(len(run_ids), 2)
            self.assertEqual(agents, {'claude', 'hermes'})
            self.assertTrue(all(r['hasStructuredWork'] for r in runs))
            self.assertEqual(len({e['runId'] for e in events}), 2)


class ChatControllerAndWorkbenchStreamTests(unittest.TestCase):
    def test_controller_make_emitter_is_thread_safe_and_row_forwards_agent_runs(self):
        from chat_controller import ChatController
        from chat_workbench import row_for_workbench
        with tempfile.TemporaryDirectory() as tmp:
            events = []
            chat = ChatController(object(), Path(tmp) / 'chat.sqlite3')

            def route(_req):
                emit_run, emit_delta = chat.make_emitter()
                def worker(idx):
                    emit_run({'runId': f'r-{idx}', 'agent': 'claude', 'kind': 'branch_start', 'branchId': f'b-{idx}'})
                    emit_delta(f'part-{idx} ')
                threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
                return {'text': 'done', 'agentRuns': [{'runId': 'r-0', 'agent': 'claude', 'hasStructuredWork': True}]}

            res = chat.run({'text': 'Parallel test', 'operationId': 'op-1', 'conversationScope': 'open', '_emit': events.append}, route)
            run_events = [e for e in events if e['event'] == 'run_event']
            self.assertEqual(len(run_events), 4)
            seqs = [e['sequence'] for e in events]
            self.assertEqual(len(seqs), len(set(seqs)))
            turn_row = res['chat']['turns'][-1]
            wb_row = row_for_workbench(turn_row)
            self.assertEqual(wb_row['agentRuns'][0]['runId'], 'r-0')


    def test_claude_tool_title_upgrades_when_full_input_arrives(self):
        from agent_run_stream import AgentRunTracker, _new_parse_state, parse_claude_stream_line
        tracker = AgentRunTracker(agent='claude')
        state = _new_parse_state()
        parse_claude_stream_line(
            json.dumps({'type': 'stream_event', 'event': {'type': 'content_block_start', 'content_block': {'type': 'tool_use', 'id': 't9', 'name': 'WebSearch', 'input': {}}}}),
            state, tracker=tracker,
        )
        self.assertEqual(tracker.branches[0]['title'], 'WebSearch')
        parse_claude_stream_line(
            json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': 't9', 'name': 'WebSearch', 'input': {'query': 'motchi hub streaming'}}]}}),
            state, tracker=tracker,
        )
        self.assertEqual(tracker.branches[0]['title'], 'WebSearch: motchi hub streaming')


class SlashActionsResearchTests(unittest.TestCase):
    def test_research_and_parallel_recognized(self):
        from slash_actions import parse_slash_command, build_slash_prompt
        self.assertEqual(parse_slash_command('/research compare laptops'), ('research', 'compare laptops'))
        self.assertEqual(parse_slash_command('/parallel audit tests'), ('parallel', 'audit tests'))
        self.assertIn('PARALLEL RESEARCH MODE', build_slash_prompt('research', 'compare laptops'))

    def test_research_enquiry_persists_agent_runs_and_emits_ndjson(self):
        from workbench import Workbench
        from agent_state import Store
        with tempfile.TemporaryDirectory() as tmp:
            work = Workbench(Store(Path(tmp) / 'store'))
            events = []

            def fake_cli(_work, _agent, prompt, **_kw):
                on_delta = _kw.get('on_delta')
                if 'Return ONLY a JSON array' in prompt:
                    return {'text': '["Check speed", "Check cost", "Check risk"]', 'deliveryStatus': 'answered'}
                if 'Synthesize a crisp final answer' in prompt:
                    out = 'Recommended option:\n1. Fast\n2. Low cost\n3. Safe'
                    if on_delta:
                        on_delta('Recommended option:\n')
                        on_delta('1. Fast\n2. Low cost\n3. Safe')
                    return {'text': out, 'deliveryStatus': 'answered'}
                return {'text': f'Verified detail for {prompt[:30]}', 'deliveryStatus': 'answered'}

            with patch('chat_coordination._run_local_cli_fallback', side_effect=fake_cli), \
                 patch('chat_coordination.inspect_agent_route', return_value={'reachable': True, 'routeKind': 'claude_cli'}):
                row = work.enquire({'id': 'res-1', 'thread': 'general', 'text': '/research compare caches'}, events.append)

            self.assertEqual(row['status'], 'answered')
            self.assertEqual(len(row['agentRuns']), 1)
            run = row['agentRuns'][0]
            self.assertTrue(run['hasStructuredWork'])
            self.assertEqual(len(run['branches']), 3)
            self.assertEqual(row['slashResult']['command'], 'research')
            self.assertEqual([e['sequence'] for e in events], list(range(1, len(events) + 1)))
            run_kinds = [e['runEvent']['kind'] for e in events if e['event'] == 'run_event']
            self.assertIn('run_plan', run_kinds)
            self.assertEqual(run_kinds[-1], 'run_done')

    def test_project_group_thread_without_prefix_dispatches_per_agent_runs(self):
        from workbench import Workbench
        from agent_state import Store
        with tempfile.TemporaryDirectory() as tmp:
            work = Workbench(Store(Path(tmp) / 'store'))
            events = []

            def fake_cli(_work, agent, _prompt, **kw):
                tr = kw.get('tracker')
                if tr:
                    tr.emit('run_start', title=f'{agent} run')
                    tr.emit('branch_start', branchId=f'{agent}-1', title=f'{agent} inspect')
                    tr.emit('branch_done', branchId=f'{agent}-1', state='done', summary=f'{agent} checked', sourcesDelta=1)
                    tr.emit('answer_start')
                    tr.emit('answer_delta', text=f'Hi from {agent}')
                    tr.emit('run_done', status='done')
                return {'text': f'Hi from {agent}', 'deliveryStatus': 'answered', 'coordination': {'routeKind': f'{agent}_cli'}}

            with patch('chat_coordination._run_local_cli_fallback', side_effect=fake_cli), \
                 patch('chat_coordination.inspect_agent_route', return_value={'reachable': True, 'routeKind': 'cli'}):
                row = work.enquire(
                    {'id': 'grp-1', 'thread': 'project:p1:coding', 'text': '@claude @hermes review caching'},
                    events.append,
                )

            self.assertEqual(row['status'], 'answered')
            self.assertEqual(len(row['agentRuns']), 2)
            self.assertEqual({r['agent'] for r in row['agentRuns']}, {'claude', 'hermes'})
            self.assertEqual(len({r['runId'] for r in row['agentRuns']}), 2)
            self.assertEqual([e['sequence'] for e in events], list(range(1, len(events) + 1)))


if __name__ == '__main__':
    unittest.main()
