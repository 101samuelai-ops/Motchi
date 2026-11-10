"""Select recorded request progress without confusing it with project completion."""
import math
from task_lifecycle import active


def running(item):
    activity = item.get('activity', {})
    return (item.get('status') in ('active', 'starting') or activity.get('state') == 'active' or
            bool(item.get('managedCodex') and activity.get('turnId') and
                 item.get('status') in ('waitingOnInput', 'waitingOnApproval')))


def priorities(tasks, limit=3):
    """Transparent suggestions from recorded fields, never model-made checkmarks."""
    remaining = [t for t in tasks if not t.get('done') and active(t)]
    completed_ids = {str(t.get('id')) for t in tasks if t.get('id') is not None and t.get('done') and active(t)}
    unlock_counts = {}
    for task in remaining:
        dependencies = task.get('dependsOn', [])
        for dependency in dependencies if isinstance(dependencies, list) else []:
            key = str(dependency); unlock_counts[key] = unlock_counts.get(key, 0)+1
    ranked = []
    for index, task in enumerate(remaining):
        task_id = str(task.get('id', index))
        dependencies = task.get('dependsOn', [])
        blocked = [str(x) for x in dependencies if str(x) not in completed_ids] if isinstance(dependencies, list) else []
        unlocks = unlock_counts.get(task_id, 0)
        priority = str(task.get('priority', '')).lower()
        explicit = {'critical': 0, 'p0': 0, 'high': 1, 'p1': 1, 'medium': 2, 'p2': 2, 'low': 3, 'p3': 3}.get(priority, 4)
        ongoing = task.get('status') == 'in_progress'
        reason = (('Finish its recorded dependencies first: ' + ', '.join(blocked)) if blocked else
                  ('Recorded priority: ' + priority) if explicit < 4 else
                  f'Unblocks {unlocks} remaining task(s)' if unlocks else
                  'Already in progress' if ongoing else
                  'Next unchecked item in the recorded checklist; no priority is recorded')
        ranked.append(((bool(blocked), explicit, -unlocks, not ongoing, index),
                       {'id': task_id, 'title': str(task.get('title', 'Task')), 'reason': reason,
                        'blockedBy': blocked, 'suggested': True}))
    return [row for _, row in sorted(ranked, key=lambda pair: pair[0])[:limit]]


def unfinished(tasks, order='priority'):
    rows = [t for t in tasks if not t.get('done') and active(t)]
    if order == 'recorded': return rows
    # Plan steps need not have persisted checklist IDs. Give only missing IDs
    # a temporary sorting key, preserving the original records for display.
    decorated = [{**t, 'id': t.get('id') if t.get('id') is not None else f'plan-step-{i}'} for i, t in enumerate(rows)]
    by_id = {str(t['id']): row for t, row in zip(decorated, rows)}
    return [{**by_id[r['id']], 'priorityReason': r['reason']} for r in priorities(decorated, len(rows))]


def select(item, overall):
    """A plan is usable only for its exact, still-running turn."""
    if not running(item):
        return {**overall, 'source': 'checklist', 'scope': 'project',
                'scopeLabel': 'Overall project', 'nextPriorities': priorities(overall.get('tasks', []))}
    activity = item.get('activity', {})
    turn = activity.get('turnId')
    raw = activity.get('plan', [])
    valid = (bool(turn) and activity.get('planTurnId') == turn and isinstance(raw, list) and raw and
             all(isinstance(t, dict) and isinstance(t.get('title'), str) and t['title'].strip() and
                 t.get('status') in ('pending', 'in_progress', 'completed', 'blocked') for t in raw))
    plan = [{**t, 'done': t['status'] == 'completed'} for t in raw] if valid else []
    completed = sum(t['done'] for t in plan)
    reviewed = activity.get('planSource') == 'conversation'
    limited = reviewed and activity.get('requestHistoryLimited')
    return {'name': overall.get('name') or item.get('title'), 'source': 'plan', 'scope': 'request',
            'scopeLabel': 'Current request', 'chatId': item.get('id'), 'chatTitle': item.get('title'),
            'turnId': turn, 'tasks': plan, 'total': len(plan) if plan and not limited else None,
            'completed': completed if plan and not limited else None,
            'percent': math.floor(completed / len(plan) * 100 + .5) if plan and not limited else None,
            'planSource': 'conversation' if reviewed else 'structured',
            'planReviewedAt': activity.get('planReviewedAt'),
            'planReviewPending': bool(activity.get('planReviewPending')),
            'issue': 'Only part of this request’s conversation is available' if limited else None if plan else
                     ('Reviewing the current conversation for an AI plan' if activity.get('planReviewPending') else
                      activity.get('planReviewIssue') or 'Waiting for an AI plan for this request'), 'nextPriorities': []}


def for_project(items, overall, selection=None):
    active = [i for i in items if running(i)]
    primary = next((i for i in items if i.get('id') == selection), None)
    primary = primary or next(iter(active), None) or next(iter(items), {})
    result = select(primary, overall)
    result['activeRequests'] = len(active)
    return result


def card_fields(progress):
    tasks = progress.get('tasks', [])
    # Preserve full counts while bounding the expandable preview.
    remaining = unfinished(tasks)
    shown = remaining[:8]
    return {k: progress.get(k) for k in ('scope', 'scopeLabel', 'chatId', 'chatTitle', 'turnId', 'issue', 'activeRequests', 'planSource', 'planReviewedAt', 'planReviewPending')} | {
        'steps': [{'id': t.get('id'), 'title': t.get('title'), 'done': bool(t.get('done')),
                   'status': t.get('status')} for t in shown],
        'omittedSteps': max(0, len(remaining)-len(shown)), 'nextPriorities': progress.get('nextPriorities', [])}
