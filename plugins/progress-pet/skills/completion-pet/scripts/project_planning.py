"""Explicit milestone scope, completion evidence and private return-to-work context.

All mutations run inside the canonical checklist Store transaction. No method
delivers instructions or derives agreement from an assistant's finished turn.
"""
import copy
import hashlib
import json
import math
import re
import time
from datetime import datetime, timezone, timedelta
from task_lifecycle import active
import progress_scope

STAGES = ('pending', 'implemented', 'verified', 'accepted')


def metadata(state):
    return state.setdefault('mochi', {}).setdefault('planning', {})


def tasks_by_id(state):
    return {str(t['id']): t for t in state.get('tasks', [])}


def stage(task):
    records = task.get('completionEvidence', {})
    floor = max(task.get('scopeChangedAt', 0), task.get('reopenedAt', 0))
    valid = [s for s in STAGES[1:] if records.get(s, {}).get('at', 0) >= floor and records.get(s, {}).get('quote')]
    return max(valid, key=STAGES.index) if valid else ('implemented' if task.get('done') else 'pending')


def criterion(state):
    return metadata(state).get('requiredStage', 'implemented')


def effective_tasks(state):
    required = STAGES.index(criterion(state))
    return [dict(t,done=bool(t['done']) and STAGES.index(stage(t))>=required) for t in state.get('tasks', [])]


def completion(state, task, level, evidence, *, manual=False):
    if level not in STAGES[1:]:
        raise ValueError('Choose implemented, verified or accepted.')
    if not active(task) or (task.get('manualOverride') and not manual):
        return False
    if not isinstance(evidence.get('quote'), str) or not evidence['quote'].strip():
        raise ValueError('Record the supporting outcome or acceptance evidence.')
    if evidence.get('at', 0) < max(task.get('scopeChangedAt', 0), task.get('reopenedAt', task.get('addedAt', 0))):
        return False
    if level == 'accepted' and evidence.get('role') != 'user':
        raise ValueError('Acceptance needs a user confirmation.')
    if level == 'verified' and evidence.get('kind') not in ('Test result', 'User verification'):
        raise ValueError('Verification needs a recorded check result.')
    records = task.setdefault('completionEvidence', {})
    if evidence.get('at', 0) < records.get(level, {}).get('at', 0):
        return False
    records[level] = copy.deepcopy(evidence)
    task['done'] = STAGES.index(stage(task)) >= STAGES.index(criterion(state))
    task['evidence'] = copy.deepcopy(evidence)
    return True


def journal(state, kind, reason, before=None, after=None, now=None):
    meta = metadata(state)
    rows = meta.setdefault('journal', [])
    rows.append({'sequence': meta.get('sequence', 0) + 1, 'kind': kind, 'reason': reason,
                 'before': before, 'after': after, 'at': time.time() if now is None else now})
    meta['sequence'] = rows[-1]['sequence']
    del rows[:-1000]


def observe(state, now=None):
    """Log real task transitions once, including changes from other agent processes."""
    meta = metadata(state)
    current = {str(t['id']): {'title': t['title'], 'done': bool(t['done']) and STAGES.index(stage(t))>=STAGES.index(criterion(state)), 'active': active(t),
                'stage': stage(t), 'evidence': t.get('evidence') or {}, 'lifecycle': t.get('lifecycle', 'active')}
               for t in state.get('tasks', [])}
    old = meta.get('observed')
    if old == current:
        return False
    if old is not None:
        for identity in sorted(old.keys() | current.keys()):
            before, after = old.get(identity), current.get(identity)
            if before == after:
                continue
            kind = 'completed' if after and after['done'] and (not before or not before['done']) else 'changed'
            journal(state, kind, identity, before, after, now)
        milestone = meta.get('milestones', {}).get(meta.get('activeMilestone'))
        agreed = set(milestone['tasks']) if milestone else old.keys() | current.keys()
        def count(rows):
            return len(leaf_ids([i for i in agreed if i in rows and rows[i]['active']], meta.get('parents', {}))[0])
        before_count, after_count = count(old), count(current)
        if before_count != after_count:
            journal(state, 'scope', f'Active task count changed from {before_count} to {after_count} after additions, removals or deferrals.',
                    {'total':before_count}, {'total':after_count}, now)
    meta['observed'] = current
    return True


def leaf_ids(ids, parents):
    """An explicitly grouped parent is excluded when its selected descendants count."""
    ids = set(ids)
    ancestors = set()
    for identity in ids:
        cursor, seen = identity, set()
        while cursor in parents and cursor not in seen:
            seen.add(cursor); cursor = parents[cursor]
            if cursor in ids:
                ancestors.add(cursor)
    return ids - ancestors, sorted(ancestors)


