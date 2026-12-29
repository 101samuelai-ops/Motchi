"""The portable Hub uses the same durable conversation engine as the Mac bubble."""
import json
import os
from pathlib import Path
import re
import shutil
from chat_controller import ChatController, MEMO_SCHEMA, compaction_prompt
from chat_runtime import ChatStore, AnswerUnavailable, compact_command
from chat_attachments import agent_dispatch_text, display_question, model_attachment_prompt, normalize_attachments
from agent_store import state
import project_discussion


def conversation_store(work):
    return ChatStore(work.store.folder/'conversations.sqlite3',shared_general=True,paper_planes=work.store.db)


def views(work, *, agent_replies=None):
    chat=conversation_store(work)
    with chat.connect() as c:
        threads=[r[0] for r in c.execute("SELECT thread FROM chat_memory UNION SELECT thread FROM chat_clears UNION SELECT thread FROM chat_meta")]
    return {thread:chat.view(thread, agent_replies=agent_replies) for thread in threads}


def update_meta(work, args):
    thread = state.text(args.get('thread'), 'thread', 200)
    chat = conversation_store(work)
    project_id = args.get('projectId')
    if project_id is not None:
        if not isinstance(project_id, str):
            raise ValueError('Invalid project identifier.')
        if project_id.strip():
            work.store.project(project_id.strip())
    return chat.set_meta(
        thread,
        title=args.get('title') if 'title' in args else None,
        pinned=bool(args['pinned']) if 'pinned' in args else None,
        unread=bool(args['unread']) if 'unread' in args else None,
        archived=bool(args['archived']) if 'archived' in args else None,
        project_id=project_id if 'projectId' in args else None,
    )


def branch_chat(work, args):
    thread = state.text(args.get('thread'), 'thread', 200)
    new_thread = state.text(args['newThread'], 'branch thread', 200) if args.get('newThread') is not None else None
    title = state.text(args['title'], 'chat title', 120) if args.get('title') is not None else None
    mode = str(args.get('mode') or 'full').strip().lower()
    has_project = 'projectId' in args and args['projectId'] is not None
    project_id = None
    if has_project:
        if not isinstance(args['projectId'], str) or len(args['projectId']) > 200:
            raise ValueError('Invalid project identifier.')
        project_id = args['projectId'].strip()
        if project_id:
            work.store.project(project_id)
    chat = conversation_store(work)
    return chat.branch(thread, new_thread=new_thread, title=title, project_id=project_id if has_project else None, mode=mode)


def export_chat(work, args):
    thread = state.text(args.get('thread'), 'thread', 200)
    fmt = str(args.get('format') or 'markdown').strip().lower()
    chat = conversation_store(work)
    return chat.export_chat(thread, fmt=fmt)


def _compact_message(out, fallback_error=None):
    if out['status'] == 'compacted':
        word = 'turn' if out['compactedTurns'] == 1 else 'turns'
        return f'Compacted {out["compactedTurns"]} older {word} into the conversation memo. Recent turns and full local history remain intact.'
    if out['status'] in ('nothing_eligible', 'conflict'):
        return out['reason']
    return fallback_error or out.get('error') or 'Memory compression is unavailable. Originals remain in local history.'


