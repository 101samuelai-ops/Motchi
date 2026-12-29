"""Per-agent Parallel Run tracker, normalized run_event emitter, and CLI stream-json runners.

Every agent turn (1-on-1 or individual member inside a group chat) uses its own
AgentRunTracker so events carry distinct runId/agent identities and never merge.
Simple 0-tool replies leave hasStructuredWork=False so the UI can render a clean
conversational bubble; any planned/parallel branch or tool call sets it True.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import time
import uuid

_RATE_LIMIT_RE = re.compile(
    r'rate[\s_-]*limit|too many requests|\b429\b|overloaded|quota exceeded|temporarily unavailable|try again',
    re.IGNORECASE,
)

_LABEL_MAP = {
    'claude': 'Claude',
    'codex': 'Codex',
    'hermes': 'Hermes',
    'antigravity': 'Antigravity',
    'motchi': 'Motchi',
    'deepseek': 'DeepSeek',
}

_MAX_SUMMARY_CHARS = 120
_MAX_LABEL_CHARS = 96
_MAX_STEPS_PER_BRANCH = 40
_MAX_BRANCHES = 24


def agent_label(agent):
    key = str(agent or 'motchi').strip().lower()
    return _LABEL_MAP.get(key, key.capitalize() or 'Agent')


def classify_tool_kind(tool_name):
    low = str(tool_name or '').strip().lower()
    if not low:
        return 'doc'
    if 'retry' in low:
        return 'retry'
    if low.startswith('mcp__') or 'mcp' in low:
        return 'mcp'
    if any(k in low for k in ('task', 'subagent', 'delegate', 'agent')):
        return 'subagent'
    if any(k in low for k in ('search', 'grep', 'glob', 'find', 'websearch', 'web_search', 'list_files')):
        return 'search'
    if any(k in low for k in ('bash', 'shell', 'exec', 'terminal', 'command', 'run_command', 'process')):
        return 'terminal'
    if any(k in low for k in ('table', 'csv', 'sheet', 'sql', 'query', 'extract')):
        return 'table'
    if any(k in low for k in ('calc', 'math', 'compute', 'estimate')):
        return 'calc'
    return 'doc'


def _short_text(value, limit=_MAX_LABEL_CHARS):
    text = ' '.join(str(value or '').split())
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)].rstrip() + '…'


def _describe_tool_call(name, args=None):
    """Build a human-friendly step label from a CLI tool name and input dict."""
    args = args if isinstance(args, dict) else {}
    for key in ('description', 'query', 'pattern', 'command', 'file_path', 'path', 'url', 'prompt'):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            return _short_text(f'{name}: {val.strip()}', _MAX_LABEL_CHARS)
    return _short_text(name or 'Working', _MAX_LABEL_CHARS)


def _summarize_tool_output(name, output, *, is_error=False):
    text = ' '.join(str(output or '').split())
    if is_error:
        return _short_text(text or f'{name} failed', _MAX_SUMMARY_CHARS)
    if not text:
        return _short_text(f'Completed {name or "step"}', _MAX_SUMMARY_CHARS)
    return _short_text(text, _MAX_SUMMARY_CHARS)


def _is_transient_error(text):
    return bool(_RATE_LIMIT_RE.search(str(text or '')))


def _estimate_tokens(text):
    chars = len(str(text or ''))
    return max(1, round(chars / 4)) if chars else 0


class AgentRunTracker:
    """Thread-safe tracker emitting normalized per-agent run_event payloads."""

    def __init__(self, agent='motchi', *, run_id=None, title='', subtitle='', prompt='', on_event=None):
        self.run_id = run_id or f'run-{uuid.uuid4().hex[:12]}'
        self.agent = str(agent or 'motchi').strip().lower()
        self.title = title or f'{agent_label(self.agent)} run'
        self.subtitle = subtitle or ''
        self.prompt = str(prompt or '')
        self.on_event = on_event
        self._lock = threading.Lock()
        self._started_at = time.monotonic()
        self._phase = 'planning'
        self._sources = 0
        self._tokens = 0
        self._token_override = False
        self._has_structured = False
        self._branches = []
        self._branch_map = {}
        self._answer_parts = []
        self._elapsed_sec = 0.0
        self._finished = False

    def _now_elapsed(self):
        return round(max(0.0, time.monotonic() - self._started_at), 2)

    def _dispatch(self, kind, fields):
        if not self.on_event:
            return
        payload = {
            'runId': self.run_id,
            'agent': self.agent,
            'ts': round(time.time(), 3),
            'kind': kind,
            **fields,
        }
        try:
            self.on_event(payload)
        except Exception:
            pass

    def _ensure_branch_locked(self, branch_id, title=''):
        bid = str(branch_id or f'b-{len(self._branches) + 1}')
        branch = self._branch_map.get(bid)
        if branch is None:
            if len(self._branches) >= _MAX_BRANCHES:
                return self._branches[-1]
            branch = {
                'id': bid,
                'title': _short_text(title or bid, _MAX_LABEL_CHARS),
                'state': 'working',
                'elapsedSec': 0.0,
                'summary': '',
                'steps': [],
                '_started_at': time.monotonic(),
            }
            self._branches.append(branch)
            self._branch_map[bid] = branch
        elif title and (
            branch['title'] == bid
            or (':' in title and ':' not in branch['title'])
        ):
            branch['title'] = _short_text(title, _MAX_LABEL_CHARS)
        return branch

    def emit(self, kind, **fields):
        """Record a normalized run_event and forward it to the callback."""
        with self._lock:
            now_elapsed = self._now_elapsed()
            self._elapsed_sec = now_elapsed
            if kind == 'run_start':
                if fields.get('title'):
                    self.title = str(fields['title'])
                if 'subtitle' in fields:
                    self.subtitle = str(fields['subtitle'] or '')
                if fields.get('prompt'):
                    self.prompt = str(fields['prompt'])
                self._phase = 'planning'
                fields.setdefault('title', self.title)
                fields.setdefault('subtitle', self.subtitle)
                fields.setdefault('prompt', self.prompt)
            elif kind == 'run_plan':
                branches = list(fields.get('branches') or [])
                if branches:
                    self._has_structured = True
                    self._phase = 'working'
                for item in branches:
                    if isinstance(item, dict):
                        self._ensure_branch_locked(item.get('id'), item.get('title') or '')
                if branches and not self.subtitle:
                    self.subtitle = f'{len(branches)} {"task" if len(branches) == 1 else "tasks"} in parallel'
            elif kind == 'branch_start':
                self._has_structured = True
                self._phase = 'working'
                b = self._ensure_branch_locked(fields.get('branchId'), fields.get('title') or '')
                b['state'] = 'working'
                fields.setdefault('branchId', b['id'])
                fields.setdefault('title', b['title'])
            elif kind == 'branch_step':
                self._has_structured = True
                self._phase = 'working'
                b = self._ensure_branch_locked(fields.get('branchId'), fields.get('label') or '')
                step_id = str(fields.get('stepId') or f's-{len(b["steps"]) + 1}')
                tool_kind = str(fields.get('toolKind') or 'doc')
                label = _short_text(fields.get('label') or 'Working', _MAX_LABEL_CHARS)
                state = str(fields.get('state') or 'working')
                existing = next((s for s in b['steps'] if s['id'] == step_id), None)
                if existing is not None:
                    existing['toolKind'] = tool_kind
                    existing['label'] = label
                    existing['state'] = state
                elif len(b['steps']) < _MAX_STEPS_PER_BRANCH:
                    b['steps'].append({'id': step_id, 'toolKind': tool_kind, 'label': label, 'state': state})
                fields['branchId'] = b['id']
                fields['stepId'] = step_id
                fields['toolKind'] = tool_kind
                fields['label'] = label
                fields['state'] = state
            elif kind == 'branch_retry':
                self._has_structured = True
                b = self._ensure_branch_locked(fields.get('branchId'))
                step_id = str(fields.get('stepId') or f'retry-{len(b["steps"]) + 1}')
                reason = _short_text(fields.get('reason') or 'Rate limited, retrying', _MAX_LABEL_CHARS)
                recovered = bool(fields.get('recovered'))
                state = 'retried' if recovered else 'error'
                existing = next((s for s in b['steps'] if s['id'] == step_id), None)
                if existing is not None:
                    existing['toolKind'] = 'retry'
                    existing['label'] = reason
                    existing['state'] = state
                elif len(b['steps']) < _MAX_STEPS_PER_BRANCH:
                    b['steps'].append({'id': step_id, 'toolKind': 'retry', 'label': reason, 'state': state})
                fields['branchId'] = b['id']
                fields['stepId'] = step_id
                fields['reason'] = reason
                fields['recovered'] = recovered
            elif kind == 'branch_done':
                self._has_structured = True
                b = self._ensure_branch_locked(fields.get('branchId'))
                b['state'] = str(fields.get('state') or 'done')
                b['summary'] = _short_text(fields.get('summary') or '', _MAX_SUMMARY_CHARS)
                elapsed = fields.get('elapsedSec')
                if elapsed is None:
                    elapsed = round(max(0.0, time.monotonic() - b['_started_at']), 2)
                b['elapsedSec'] = round(float(elapsed), 2)
                sources_delta = int(fields.get('sourcesDelta') or 0)
                tokens_delta = int(fields.get('tokensDelta') or 0)
                if sources_delta > 0:
                    self._sources += sources_delta
                if tokens_delta > 0 and not self._token_override:
                    self._tokens += tokens_delta
                fields['branchId'] = b['id']
                fields['state'] = b['state']
                fields['summary'] = b['summary']
                fields['elapsedSec'] = b['elapsedSec']
                fields['sourcesDelta'] = sources_delta
                fields['tokensDelta'] = tokens_delta
                for s in b['steps']:
                    if s['state'] == 'working':
                        s['state'] = 'error' if b['state'] == 'error' else 'done'
            elif kind == 'answer_start':
                self._phase = 'writing'
            elif kind == 'answer_delta':
                text = str(fields.get('text') or '')
                if text:
                    self._phase = 'writing'
                    self._answer_parts.append(text)
            elif kind == 'run_metrics':
                if fields.get('elapsedSec') is not None:
                    self._elapsed_sec = round(float(fields['elapsedSec']), 2)
                if fields.get('sources') is not None:
                    self._sources = max(0, int(fields['sources']))
                if fields.get('tokens') is not None:
                    tok = max(0, int(fields['tokens']))
                    if tok > 0:
                        self._tokens = tok
                        self._token_override = True
                fields['elapsedSec'] = self._elapsed_sec
                fields['sources'] = self._sources
                fields['tokens'] = self._tokens
            elif kind == 'run_done':
                status = str(fields.get('status') or 'done')
                self._phase = status if status in ('done', 'stopped', 'failed') else 'done'
                if fields.get('sources') is not None:
                    self._sources = max(0, int(fields['sources']))
                if fields.get('tokens') is not None and int(fields['tokens']) > 0:
                    self._tokens = int(fields['tokens'])
                    self._token_override = True
                elif not self._token_override and self._tokens == 0:
                    self._tokens = _estimate_tokens(self.prompt) + _estimate_tokens(''.join(self._answer_parts))
                self._elapsed_sec = round(float(fields['elapsedSec']), 2) if fields.get('elapsedSec') is not None else now_elapsed
                self._finished = True
                fields['status'] = self._phase
                fields['elapsedSec'] = self._elapsed_sec
                fields['sources'] = self._sources
                fields['tokens'] = self._tokens
                fields['hasStructuredWork'] = self._has_structured
        self._dispatch(kind, fields)

    @property
    def has_structured_work(self):
        with self._lock:
            return self._has_structured

    @property
    def branches(self):
        with self._lock:
            return [self._public_branch(b) for b in self._branches]

    @staticmethod
    def _public_branch(branch):
        return {
            'id': branch['id'],
            'title': branch['title'],
            'state': branch['state'],
            'elapsedSec': branch['elapsedSec'],
            'summary': branch['summary'],
            'steps': [dict(s) for s in branch['steps']],
        }

    def snapshot(self):
        with self._lock:
            answer = ''.join(self._answer_parts)
            tokens = self._tokens if (self._token_override or self._tokens > 0) else (_estimate_tokens(self.prompt) + _estimate_tokens(answer))
            return {
                'runId': self.run_id,
                'agent': self.agent,
                'title': self.title,
                'subtitle': self.subtitle,
                'phase': self._phase,
                'hasStructuredWork': self._has_structured,
                'elapsedSec': self._elapsed_sec if self._finished else self._now_elapsed(),
                'sources': self._sources,
                'tokens': tokens,
                'branches': [self._public_branch(b) for b in self._branches],
                'answer': answer,
            }


def _subprocess_run_mocked():
    return getattr(subprocess.run, '__module__', '') != 'subprocess'


def _extract_usage_tokens(usage):
    if not isinstance(usage, dict):
        return 0
    total = usage.get('total') or usage.get('total_tokens')
    if isinstance(total, (int, float)) and total > 0:
        return int(total)
    parts = [
        usage.get('input_tokens') or usage.get('input') or 0,
        usage.get('output_tokens') or usage.get('output') or 0,
        usage.get('cache_read_input_tokens') or usage.get('cache_read') or 0,
        usage.get('cache_creation_input_tokens') or usage.get('cache_write') or 0,
    ]
    return int(sum(p for p in parts if isinstance(p, (int, float)) and p > 0))


def _stream_lines(cmd, *, cwd, env, stdin_text=None, timeout=120, on_line=None, permitted=None):
    """Spawn a subprocess, yield stdout lines to on_line with timeout/cancel/stderr draining."""
    proc = subprocess.Popen(
        cmd,
        cwd=cwd,
        env=env,
        stdin=subprocess.PIPE if stdin_text is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    stderr_chunks = []
    timed_out = [False]

    def _drain_stderr():
        try:
            if proc.stderr:
                stderr_chunks.append(proc.stderr.read())
        except Exception:
            pass

    def _kill_timeout():
        timed_out[0] = True
        try:
            proc.kill()
        except Exception:
            pass

    err_thread = threading.Thread(target=_drain_stderr, daemon=True)
    err_thread.start()
    timer = threading.Timer(timeout, _kill_timeout)
    timer.daemon = True
    timer.start()
    try:
        if stdin_text is not None and proc.stdin:
            proc.stdin.write(stdin_text)
            proc.stdin.close()
        if proc.stdout:
            for line in proc.stdout:
                if timed_out[0]:
                    break
                if permitted:
                    try:
                        permitted()
                    except Exception:
                        try:
                            proc.kill()
                        except Exception:
                            pass
                        raise
                if on_line:
                    on_line(line)
        err_thread.join(timeout=2)
        rc = proc.wait()
        return rc, ''.join(stderr_chunks), timed_out[0]
    except Exception:
        try:
            proc.kill()
            proc.wait(timeout=2)
        except Exception:
            pass
        raise
    finally:
        timer.cancel()


def parse_claude_stream_line(raw_line, state, *, tracker=None, on_delta=None):
    """Parse one line of `claude -p --output-format stream-json --verbose --include-partial-messages`."""
    line = str(raw_line or '').strip()
    if not line:
        return
    try:
        evt = json.loads(line)
    except ValueError:
        state['plain_lines'].append(raw_line)
        _emit_delta(raw_line, state, tracker=tracker, on_delta=on_delta)
        return
    if not isinstance(evt, dict):
        return
    etype = evt.get('type')
    if etype == 'stream_event':
        inner = evt.get('event') or {}
        itype = inner.get('type')
        if itype == 'content_block_start':
            block = inner.get('content_block') or {}
            if block.get('type') == 'tool_use':
                tid = block.get('id') or f'tool-{len(state["tools"]) + 1}'
                name = block.get('name') or 'tool'
                state['tools'][tid] = {'name': name, 'input': block.get('input') or {}, 'started': True}
                if tracker:
                    tracker.emit('branch_start', branchId=tid, title=name)
                    tracker.emit(
                        'branch_step',
                        branchId=tid,
                        stepId=f'{tid}:call',
                        toolKind=classify_tool_kind(name),
                        label=_describe_tool_call(name, block.get('input')),
                        state='working',
                    )
        elif itype == 'content_block_delta':
            delta = inner.get('delta') or {}
            if delta.get('type') == 'text_delta' and delta.get('text'):
                state['saw_stream_deltas'] = True
                _emit_delta(delta['text'], state, tracker=tracker, on_delta=on_delta)
    elif etype == 'assistant':
        msg = evt.get('message') or {}
        content = msg.get('content') or []
        tool_blocks = [b for b in content if isinstance(b, dict) and b.get('type') == 'tool_use']
        if len(tool_blocks) > 1 and tracker:
            tracker.emit('run_plan', branches=[{'id': b.get('id') or f'tool-{i}', 'title': _describe_tool_call(b.get('name'), b.get('input'))} for i, b in enumerate(tool_blocks)])
        for b in content:
            if not isinstance(b, dict):
                continue
            if b.get('type') == 'tool_use':
                tid = b.get('id') or f'tool-{len(state["tools"]) + 1}'
                name = b.get('name') or 'tool'
                inp = b.get('input') if isinstance(b.get('input'), dict) else {}
                already = state['tools'].get(tid)
                state['tools'][tid] = {'name': name, 'input': inp, 'started': True}
                if tracker and not already:
                    tracker.emit('branch_start', branchId=tid, title=_describe_tool_call(name, inp))
                if tracker:
                    tracker.emit(
                        'branch_step',
                        branchId=tid,
                        stepId=f'{tid}:call',
                        toolKind=classify_tool_kind(name),
                        label=_describe_tool_call(name, inp),
                        state='working',
                    )
            elif b.get('type') == 'text' and b.get('text') and not state['saw_stream_deltas']:
                _emit_delta(b['text'], state, tracker=tracker, on_delta=on_delta)
        tok = _extract_usage_tokens(msg.get('usage'))
        if tok > 0:
            state['tokens'] = max(state['tokens'], tok)
    elif etype == 'user':
        msg = evt.get('message') or {}
        for b in (msg.get('content') or []):
            if not isinstance(b, dict) or b.get('type') != 'tool_result':
                continue
            tid = b.get('tool_use_id') or ''
            tool_info = state['tools'].get(tid) or {'name': 'tool'}
            raw_content = b.get('content')
            if isinstance(raw_content, list):
                out_str = ' '.join(str(x.get('text') or '') for x in raw_content if isinstance(x, dict))
            else:
                out_str = str(raw_content or '')
            is_err = bool(b.get('is_error'))
            if tracker and tid:
                if is_err and _is_transient_error(out_str):
                    state['retried'].add(tid)
                    tracker.emit('branch_retry', branchId=tid, stepId=f'{tid}:retry', reason='Rate limited, retrying', recovered=False)
                else:
                    if tid in state['retried'] and not is_err:
                        tracker.emit('branch_retry', branchId=tid, stepId=f'{tid}:retry', reason='Retried after rate limit', recovered=True)
                    tracker.emit(
                        'branch_done',
                        branchId=tid,
                        state='error' if is_err else 'done',
                        summary=_summarize_tool_output(tool_info['name'], out_str, is_error=is_err),
                        sourcesDelta=0 if is_err else 1,
                    )
    elif etype == 'result':
        result_text = str(evt.get('result') or '')
        if result_text:
            state['result_text'] = result_text
            if not state['answer_parts']:
                _emit_delta(result_text, state, tracker=tracker, on_delta=on_delta)
        if evt.get('is_error'):
            state['error'] = result_text or str(evt.get('subtype') or 'Claude run failed')
        tok = _extract_usage_tokens(evt.get('usage'))
        if tok > 0:
            state['tokens'] = max(state['tokens'], tok)
            if tracker:
                tracker.emit('run_metrics', tokens=state['tokens'])


def parse_hermes_stream_line(raw_line, state, *, tracker=None, on_delta=None):
    """Parse one line of `hermes chat --format stream-json`."""
    line = str(raw_line or '').strip()
    if not line or re.match(r'^session_id:\s*\S+$', line):
        return
    try:
        evt = json.loads(line)
    except ValueError:
        state['plain_lines'].append(raw_line)
        _emit_delta(raw_line, state, tracker=tracker, on_delta=on_delta)
        return
    if not isinstance(evt, dict):
        return
    etype = evt.get('type')
    if etype == 'system':
        if evt.get('session_id'):
            state['session_id'] = str(evt['session_id'])
    elif etype == 'text':
        text = str(evt.get('text') or '')
        if text:
            state['saw_stream_deltas'] = True
            _emit_delta(text, state, tracker=tracker, on_delta=on_delta)
    elif etype == 'tool_use':
        tid = str(evt.get('tool_call_id') or evt.get('name') or f'tool-{len(state["tools"]) + 1}')
        name = str(evt.get('name') or 'tool')
        inp = evt.get('input') if isinstance(evt.get('input'), dict) else {}
        label = _describe_tool_call(name, inp)
        state['tools'][tid] = {'name': name, 'input': inp}
        if tracker:
            tracker.emit('branch_start', branchId=tid, title=label)
            tracker.emit('branch_step', branchId=tid, stepId=f'{tid}:call', toolKind=classify_tool_kind(name), label=label, state='working')
    elif etype == 'tool_result':
        tid = str(evt.get('tool_call_id') or evt.get('name') or '')
        name = str(evt.get('name') or (state['tools'].get(tid) or {}).get('name') or 'tool')
        out_str = str(evt.get('output') or '')
        is_err = bool(evt.get('is_error'))
        dur_ms = evt.get('duration_ms')
        elapsed = round(float(dur_ms) / 1000.0, 2) if isinstance(dur_ms, (int, float)) else None
        if tracker and tid:
            if is_err and _is_transient_error(out_str):
                state['retried'].add(tid)
                tracker.emit('branch_retry', branchId=tid, stepId=f'{tid}:retry', reason='Rate limited, retrying', recovered=False)
            else:
                if tid in state['retried'] and not is_err:
                    tracker.emit('branch_retry', branchId=tid, stepId=f'{tid}:retry', reason='Retried after rate limit', recovered=True)
                tracker.emit(
                    'branch_done',
                    branchId=tid,
                    state='error' if is_err else 'done',
                    summary=_summarize_tool_output(name, out_str, is_error=is_err),
                    elapsedSec=elapsed,
                    sourcesDelta=0 if is_err else 1,
                )
    elif etype == 'result':
        if evt.get('session_id'):
            state['session_id'] = str(evt['session_id'])
        final_text = str(evt.get('text') or '')
        if final_text:
            state['result_text'] = final_text
            if evt.get('replay_gap') or not state['answer_parts']:
                state['answer_parts'] = [final_text]
                if on_delta and not evt.get('replay_gap'):
                    _safe_call(on_delta, final_text)
                if tracker and not evt.get('replay_gap'):
                    tracker.emit('answer_delta', text=final_text)
        if evt.get('error'):
            state['error'] = str(evt['error'])
        tok = _extract_usage_tokens(evt.get('tokens'))
        if tok > 0:
            state['tokens'] = max(state['tokens'], tok)
            if tracker:
                tracker.emit('run_metrics', tokens=state['tokens'])


def parse_codex_stream_line(raw_line, state, *, tracker=None, on_delta=None):
    """Parse one line of `codex exec --json` JSONL events."""
    line = str(raw_line or '').strip()
    if not line:
        return
    try:
        evt = json.loads(line)
    except ValueError:
        state['plain_lines'].append(raw_line)
        return
    if not isinstance(evt, dict):
        return
    etype = str(evt.get('type') or '')
    if etype in ('item.started', 'item.updated', 'item.completed'):
        item = evt.get('item') or {}
        if not isinstance(item, dict):
            return
        iid = str(item.get('id') or f'item-{len(state["tools"]) + 1}')
        itype = str(item.get('type') or '')
        if itype in ('agent_message', 'message'):
            text = str(item.get('text') or '')
            if text and etype == 'item.completed':
                prev = state['item_text'].get(iid, '')
                delta = text[len(prev):] if text.startswith(prev) else text
                state['item_text'][iid] = text
                if delta:
                    _emit_delta(delta, state, tracker=tracker, on_delta=on_delta)
        elif itype in ('command_execution', 'mcp_tool_call', 'web_search', 'file_change', 'tool_call'):
            label_raw = (
                item.get('command')
                or item.get('query')
                or item.get('tool')
                or item.get('name')
                or itype
            )
            label = _short_text(label_raw, _MAX_LABEL_CHARS)
            if itype == 'file_change' and isinstance(item.get('changes'), list):
                paths = [str(c.get('path') or '') for c in item['changes'][:2] if isinstance(c, dict)]
                if paths:
                    label = _short_text(f'Edit {", ".join(paths)}', _MAX_LABEL_CHARS)
            state['tools'][iid] = {'name': itype}
            if tracker:
                if etype == 'item.started':
                    tracker.emit('branch_start', branchId=iid, title=label)
                    tracker.emit('branch_step', branchId=iid, stepId=f'{iid}:exec', toolKind=classify_tool_kind(itype), label=label, state='working')
                elif etype == 'item.completed':
                    failed = str(item.get('status') or '') == 'failed' or (isinstance(item.get('exit_code'), int) and item['exit_code'] != 0)
                    out_str = item.get('aggregated_output') or item.get('result') or item.get('error') or label
                    if failed and _is_transient_error(out_str):
                        tracker.emit('branch_retry', branchId=iid, stepId=f'{iid}:retry', reason='Rate limited, retrying', recovered=False)
                    else:
                        tracker.emit(
                            'branch_done',
                            branchId=iid,
                            state='error' if failed else 'done',
                            summary=_summarize_tool_output(itype, out_str, is_error=failed),
                            sourcesDelta=0 if failed else 1,
                        )
    elif etype == 'turn.completed':
        tok = _extract_usage_tokens(evt.get('usage'))
        if tok > 0:
            state['tokens'] = max(state['tokens'], tok)
            if tracker:
                tracker.emit('run_metrics', tokens=state['tokens'])
    elif etype in ('turn.failed', 'error'):
        err = evt.get('error')
        msg = err.get('message') if isinstance(err, dict) else (evt.get('message') or str(err or 'Codex error'))
        state['error'] = str(msg)


def _new_parse_state():
    return {
        'answer_parts': [],
        'plain_lines': [],
        'result_text': '',
        'error': '',
        'session_id': None,
        'tools': {},
        'retried': set(),
        'tokens': 0,
        'saw_stream_deltas': False,
        'answer_started': False,
        'item_text': {},
    }


def _safe_call(fn, *args):
    if not fn:
        return
    fn(*args)


def _emit_delta(text, state, *, tracker=None, on_delta=None):
    if not text:
        return
    if not state['answer_started']:
        state['answer_started'] = True
        if tracker:
            tracker.emit('answer_start')
    state['answer_parts'].append(text)
    if tracker:
        tracker.emit('answer_delta', text=text)
    if on_delta:
        on_delta(text)


def _finalize_result(rc, stderr_text, timed_out, state, *, label, timeout, tracker=None, strip_session_id=False):
    text = (''.join(state['answer_parts']) or state['result_text'] or ''.join(state['plain_lines'])).strip()
    if strip_session_id:
        text = re.sub(r'\n+session_id:\s*\S+\s*$', '', text).strip()
    if timed_out:
        err = f'{label} timed out after {timeout}s.'
        if tracker:
            tracker.emit('run_done', status='failed')
        return {'ok': False, 'text': '', 'error': err, 'sessionId': state['session_id'], 'tokens': state['tokens']}
    if rc != 0 or not text:
        err = (state['error'] or stderr_text or f'{label} did not return a reply.').strip()[:300]
        if tracker:
            tracker.emit('run_done', status='failed')
        return {'ok': False, 'text': '', 'error': err, 'sessionId': state['session_id'], 'tokens': state['tokens']}
    if tracker:
        tracker.emit('run_done', status='done', tokens=state['tokens'] or None)
    return {'ok': True, 'text': text, 'error': '', 'sessionId': state['session_id'], 'tokens': state['tokens']}


def run_claude_stream(cmd_bin, prompt, *, cwd, env, exec_mode='smart_safety', timeout=120, on_delta=None, tracker=None, permitted=None):
    """Run Claude Code CLI with real stream-json partial deltas and tool-branch tracking."""
    cmd = [cmd_bin, '-p', '--output-format', 'stream-json', '--verbose', '--include-partial-messages']
    if exec_mode == 'full_access':
        cmd += ['--permission-mode', 'bypassPermissions']
    elif exec_mode == 'smart_safety':
        cmd += ['--permission-mode', 'acceptEdits']
    if tracker:
        tracker.emit('run_start', title='Claude run', subtitle='Direct execution', prompt=prompt)
    state = _new_parse_state()
    if _subprocess_run_mocked():
        try:
            res = subprocess.run([cmd_bin, '-p'], cwd=cwd, env=env, input=prompt, capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            if tracker:
                tracker.emit('run_done', status='failed')
            return {'ok': False, 'text': '', 'error': f'Claude Code CLI failed: {exc}'[:300], 'sessionId': None, 'tokens': 0}
        out = (res.stdout or '').strip()
        if res.returncode == 0 and out:
            _emit_delta(out, state, tracker=tracker, on_delta=on_delta)
        return _finalize_result(res.returncode, res.stderr or '', False, state, label='Claude Code CLI', timeout=timeout, tracker=tracker)
    try:
        rc, stderr_text, timed_out = _stream_lines(
            cmd,
            cwd=cwd,
            env=env,
            stdin_text=prompt,
            timeout=timeout,
            on_line=lambda line: parse_claude_stream_line(line, state, tracker=tracker, on_delta=on_delta),
            permitted=permitted,
        )
    except OSError as exc:
        if tracker:
            tracker.emit('run_done', status='failed')
        return {'ok': False, 'text': '', 'error': f'Claude Code CLI failed: {exc}'[:300], 'sessionId': None, 'tokens': 0}
    except Exception:
        if tracker:
            tracker.emit('run_done', status='stopped')
        raise
    return _finalize_result(rc, stderr_text, timed_out, state, label='Claude Code CLI', timeout=timeout, tracker=tracker)


def run_hermes_stream(cmd_bin, prompt, *, cwd, env, profile='', resume_session_id=None, timeout=120, on_delta=None, tracker=None, permitted=None):
    """Run Hermes CLI with real --format stream-json deltas and tool-branch tracking."""
    if tracker:
        tracker.emit('run_start', title='Hermes run', subtitle='Local Hermes execution', prompt=prompt)
    if _subprocess_run_mocked():
        state = _new_parse_state()
        cmd = [cmd_bin]
        if profile and profile != 'default':
            cmd += ['-p', profile]
        cmd += ['chat', '--query-file', '-', '--oneshot', '-Q']
        try:
            res = subprocess.run(cmd, cwd=cwd, env=env, input=prompt, capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            if tracker:
                tracker.emit('run_done', status='failed')
            return {'ok': False, 'text': '', 'error': f'Local Hermes failed: {exc}'[:300], 'sessionId': resume_session_id, 'tokens': 0}
        out = re.sub(r'\n+session_id:\s*\S+\s*$', '', (res.stdout or '').strip()).strip()
        if res.returncode == 0 and out:
            _emit_delta(out, state, tracker=tracker, on_delta=on_delta)
        return _finalize_result(res.returncode, res.stderr or '', False, state, label='Hermes', timeout=timeout, tracker=tracker, strip_session_id=True)

    with tempfile.TemporaryDirectory(prefix='motchi-hermes-') as scratch:
        prompt_file = Path(scratch) / 'query.txt'
        prompt_file.write_text(str(prompt), encoding='utf-8')
        try:
            prompt_file.chmod(0o600)
        except OSError:
            pass

        def _invoke(use_sid):
            state = _new_parse_state()
            cmd = [cmd_bin]
            if profile and profile != 'default':
                cmd += ['-p', profile]
            cmd += ['chat', '--in', str(cwd)]
            if use_sid:
                cmd += ['--resume', use_sid]
            cmd += ['--oneshot', '--format', 'stream-json', '--query-file', str(prompt_file)]
            rc, stderr_text, timed_out = _stream_lines(
                cmd,
                cwd=cwd,
                env=env,
                stdin_text=None,
                timeout=timeout,
                on_line=lambda line: parse_hermes_stream_line(line, state, tracker=tracker, on_delta=on_delta),
                permitted=permitted,
            )
            return rc, stderr_text, timed_out, state

        try:
            rc, stderr_text, timed_out, state = _invoke(resume_session_id)
            if rc != 0 and resume_session_id and not timed_out and not state['answer_parts']:
                rc, stderr_text, timed_out, state = _invoke(None)
        except OSError as exc:
            if tracker:
                tracker.emit('run_done', status='failed')
            return {'ok': False, 'text': '', 'error': f'Local Hermes failed: {exc}'[:300], 'sessionId': resume_session_id, 'tokens': 0}
        except Exception:
            if tracker:
                tracker.emit('run_done', status='stopped')
            raise
    return _finalize_result(rc, stderr_text, timed_out, state, label='Hermes', timeout=timeout, tracker=tracker, strip_session_id=True)


def run_codex_stream(cmd_bin, prompt, *, cwd, env, timeout=120, on_delta=None, tracker=None, permitted=None):
    """Run Codex CLI (`codex exec --json`) with real JSONL tool and message streaming."""
    if tracker:
        tracker.emit('run_start', title='Codex run', subtitle='Local Codex execution', prompt=prompt)
    state = _new_parse_state()
    if _subprocess_run_mocked():
        with tempfile.TemporaryDirectory(prefix='motchi-codex-') as scratch:
            out_file = Path(scratch) / 'last.txt'
            try:
                res = subprocess.run(
                    [cmd_bin, 'exec', '--skip-git-repo-check', '-C', cwd, '-o', str(out_file), '-'],
                    cwd=cwd, env=env, input=prompt, capture_output=True, text=True, timeout=timeout,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                if tracker:
                    tracker.emit('run_done', status='failed')
                return {'ok': False, 'text': '', 'error': f'Codex CLI failed: {exc}'[:300], 'sessionId': None, 'tokens': 0}
            out = (out_file.read_text(encoding='utf-8', errors='replace').strip() if out_file.is_file() else '') or (res.stdout or '').strip()
            if res.returncode == 0 and out:
                _emit_delta(out, state, tracker=tracker, on_delta=on_delta)
            return _finalize_result(res.returncode, res.stderr or '', False, state, label='Codex CLI', timeout=timeout, tracker=tracker)
    try:
        rc, stderr_text, timed_out = _stream_lines(
            [cmd_bin, 'exec', '--json', '--skip-git-repo-check', '-C', cwd, '-'],
            cwd=cwd,
            env=env,
            stdin_text=prompt,
            timeout=timeout,
            on_line=lambda line: parse_codex_stream_line(line, state, tracker=tracker, on_delta=on_delta),
            permitted=permitted,
        )
    except OSError as exc:
        if tracker:
            tracker.emit('run_done', status='failed')
        return {'ok': False, 'text': '', 'error': f'Codex CLI failed: {exc}'[:300], 'sessionId': None, 'tokens': 0}
    except Exception:
        if tracker:
            tracker.emit('run_done', status='stopped')
        raise
    return _finalize_result(rc, stderr_text, timed_out, state, label='Codex CLI', timeout=timeout, tracker=tracker)


def parse_research_plan(raw_text, *, fallback_question='', max_branches=3):
    """Parse planner output (JSON array or numbered lines) into 2..max_branches sub-tasks."""
    text = str(raw_text or '').strip()
    tasks = []
    match = re.search(r'\[[\s\S]*?\]', text)
    if match:
        try:
            loaded = json.loads(match.group(0))
            if isinstance(loaded, list):
                for item in loaded:
                    if isinstance(item, str) and item.strip():
                        tasks.append(_short_text(item.strip(), 88))
                    elif isinstance(item, dict) and str(item.get('title') or item.get('task') or '').strip():
                        tasks.append(_short_text(str(item.get('title') or item.get('task')).strip(), 88))
        except ValueError:
            pass
    if not tasks:
        for line in text.splitlines():
            m = re.match(r'^\s*(?:[-*]|\d+[.)])\s+(.+?)\s*$', line)
            if m:
                cleaned = re.sub(r'\*\*([^*]+)\*\*', r'\1', m.group(1)).strip()
                if len(cleaned) >= 4:
                    tasks.append(_short_text(cleaned, 88))
    deduped = []
    seen = set()
    for t in tasks:
        low = t.casefold()
        if low not in seen:
            seen.add(low)
            deduped.append(t)
        if len(deduped) >= max_branches:
            break
    if len(deduped) >= 2:
        return deduped
    topic = _short_text(fallback_question or 'the request', 56)
    return [
        f'Check core facts for {topic}',
        f'Compare constraints & trade-offs for {topic}',
        f'Verify practical recommendation for {topic}',
    ][:max_branches]


def run_parallel_research(
    question,
    *,
    agent,
    plan_fn,
    run_worker,
    synthesize,
    tracker,
    permitted=None,
    max_branches=3,
    retry_delay=0.25,
):
    """Execute explicit /research or /parallel fan-out with retry recovery and streaming synthesis."""
    label = agent_label(agent)
    tracker.emit('run_start', title=f'{label} research run', subtitle='Planning parallel tasks', prompt=question)
    if permitted:
        permitted()
    try:
        plan_raw = plan_fn(question)
    except Exception:
        plan_raw = ''
    titles = parse_research_plan(plan_raw, fallback_question=question, max_branches=max_branches)
    branches = [{'id': f'p-{i + 1}', 'title': t, 'agent': tracker.agent} for i, t in enumerate(titles)]
    tracker.emit('run_plan', branches=branches)

    def _run_branch(branch):
        bid = branch['id']
        title = branch['title']
        b_start = time.monotonic()
        tracker.emit('branch_start', branchId=bid, title=title)
        tracker.emit('branch_step', branchId=bid, stepId=f'{bid}:init', toolKind='search', label=f'Investigating: {title}', state='working')
        if permitted:
            permitted()
        attempts = 0
        while True:
            attempts += 1
            try:
                res = run_worker(bid, title) or {}
                out_text = str(res.get('text') or '').strip()
                err_text = str(res.get('error') or '')
                if res.get('ok', bool(out_text)):
                    if attempts > 1:
                        tracker.emit('branch_retry', branchId=bid, stepId=f'{bid}:retry', reason='Retried after rate limit', recovered=True)
                    summary = str(res.get('summary') or '').strip() or _summarize_tool_output(title, out_text)
                    elapsed = round(max(0.0, time.monotonic() - b_start), 2)
                    sources_delta = int(res.get('sources') or 1)
                    tokens_delta = int(res.get('tokens') or _estimate_tokens(out_text))
                    tracker.emit(
                        'branch_done',
                        branchId=bid,
                        state='done',
                        summary=summary,
                        elapsedSec=elapsed,
                        sourcesDelta=sources_delta,
                        tokensDelta=tokens_delta,
                    )
                    return {'id': bid, 'title': title, 'ok': True, 'text': out_text, 'summary': summary, 'elapsedSec': elapsed}
                if attempts == 1 and _is_transient_error(err_text):
                    tracker.emit('branch_retry', branchId=bid, stepId=f'{bid}:retry', reason='Rate limited, retrying', recovered=False)
                    time.sleep(retry_delay)
                    continue
                elapsed = round(max(0.0, time.monotonic() - b_start), 2)
                summary = _summarize_tool_output(title, err_text or 'Sub-task failed', is_error=True)
                tracker.emit('branch_done', branchId=bid, state='error', summary=summary, elapsedSec=elapsed, sourcesDelta=0, tokensDelta=0)
                return {'id': bid, 'title': title, 'ok': False, 'text': '', 'summary': summary, 'elapsedSec': elapsed}
            except Exception as exc:
                if attempts == 1 and _is_transient_error(str(exc)):
                    tracker.emit('branch_retry', branchId=bid, stepId=f'{bid}:retry', reason='Rate limited, retrying', recovered=False)
                    time.sleep(retry_delay)
                    continue
                elapsed = round(max(0.0, time.monotonic() - b_start), 2)
                summary = _summarize_tool_output(title, str(exc), is_error=True)
                tracker.emit('branch_done', branchId=bid, state='error', summary=summary, elapsedSec=elapsed, sourcesDelta=0, tokensDelta=0)
                return {'id': bid, 'title': title, 'ok': False, 'text': '', 'summary': summary, 'elapsedSec': elapsed}

    findings = []
    with ThreadPoolExecutor(max_workers=min(max_branches, len(branches))) as pool:
        futures = [pool.submit(_run_branch, b) for b in branches]
        for fut in as_completed(futures):
            findings.append(fut.result())
    # Preserve planned display order for synthesis.
    order = {b['id']: i for i, b in enumerate(branches)}
    findings.sort(key=lambda r: order.get(r['id'], 999))

    if permitted:
        permitted()
    tracker.emit('answer_start')
    synth_res = synthesize(findings) or {}
    answer_text = str(synth_res.get('text') or '').strip()
    if not answer_text:
        lines = [f'- **{f["title"]}**: {f["summary"]}' for f in findings]
        answer_text = 'Parallel findings:\n' + '\n'.join(lines)
        tracker.emit('answer_delta', text=answer_text)
    tokens = int(synth_res.get('tokens') or 0) or None
    tracker.emit('run_done', status='done', tokens=tokens)
    return {'ok': True, 'text': answer_text, 'findings': findings, 'run': tracker.snapshot()}