def counted_tasks(state):
    tasks = [t for t in effective_tasks(state) if active(t)]
    ids, parents = leaf_ids([str(t['id']) for t in tasks], metadata(state).get('parents', {}))
    return [t for t in tasks if str(t['id']) in ids], parents


def summary(state, milestone=None):
    meta = metadata(state); tasks = {str(t['id']):t for t in effective_tasks(state)}
    selected = meta.get('milestones', {}).get(milestone or meta.get('activeMilestone'))
    agreed = selected['tasks'] if selected else list(tasks)
    missing = sorted(set(agreed) - tasks.keys())
    active_ids = [i for i in agreed if i in tasks and active(tasks[i])]
    ids, parents = leaf_ids(active_ids, meta.get('parents', {}))
    rows = [tasks[i] for i in active_ids if i in ids]
    done = sum(t['done'] for t in rows)
    issue = 'Some agreed tasks are unavailable; restore their identities or review scope.' if missing else None
    raw = tasks_by_id(state)
    counts = {s: sum(stage(raw[str(t['id'])]) == s for t in rows) for s in STAGES}
    weights = meta.get('weights', {})
    weighted = None
    if meta.get('useWeights'):
        total_weight = sum(weights.get(str(t['id']), 1) for t in rows)
        completed_weight = sum(weights.get(str(t['id']), 1) for t in rows if t['done'])
        weighted = {'total': total_weight, 'completed': completed_weight,
                    'percent': round(100 * completed_weight / total_weight, 1) if total_weight and not issue else None,
                    'explanation': 'Reviewed relative effort, not time. Unweighted tasks count as 1; grouped parents are excluded.'}
    return {'name': selected['name'] if selected else 'Overall project', 'milestoneId': selected['id'] if selected else None,
            'completed': done, 'total': len(rows), 'percent': round(done / len(rows) * 100) if rows and not issue else None,
            'agreedTotal': len(agreed), 'excludedInactive': len(agreed)-len(active_ids)-len(missing),
            'excludedParents': parents, 'missingTasks': missing, 'issue': issue, 'stages': counts,
            'requiredStage': criterion(state), 'criteria': meta.get('criteria', ''), 'weighted': weighted,
            'scopeHistory': [e for e in meta.get('journal', []) if e['kind'] in ('scope', 'criteria', 'weights')][-12:][::-1],
            'tasks': rows}


