"""Read a bounded, project-scoped projection of the local Agent HUD snapshot.

Usage and activity are observations, never checklist completion evidence.
No credentials, account identities, paths or raw conversation text are exposed.
"""
import json
from pathlib import Path
import time
from functools import lru_cache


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
