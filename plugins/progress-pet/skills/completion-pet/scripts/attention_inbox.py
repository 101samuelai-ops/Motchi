"""Local attention history, notification policy and opt-in usefulness measurements.

No transcript/audio is collected. Dismissing an entry never answers its source.
Source absence resolves entries only after a successful complete catalog read.
"""
import copy
import hashlib
import json
from pathlib import Path
import threading
import time
from datetime import datetime
import progress_scope
import project_planning


def project_id(cwd):
    return hashlib.sha256(str(Path(cwd).resolve()).encode()).hexdigest()[:24]


def quiet(settings, now):
    if not settings.get('quietHours'):
        return False
    minute = datetime.fromtimestamp(now).strftime('%H:%M')
    start, end = settings.get('quietStart', '22:00'), settings.get('quietEnd', '08:00')
    return (start <= minute < end) if start < end else (minute >= start or minute < end) if start != end else True


def question_notices(question, provider):
    """Presentation identity only; source IDs still bind every actual reply."""
    source = question.get('source')
    parts = question.get('entries') if source == 'local' else None
    if not isinstance(parts, list) or not parts:
        parts = [dict(question, index=0)]
    for part in parts:
        title = part.get('question', question.get('question', 'Question awaiting reply'))
        options = part.get('options', [])
        origin = None
        legacy = [(question['id'], question.get('question', title)[:600])]
        if source == 'local' and isinstance(question.get('callId'), str) and type(part.get('index')) is int:
            origin = ['codex', 'request_user_input_async' if question.get('async') else 'request_user_input', question['callId'], part['index']]
        elif source == 'hud' and isinstance(question.get('hudAnswerKey'), str):
            try:
                key = json.loads(question['hudAnswerKey'])
            except ValueError:
                key = None
            if (provider == 'codex' and isinstance(key, list) and len(key) == 3 and
                    key[0] in ('request_user_input', 'request_user_input_async') and
                    isinstance(key[1], str) and key[1] and type(key[2]) is int and key[2] >= 0):
                origin = ['codex', *key]
                legacy.append(('local:'+key[1], title[:600]))
            elif isinstance(question.get('hudRequestId'), str):
                origin = ['hud', provider, question['hudRequestId'], question['hudAnswerKey']]
        identity = question['id']
        if origin is not None:
            identity = 'notice:'+hashlib.sha256(json.dumps([origin, title, options], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        yield identity, title, legacy


def entries(items):
    result = []
    seen_projects = set()
    def add(item, kind, identity, title, action, supported=True, task=None, notice_identity=None, legacy=()):
        pid = project_id(item['cwd'])
        def key_for(value):
            return hashlib.sha256(json.dumps([pid, item['id'], kind, value]).encode()).hexdigest()[:32]
        key = key_for(notice_identity or identity)
        result.append({'id': key, 'projectId': pid, 'projectName': item.get('overallProgress', {}).get('name') or Path(item['cwd']).name,
                       'selection': item['id'], 'kind': kind, 'sourceId': identity,
                       'title': title[:600], 'action': action, 'supported': supported, 'taskId': task,
                       'sourceIds':[identity], 'legacyEntries':[[key_for(old), text] for old, text in legacy if key_for(old)!=key]})
    for item in items:
        for q in item.get('questions', []):
            for identity, title, legacy in question_notices(q, item.get('agentSource', 'codex')):
                add(item, 'question', q['id'], title,
                    'Choose or speak an answer' if q.get('canReply') else 'Reply in the originating agent',
                    bool(q.get('canReply')), notice_identity=identity, legacy=legacy)
        for a in item.get('approvals', []):
            add(item, 'approval', a['id'], a.get('reason', 'Permission requested'),
                'Review the permission request' if a.get('canDecide') else 'Review in the originating agent', bool(a.get('canDecide')))
        if item.get('status') in ('error','failed'):
            add(item, 'blocker', item.get('trackingKey') or item['id'], 'The agent reported an error', 'Inspect the reported error before restarting')
        if item.get('status') == 'active' and item.get('trackingKey'):
            add(item, 'activity', item['trackingKey'], 'Working on '+item.get('title','this request'), 'Open the current request plan')
        if item['cwd'] in seen_projects:
            continue
        seen_projects.add(item['cwd'])
        tasks = item.get('overallProgress', {}).get('tasks', [])
        stages = item.get('planning', {}).get('taskStages', {})
        for t in progress_scope.priorities(tasks, len(tasks)):
            if t['blockedBy']:
                add(item, 'blocker', 'task:'+t['id'], t['title'], t['reason'], task=t['id'])
        review = []
        for task in tasks:
            s = stages.get(str(task['id']), {})
            if s.get('stage') in ('implemented','verified') and not s.get('legacy'):
                review.append((str(task['id']), s['stage']))
        if review:
            signature = hashlib.sha256(json.dumps(sorted(review)).encode()).hexdigest()[:20]
            add(item, 'review', signature, f'{len(review)} recorded outcomes ready for review', 'Review completion evidence in Milestones')
        if tasks and all(t.get('done') for t in tasks):
            signature = hashlib.sha256(json.dumps(sorted(str(t['id']) for t in tasks)).encode()).hexdigest()[:20]
            add(item, 'activity', 'checked:'+signature, 'All active checklist tasks are checked', 'Review verification and acceptance before calling the project finished')
    unique = {}
    for row in result:
        previous = unique.get(row['id'])
        if previous:
            aliases = list(dict.fromkeys(previous['sourceIds'] + row['sourceIds']))
            legacy = previous['legacyEntries'] + row['legacyEntries']
            if row['supported'] or not previous['supported']:
                previous.update(row)
            previous.update(sourceIds=aliases, legacyEntries=legacy)
        else:
            unique[row['id']] = row
    return list(unique.values())


def activity(item):
    tasks = item.get('overallProgress', {}).get('tasks', [])
    if item.get('questions') or item.get('approvals'):
        return {'state':'waiting_user', 'nextAction':'Answer the pending question or review its permission request.'}
    blockers = [t for t in progress_scope.priorities(tasks, len(tasks)) if t['blockedBy']]
    if item.get('status') in ('failed','error'):
        return {'state':'blocked', 'nextAction':'Review the recorded agent error.'}
    if progress_scope.running(item):
        return {'state':'running', 'nextAction':'The exact request is active. Review its plan or prepare a confirmed addition.'}
    if blockers:
        return {'state':'blocked', 'nextAction':blockers[0]['reason']}
    if any(s.get('stage') in ('implemented','verified') and not s.get('legacy') for s in item.get('planning', {}).get('taskStages', {}).values()):
        return {'state':'ready_review', 'nextAction':'Check the recorded outcome and its verification evidence.'}
    return {'state':'idle', 'nextAction':'No active work or actionable blocker is recorded. Inactivity is not failure.'}


class Inbox:
    def __init__(self, root):
        self.path = Path(root)/'attention-inbox.json'
        self.lock = threading.RLock()
        self.data = {'entries':{}, 'muted':[], 'metrics':[], 'events':[]}
        self.opened = {}
        try:
            saved = json.loads(self.path.read_text())
            if isinstance(saved, dict): self.data.update(saved)
        except (OSError, ValueError):
            pass

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.data, ensure_ascii=False)); tmp.chmod(0o600); tmp.replace(self.path)

    def metric(self, kind, identity, at, value=None):
        self.data['metrics'].append({'kind':kind, 'id':identity, 'at':at, 'value':value})
        del self.data['metrics'][:-2000]

    def sync(self, items, settings, complete=True, now=None):
        now = time.time() if now is None else now
        with self.lock:
            before = json.dumps(self.data, sort_keys=True)
            found = entries(items); ids = {r['id'] for r in found}
            legacy_available = {key for key, row in self.data['entries'].items() if not row.get('supersededBy')}
            for row in found:
                previous = self.data['entries'].get(row['id'])
                # Upgrade old presentation records only through exact source IDs
                # and unchanged visible text. Keep their history, never a reply receipt.
                legacy = [self.data['entries'][key] for key, title in row.pop('legacyEntries', [])
                          if key in legacy_available and self.data['entries'][key]['title'] == title]
                if previous is None:
                    previous = {**row, 'firstSeen':now, 'dismissed':False, 'resolvedAt':None, 'notifiedAt':None}
                    self.data['entries'][row['id']] = previous
                aliases = list(dict.fromkeys(previous.get('sourceIds', [previous['sourceId']]) + row['sourceIds']))
                previous.update(row, sourceIds=aliases)
                for old in legacy:
                    previous['dismissed'] = previous['dismissed'] or old.get('dismissed', False)
                    previous['firstSeen'] = min(previous['firstSeen'], old['firstSeen'])
                    times = [v for v in (previous.get('notifiedAt'), old.get('notifiedAt')) if v is not None]
                    previous['notifiedAt'] = min(times) if times else None
                    previous['sourceIds'] = list(dict.fromkeys(previous['sourceIds'] + old.get('sourceIds', [old['sourceId']])))
                    if old.get('handledAt'):
                        previous.update(handledAt=old['handledAt'], resolvedAt=old.get('resolvedAt') or old['handledAt'])
                    old.update(supersededBy=list(dict.fromkeys(old.get('supersededBy', []) + [row['id']])), resolvedAt=old.get('resolvedAt') or now)
                if previous.get('resolvedAt') and not previous.get('handledAt'):
                    # A reconnect or incomplete source refresh is not a new request.
                    previous.update(resolvedAt=None)
            if complete:
                for row in self.data['entries'].values():
                    if row['id'] not in ids and not row.get('resolvedAt'):
                        row['resolvedAt'] = now
            eligible = [r for r in self.data['entries'].values() if not r.get('resolvedAt') and not r.get('supersededBy') and not r['dismissed']
                        and r['kind']!='activity' and r['projectId'] not in self.data['muted'] and not r.get('notifiedAt')]
            allowed = settings.get('notificationMode','action') != 'off' and not quiet(settings, now)
            batch = settings.get('notificationBatchSeconds',30)
            ready = eligible if allowed and eligible and now-min(r['firstSeen'] for r in eligible) >= batch else []
            # Archive bounds do not discard unresolved requests, including muted/dismissed ones.
            resolved = sorted((r for r in self.data['entries'].values() if r.get('resolvedAt')), key=lambda r:r['resolvedAt'])
            for row in resolved[:-500]: self.data['entries'].pop(row['id'], None)
            if json.dumps(self.data, sort_keys=True) != before:
                self.save()
            return {'interruptSelections':list(dict.fromkeys(r['selection'] for r in ready)),
                    'entryIds':[r['id'] for r in ready],
                    'count':len(ready), 'quiet':quiet(settings,now), 'routineAllowed':settings.get('notificationMode','action')=='all' and not quiet(settings,now),
                    'mutedProjects':list(self.data['muted'])}

    def view(self):
        with self.lock:
            rows = sorted(self.data['entries'].values(), key=lambda r:(bool(r.get('resolvedAt')), r['dismissed'],
                {'question':0,'approval':1,'blocker':2,'review':3}.get(r['kind'],4), -r['firstSeen']))
            metrics = self.data['metrics']
            count = lambda kind:sum(m['kind']==kind for m in metrics)
            understood = [m['value'] for m in metrics if m['kind']=='understood']
            notices = count('notice')
            return {'entries':copy.deepcopy(rows), 'mutedProjects':list(self.data['muted']),
                    'metrics':{'notices':notices, 'dismissals':count('dismiss'), 'mutes':count('mute'),
                        'decisionsResolved':count('decisionResolved'), 'restored':count('restore'),
                        'understandingSamples':len(understood), 'averageUnderstandingSeconds':round(sum(understood)/len(understood),1) if understood else None,
                        'dismissRate':count('dismiss')/notices if notices else None,
                        'muteRate':count('mute')/notices if notices else None,
                        'scope':'Last 2,000 local events. Resolutions count confirmed Motchi replies/decisions, not expired or merely missing requests. Understanding time is user-marked.'}}

    def mark_resolved(self, selection, source_id, now=None):
        now = time.time() if now is None else now
        with self.lock:
            for row in self.data['entries'].values():
                if row['selection']==selection and source_id in row.get('sourceIds', [row['sourceId']]) and row['kind'] in ('question','approval') and not row.get('handledAt') and not row.get('supersededBy'):
                    row.update(handledAt=now,resolvedAt=now)
                    self.metric('decisionResolved',row['id'],now)
                    self.save()

    def action_entries(self, ids):
        if not isinstance(ids, list) or len(ids)>1000 or any(not isinstance(i, str) or i not in self.data['entries'] for i in ids):
            raise ValueError('Choose available attention entries.')
        pending, seen, rows = list(ids), set(), []
        while pending:
            identity = pending.pop()
            if identity in seen:
                continue
            seen.add(identity)
            row = self.data['entries'].get(identity)
            if row is None:
                raise ValueError('That attention entry is unavailable.')
            successors = row.get('supersededBy', [])
            if successors:
                pending.extend(successors)
            else:
                rows.append(row)
        return rows

    def action(self, request, project_ids, now=None):
        now = time.time() if now is None else now
        with self.lock:
            operation = request.get('operation'); identity = request.get('entryId')
            event = request.get('operationId')
            if not isinstance(event,str) or not 8<=len(event)<=100:
                raise ValueError('Use a new stable action identifier.')
            if event in self.data['events']:
                return self.view()
            if operation == 'noticeShown':
                ids = request.get('entryIds')
                for row in self.action_entries(ids):
                    if not row.get('notifiedAt'):
                        row['notifiedAt'] = now; self.metric('notice',row['id'],now)
            elif operation in ('dismiss','restore'):
                ids = request.get('entryIds', [identity])
                if not ids:
                    raise ValueError('That attention entry is unavailable.')
                for row in self.action_entries(ids):
                    if row['dismissed'] != (operation=='dismiss'):
                        row['dismissed'] = operation=='dismiss'
                        self.metric(operation, row['id'], now)
            elif operation in ('mute','unmute'):
                pid = request.get('projectId')
                if pid not in project_ids: raise ValueError('Choose a current project.')
                muted = self.data['muted']
                if operation=='mute' and pid not in muted:
                    muted.append(pid); self.metric('mute',pid,now)
                elif operation=='unmute' and pid in muted:
                    muted.remove(pid)
            elif operation == 'opened':
                pid = request.get('projectId')
                if pid not in project_ids: raise ValueError('Choose a current project.')
                self.opened[event] = (pid,now)
            elif operation == 'understood':
                start = self.opened.pop(request.get('visitId'), None)
                if not start or start[0]!=request.get('projectId'):
                    raise ValueError('Open the project summary before marking it understood.')
                self.metric('understood',start[0],now,round(min(3600,max(0,now-start[1])),2))
            elif operation == 'resetMetrics':
                self.data['metrics'] = []; self.opened = {}
            else:
                raise ValueError('Choose a supported attention action.')
            self.data['events'].append(event); del self.data['events'][:-2000]
            self.save()
            return self.view()