def forecast(state, now=None):
    now = time.time() if now is None else now
    meta = metadata(state)
    result = {'enabled': bool(meta.get('forecastEnabled')), 'available': False,
              'reason': 'Forecasts are optional. Enable them in project settings.'}
    if not result['enabled']:
        return result
    scope = summary(state)
    remaining = scope['total'] - scope['completed']
    if not remaining or scope['issue']:
        result['reason'] = 'No remaining agreed tasks, or scope is unavailable.'
        return result
    rows = meta.get('journal', [])
    if any(e['kind'] == 'scope' and now - e['at'] < 3*86400 for e in rows):
        result['reason'] = 'Scope changed in the last three days. Collect stable progress before estimating.'
        return result
    ids = {str(t['id']) for t in scope['tasks']}
    times = {}
    for row in rows:
        if row['kind'] != 'completed' or row['reason'] not in ids:
            continue
        at = (row.get('after') or {}).get('evidence', {}).get('at', 0)
        # Observation timestamps and imported historical checkmarks do not fabricate a delivery rate.
        if type(at) in (int,float) and now - 28*86400 <= at <= now:
            times[row['reason']] = at
    dates = {int(t//86400) for t in times.values()}
    if len(times) < 6 or len(dates) < 3 or max(times.values(), default=0)-min(times.values(), default=0) < 7*86400:
        result['reason'] = 'Need at least six evidenced completions across three days spanning seven days in this scope.'
        return result
    span = max(7, (now - min(times.values()))/86400)
    days = remaining / (len(times)/span)
    low, high = math.ceil(days*.6), math.ceil(days*1.8)
    def date(offset):
        return (datetime.fromtimestamp(now, timezone.utc)+timedelta(days=offset)).date().isoformat()
    result.update(available=True, earliest=date(low), latest=date(high), sampleSize=len(times),
                  reason='Planning range from observed task throughput; not a deadline or statistical confidence interval.',
                  assumptions='Equal task counts; similar future task size, staffing and pace; no added scope. Reopened work remains outstanding.',
                  remaining=remaining, observedDays=round(span, 1))
    return result


def return_summary(state):
    meta = metadata(state); visit = meta.get('visit')
    rows = [e for e in meta.get('journal', []) if visit and e['sequence'] > visit['sequence']]
    tasks = {str(t['id']):t for t in effective_tasks(state)}
    completed = [t for t in tasks.values() if t.get('done') and any(e['kind']=='completed' and e['reason']==str(t['id']) for e in rows)]
    deferred = [t for t in tasks.values() if not active(t)]
    if visit:
        deferred = [t for t in deferred if any(e['reason']==str(t['id']) for e in rows)]
    decisions = [n for n in state.get('mochi', {}).get('memory', {}).get('notes', {}).values()
                 if n.get('category') == 'decision' and n.get('status') == 'open']
    return {'since': visit.get('at') if visit else None, 'firstVisit': visit is None,
            'historyLimited': bool(visit and meta.get('journal') and visit['sequence'] < meta['journal'][0]['sequence']-1),
            'completed': completed[:8], 'completedCount':len(completed), 'postponedCount':len(deferred),
            'current': progress_scope.unfinished(list(tasks.values()))[:8],
            'postponed': deferred[:8], 'nextDecision': min(decisions, key=lambda n:n.get('at', 0), default=None),
            'changes': rows[-12:][::-1], 'throughSequence': meta.get('sequence', 0)}


def impact(state, text):
    scope = summary(state)
    terms = set(re.findall(r'[a-z0-9]{3,}|[\u3400-\u9fff]{2}', text.casefold()))
    related = [t for t in state.get('tasks', []) if terms & set(re.findall(r'[a-z0-9]{3,}|[\u3400-\u9fff]{2}', t['title'].casefold()))]
    return {'milestone': scope['name'], 'milestoneId': scope['milestoneId'], 'agreedTasks': scope['agreedTotal'],
            'relatedTasks': [{'id': t['id'], 'title': t['title'], 'dependsOn': t.get('dependsOn', [])} for t in related[:5]],
            'explanation': 'Potential scope change; matching is reviewed before delivery. Milestone membership stays unchanged until you review it.',
            'unknown': 'No reliable new effort, deadline or dependency estimate is recorded.'}


def view(state):
    meta = metadata(state)
    scope = summary(state);scope.pop('tasks', None)
    scope['scopeHistory'] = [{**{k:e.get(k) for k in ('kind','reason','at')},
        'beforeCount':len(e['before']['tasks']) if isinstance(e.get('before'),dict) and 'tasks' in e['before'] else (e.get('before') or {}).get('total'),
        'afterCount':len(e['after']['tasks']) if isinstance(e.get('after'),dict) and 'tasks' in e['after'] else (e.get('after') or {}).get('total')}
        for e in scope['scopeHistory']]
    return {'revision': state.get('revision', 0), 'summary': scope,
            'milestones': list(meta.get('milestones', {}).values()), 'activeMilestone': meta.get('activeMilestone'),
            'parents': meta.get('parents', {}), 'weights': meta.get('weights', {}), 'useWeights': bool(meta.get('useWeights')),
            'forecast': forecast(state), 'return': return_summary(state),
            'taskStages': {str(t['id']): {'stage': stage(t), 'evidence': t.get('completionEvidence', {}),
                'legacy': bool(t.get('done') and not t.get('completionEvidence'))} for t in state.get('tasks', [])}}


def context(state, budget=4000):
    """Bound provider context independently of the complete, inspectable UI view."""
    plan = view(state); scope = plan['summary']; back = plan['return']
    scope.pop('tasks', None)
    scope['scopeHistory'] = [{k:e.get(k) for k in ('kind','reason','at','beforeCount','afterCount')} for e in scope['scopeHistory'][:4]]
    scope['missingTasks'] = scope['missingTasks'][:8]; scope['excludedParents'] = scope['excludedParents'][:8]
    for key in ('completed','current','postponed'):
        back[key] = [{k:t.get(k) for k in ('id','title','done','priorityReason')} for t in back[key][:5]]
    back['changes'] = [{'kind':e['kind'],'reason':e['reason'],'at':e['at']} for e in back['changes'][:4]]
    result = {'summary':scope,'return':back,'forecast':plan['forecast'], 'omittedDetails':False}
    for field in ('changes','postponed','completed','current'):
        while back[field] and len(json.dumps(result,ensure_ascii=False))>budget:
            back[field].pop();result['omittedDetails']=True
    if len(json.dumps(result,ensure_ascii=False))>budget:
        scope['criteria']=scope['criteria'][:250];scope['scopeHistory']=scope['scopeHistory'][:1]
        result['omittedDetails']=True
    return result


def apply(state, request, chat_ids, now=None):
    now = time.time() if now is None else now
    meta = metadata(state); tasks = tasks_by_id(state); operation = request.get('operation')
    observe(state, now)
    if operation == 'milestone':
        name = str(request.get('name', '')).strip()
        ids, chats = request.get('taskIds'), request.get('chatIds')
        if not 1 <= len(name) <= 100 or not isinstance(ids, list) or not isinstance(chats, list):
            raise ValueError('Name the milestone and review its task and chat membership.')
        if any(not isinstance(i, str) for i in ids+chats) or set(ids)-tasks.keys() or set(chats)-set(chat_ids):
            raise ValueError('Milestone membership must use this project’s current task and chat identities.')
        mid = request.get('milestoneId') or 'milestone-'+hashlib.sha256((name+str(now)).encode()).hexdigest()[:16]
        milestones = meta.setdefault('milestones', {})
        if request.get('milestoneId') and mid not in milestones:
            raise ValueError('That milestone is unavailable. Refresh before editing.')
        before = copy.deepcopy(milestones.get(mid))
        milestones[mid] = {'id': mid, 'name': name, 'tasks': list(dict.fromkeys(ids)), 'chats': list(dict.fromkeys(chats)), 'at': now}
        meta['activeMilestone'] = mid
        journal(state, 'scope', 'Agreed milestone membership updated; task counts can change.', before, milestones[mid], now)
    elif operation == 'selectMilestone':
        mid = request.get('milestoneId')
        if mid is not None and mid not in meta.get('milestones', {}):
            raise ValueError('Choose an existing milestone.')
        meta['activeMilestone'] = mid
    elif operation == 'criteria':
        required = request.get('requiredStage')
        criteria = str(request.get('criteria', '')).strip()
        if required not in STAGES[1:] or len(criteria) > 1500:
            raise ValueError('Choose the completion stage and describe its checks.')
        before = {'requiredStage': criterion(state), 'criteria': meta.get('criteria', '')}
        meta.update(requiredStage=required, criteria=criteria)
        for task in tasks.values():
            current = stage(task)
            if task.get('done') and not task.get('completionEvidence'):
                task['completionEvidence'] = {'implemented': {'quote': 'Legacy recorded completion; verification and acceptance unknown.', 'at': max(task.get('scopeChangedAt', 0), task.get('reopenedAt', 0)), 'kind':'Legacy checklist'}}
            task['done'] = active(task) and STAGES.index(current) >= STAGES.index(required)
        journal(state, 'criteria', 'Completion criterion explicitly reviewed.', before, {'requiredStage': required, 'criteria': criteria}, now)
    elif operation == 'stage':
        task = tasks.get(request.get('taskId'))
        if task is None:
            raise ValueError('Choose a task in this project.')
        level = request.get('stage')
        evidence = {'quote': str(request.get('evidence', '')).strip()[:1500], 'at': now, 'role': 'user',
                    'kind': 'User verification' if level == 'verified' else 'User confirmation', 'chat': request.get('selection')}
        completion(state, task, level, evidence, manual=True)
        task['manualOverride'] = True
    elif operation == 'weights':
        weights, parents = request.get('weights'), request.get('parents')
        if type(request.get('enabled')) is not bool or not isinstance(weights, dict) or not isinstance(parents, dict):
            raise ValueError('Review task weights and parent groups.')
        if set(weights)-tasks.keys() or set(parents)-tasks.keys() or any(p not in tasks for p in parents.values()):
            raise ValueError('Weights and groups must reference this project’s tasks.')
        if any(type(w) not in (int,float) or not math.isfinite(w) or not 0 < w <= 100 for w in weights.values()):
            raise ValueError('Weights must be greater than 0 and at most 100.')
        for child in parents:
            cursor, seen = child, set()
            while cursor in parents:
                if cursor in seen:
                    raise ValueError('Parent groups cannot contain cycles.')
                seen.add(cursor); cursor = parents[cursor]
        before = {k: meta.get(k) for k in ('weights','parents','useWeights')}
        meta.update(weights=weights, parents=parents, useWeights=request['enabled'])
        journal(state, 'weights', 'Relative weights and parent groups explicitly reviewed.', before,
                {k:meta[k] for k in ('weights','parents','useWeights')}, now)
    elif operation == 'forecast':
        if type(request.get('enabled')) is not bool:
            raise ValueError('Choose whether to enable forecasts.')
        meta['forecastEnabled'] = request['enabled']
    elif operation == 'visit':
        sequence = request.get('throughSequence')
        if type(sequence) is not int or not 0 <= sequence <= meta.get('sequence', 0):
            raise ValueError('Refresh the summary before marking it read.')
        meta['visit'] = {'at': now, 'sequence': max(sequence, meta.get('visit', {}).get('sequence', 0))}
    else:
        raise ValueError('Choose a supported project planning action.')
    observe(state, now)
