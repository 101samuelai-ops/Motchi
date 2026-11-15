#!/usr/bin/env python3
"""Native messaging quota-only sink. No executable actions or network access."""
import fcntl,json,math,os,re,struct,sys,time
from pathlib import Path
ROOT=Path.home()/'Library/Application Support/Mochi/agent-hud'

def store(body,root=ROOT,now=None):
    now=time.time() if now is None else now
    if body.get('plan')!='free':raise ValueError('Free plan observation required')
    org=body.get('organization')
    if not isinstance(org,str) or not re.fullmatch(r'[a-fA-F0-9-]{20,50}',org):raise ValueError('Invalid organization')
    rows={}
    for key,value in (body.get('windows') or {}).items():
        if key not in ('5h','7d') or not isinstance(value,dict):continue
        used,reset=value.get('usedPercent'),value.get('resetAt')
        if any(type(n) not in (int,float) or not math.isfinite(n) for n in (used,reset)):continue
        if not 0<=used<=100 or not now<reset<=now+8*86400:continue
        rows[key]={'usedPercent':used,'resetAt':reset,'observedAt':now,'plan':'free'}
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
        temp=path.with_suffix('.tmp');temp.write_text(json.dumps(saved));temp.chmod(0o600);temp.replace(path)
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