def compact(work, args):
    from discussion_session import DiscussionSessions
    from workbench import enquiry_flags
    thread = state.text(args.get('thread'), 'thread', 200)
    chat = conversation_store(work)
    thread = chat.thread_key(thread)
    chat.import_legacy(thread, work.store.db)
    session = None
    last_error = None

    def summarize(old, rows):
        nonlocal session, last_error
        import subprocess as _sub
        routing = work.routing.settings()
        brain_agent = (routing.get('brainAgent') or routing.get('coordinator') or 'codex').strip().lower()
        brain_profile = (routing.get('brainProfile') or '').strip()
        memo_prompt = compaction_prompt(old, rows)
        if brain_agent == 'hermes':
            hermes_bin = shutil.which('hermes') or next((str(p) for p in (Path.home()/'.local/bin/hermes', Path('/opt/homebrew/bin/hermes'), Path('/usr/local/bin/hermes')) if p.is_file()), None)
            if not hermes_bin:
                last_error = 'Install Hermes CLI before compacting with Hermes Brain.'
                raise AnswerUnavailable(last_error)
            cmd = [hermes_bin]
            if brain_profile and brain_profile != 'default':
                cmd += ['-p', brain_profile]
            cmd += ['chat', '--query-file', '-', '--oneshot', '-Q']
            env = dict(os.environ)
            env['PATH'] = os.pathsep.join([str(Path.home()/'.local/bin'), '/opt/homebrew/bin', '/usr/local/bin', env.get('PATH', '')])
            try:
                res = _sub.run(cmd, cwd=str(work.store.folder), env=env, input=memo_prompt, capture_output=True, text=True, timeout=60)
            except (OSError, _sub.SubprocessError) as exc:
                last_error = f'Hermes compaction failed: {exc}'[:300]
                raise AnswerUnavailable(last_error)
            text = re.sub(r'\n+session_id:\s*\S+\s*$', '', (res.stdout or '').strip()).strip()
            if res.returncode != 0 or not text:
                last_error = (res.stderr or 'Hermes brain did not return a memo.').strip()[:300]
                raise AnswerUnavailable(last_error)
            return text
        if brain_agent == 'claude':
            claude_bin = shutil.which('claude') or next((str(p) for p in (Path.home()/'.local/bin/claude', Path('/opt/homebrew/bin/claude'), Path('/usr/local/bin/claude')) if p.is_file()), None)
            if not claude_bin:
                last_error = 'Install Claude CLI before compacting with Claude Brain.'
                raise AnswerUnavailable(last_error)
            env = dict(os.environ)
            env['PATH'] = os.pathsep.join([str(Path.home()/'.local/bin'), '/opt/homebrew/bin', '/usr/local/bin', env.get('PATH', '')])
            try:
                res = _sub.run([claude_bin, '-p'], cwd=str(work.store.folder), env=env, input=memo_prompt, capture_output=True, text=True, timeout=60)
            except (OSError, _sub.SubprocessError) as exc:
                last_error = f'Claude compaction failed: {exc}'[:300]
                raise AnswerUnavailable(last_error)
            text = (res.stdout or '').strip()
            if res.returncode != 0 or not text:
                last_error = (res.stderr or 'Claude brain did not return a memo.').strip()[:300]
                raise AnswerUnavailable(last_error)
            return text
        if brain_agent not in ('', 'codex'):
            last_error = 'Use Codex, Hermes, or Claude as Motchi Brain to compact this conversation.'
            raise AnswerUnavailable(last_error)
        command = shutil.which('codex') if args.get('provider', 'codex') == 'codex' else None
        if not command:
            last_error = 'Install Codex CLI and sign in using its official login before compacting.'
            raise AnswerUnavailable(last_error)
        flags = ['-c', 'model=' + json.dumps(routing['model'])] if routing['model'] else []
        session = DiscussionSessions([command, *enquiry_flags(work.store.folder), *flags, 'app-server', '--stdio'], work.store.folder)
        raw = session.answer('memo:' + thread, memo_prompt, {'projects': []}, MEMO_SCHEMA,
                             timeout=35, max_seconds=60, fresh=True)
        return json.loads(raw)['text']

    try:
        out = chat.compact(thread, summarize, force=True)
    finally:
        if session:
            session.close()
    view = chat.view(thread)
    return {**out, 'thread': view['thread'], 'text': _compact_message(out, last_error), 'chat': view, 'localCommand': '/compact'}


