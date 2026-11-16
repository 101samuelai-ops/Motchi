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
    sources={p['id']:p for p in snapshot.get('providers',[]) if p.get('detected') or p.get('sessions')}
    providers={k:p.get('name') or k for k,p in sources.items()}
    requested={k:v for k,v in providers.items() if re.search(r'\b'+re.escape(k)+r'\b',question,re.I)}
    providers=requested or providers
    lines=[]
    for provider,name in providers.items():
        source=sources[provider];status=source.get('accountStatus') or {}
        aliases={provider,(status.get('webSignIn') or {}).get('provider')}
        accounts={a['id']:a for a in snapshot.get('accounts',[]) if a.get('provider') in aliases}
        quotas=[q for q in snapshot.get('quotas',[]) if q.get('vendor') in aliases]
        if source.get('enabled') is False or status.get('failure')=='signedOut' or status.get('status')=='error': quotas=[]
        available=[]
        for quota in quotas:
            try:
                if quota.get('status')=='stale': continue
                if quota.get('resetAt') and datetime.fromisoformat(quota['resetAt'].replace('Z','+00:00')).timestamp() <= now: continue
                if quota.get('accountId'):
                    account=accounts.get(quota['accountId'])
                    if not account or account.get('current') is False or account.get('stale'): continue
                    checked=datetime.fromisoformat(account['checkedAt'].replace('Z','+00:00')).timestamp()
                    if not -5 <= now-checked <= 900: continue
                age=now-datetime.fromisoformat(quota['observedAt'].replace('Z','+00:00')).timestamp()
                used=quota['usedPercent']
                if not -5<=age<=300 or type(used) not in (int,float) or not 0<=used<=100: continue
                available.append(f"{quota.get('name') or 'Allowance'}: {100-used:g}% remaining"+
                    (f"; resets {quota['resetAt']}" if quota.get('resetAt') else '; reset time unavailable'))
            except (KeyError, ValueError, TypeError): continue
        lines.append(name+': '+('; '.join(available) if available else 'remaining allowance unavailable'))
        if provider=='claude' and not available:
            lines.append('Claude Free policy: the session limit resets every five hours, but the message allowance varies with demand. No fixed message or token capacity is published. '
                         'Source: https://support.claude.com/en/articles/8114491-get-started-with-claude')
        rows=[s for s in snapshot.get('sessions',[]) if s.get('source')==provider]
        ids={s.get('id') for s in rows}
        roots=[s for s in rows if not s.get('parentId') or s.get('parentId') not in ids]
        tokens=sum(s['tokens'] for s in roots if type(s.get('tokens')) in (int,float) and 0<=s['tokens']<1e15)
        if rows:lines.append(f'Observed local {name} history: {tokens:g} logged tokens across {len(rows)} recent chats. This excludes unreadable website/device activity and does not identify the billed account.')
    return {'scope':'overview','text':'\n'.join(lines or ['No current provider limits are available.'])+
            '\nLimits may be shared across models. Token usage is not a remaining allowance.'}


@lru_cache(maxsize=2)
def _snapshot(path, modified, size):
    if size > 32_000_000: raise ValueError('Snapshot too large')
    with Path(path).open('rb') as stream:
        raw=stream.read(32_000_001)
    if len(raw)>32_000_000: raise ValueError('Snapshot grew beyond limit')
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


def ui_preferences(snapshot_path=None):
    """Only public appearance switches; keep saved companion preferences intact."""
    path = Path(snapshot_path or Path.home()/'Library/Application Support/Mochi/agent-hud/motchi-snapshot.json')
    try:
        stat = path.stat()
        record = _snapshot(str(path), stat.st_mtime_ns, stat.st_size)
        settings = record['snapshot']['settings']
        appearance = settings.get('appearance')
        if appearance not in ('light', 'dark', 'system'): return None
        return {'appearance': appearance, 'animations': settings.get('animations') is not False}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def agent_connections(snapshot_path=None, now=None):
    """Connection evidence for setup, without account labels, credentials or paths."""
    now = time.time() if now is None else now
    path = Path(snapshot_path or Path.home()/'Library/Application Support/Mochi/agent-hud/motchi-snapshot.json')
    try:
        stat = path.stat()
        record = _snapshot(str(path), stat.st_mtime_ns, stat.st_size)
        if record.get('protocol') != 1 or not -5 <= now-float(record['at']) <= 120:
            return {}
        snapshot = record['snapshot']
        if snapshot.get('mode') != 'live': return {}
        result = {}
        for source in snapshot.get('providers', []):
            status = source.get('accountStatus') or {}
            providers = {source['id'], (status.get('webSignIn') or {}).get('provider')}
            accounts = [a for a in snapshot.get('accounts', []) if a.get('provider') in providers and a.get('current') is not False]
            known = False
            for account in accounts:
                try:
                    checked = datetime.fromisoformat(account['checkedAt'].replace('Z', '+00:00')).timestamp()
                    known |= checked <= now+60
                except (KeyError, ValueError, TypeError, AttributeError): pass
            configured = bool(status.get('configured') or (source.get('discovery') or {}).get('configured'))
            desktop_hermes = source['id']=='hermes' and bool((source.get('discovery') or {}).get('configured'))
            ready = desktop_hermes or (status.get('failure') != 'signedOut' and (known or configured))
            result[source['id']] = {'name':source.get('name') or source['id'], 'ready':ready,
                'method':'account' if known else 'configured' if configured else 'unconnected',
                'notice':'Existing Hermes desktop setup; its model and credentials stay in Hermes. Nous Portal sign-in is separate and is not required to edit this role.' if desktop_hermes else
                'Sign in again before editing this role.' if status.get('failure') == 'signedOut' else
                'Connected account; refresh to see current limits.' if known else
                'Existing client/API configuration; account entitlement is not verified.' if configured else
                'Connect this agent in Settings → Agents, then refresh.'}
        return result
    except (OSError, ValueError, KeyError, TypeError, AttributeError): return {}


def require_role_connections(patch, previous, snapshot_path=None, now=None):
    """Validate only changed roles; retain unrelated roles and allow disabling/removal."""
    roles = patch.get('agentRoles')
    if not isinstance(roles, dict): return
    connections = agent_connections(snapshot_path, now)
    for agent, role in roles.items():
        if role == previous.get('agentRoles', {}).get(agent): continue
        old = previous.get('agentRoles', {}).get(agent)
        if old and role == dict(old, enabled=False): continue
        if not connections.get(agent, {}).get('ready'):
            raise ValueError('Connect '+agent+' in Settings → Agents before changing its role. Your saved role and draft are retained.')
