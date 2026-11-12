"""Conservative balance presentation: a usage estimate is never credit."""
import math
import os
from pathlib import Path
import time
import tomllib
from hud_context import _snapshot


def credit_status(config_path=None, snapshot_path=None, now=None):
    config_path = config_path or Path(os.environ.get('CODEX_HOME', str(Path.home()/'.codex'))) / 'config.toml'
    try:
        config = tomllib.loads(Path(config_path).read_text())
        profile = config.get('profiles', {}).get(config.get('profile'), {})
        provider = profile.get('model_provider', config.get('model_provider', 'openai'))
        connection = config.get('model_providers', {}).get(provider, {})
        # Do not read or return credentials. An unspecified auth mode is unknown,
        # not proof of API billing or a subscription balance.
        api = bool(connection.get('env_key') or connection.get('experimental_bearer_token') or config.get('forced_login_method') == 'api')
        if not api: return {'mode':'agent', 'visible':False}
        result = {'mode':'api', 'visible':True, 'provider':str(provider)[:80],
                  'available':False, 'notice':'Remaining credit is unavailable from this provider. Token costs are estimates, not your balance.'}
        path = Path(snapshot_path or Path.home()/'Library/Application Support/Mochi/agent-hud/motchi-snapshot.json')
        stat = path.stat(); record = _snapshot(str(path), stat.st_mtime_ns, stat.st_size)
        age = (time.time() if now is None else now) - record['at']
        snap = record['snapshot']
        if record.get('protocol') != 1 or snap.get('mode') != 'live' or not -5 <= age <= 120: return result
        # A collector must explicitly bind this balance to the selected provider
        # and credential. Merely sharing a vendor name is not sufficient.
        rows = [r for r in snap.get('billing', []) if r.get('providerId') == provider and r.get('selectedCredential') is True]
        if len(rows) != 1: return result
        row = rows[0]; amount = row.get('amount'); currency = row.get('currency')
        finite = lambda n: type(n) in (int,float) and math.isfinite(n)
        if not finite(amount) or not isinstance(currency, str) or len(currency)!=3 or row.get('notice'): return result
        total = row.get('creditLimit')
        percent = min(100,max(0,amount/total*100)) if finite(total) and total>0 and amount<=total else None
        return {**result, 'available':True, 'amount':amount, 'currency':currency, 'percent':percent,
                'checkedAt':record['at'], 'notice':'Provider-reported remaining credit.'}
    except (OSError, ValueError, TypeError, KeyError):
        return locals().get('result', {'mode':'unknown','visible':False})