def _run_streaming_brain(cmd, *, cwd, env, prompt, on_delta=None, strip_session_id=False, timeout=120, label='Brain'):
    """Run a CLI brain subprocess with live stdout streaming (falls back to subprocess.run when mocked)."""
    import subprocess as _sub
    import threading as _threading
    if getattr(_sub.run, '__module__', '') != 'subprocess':
        try:
            res = _sub.run(cmd, cwd=cwd, env=env, input=prompt, capture_output=True, text=True, timeout=timeout)
        except (OSError, _sub.SubprocessError) as exc:
            raise AnswerUnavailable(f'{label} brain failed: {exc}'[:300])
        out_text = (res.stdout or '').strip()
        if strip_session_id:
            out_text = re.sub(r'\n+session_id:\s*\S+\s*$', '', out_text).strip()
        if res.returncode != 0 or not out_text:
            raise AnswerUnavailable((res.stderr or f'{label} brain did not return a reply.').strip()[:300])
        return out_text

    try:
        proc = _sub.Popen(
            cmd,
            cwd=cwd,
            env=env,
            stdin=_sub.PIPE,
            stdout=_sub.PIPE,
            stderr=_sub.PIPE,
            text=True,
            bufsize=1,
        )
    except OSError as exc:
        raise AnswerUnavailable(f'{label} brain failed: {exc}'[:300])

    stderr_chunks = []
    timed_out = [False]

    def _drain_stderr():
        try:
            if proc.stderr:
                stderr_chunks.append(proc.stderr.read())
        except Exception:
            pass

    def _on_timeout():
        timed_out[0] = True
        try:
            proc.kill()
        except Exception:
            pass

    stderr_thread = _threading.Thread(target=_drain_stderr, daemon=True)
    stderr_thread.start()
    timer = _threading.Timer(timeout, _on_timeout)
    timer.daemon = True
    timer.start()
    chunks = []
    try:
        if proc.stdin:
            proc.stdin.write(prompt)
            proc.stdin.close()
        if proc.stdout:
            for line in proc.stdout:
                if timed_out[0]:
                    break
                if strip_session_id and re.match(r'^\s*session_id:\s*\S+\s*$', line):
                    continue
                chunks.append(line)
                if on_delta:
                    try:
                        on_delta(line)
                    except Exception:
                        pass
        stderr_thread.join(timeout=2)
        rc = proc.wait()
        if timed_out[0]:
            raise AnswerUnavailable(f'{label} brain timed out after {timeout}s.')
    except AnswerUnavailable:
        try:
            proc.wait(timeout=2)
        except Exception:
            pass
        raise
    except (OSError, _sub.SubprocessError) as exc:
        try:
            proc.kill()
            proc.wait(timeout=2)
        except Exception:
            pass
        raise AnswerUnavailable(f'{label} brain failed: {exc}'[:300])
    finally:
        timer.cancel()

    stderr_text = ''.join(stderr_chunks)
    out_text = ''.join(chunks).strip()
    if strip_session_id:
        out_text = re.sub(r'\n+session_id:\s*\S+\s*$', '', out_text).strip()
    if rc != 0 or not out_text:
        raise AnswerUnavailable((stderr_text or f'{label} brain did not return a reply.').strip()[:300])
    return out_text


