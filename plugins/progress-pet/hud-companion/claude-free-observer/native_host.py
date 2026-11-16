#!/usr/bin/env python3
"""Native messaging quota-only sink. No executable actions or network access."""
import fcntl,json,math,os,re,struct,sys,time
from pathlib import Path
ROOT=Path.home()/'Library/Application Support/Mochi/agent-hud'

def identifier(value):
    return isinstance(value,str) and re.fullmatch(r'[a-fA-F0-9-]{20,50}',value)

def browser_record(body,now):
    verified=body.get('verifiedAt')
    if type(verified) not in (int,float) or not math.isfinite(verified) or not now-30<=verified<=now+5:
        raise ValueError('Fresh browser identity required')
    status=body.get('status')
    if status in ('signed-out','unavailable'):
        return {'version':2,'status':status,'verifiedAt':verified,'receivedAt':now}
    if status!='connected' or body.get('plan')!='free' or not identifier(body.get('account')) or not identifier(body.get('organization')):
        raise ValueError('Verified Free browser account required')
    quota=body.get('quotaStatus')
    if quota not in ('reported','not-reported','request-failed'):raise ValueError('Invalid quota status')
    rows=valid_windows(body.get('windows'),now)
    if quota=='reported' and not rows:raise ValueError('No valid reported windows')
    return {'version':2,'status':status,'account':body['account'],'organization':body['organization'],
            'plan':'free','verifiedAt':verified,'receivedAt':now,'quotaStatus':quota,'windows':rows}

def valid_windows(windows,now):
    rows={}
    for key,value in (windows or {}).items():
        if key not in ('5h','7d') or not isinstance(value,dict):continue
        used,reset=value.get('usedPercent'),value.get('resetAt')
        if any(type(n) not in (int,float) or not math.isfinite(n) for n in (used,reset)):continue
        if not 0<=used<=100 or not now<reset<=now+8*86400:continue
        rows[key]={'usedPercent':used,'resetAt':reset,'observedAt':now,'plan':'free'}
    return rows

def write_json(path,body):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(body));temp.chmod(0o600);temp.replace(path)

def store(body,root=ROOT,now=None):
    now=time.time() if now is None else now
    if body.get('version')==3:
        observed=body.get('observedAt')
        if body.get('status')!='region-blocked' or type(observed) not in (int,float) or not math.isfinite(observed) or not now-30<=observed<=now+5:
            raise ValueError('Fresh region availability required')
        root=Path(root);root.mkdir(parents=True,exist_ok=True)
        with (root/'claude-free-observations.lock').open('a') as lock:
            os.chmod(lock.name,0o600);fcntl.flock(lock,fcntl.LOCK_EX)
            path=root/'claude-browser-availability.json'
            try:old=json.loads(path.read_text())
            except (OSError,ValueError):old={}
            if old.get('observedAt',0)>observed:return {'saved':False}
            write_json(path,{'version':3,'status':'region-blocked','observedAt':observed,'receivedAt':now})
        return {'saved':True}
    record=browser_record(body,now) if body.get('version')==2 else None
    if record is not None:
        root=Path(root);root.mkdir(parents=True,exist_ok=True)
        with (root/'claude-free-observations.lock').open('a') as lock:
            os.chmod(lock.name,0o600);fcntl.flock(lock,fcntl.LOCK_EX)
            path=root/'claude-browser-account.json'
            try:old=json.loads(path.read_text())
            except (OSError,ValueError):old={}
            if old.get('verifiedAt',0)>record['verifiedAt']:return {'saved':False}
            if old.get('status')=='signed-out' and record['status']=='connected' and old.get('verifiedAt',0)>=record['verifiedAt']:return {'saved':False}
            if (record['status']==old.get('status')=='connected' and record['account']==old.get('account') and record['organization']==old.get('organization')):
                rows={k:v for k,v in old.get('windows',{}).items() if v.get('resetAt',0)>now}
                for key,row in record['windows'].items():
                    before=rows.get(key,{})
                    if before.get('resetAt')==row['resetAt']:row['usedPercent']=max(row['usedPercent'],before.get('usedPercent',0))
                    rows[key]=row
                record['windows']=rows
            write_json(path,record)
        return {'saved':True}
    if body.get('plan')!='free':raise ValueError('Free plan observation required')
    org=body.get('organization')
    if not identifier(org):raise ValueError('Invalid organization')
    rows=valid_windows(body.get('windows'),now)
    if not rows:raise ValueError('No valid windows')
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    with (root/'claude-free-observations.lock').open('a') as lock:
        os.chmod(lock.name,0o600);fcntl.flock(lock,fcntl.LOCK_EX)
        path=root/'claude-free-observations.json'
        try:saved=json.loads(path.read_text())
        except (OSError,ValueError):saved={}
        old=saved.get(org,{})
        for key,row in rows.items():
            before=old.get(key,{})
            if before.get('resetAt')==row['resetAt']:row['usedPercent']=max(row['usedPercent'],before.get('usedPercent',0))
        old.update(rows);saved[org]=old
        saved={k:{w:v for w,v in windows.items() if v.get('resetAt',0)>now} for k,windows in list(saved.items())[-32:]}
        write_json(path,saved)
    return {'saved':True}

def main():
    try:
        header=sys.stdin.buffer.read(4)
        if len(header)!=4:return
        length=struct.unpack('<I',header)[0]
        if not 0<length<=8192:return
        raw=sys.stdin.buffer.read(length)
        if len(raw)!=length:return
        result=store(json.loads(raw))
    except Exception:result={'saved':False}
    raw=json.dumps(result).encode();sys.stdout.buffer.write(struct.pack('<I',len(raw))+raw);sys.stdout.buffer.flush()
if __name__=='__main__':main()
