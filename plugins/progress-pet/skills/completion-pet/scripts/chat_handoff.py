"""Send a named-agent request and reconcile its linked reply into the same turn."""
import json
from pathlib import Path

from agent_mailbox import CHAT_RETURN_PREFIX, Mailbox, MailboxUnavailable
from agent_wake import AgentWake, capability_for
from hub_routing import explicit_agents
import project_discussion


def requested_agents(text):
    if not project_discussion.work_request(text) or project_discussion.new_chat_request(text):
        return set()
    return explicit_agents(text) - {'motchi'}


def send(store, chat, request, agents, *, project=None, project_path=None, preferences=None, target_mailbox_id=None, direct_agent_tab=False):
    preferences = preferences or {}
    if len(agents) != 1:
        return {'text': 'Choose one agent for this Paper Plane.'}
    agent = next(iter(agents))
    label = {'claude-desktop': 'Claude Desktop', 'opencode': 'OpenCode', 'codex': 'Codex'}.get(agent, agent.capitalize())
    if project is None:
        path = Path(project_path) if project_path else store.folder.parent / 'Projects' / 'General tasks'
        with store.connect() as db:
            registered = db.execute('SELECT id FROM projects WHERE path=?', (str(path.resolve()),)).fetchone()
        project = registered['id'] if registered else None
    mailbox = Mailbox(store)
    enabled = preferences.get('agentRoles', {}).get(agent, {}).get('enabled') is not False
    match_agents = ('claude', 'claude-desktop') if agent == 'claude' else (agent,)
    if project and enabled:
        selected = {row['id']: row for row in mailbox.list(project) if row['agent'] in match_agents}
        if capability_for(agent)['wakeSupported']:
            for enrolled in AgentWake(store).enrolled_sessions(project):
                if enrolled['agent'] in match_agents:
                    selected.setdefault(enrolled['mailbox_id'], {
                        'id': enrolled['mailbox_id'],
                        'project': enrolled['project'],
                        'agent': enrolled['agent'],
                        'conversation': enrolled['conversation'],
                        'run': enrolled['run'],
                    })
        targets = list(selected.values())
    else:
        targets = []
    if target_mailbox_id:
        exact = [row for row in targets if row['id'] == target_mailbox_id]
        if not exact:
            return {'text': f'Selected {label} mailbox is offline or expired. Have that exact chat check in again. The request is still unsent.'}
        targets = exact
    workspace = 'this project' if project_path else 'General tasks'
    if not targets:
        if project and not project_path:
            workspace = store.project(project)['name']
        return {'text': f'Open the intended {label} chat in {workspace} and have it check its Motchi mailbox. The request is still unsent.'}
    if len(targets) != 1:
        return {
            'text': f'Multiple {label} chats have live mailboxes in this workspace. Choose the exact chat before sending.',
            'choices': [
                {'label': f"{t['agent']} · {t['conversation']}", 'mailboxId': t['id'], 'projectId': t['project'], 'agent': t['agent']}
                for t in targets
            ],
        }
    if preferences.get('autoDispatchTasks') is False:
        return {'text': f'Automatic sending is off. Use the Paper Planes composer to review and send this request to {label}.'}
    generation = request['_generationId']
    route = dict(project_id=project, agent_id='motchi', conversation_id=CHAT_RETURN_PREFIX + generation, run_id='user')
    chosen = targets[0]
    handoff = dict(
        project=project,
        sender=mailbox.identity(route)[0],
        recipient=chosen['id'],
        agent=label,
        agentSlug=agent,
        recipientConversation=chosen.get('conversation'),
        recipientRun=chosen.get('run'),
        directAgentTab=bool(direct_agent_tab),
    )
    result = {'text': f'Waiting for {label}…', 'deliveryStatus': 'waiting', 'chatHandoff': handoff}
    chat.mark_handoff(generation, result)
    request['_permitted']()
    body = request['text'] + ('\n\nReturn the user-facing result to Motchi via send_paper_plane. '
                              'Set reply_to to the ID of this incoming Paper Plane. '
                              'Include the answer or blocker. Keep intermediate status out of your reply.')
    try:
        mailbox.open(route)
        plane = mailbox.send({**route, 'operation_id': generation, 'to': handoff['recipient'], 'text': body})
        if plane.get('status') == 'queued':
            AgentWake(store).enroll(plane['id'], 'named_agent_chat', authorized_by=generation)
            handoff['messageId'] = plane['id']
    except MailboxUnavailable:
        return {'text': f'{label}’s mailbox is unavailable. Have the intended chat check in again. The request is still unsent.'}
    return result


