"""Real loopback preview HTTP, read-only boundaries and microphone ownership."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'smart-digital-calendar/android'))
from preview_live import LivePreview, NoRedirect

checks=0
def check(value,label):
    global checks
    assert value,label
    checks+=1

class Connection:
    token='PRIVATE_PAIR_TOKEN_NOT_FOR_THE_PAGE'
    def __init__(self):self.calls=[];self.enabled=False;self.turn='turn-initial';self.events=[];self.closed=False
    def request(self,path,body=None):
        self.calls.append((path,body))
        if path=='/v1/settings':return dict(speechLanguage='zh',**(body or {}))
        if path=='/v1/projects':return {'projects':[{'id':'alpha','name':'Alpha'}]}
        if path in ('/v1/mac-voice','/v1/desktop-voice'):
            self.enabled=body.get('enabled',False)
            if body.get('activate'):self.turn='replacement-turn'
            events,self.events=self.events,[]
            return {'enabled':self.enabled,'running':self.enabled,'turnId':self.turn,'events':events}
        if path=='/v1/operations':return {'id':body['operationId'],'status':'queued'}
        return {'status':'done','result':{'text':'One task remains.'}}
    def close(self):self.closed=True

connection=Connection();preview=LivePreview(connection)
thread=threading.Thread(target=preview.server.serve_forever,daemon=True);thread.start()
def http(path='/',body=None,headers=None):
    supplied={'Origin':preview.url.rstrip('/'),'X-Motchi-Preview':preview.csrf,'Content-Type':'application/json'}
    if headers:supplied.update(headers)
    request=urllib.request.Request(preview.url.rstrip('/')+path,data=json.dumps(body).encode() if body is not None else None,headers=supplied)
    with urllib.request.urlopen(request,timeout=3) as response:return response.read(),response.headers
def call(action,**extra):return json.loads(http('/api',{'action':action,**extra})[0])
def status(body,headers):
    try:http('/api',body,headers);return 200
    except urllib.error.HTTPError as error:return error.code
try:
    page,headers=http()
    check(b'live Mac' in page and b'motchi-preview' in page,'The page labels live data and carries a same-origin request nonce')
    check(connection.token.encode() not in page and connection.token.encode() not in http('/native.js')[0],
          'Pairing credentials are absent from browser assets')
    check(b"connect-src 'self'" in page and b"media-src 'self' blob:" in page,
          'The preview permits its own transport and local reply playback')
    check(headers['Cross-Origin-Resource-Policy']=='same-origin' and "frame-ancestors 'none'"==headers['Content-Security-Policy'],
          'Other origins cannot embed the preview or import its assets')
    check(status({'action':'snapshot'},{'Origin':'https://other.example'})==403,'An unrelated website cannot read projects')
    check(status({'action':'snapshot'},{'X-Motchi-Preview':'wrong'})==403,'A forged request cannot use the preview connection')
    check(status({'action':'snapshot'},{'Host':'other.example'})==403,'Host rebinding cannot reach live project data')
    check(call('snapshot')['data']['projects'][0]['id']=='alpha','Project cards come from the authenticated Mac service')
    check(call('settings',patch={'pauseStyle':'patient'})['data']['pauseStyle']=='patient' and preview.language=='zh','Preferences use the authenticated Mac settings transport')
    call('listenNow');call('endConversation')
    check(connection.calls[-1][1].get('dismissConversation') is True,'End conversation reaches the active Mac voice controller')
    call('wakeListening',enabled=False)
    connection.turn='turn-initial';preview.turn=''
    blocked=threading.Event();release=threading.Event();original=connection.request
    def slow_snapshot(path,body=None):
        if path=='/v1/projects':blocked.set();release.wait(2)
        return original(path,body)
    connection.request=slow_snapshot
    slow=threading.Thread(target=lambda:preview.call({'action':'snapshot'}));slow.start()
    try:
        assert blocked.wait(1)
        receipt=call('job',id='latency-test-123')
        check(receipt['data']['status']=='done' and not release.is_set(),
              'A slow project snapshot cannot block an already finished answer receipt')
    finally:
        release.set();slow.join(2);connection.request=original
    before=len(connection.calls);state=call('voiceInfo')['data']
    check(not state['enabled'] and len(connection.calls)==before,'Opening the preview does not start microphone capture')
    call('voiceContext',projectId='alpha',selection='alpha-chat')
    state=call('wakeListening',enabled=True)['data'];payload=connection.calls[-1][1]
    check(state['running'] and payload['projectId']=='alpha' and payload['conversationVersion']==2,
          'Explicit listening uses the exact context and the updated Mac conversation protocol')
    connection.events=[{'wake':True,'partial':True,'heard':'What remains?','turnId':connection.turn}]
    call('voiceInfo',speaking=True)
    check(connection.calls[-1][1]['speaking'] is True and connection.calls[-1][1]['heartbeat'] is True,
          'Playback heartbeat reaches echo muting without granting an automatic microphone restart')
    call('voiceInfo',speaking=False,playbackTurnId=connection.turn,playbackOperationId='answer-operation')
    check(connection.calls[-1][1]['playbackTurnId']==connection.turn and
          connection.calls[-1][1]['playbackOperationId']=='answer-operation' and
          connection.calls[-1][1]['speaking'] is False,
          'Exact stopped-playback receipts reach the Mac controller for prompt follow-up listening')
    check(call('voiceEvents')['data']['events'][0]['heard']=='What remains?' and not call('voiceEvents')['data']['events'],
          'Live captions drain once instead of creating duplicate messages')
    connection.events=[{'wake':True,'text':'old answer'}];call('voiceInfo');call('listenNow')
    check(not call('voiceEvents')['data']['events'],'Replacing a question discards previously queued preview events')
    before=len(connection.calls)
    for action in ('send','start','comment','toggle','undo','approve'):
        check(status({'action':'submit','request':{'action':action,'operationId':'test-operation'}},{})==400,
              'Preview rejects '+action+' before any Mac work request')
    check(len(connection.calls)==before,'Rejected writes never reach the real companion')
    result=call('submit',request={'action':'discuss','text':'What remains?','operationId':'test-operation','_permitted':'injected'})
    check(result['data']['status']=='queued' and '_permitted' not in connection.calls[-1][1],
          'Only read-only question fields reach the answer provider')
    check(status({'action':'job','id':'../../private'},{})==400,'Operation IDs cannot become arbitrary API paths')
    preview.state.update(issue='Question reached 60 seconds.', stage='listening', rms=100)
    paused=call('wakeListening',enabled=False)['data']
    check(not connection.enabled,'Pause ends the preview-owned microphone session')
    check(not paused['issue'] and paused['stage']=='idle' and paused['rms']==0,
          'Pause clears stale listening errors and input levels')
    try:NoRedirect().redirect_request(None,None,None,None,None,None);redirected=True
    except ValueError:redirected=False
    check(not redirected,'Pair credentials cannot follow a redirect to another endpoint')
finally:
    preview.server.shutdown();preview.close();thread.join(timeout=2)
check(connection.closed,'Closing the preview revokes its temporary connection')

connection=Connection();preview=LivePreview(connection,work_controls=True)
thread=threading.Thread(target=preview.server.serve_forever,daemon=True);thread.start()
try:
    check(call('info')['data']['workControls'] and b'Explicit Codex work controls enabled' in http()[0],
          'Opted-in preview truthfully exposes work capability')
    request={'action':'send','text':'Add a fixture button','operationId':'work-operation-1','projectId':'exact-project','selection':'exact-chat','_permitted':'injected'}
    call('submit',request=request)
    forwarded=connection.calls[-1]
    check(forwarded[0]=='/v1/operations' and forwarded[1]=={k:v for k,v in request.items() if k!='_permitted'},
          'Explicit work preserves exact project, chat, text and stable operation ID while discarding private fields')
    call('submit',request=request)
    check(connection.calls[-1]==forwarded,'Retry transport preserves the same operation ID for server deduplication')
    before=len(connection.calls)
    check(status({'action':'submit','request':dict(request,action='start')},{})==400,
          'A tracked chat cannot start connected work without explicit confirmation')
    check(status({'action':'submit','request':dict(request,selection='')},{})==400,
          'Work without an exact chat is rejected before forwarding')
    for action in ('approve','toggle','undo'):
        check(status({'action':'submit','request':dict(request,action=action)},{})==400,
              'Unsupported or incomplete checklist action rejected: '+action)
    check(len(connection.calls)==before,'Rejected work never reaches the companion')
    call('submit',request=dict(request,action='start',confirmed=True))
    check(connection.calls[-1][1]['confirmed'] is True,'Confirmed new-chat intent is forwarded intact')
    call('submit',request=dict(request,action='toggle',taskId='real-task',done=True,revision=4))
    check(connection.calls[-1][1]['taskId']=='real-task' and connection.calls[-1][1]['revision']==4,'Confirmed checklist edit preserves its exact task and revision')
finally:
    preview.server.shutdown();preview.close();thread.join(timeout=2)

connection=Connection();preview=LivePreview(connection,desktop_voice=True)
try:
    preview.call({'action':'voiceInfo'})
    check(connection.calls[-1][0]=='/v1/desktop-voice','Desktop mirror attaches without an explicit Talk press')
    count=len(connection.calls);preview.call({'action':'releaseVoice'})
    check(len(connection.calls)==count,'Closing a desktop preview tab does not pause the app microphone')
    preview.call({'action':'wakeListening','enabled':False})
    check(connection.calls[-1]==('/v1/desktop-voice',{'enabled':False}),'Explicit Pause reaches the desktop owner')
    preview.call({'action':'wakeListening','enabled':True})
    count=len(connection.calls);preview.close()
    check(len(connection.calls)==count,'Stopping the preview server leaves the app microphone active')
finally:preview.close()

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/completion-pet/scripts'))
import microphone_policy as policy
with tempfile.TemporaryDirectory() as directory:
    scoped=Connection();scoped.root=Path(directory);scoped.device_id='preview-only'
    policy.pause(scoped.root)
    trial=LivePreview(scoped,voice_test=True)
    try:
        check(policy.read(scoped.root)=={'paused':True},'Opening a voice-test page does not start its microphone exception timer')
        trial.call({'action':'wakeListening','enabled':True})
        check(policy.allowed(scoped.root,scoped.device_id) and not policy.allowed(scoped.root,'calendar'),
              'First Talk permits only the preview device while other microphones remain paused')
        policy.pause(scoped.root)
        ended=trial.call({'action':'voiceInfo'})
        check(not ended['enabled'] and 'test ended' in ended['status'] and not policy.allowed(scoped.root,scoped.device_id),
              'Expired or locally stopped tests show paused and cannot silently renew their exception')
        trial.call({'action':'listenNow'})
        check(policy.allowed(scoped.root,scoped.device_id) and not policy.allowed(scoped.root,'calendar'),
              'Explicit Talk starts another bounded local test without enabling the calendar microphone')
        stamp=policy.read(scoped.root)
        trial.call({'action':'voiceInfo'})
        check(policy.read(scoped.root)==stamp and stamp['until']-stamp['issuedAt']<=300,
              'Polling and active Talk do not silently extend the five-minute microphone lease')
    finally:trial.close()
    check(policy.read(scoped.root)=={'paused':True},'Closing a scoped test keeps the local microphone pause')
print(f'{checks} live Mac preview HTTP, voice and read-only checks passed')
