"""Evidence-backed task scope changes, retaining task identity and undo history."""
import copy
import hashlib
import json

KINDS = ('defer', 'resume', 'reopen', 'expand', 'replace', 'skip', 'prioritize')


def active(task):
    return task.get('lifecycle', 'active') not in ('deferred', 'superseded')


def apply(state, action, evidence, role, record_change, *, manual=False):
    kind = action.get('kind')
    if kind not in KINDS:
        return False
    if not manual and role != 'user' and kind != 'reopen':
        return True
    meta = state.setdefault('mochi', {})
    source = 'scope:' + hashlib.sha256(json.dumps([kind, action.get('taskId'), evidence], sort_keys=True).encode()).hexdigest()[:24]
    sources = meta.setdefault('sources', {})
    if source in sources:
        return True
    task = next((t for t in state['tasks'] if t['id'] == action.get('taskId')), None)
    if not task or (not manual and (task.get('manualOverride') or
            evidence.get('at', 0) < max(task.get('scopeChangedAt', 0), task.get('reopenedAt', 0),
                                       (task.get('evidence') or {}).get('at', 0)))):
        return True
    if kind == 'skip':
        matches = meta.setdefault('matches', [])
        matches.append({'taskId': task['id'], 'title': task['title'], 'decision': 'skip',
                        'reason': evidence.get('reason'), 'evidence': evidence, 'at': evidence.get('at', 0)})
        del matches[:-100]
        sources[source] = {'taskId': task['id']}
        return True
    title = action.get('title')
    if kind in ('expand', 'replace') and (not isinstance(title, str) or not 1 <= len(title.strip()) <= 300):
        return True
    if kind == 'reopen' and not active(task):
        return True  # A bug report cannot silently reinstate deferred scope.
    before = copy.deepcopy(task)
    if kind == 'prioritize':
        if action.get('priority') not in ('critical','high','medium','low'):
            return True
        task.update(priority=action['priority'], priorityEvidence=evidence)
        record_change(state, kind, before, task, evidence, evidence.get('reason'))
        sources[source] = {'taskId':task['id']}
        return True
    task.update(scopeChangedAt=evidence.get('at', 0), evidence=evidence)
    if manual:
        task['manualOverride'] = True
    related = None
    if kind in ('resume', 'reopen', 'expand'):
        task.update(lifecycle='active', done=False, reopenedAt=evidence.get('at', 0), completionEvidence={})
        if kind == 'expand':
            task['title'] = title.strip()
    elif kind == 'defer':
        task['lifecycle'] = 'deferred'
    elif kind == 'replace':
        task['lifecycle'] = 'superseded'
        related = {'id': source.split(':')[1][:12], 'title': title.strip(), 'done': False,
                   'lifecycle': 'active', 'supersedes': task['id'], 'addedAt': evidence.get('at', 0),
                   'evidence': evidence, 'auto': not manual}
        if any(t['id'] == related['id'] for t in state['tasks']):
            task.clear(); task.update(before)
            return True
        state['tasks'].append(related)
        task['supersededBy'] = related['id']
    record_change(state, kind, before, task, evidence, evidence.get('reason'))
    if related:
        meta['changes'][-1]['relatedAfter'] = copy.deepcopy(related)
    sources[source] = {'taskId': task['id']}
    return True
