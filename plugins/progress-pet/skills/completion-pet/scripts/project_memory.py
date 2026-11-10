"""Project-local facts and decisions with sources, corrections and forget tombstones."""
import copy
import hashlib
import json
import re
import time

FIELDS = ('goal', 'audience', 'milestone', 'priorities', 'constraints', 'definitionOfDone')
STATUSES = ('accepted', 'rejected', 'deferred', 'superseded', 'open')


def metadata(state):
    memory = state.setdefault('mochi', {}).setdefault('memory', {})
    for field, default in (('profile', {}), ('notes', {}), ('forgotten', {}), ('history', [])):
        memory.setdefault(field, copy.deepcopy(default))
    return memory


def note_id(category, value):
    normalized = re.sub(r'\s+', ' ', value.strip().casefold())
    return category + ':' + hashlib.sha256(normalized.encode()).hexdigest()[:24]


def apply(state, *, category, value, evidence, key=None, status='accepted', reason='', manual=False, forget=False):
    if category not in ('profile', 'idea', 'decision') or status not in STATUSES:
        raise ValueError('Choose a supported memory category and state.')
    if not isinstance(value, str) or len(value) > 1500 or (not value.strip() and not forget):
        raise ValueError('Use a memory of 1–1,500 characters.')
    memory = metadata(state)
    if category == 'profile':
        if key not in FIELDS:
            raise ValueError('Choose a project memory field.')
        bucket = memory['profile']
    else:
        bucket = memory['notes']
        key = key or note_id(category, value)
        if key not in bucket and key != note_id(category, value):
            raise ValueError('That memory no longer exists. Refresh before editing.')
    before = copy.deepcopy(bucket.get(key))
    at = time.time() if manual else evidence.get('at', 0)
    if not manual and (key in memory['forgotten'] or (before and
            (before.get('manualOverride') or at < before.get('at', 0)))):
        return False
    if forget:
        if not manual:
            raise ValueError('Forgetting a memory requires an explicit user action.')
        bucket.pop(key, None)
        memory['forgotten'][key] = {'at': at}
        # Erase remembered values/quotes, retaining only replay protection.
        memory['history'] = [h for h in memory['history'] if h['key'] != key]
        return True
    if before and before.get('value') == value.strip() and before.get('status') == status and not manual:
        return False
    if manual:
        memory['forgotten'].pop(key, None)
    record = {'id': key, 'category': category, 'value': value.strip(), 'status': status,
              'reason': str(reason)[:400], 'evidence': evidence, 'at': at, 'manualOverride': manual}
    bucket[key] = record
    memory['history'].append({'key': key, 'before': before, 'after': copy.deepcopy(record)})
    del memory['history'][:-100]
    return True


def view(state):
    memory = metadata(state)
    return {'profile': copy.deepcopy(memory['profile']),
            'notes': sorted(copy.deepcopy(list(memory['notes'].values())), key=lambda n: n['at'], reverse=True),
            'history': copy.deepcopy(memory['history'][-12:][::-1]),
            'revision': state.get('revision', 0)}


def context(state, budget=6000):
    memory = view(state)
    result = {'profile': {}, 'decisions': [], 'ideas': [], 'omittedRecords': 0,
              'rule': 'Only accepted records are agreed context. Open ideas/decisions are uncommitted. Rejected, deferred and superseded records are excluded from current requirements. Explicit corrections override chat inference.'}
    used = 0
    rows = [*memory['profile'].values(), *memory['notes']]
    for row in rows:
        size = len(json.dumps(row, ensure_ascii=False))
        if used + size > budget:
            result['omittedRecords'] += 1
            continue
        used += size
        if row['category'] == 'profile': result['profile'][row['id']] = row
        elif row['category'] == 'decision': result['decisions'].append(row)
        elif row['status'] == 'open': result['ideas'].append(row)
    return result


def inferred(state, action, entry, evidence):
    kind = action.get('kind')
    if kind not in ('memory', 'idea', 'decision'):
        return False
    # Assistant suggestions may be retained as ideas; they cannot establish
    # user goals or accepted/rejected decisions by themselves.
    if kind != 'idea' and entry['role'] != 'user':
        return True
    value = action.get('title', '')
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 1500:
        return True
    status = 'open' if kind == 'idea' else action.get('status', 'accepted')
    if status not in STATUSES:
        return True
    key = action.get('memoryKey') if kind == 'memory' else action.get('taskId') or None
    if kind == 'memory' and key not in FIELDS:
        return True
    if kind != 'memory' and key and key not in metadata(state)['notes']:
        return True
    apply(state, category='profile' if kind == 'memory' else kind, value=value,
          key=key, status=status, evidence=evidence, reason=action.get('reason', ''))
    return True


def command(text):
    """Explicit conversational memory commands; ordinary discussion stays read-only."""
    aliases = {'goal': 'goal', 'audience': 'audience', 'milestone': 'milestone', 'priorities': 'priorities',
               'constraints': 'constraints', 'definition of done': 'definitionOfDone',
               '目标': 'goal', '受众': 'audience', '里程碑': 'milestone', '优先事项': 'priorities',
               '约束': 'constraints', '完成标准': 'definitionOfDone'}
    text = text.strip().rstrip('.。!?！？')
    if re.fullmatch(r'(?:what do you remember(?: about (?:this|the) project)?|show (?:project )?memory|你记住了什么|查看(?:项目)?记忆)', text, re.I):
        return {'action': 'read'}
    match = re.fullmatch(r'(remember|update|forget|记住|更新|忘记)\s*(?:the |project |项目)?(' + '|'.join(map(re.escape, aliases)) + r')(?:\s*(?::|：|is|是)\s*(.+))?', text, re.I)
    if not match:
        return None
    kind, field, value = match.groups()
    forget = kind.casefold() in ('forget', '忘记')
    if not forget and not value:
        return None
    return {'action': 'forget' if forget else 'save', 'category': 'profile',
            'key': aliases[field.casefold()], 'value': value or '', 'status': 'accepted'}


def render(memory, chinese=False):
    labels = dict(zip(FIELDS, ('目标', '受众', '里程碑', '优先事项', '约束', '完成标准'))) if chinese else {}
    rows = [f"{labels.get(k, k)}: {v['value']}" for k, v in memory['profile'].items() if v['status'] == 'accepted']
    rows += [f"{n['status']} · {n['value']}" for n in memory['notes'][:8]]
    return '\n'.join(rows) if rows else ('这个项目还没有已保存的记忆。' if chinese else 'No project memories have been saved yet.')