def enquiry(work,args,emit=None):
    from discussion_session import DiscussionSessions
    from workbench import enquiry_flags
    identity=state.text(args.get('id'),'enquiry',200);thread=state.text(args.get('thread'),'thread',200)
    bundle=normalize_attachments(args.get('attachments'),profile='desktop')
    raw_text='' if args.get('text') is None else str(args.get('text'))
    if not bundle['items']:
        question=state.text(raw_text,'question',8000)
    else:
        question=raw_text.strip()
        if len(question)>8000:raise ValueError('question is too long.')
    if not bundle['items'] and compact_command(raw_text) and not args.get('regenerate'):
        return compact(work, {'thread': thread, 'provider': args.get('provider', 'codex')})
    project_id=args.get('project')
    raw_skills=args.get('skills')
    attached_skills=[]
    if isinstance(raw_skills,list):
        for item in raw_skills:
            if isinstance(item,str):
                cleaned=item.strip()
                if cleaned and len(cleaned)<=80 and '\n' not in cleaned and '\r' not in cleaned and cleaned not in attached_skills:
                    attached_skills.append(cleaned)
                    if len(attached_skills)>=12:break
    session=None
    last_runs=[]
    def _track_run(agent_name, *, title='', subtitle='', prompt_text=''):
        from agent_run_stream import AgentRunTracker
        emit_run, _ = chat.make_emitter()
        tracker = AgentRunTracker(agent=agent_name, title=title, subtitle=subtitle, prompt=prompt_text, on_event=emit_run)
        last_runs.append(tracker)
        return tracker
    class Answers:
        def ask(self,selection,question_arg,discussion_context=None,permitted=None):
            nonlocal session
            import subprocess as _sub
            routing=work.routing.settings()
            brain_agent=(routing.get('brainAgent') or routing.get('coordinator') or 'codex').strip().lower()
            brain_profile=(routing.get('brainProfile') or '').strip()
            thinking_style=(routing.get('thinkingStyle') or '').strip()
            reply_style=(routing.get('replyStyle') or '').strip()
            context=dict(discussion_context or {})
            saved=chat.context() or chat.store.context(thread);context.update(conversation=saved['messages'][-8:],conversationMemo=saved['memo'],conversationMemoryIssue=saved['compressionIssue'])
            if bundle['metadata']:context['attachments']=bundle['metadata']
            att_block=model_attachment_prompt(bundle)
            effective_q=question_arg or display_question('',bundle['metadata'])
            replay_q=(effective_q+'\n\n'+att_block) if (att_block and not bundle['images']) else effective_q
            from motchi_prompt import THINKING_PRESETS, instructions as motchi_instructions
            exec_mode = (routing.get('executionMode') or 'smart_safety').strip()
            thinking_profile = (routing.get('thinkingProfile') or 'concise_senior').strip()
            global_agents_md = (routing.get('globalAgentsMd') or '').strip()[:3500]
            # Auto-load active project's AGENTS.md and set active workspace cwd so agents can act!
            active_cwd = str(work.store.folder)
            project_agents_md = ''
            active_project_id = args.get('project')
            if active_project_id:
                try:
                    p_info = work.store.project(active_project_id)
                    if p_info and p_info.get('path') and Path(p_info['path']).is_dir():
                        active_cwd = str(p_info['path'])
                        agents_file = Path(active_cwd) / 'AGENTS.md'
                        if agents_file.is_file():
                            project_agents_md = agents_file.read_text(encoding='utf-8', errors='replace')[:3500]
                except Exception:
                    pass
            custom_parts=[]
            preset_text = THINKING_PRESETS.get(thinking_profile, '')
            if preset_text: custom_parts.append('THINKING PROFILE: '+preset_text)
            if thinking_style: custom_parts.append('THINKING PROCESS: '+thinking_style)
            if reply_style: custom_parts.append('REACTION & REPLY STYLE: '+reply_style)
            if global_agents_md: custom_parts.append('GLOBAL AGENTS.MD:\n'+global_agents_md)
            if project_agents_md: custom_parts.append('PROJECT AGENTS.MD:\n'+project_agents_md)
            if attached_skills:
                try:
                    import github_skills
                    resolved_skills = github_skills.resolve_skills(
                        attached_skills,
                        work.store.folder / 'downloaded-skills',
                        project_path=active_cwd,
                    )
                    skills_block = github_skills.format_skills_prompt(resolved_skills)
                    if skills_block:
                        custom_parts.append(skills_block)
                        context['deliveredSkills'] = [s['name'] for s in resolved_skills]
                except Exception:
                    pass
            custom_block=('\n'+'\n'.join(custom_parts)+'\n') if custom_parts else ''
            policy_header = motchi_instructions('discussion', exec_mode)
            prompt=(policy_header + '\n'
                + custom_block
                + 'USER REQUEST: '+effective_q+'\nCONTEXT DATA: '+json.dumps(context,ensure_ascii=False))
            if att_block:
                prompt+='\n\n'+att_block
            if brain_agent == 'hermes':
                hermes_bin=shutil.which('hermes') or next((str(p) for p in (Path.home()/'.local/bin/hermes', Path('/opt/homebrew/bin/hermes'), Path('/usr/local/bin/hermes')) if p.is_file()), None)
                if not hermes_bin: raise AnswerUnavailable('Install Hermes CLI before using Hermes as Motchi Brain.')
                chat.capture(context,selection,replay_q)
                env=dict(os.environ)
                env['PATH']=os.pathsep.join([str(Path.home()/'.local/bin'), '/opt/homebrew/bin', '/usr/local/bin', env.get('PATH', '')])
                from agent_run_stream import run_hermes_stream
                tracker = _track_run('hermes', title='Hermes run', subtitle='Local Hermes execution', prompt_text=effective_q)
                _, emit_delta = chat.make_emitter()
                res = run_hermes_stream(
                    hermes_bin, prompt, cwd=active_cwd, env=env,
                    profile=brain_profile, timeout=120, on_delta=emit_delta, tracker=tracker, permitted=permitted,
                )
                if not res['ok']:
                    raise AnswerUnavailable(res['error'] or 'Hermes brain did not return a reply.')
                return json.dumps({'text': res['text']}, ensure_ascii=False)
            if brain_agent == 'claude':
                claude_bin=shutil.which('claude') or next((str(p) for p in (Path.home()/'.local/bin/claude', Path('/opt/homebrew/bin/claude'), Path('/usr/local/bin/claude')) if p.is_file()), None)
                if not claude_bin: raise AnswerUnavailable('Install Claude CLI before using Claude as Motchi Brain.')
                chat.capture(context,selection,replay_q)
                env=dict(os.environ)
                env['PATH']=os.pathsep.join([str(Path.home()/'.local/bin'), '/opt/homebrew/bin', '/usr/local/bin', env.get('PATH', '')])
                from agent_run_stream import run_claude_stream
                tracker = _track_run('claude', title='Claude run', subtitle='Direct execution', prompt_text=effective_q)
                _, emit_delta = chat.make_emitter()
                res = run_claude_stream(
                    claude_bin, prompt, cwd=active_cwd, env=env,
                    exec_mode=exec_mode, timeout=120, on_delta=emit_delta, tracker=tracker, permitted=permitted,
                )
                if not res['ok']:
                    raise AnswerUnavailable(res['error'] or 'Claude brain did not return a reply.')
                return json.dumps({'text': res['text']}, ensure_ascii=False)
            if brain_agent not in ('','codex'):
                from hub_routing import deepseek_cli_executable
                if brain_agent == 'deepseek':
                    ds_bin = deepseek_cli_executable()
                    if ds_bin:
                        chat.capture(context, selection, replay_q)
                        env = dict(os.environ)
                        env['PATH'] = os.pathsep.join([str(Path.home()/'.local/bin'), '/opt/homebrew/bin', '/usr/local/bin', env.get('PATH', '')])
                        text = _run_streaming_brain(
                            [ds_bin, '-p'], cwd=active_cwd, env=env, prompt=prompt,
                            on_delta=chat.delta, strip_session_id=False, timeout=120, label='DeepSeek',
                        )
                        return json.dumps({'text': text}, ensure_ascii=False)
                # Non-CLI brain agents route through chat_handoff (see route()) so replies reconcile into chat
                raise AnswerUnavailable(f'{brain_agent} is selected as Motchi Brain, but has no active CLI or checked-in mailbox yet. Connect {brain_agent} or switch Motchi Brain in Settings → Companion → Brain.')
            command=shutil.which('codex') if args.get('provider','codex')=='codex' else None
            if not command:raise AnswerUnavailable('Install Codex CLI and sign in using its official login.')
            flags=['-c','model='+json.dumps(routing['model'])] if routing.get('model') else []
            if exec_mode == 'full_access':
                flags += ['-c', 'sandbox_mode="danger-full-access"']
            elif exec_mode == 'smart_safety':
                flags += ['-c', 'sandbox_mode="workspace-write"']
            session=DiscussionSessions([command,*enquiry_flags(Path(active_cwd), execution_mode=exec_mode),*flags,'app-server','--stdio'],Path(active_cwd))
            chat.prepare(session,permitted)
            chat.capture(context,selection,replay_q)
            tracker = _track_run('codex', title='Codex run', subtitle='Direct enquiry', prompt_text=effective_q)
            tracker.emit('run_start', title='Codex run', subtitle='Direct enquiry', prompt=effective_q)
            tracker.emit('answer_start')
            def _codex_delta(chunk):
                tracker.emit('answer_delta', text=chunk)
                chat.delta(chunk)
            try:
                raw_out = session.answer(thread,prompt,context,project_discussion.answer_schema(),
                    permitted=permitted,timeout=60,max_seconds=180,on_delta=_codex_delta,fresh=True,
                    execution_mode=exec_mode,
                    **({'images':bundle['images']} if bundle['images'] else {}))
                tracker.emit('run_done', status='done')
                return raw_out
            except Exception:
                tracker.emit('run_done', status='failed')
                raise
    bridge=Answers();chat=ChatController(bridge,work.store.folder/'conversations.sqlite3',shared_general=True,paper_planes=work.store.db)
    thread=chat.store.thread_key(thread)
    chat.store.import_legacy(thread,work.store.db)
    from slash_actions import (
        parse_slash_command,
        build_slash_prompt,
        build_boost_critique_prompt,
        extract_plan_steps,
        extract_learned_skill,
        collect_agent_availability,
        extract_teamwork_dispatches,
    )
    slash_cmd, slash_rest = parse_slash_command(question)

    # /btw is an ephemeral side-question: answer via Motchi Brain without polluting main thread context
    if slash_cmd == 'btw' and not args.get('regenerate'):
        try:
            saved_view = chat.store.context(thread)
            btw_context = {
                'scope': 'project' if project_id else 'general',
                'historyKey': thread,
                'conversation': saved_view['messages'][-6:],
                'conversationMemo': saved_view['memo'],
                'ephemeral': True,
            }
            btw_prompt = build_slash_prompt('btw', slash_rest)
            raw = bridge.ask(None, btw_prompt, btw_context, None)
            btw_answer = json.loads(raw)['text']
            return {
                'id': identity,
                'generationId': identity,
                'thread': thread,
                'question': question,
                'answer': btw_answer,
                'status': 'answered',
                'localCommand': '/btw',
                'ephemeral': True,
                'slashResult': {'command': 'btw', 'ephemeral': True},
            }
        except AnswerUnavailable as exc:
            return {
                'id': identity,
                'generationId': identity,
                'thread': thread,
                'question': question,
                'answer': str(exc),
                'status': 'failed',
                'localCommand': '/btw',
                'ephemeral': True,
                'slashResult': {'command': 'btw', 'ephemeral': True},
            }
        finally:
            if session:
                session.close()

    def route(request):
        from chat_coordination import coordinate_enquiry
        target_agent_raw = (args.get('targetAgent') or '').strip().lower()
        is_direct_agent = bool(target_agent_raw and target_agent_raw != 'motchi')
        if slash_cmd and is_direct_agent:
            direct_body = build_slash_prompt(slash_cmd, slash_rest, direct_agent=target_agent_raw)
            dispatch_text = agent_dispatch_text(direct_body, bundle, max_chars=7200) if (direct_body and not bundle['images']) else direct_body
        else:
            dispatch_text = agent_dispatch_text(question, bundle, max_chars=7200) if (question and not bundle['images']) else question
        coordinated = coordinate_enquiry(work, chat, request, args, bundle, question, dispatch_text)
        codex_question = question
        if isinstance(coordinated, dict):
            if '_overrideQuestion' not in coordinated:
                if slash_cmd:
                    coordinated = {**coordinated, 'slashResult': {'command': slash_cmd, 'targetAgent': target_agent_raw or None}}
                return coordinated
            codex_question = coordinated['_overrideQuestion']
        if not slash_cmd:
            routing_now = work.routing.settings()
            brain_now = (routing_now.get('brainAgent') or routing_now.get('coordinator') or 'codex').strip().lower()
            from hub_routing import deepseek_cli_executable as _ds_cli
            has_cli_brain = (
                brain_now in ('', 'codex', 'hermes')
                or (brain_now == 'claude' and (shutil.which('claude') or next((p.is_file() for p in (Path.home()/'.local/bin/claude', Path('/opt/homebrew/bin/claude'), Path('/usr/local/bin/claude'))), False)))
                or (brain_now == 'deepseek' and bool(_ds_cli()))
            )
            if not has_cli_brain:
                from chat_handoff import send as handoff_send
                from chat_coordination import inspect_agent_route
                r_status = inspect_agent_route(work.store, work.routing, brain_now, project=project_id, sessions=args.get('sessions') or ())
                if r_status.get('mailbox'):
                    target_mb = r_status['mailbox']
                    sent = handoff_send(
                        work.store, chat.store,
                        dict(request, text=dispatch_text or codex_question),
                        {target_mb['agent']},
                        project=target_mb['project'],
                        preferences={'autoDispatchTasks': True},
                        target_mailbox_id=target_mb['id'],
                    )
                    if sent.get('deliveryStatus'):
                        return sent
        projects=[]
        available=work.store.list_projects()
        if project_id:
            available=[p for p in available if p['id']==project_id]
            if not available:
                raise AnswerUnavailable('Choose an available project in the chat header.')
        q_low = (codex_question or '').lower()
        needs_task_detail = bool(project_id) or bool(re.search(r'\b(project|task|checklist|progress|status|roadmap|milestone|remaining)\b|项目|任务|进度|清单', q_low))
        for p in available[:12]:
            p_name_low = (p.get('name') or '').lower()
            include_detail = bool(project_id) or (p_name_low and p_name_low in q_low) or (needs_task_detail and len(available) <= 4)
            if include_detail:
                info=work.store.context(p['id'])
                projects.append({
                    'id': p['id'],
                    'name': p['name'],
                    'progress': p['progress'],
                    'checklist': {'tasks': p['tasks'][:15]},
                    'history': {'messages': [{**m, 'text': m['body'][:400]} for m in info.get('messages', [])[-3:]], 'coverage': info.get('coverage_limit')},
                    'activity': p['runs'][:4],
                })
            else:
                pending_count = sum(1 for t in (p.get('tasks') or []) if t.get('status') != 'done')
                projects.append({'id': p['id'], 'name': p['name'], 'progress': p['progress'], 'pendingTasks': pending_count})
        sessions = args.get('sessions')
        if not isinstance(sessions, list):
            sessions = []
        if project_id:
            sessions=[]
        context={'scope':'project' if project_id else 'general','historyKey':thread,'projects':projects,'routing':work.routing.settings(),
            **({'attachedSkills':attached_skills} if attached_skills else {}),
            'activity':[{'agent':s.get('source'),'title':s.get('title'),'state':s.get('state')} for s in sessions[:15] if isinstance(s,dict)]}
        availability = None
        effective_prompt = codex_question
        if slash_cmd in ('research', 'parallel') and not args.get('regenerate'):
            from agent_run_stream import AgentRunTracker, run_parallel_research
            from chat_coordination import _run_local_cli_fallback, inspect_agent_route
            routing_now = work.routing.settings()
            brain_agent = (routing_now.get('brainAgent') or routing_now.get('coordinator') or 'codex').strip().lower() or 'codex'
            topic = slash_rest or codex_question
            proj_path = available[0].get('path') if (project_id and available) else None
            route_info = inspect_agent_route(work.store, work.routing, brain_agent, project=project_id, sessions=sessions)
            emit_run, emit_delta = chat.make_emitter()
            research_tracker = AgentRunTracker(
                agent=brain_agent,
                title=f'{brain_agent.capitalize()} research run',
                subtitle='Planning parallel tasks',
                prompt=topic,
                on_event=emit_run,
            )
            def _plan_fn(q):
                planner_prompt = (
                    'Split this request into 3 short independent parallel research tasks. '
                    'Return ONLY a JSON array of 3 concise task strings (under 10 words each).\n\n'
                    f'REQUEST: {q}'
                )
                r = _run_local_cli_fallback(
                    work, brain_agent, planner_prompt, project_path=proj_path, route_status=route_info,
                    permitted=request['_permitted'],
                )
                return (r or {}).get('text') or ''
            def _worker_fn(bid, task_title):
                worker_prompt = (
                    f'You are investigating ONE sub-task of a parallel research run: "{task_title}".\n'
                    f'Overall question: {topic}\n'
                    'Return concise factual findings (under 180 words) ending with a one-line takeaway.'
                )
                r = _run_local_cli_fallback(
                    work, brain_agent, worker_prompt, project_path=proj_path, route_status=route_info,
                    permitted=request['_permitted'],
                )
                if not r:
                    return {'ok': False, 'error': f'{brain_agent} is unavailable.'}
                return {'ok': r.get('deliveryStatus') == 'answered', 'text': r.get('text') or '', 'error': r.get('text') or ''}
            def _synthesize_fn(findings):
                digest = '\n\n'.join(f'Task {i+1}: {f["title"]}\nFindings: {f["text"] or f["summary"]}' for i, f in enumerate(findings))
                synth_prompt = (
                    f'Synthesize a crisp final answer to "{topic}" from these parallel findings. '
                    'Start with one short conclusion line, then 3 numbered points.\n\n'
                    f'{digest}'
                )
                r = _run_local_cli_fallback(
                    work, brain_agent, synth_prompt, project_path=proj_path, route_status=route_info,
                    on_delta=lambda chunk: (research_tracker.emit('answer_delta', text=chunk), emit_delta(chunk)),
                    permitted=request['_permitted'],
                )
                return {'text': (r or {}).get('text') or ''}
            research_out = run_parallel_research(
                topic,
                agent=brain_agent,
                plan_fn=_plan_fn,
                run_worker=_worker_fn,
                synthesize=_synthesize_fn,
                tracker=research_tracker,
                permitted=request['_permitted'],
            )
            return {
                'text': research_out['text'],
                'scope': context['scope'],
                'agentRuns': [research_out['run']],
                'slashResult': {'command': slash_cmd, 'branches': len(research_out['run']['branches'])},
            }
        if slash_cmd:
            if slash_cmd == 'teamwork':
                target_proj = available[0] if (project_id and available) else None
                availability = collect_agent_availability(work, project=target_proj, sessions=sessions)
                context['agentAvailability'] = availability
            effective_prompt = build_slash_prompt(slash_cmd, slash_rest, availability=availability)
        raw=bridge.ask(None,effective_prompt,context,request['_permitted'])
        answer_text = json.loads(raw)['text']
        slash_result = None
        if slash_cmd == 'boost':
            critique_prompt = build_boost_critique_prompt(slash_rest, answer_text)
            raw2 = bridge.ask(None, critique_prompt, context, request['_permitted'])
            answer_text = json.loads(raw2)['text']
            slash_result = {'command': 'boost', 'passes': 2}
        elif slash_cmd in ('plan', 'goal'):
            steps = extract_plan_steps(answer_text)
            slash_result = {
                'command': slash_cmd,
                'steps': steps,
                'canSaveChecklist': bool(steps),
                'projectId': project_id or (available[0]['id'] if available else None),
            }
        elif slash_cmd == 'grill-me':
            slash_result = {'command': 'grill-me', 'mode': 'interview'}
        elif slash_cmd == 'teamwork':
            dispatches = extract_teamwork_dispatches(answer_text, availability or [])
            slash_result = {
                'command': 'teamwork',
                'availability': availability or [],
                'dispatches': dispatches,
                'projectId': project_id or (available[0]['id'] if available else None),
            }
        elif slash_cmd == 'learn':
            learned = extract_learned_skill(answer_text, fallback_topic=slash_rest)
            slash_result = {
                'command': 'learn',
                **learned,
                'canSaveSkill': True,
            }
        from chat_coordination import detect_inline_project_link
        linked_project = detect_inline_project_link(
            work.store,
            chat.store,
            codex_question,
            project_id=project_id,
            project_threads=args.get('projectThreads') if isinstance(args.get('projectThreads'), dict) else None,
        )
        out={'text':answer_text,'scope':context['scope']}
        if last_runs:
            out['agentRuns']=[t.snapshot() for t in last_runs[-1:]]
        if linked_project:
            out['linkedProject']=linked_project
        if slash_result:
            out['slashResult']=slash_result
        return out
    def public_event(event):
        if not emit:
            return
        kind=event['event']
        payload={k:event[k] for k in ('event','generationId','thread','requestId','sequence')}
        if kind in ('start','done','cancelled','error'):
            view=event['chat'] if kind=='start' else event['result']['chat']
            row=next(r for r in view['turns'] if r['id']==event['generationId'])
            payload['row']=row_for_workbench(row)
        elif kind=='delta':
            payload['text']=event['text']
        elif kind=='status':
            payload['phase']=event['phase']
        elif kind=='run_event':
            payload['runEvent']=event['runEvent']
        else:
            return
        emit(payload)

    try:
        result=chat.run(dict(text=question,selection=thread,operationId=identity,requestId=identity,
                            regenerate=args.get('regenerate'),_attachmentsMeta=bundle['metadata'],
                            _attachmentsDigest=bundle['digest'],_hasImageAttachments=bool(bundle['images']),
                            _emit=public_event),route)
        row=next((r for r in result['chat']['turns'] if r['id']==result['generationId']),None)
        if not row:
            raise ValueError('This saved answer has moved to local history.')
        return row_for_workbench(row)
    finally:
        if session:session.close()


