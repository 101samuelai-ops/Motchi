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


def send(store, chat, request, agents, *, project=None, project_path=None, preferences=None):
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
    if project and enabled:
        selected = {row['id']: row for row in mailbox.list(project) if row['agent'] == agent}
        if capability_for(agent)['wakeSupported']:
            for enrolled in AgentWake(store).enrolled_sessions(project):
                if enrolled['agent'] == agent:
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
    workspace = 'this project' if project_path else 'General tasks'
    if not targets:
        if project and not project_path:
            workspace = store.project(project)['name']
        return {'text': f'Open the intended {label} chat in {workspace} and have it check its Motchi mailbox. The request is still unsent.'}
    if len(targets) != 1:
        return {'text': f'Multiple {label} chats have live mailboxes in this workspace. Use the Paper Planes composer to choose the exact chat.'}
    if preferences.get('autoDispatchTasks') is False:
        return {'text': f'Automatic sending is off. Use the Paper Planes composer to review and send this request to {label}.'}
    generation = request['_generationId']
    route = dict(project_id=project, agent_id='motchi', conversation_id=CHAT_RETURN_PREFIX + generation, run_id='user')
    handoff = dict(project=project, sender=mailbox.identity(route)[0], recipient=targets[0]['id'], agent=label)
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
    except MailboxUnavailable:
        return {'text': f'{label}’s mailbox is unavailable. Have the intended chat check in again. The request is still unsent.'}
    return result


def refresh(chat, thread):
    if not chat.paper_planes or not chat.paper_planes.is_file():
        return
    with chat.connect() as db:
        rows = db.execute("""SELECT id,result FROM chat_turns WHERE thread=?
            AND status IN ('done','interrupted','failed','stopped')
            AND json_extract(result,'$.deliveryStatus') IN ('waiting','replied')
            AND json_type(result,'$.chatHandoff')='object'""", (thread,)).fetchall()
        if not rows:
            return
        db.execute('ATTACH DATABASE ? AS planes', (str(chat.paper_planes),))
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
                result.update(text=f"{route['agent']} reported:\n\n{reply['body']}", deliveryStatus='replied')
                route.update(messageId=reply['outgoing'], replyId=reply['id'], wakeStatus='result')
                route.pop('wakeFailure', None)
                route.pop('wakeReason', None)
                route.pop('wakeAction', None)
                if wake and wake['wake_message_id']:
                    route['wakeMessageId'] = wake['wake_message_id']
                if wake and wake['adapter']:
                    route['wakeAdapter'] = wake['adapter']
                if result == json.loads(row['result']):
                    continue
            if db.execute("UPDATE chat_turns SET answer=?,status='done',result=?,replay=NULL WHERE id=? AND result=?",
                          (result['text'], json.dumps(result, ensure_ascii=False), row['id'], row['result'])).rowcount and reply and reply['id']:
                db.execute("UPDATE planes.paper_planes SET status='received' WHERE id=? AND status='queued'", (reply['id'],))