def refresh(chat, thread, *, agent_replies=None):
    if not chat.paper_planes or not chat.paper_planes.is_file():
        return
    with chat.connect() as db:
        rows = db.execute("""SELECT id,result FROM chat_turns WHERE thread=?
            AND status IN ('done','interrupted','failed','stopped')
            AND json_extract(result,'$.deliveryStatus') IN ('waiting','replied')
            AND json_type(result,'$.chatHandoff')='object'""", (thread,)).fetchall()
        db.execute('ATTACH DATABASE ? AS planes', (str(chat.paper_planes),))
        if not rows:
            _refresh_native_handoffs(db, thread, agent_replies=agent_replies)
            _refresh_workflows(db, thread)
            return
        has_wakes = bool(db.execute("SELECT 1 FROM planes.sqlite_master WHERE name='paper_plane_wakes'").fetchone())
        for row in rows:
            result = json.loads(row['result'])
            route = result['chatHandoff']
            reply = db.execute("""SELECT returned.id,returned.body,original.id AS outgoing,original.status AS outgoing_status
                FROM planes.paper_planes original LEFT JOIN planes.paper_planes returned
                  ON returned.reply_to=original.id AND returned.project=original.project
                  AND returned.sender=original.recipient AND returned.recipient=original.sender
                WHERE original.operation=? AND original.project=? AND original.sender=? AND original.recipient=?
                ORDER BY returned.created DESC,returned.id DESC LIMIT 1""",
                (row['id'], route['project'], route['sender'], route['recipient'])).fetchone()
            wake = (db.execute('SELECT status,failure_kind,reason,recommended_action,wake_message_id,adapter FROM planes.paper_plane_wakes WHERE plane_id=?',
                               (reply['outgoing'],)).fetchone()
                    if has_wakes and reply and reply['outgoing'] else None)
            if not reply or not reply['id']:
                if not reply:
                    result.update(text=f"Delivery to {route['agent']} is unconfirmed. Check the Paper Plane before sending again.",
                                  deliveryStatus='uncertain')
                else:
                    result['text'] = f"Waiting for {route['agent']}…"
                    route['messageId'] = reply['outgoing']
                    if wake:
                        route['wakeStatus'] = wake['status']
                        if wake['status'] in ('agent_acknowledged', 'result'):
                            route.pop('wakeFailure', None)
                            route.pop('wakeReason', None)
                            route.pop('wakeAction', None)
                        else:
                            if wake['failure_kind']:
                                route['wakeFailure'] = wake['failure_kind']
                            else:
                                route.pop('wakeFailure', None)
                            if wake['reason']:
                                route['wakeReason'] = wake['reason']
                            else:
                                route.pop('wakeReason', None)
                            if wake['recommended_action']:
                                route['wakeAction'] = wake['recommended_action']
                            else:
                                route.pop('wakeAction', None)
                        if wake['wake_message_id']:
                            route['wakeMessageId'] = wake['wake_message_id']
                        if wake['adapter']:
                            route['wakeAdapter'] = wake['adapter']
                    elif reply['outgoing_status'] == 'received':
                        route['wakeStatus'] = 'agent_acknowledged'
                        route.pop('wakeFailure', None)
                        route.pop('wakeReason', None)
                        route.pop('wakeAction', None)
                    else:
                        route.setdefault('wakeStatus', 'queued')
                if result == json.loads(row['result']):
                    continue
            else:
                formatted_reply = reply['body'] if route.get('directAgentTab') else f"{route['agent']} reported:\n\n{reply['body']}"
                result.update(text=formatted_reply, deliveryStatus='replied')
                route.update(messageId=reply['outgoing'], replyId=reply['id'], wakeStatus='result')
                route.pop('wakeFailure', None)
                route.pop('wakeReason', None)
                route.pop('wakeAction', None)
                if wake and wake['wake_message_id']:
                    route['wakeMessageId'] = wake['wake_message_id']
                if wake and wake['adapter']:
                    route['wakeAdapter'] = wake['adapter']
                coord = result.get('coordination')
                if isinstance(coord, dict):
                    trace = list(coord.get('trace') or [])
                    if not any(item.get('step') == 'reply' for item in trace if isinstance(item, dict)):
                        trace.append({
                            'step': 'reply',
                            'agent': route['agent'],
                            'status': 'replied',
                            'detail': 'Returned source-backed reply via Motchi Link Paper Plane.',
                        })
                    coord['trace'] = trace
                    coord['traceCollapsed'] = True
                if result == json.loads(row['result']):
                    continue
            if db.execute("UPDATE chat_turns SET answer=?,status='done',result=?,replay=NULL WHERE id=? AND result=?",
                          (result['text'], json.dumps(result, ensure_ascii=False), row['id'], row['result'])).rowcount and reply and reply['id']:
                db.execute("UPDATE planes.paper_planes SET status='received' WHERE id=? AND status='queued'", (reply['id'],))
        _refresh_native_handoffs(db, thread, agent_replies=agent_replies)
        _refresh_workflows(db, thread)