def row_for_workbench(row):
    res=row.get('result') or {}
    attachments=res.get('userAttachments') or []
    handoff=res.get('chatHandoff')
    delivery=res.get('deliveryStatus')
    extra = {}
    for key in ('coordination', 'pendingFolder', 'pendingRoute', 'chatWorkflow',
                'nativeHandoff', 'nativeDispatch', 'linkedProject', 'projectTransition',
                'sourceTransition', 'undoAction', 'pendingAction', 'workbenchDraft', 'slashResult',
                'groupRoom'):
        if isinstance(res.get(key), dict):
            extra[key] = res[key]
    if isinstance(res.get('agentRuns'), list):
        extra['agentRuns'] = res['agentRuns']
    for key in ('projectId', 'projectName', 'projectPath'):
        if res.get(key):
            extra[key] = res[key]
    if res.get('awaitingAnswer'):
        extra['awaitingAnswer'] = True
    if res.get('idempotentReplay'):
        extra['idempotentReplay'] = True
    if row.get('request'):
        extra['requestId'] = row['request']
    return {**{k:row[k] for k in ('id','thread','question','answer','created','regenerable') if k in row},
            'attachments':attachments,
            **({'chatHandoff':handoff} if isinstance(handoff,dict) else {}),
            **({'deliveryStatus':delivery} if isinstance(delivery,str) else {}),
            **extra,
            'generationId':row['id'],
            'status':{'generating':'thinking','stopping':'stopping','stopped':'cancelled','done':'answered'}.get(row['status'],row['status'])}


def cancel(work,args):
    chat=conversation_store(work)
    identity=state.text(args.get('id'),'generation',200)
    thread=args.get('thread')
    if thread is None:
        # The original stdio action accepted a request ID. Reject an ambiguous
        # reference instead of choosing whichever conversation was most recent.
        with chat.connect() as c:
            rows=c.execute('SELECT thread,id FROM chat_turns WHERE id=? OR request=? LIMIT 2',(identity,identity)).fetchall()
        if len(rows)!=1:raise ValueError('Choose the exact Motchi answer to stop.')
        thread,identity=rows[0]['thread'],rows[0]['id']
    else:
        thread=chat.thread_key(state.text(thread,'thread',200))
    return row_for_workbench(chat.stop(thread,identity))
