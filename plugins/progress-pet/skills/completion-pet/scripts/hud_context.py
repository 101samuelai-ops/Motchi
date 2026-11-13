"""Read a bounded, project-scoped projection of the local Agent HUD snapshot.

Usage and activity are observations, never checklist completion evidence.
No credentials, account identities, paths or raw conversation text are exposed.
"""
import json
from pathlib import Path
import time
import re
from datetime import datetime
from functools import lru_cache


def limits_answer(question, snapshot_path=None, now=None):
    """Report only provider-supplied limits, without inventing per-model budgets."""
    if not re.search(r'\b(quota|limits?|allowance|credits?)\b|剩余额度|剩余限额|用量上限|还有多少额度', question, re.I): return None
    if not re.search(r'\b(left|remaining|usage|what|how|show|check)\b|额度|限额|上限', question, re.I): return None
    now=time.time() if now is None else now
    path=Path(snapshot_path or Path.home()/'Library/Application Support/Mochi/agent-hud/motchi-snapshot.json')
    try:
        stat=path.stat();record=_snapshot(str(path),stat.st_mtime_ns,stat.st_size)
        if record.get('protocol')!=1 or not -5<=now-float(record['at'])<=120: raise ValueError()
        snapshot=record['snapshot']
        if snapshot.get('mode')!='live': raise ValueError()
    except (OSError, ValueError, KeyError, TypeError):
        return {'scope':'overview','text':'Current model limits are unavailable. Reconnect the HUD to refresh them.'}
    providers={p['id']:p.get('name') or p['id'] for p in snapshot.get('providers',[]) if p.get('detected') or p.get('sessions')}
    requested={k:v for k,v in providers.items() if re.search(r'\b'+re.escape(k)+r'\b',question,re.I)}
    providers=requested or providers
    lines=[]
    for provider,name in providers.items():
        quotas=[q for q in snapshot.get('quotas',[]) if q.get('vendor')==provider]
        available=[]
        for quota in quotas:
            try:
                age=now-datetime.fromisoformat(quota['observedAt'].replace('Z','+00:00')).timestamp()
                used=quota['usedPercent']
                if not -5<=age<=300 or type(used) not in (int,float) or not 0<=used<=100: continue
                available.append(f"{quota.get('name') or 'Allowance'}: {100-used:g}% remaining"+
                    (f"; resets {quota['resetAt']}" if quota.get('resetAt') else '; reset time unavailable'))
            except (KeyError, ValueError, TypeError): continue
        lines.append(name+': '+('; '.join(available) if available else 'remaining allowance unavailable'))
    return {'scope':'overview','text':'\n'.join(lines or ['No current provider limits are available.'])+
            '\nLimits may be shared across models. Token usage is not a remaining allowance.'}


@lru_cache(maxsize=2)
def _snapshot(path, modified, size):
    if size > 4_000_000: raise ValueError('Snapshot too large')
    with Path(path).open('rb') as stream:
        raw=stream.read(4_000_001)
    if len(raw)>4_000_000: raise ValueError('Snapshot grew beyond limit')
    return json.loads(raw)


def project_activity(directory, snapshot_path=None, now=None):
    path = snapshot_path or Path.home() / 'Library/Application Support/Mochi/agent-hud/motchi-snapshot.json'
    unavailable = {'available': False, 'notice': 'Agent HUD activity is unavailable.'}
    try:
        stat=Path(path).stat()
        record=_snapshot(str(path),stat.st_mtime_ns,stat.st_size)
        age = (time.time() if now is None else now) - float(record['at'])
        snapshot = record['snapshot']
        if record.get('protocol') != 1 or snapshot.get('schemaVersion') != 1 or snapshot.get('mode') != 'live':
            return unavailable
        if age < -5 or age > 120:
            return {'available': False, 'notice': 'Agent HUD activity is stale; reconnect before using it.'}
        directory = Path(directory).expanduser().resolve()
        rows = []
        for session in snapshot.get('sessions', []):
            if not isinstance(session, dict) or not isinstance(session.get('cwd'), str): continue
            if Path(session['cwd']).expanduser().resolve() != directory: continue
            row = {key: session.get(key) for key in ('id','source','model','state','tokens','cost','unpricedTokens','updatedAt','parentId')}
            rows.append(row)
            if len(rows) == 30: break
        return {'available': True, 'ageSeconds': round(age, 1), 'sessions': rows,
                'coverage': 'Recent HUD snapshot only; not all history.',
                'indexingComplete': snapshot.get('indexing', {}).get('complete') is True,
                'interpretation': 'Activity does not prove a task is complete. Cost is a list-price estimate, not an invoice. '
                                  'Rows include child-session usage; do not add parent and child totals.'}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return unavailable