def _match_native_reply(agent_replies, agent, session_id, turn_id, message_id=None):
    if not isinstance(agent_replies, dict) or not session_id:
        return None
    wanted_turn = str(turn_id or '').strip()
    wanted_msg = str(message_id or '').strip()
    # Require explicit turn or message correlation; never attach an uncorrelated/older session reply.
    if not wanted_turn and not wanted_msg:
        return None
    target_agent = str(agent or '').strip().lower()
    target_session = str(session_id).strip()
    bare_session = target_session.split(':', 1)[1] if ':' in target_session else target_session
    for value in agent_replies.values():
        if not isinstance(value, dict):
            continue
        source = str(value.get('source') or '').strip().lower()
        sess = str(value.get('session') or '').strip()
        bare_val = sess.split(':', 1)[1] if ':' in sess else sess
        if target_agent and source != target_agent:
            continue
        if sess != target_session and bare_val != bare_session:
            continue
        reply_turn = str(value.get('turn') or '').strip()
        reply_msg = str(value.get('messageId') or value.get('id') or '').strip()
        turn_ok = bool(wanted_turn and reply_turn and reply_turn == wanted_turn)
        msg_ok = bool(wanted_msg and reply_msg and reply_msg == wanted_msg)
        if not (turn_ok or msg_ok):
            continue
        text = str(value.get('text') or '').strip()
        if text:
            return value
    return None


def _refresh_native_handoffs(db, thread, *, agent_replies=None):
    if not db.execute("SELECT 1 FROM planes.sqlite_master WHERE name='workbench_queue'").fetchone():
        return
    rows = db.execute(
        """SELECT id,result FROM chat_turns WHERE thread=?
        AND status IN ('done','interrupted','failed','stopped')
        AND json_extract(result,'$.deliveryStatus') IN ('waiting','awaiting_confirmation','queued','started','uncertain')
        AND json_type(result,'$.nativeHandoff')='object'""",
        (thread,),
    ).fetchall()
    for row in rows:
        existing_raw = row['result']
        result = json.loads(existing_raw)
        handoff = result['nativeHandoff']
        op_id = handoff.get('operationId')
        if not op_id:
            continue
        qrow = db.execute('SELECT status, receipt FROM planes.workbench_queue WHERE id=?', (op_id,)).fetchone()
        if not qrow:
            continue
        qstatus = qrow['status']
        receipt = json.loads(qrow['receipt'] or '{}')
        label = handoff.get('label') or handoff.get('agent') or 'Connected agent'
        agent = handoff.get('agent') or ''
        session_id = handoff.get('sessionId') or ''
        msg_id = receipt.get('id') or receipt.get('messageId') or handoff.get('messageId')
        turn_id = receipt.get('turnId') or handoff.get('turnId')
        if msg_id:
            handoff['messageId'] = msg_id
        if turn_id:
            handoff['turnId'] = turn_id
        handoff['status'] = qstatus
        if qstatus == 'draft':
            continue
        if qstatus == 'cancelled':
            result['deliveryStatus'] = 'cancelled'
            result['text'] = f'Cancelled draft for {label}. Nothing was sent.'
            result.pop('nativeDispatch', None)
        elif qstatus in ('refused', 'expired'):
            result['deliveryStatus'] = 'blocked'
            result['text'] = receipt.get('reason') or f'{label} did not accept this message ({qstatus}). Nothing was retried.'
            result.pop('nativeDispatch', None)
        elif qstatus == 'uncertain':
            result['deliveryStatus'] = 'uncertain'
            result['text'] = receipt.get('reason') or f'Delivery to {label} is unconfirmed. Check the session before sending again.'
            result.pop('nativeDispatch', None)
        elif qstatus in ('done', 'replied'):
            matched = _match_native_reply(agent_replies, agent, session_id, turn_id, message_id=msg_id)
            linked_receipt_text = str(receipt.get('answer') or receipt.get('text') or '').strip()
            if matched:
                body = matched['text']
                if matched.get('truncated'):
                    body += '\n\n(Excerpt — open the source chat for the full result.)'
                result['text'] = body if handoff.get('directAgentTab') else f'{label} reported:\n\n{body}'
                handoff['replyKey'] = matched.get('key')
                handoff.pop('correlationPending', None)
                result['deliveryStatus'] = 'replied'
            elif linked_receipt_text:
                result['text'] = linked_receipt_text if handoff.get('directAgentTab') else f'{label} reported:\n\n{linked_receipt_text}'
                handoff.pop('correlationPending', None)
                result['deliveryStatus'] = 'replied'
            else:
                handoff['correlationPending'] = True
                result['text'] = (
                    f'{label} completed turn {turn_id} (waiting for correlated reply). Open the source chat to inspect.'
                    if turn_id
                    else f'{label} completed without a turn correlation ID. Open the source chat to inspect.'
                )
                result['deliveryStatus'] = 'waiting'
            result.pop('nativeDispatch', None)
        elif qstatus in ('queued', 'taken', 'started', 'dispatching', 'received'):
            result['deliveryStatus'] = 'waiting'
            result['text'] = f'Waiting for {label} ({qstatus})…'
            result.pop('nativeDispatch', None)
        if result == json.loads(existing_raw):
            continue
        db.execute(
            "UPDATE chat_turns SET answer=?,status='done',result=?,replay=NULL WHERE id=? AND result=?",
            (result['text'], json.dumps(result, ensure_ascii=False), row['id'], existing_raw),
        )


def _format_workflow_summary(wf, wf_meta):
    title = f'Orchestra ({wf_meta["teamName"]})' if wf_meta.get('teamName') else 'Workflow'
    history = wf.get('history') or []
    parts = [f'{title} completed:']
    for item in history:
        phase = item.get('phase', 'stage')
        agent = item.get('agent', 'agent')
        outcome = item.get('outcome', '')
        summary = str(item.get('summary') or '').strip()
        evidence = ', '.join(str(e) for e in (item.get('evidence') or ())[:2])
        line = f'- {phase} ({agent}, {outcome}): {summary}'
        if evidence:
            line += f' [evidence: {evidence}]'
        parts.append(line)
    return '\n'.join(parts)


def _refresh_workflows(db, thread):
    if not db.execute("SELECT 1 FROM planes.sqlite_master WHERE name='hub_workflows'").fetchone():
        return
    rows = db.execute(
        """SELECT id,result FROM chat_turns WHERE thread=?
        AND status IN ('done','interrupted','failed','stopped')
        AND json_extract(result,'$.deliveryStatus')='waiting'
        AND json_type(result,'$.chatWorkflow')='object'""",
        (thread,),
    ).fetchall()
    for row in rows:
        existing_raw = row['result']
        result = json.loads(existing_raw)
        wf_meta = result['chatWorkflow']
        wf_row = db.execute('SELECT data FROM planes.hub_workflows WHERE id=?', (wf_meta.get('workflowId'),)).fetchone()
        if not wf_row:
            continue
        wf = json.loads(wf_row['data'])
        trace = [
            {
                'step': h.get('phase', 'stage'),
                'agent': h.get('agent', ''),
                'status': h.get('outcome', 'done'),
                'detail': h.get('summary', ''),
                'evidence': h.get('evidence', []),
            }
            for h in (wf.get('history') or [])
        ]
        status = wf.get('status')
        target_agent = (wf.get('target') or {}).get('agent', '')
        phase = wf.get('phase', '')
        if status == 'completed':
            result['text'] = _format_workflow_summary(wf, wf_meta)
            result['deliveryStatus'] = 'replied'
            wf_meta.update(phase=phase, status='completed', agent=target_agent)
            coord = result.setdefault('coordination', {})
            coord.update(phase=phase, workflowStatus='completed', trace=trace, traceCollapsed=True)
        elif status in ('cancelled', 'blocked', 'unavailable', 'needs_choice'):
            result['text'] = wf.get('issue') or wf.get('reason') or f'Workflow {status}.'
            result['deliveryStatus'] = 'cancelled' if status == 'cancelled' else 'blocked'
            wf_meta.update(phase=phase, status=status, agent=target_agent)
            coord = result.setdefault('coordination', {})
            coord.update(phase=phase, workflowStatus=status, trace=trace, traceCollapsed=True)
        else:
            if target_agent:
                trace.append({
                    'step': phase,
                    'agent': target_agent,
                    'status': status,
                    'detail': f'Active {phase} stage with {target_agent}.',
                })
            team_label = f'Orchestra ({wf_meta["teamName"]})' if wf_meta.get('teamName') else 'Workflow'
            result['text'] = f'{team_label} running · {phase} ({target_agent or "agent"})…'
            wf_meta.update(phase=phase, status=status, agent=target_agent)
            coord = result.setdefault('coordination', {})
            coord.update(phase=phase, workflowStatus=status, trace=trace, traceCollapsed=False)
        if result == json.loads(existing_raw):
            continue
        db.execute(
            "UPDATE chat_turns SET answer=?,status='done',result=?,replay=NULL WHERE id=? AND result=?",
            (result['text'], json.dumps(result, ensure_ascii=False), row['id'], existing_raw),
        )
