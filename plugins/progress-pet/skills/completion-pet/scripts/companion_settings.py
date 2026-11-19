"""Small, validated preferences for the shared Mac companion service."""
import json
from pathlib import Path
import threading
import hashlib
import re
import time
import copy

DEFAULTS = {
    'appearance': {},
    'agentRoles': {},
    'autoDispatchTasks': True,
    'hermesConnection': 'desktop',
    'notifyTaskDone': True,
    'notifyMonitoring': True,
    'followWorkingChat': True,
    'keepConversationOpen': True,
    'pauseStyle': 'natural',
    'speechLanguage': 'auto',
    'spokenReplies': True,
    'speakerFocus': True,
    'speakerTolerance': 'relaxed',
    'naturalQuestionReplies': True,
    'voiceEngine': 'system',
    'voiceTone': 'warm',
    'voiceExpression': 'expressive',
    'voiceSpeed': 1.0,
    'answerStyle': 'concise',
    'checklistOrder': 'priority',
    'unfinishedOnly': True,
    'answerLanguage': 'auto',
    'initiative': 'suggest',
    'notificationMode': 'action',
    'quietHours': False,
    'quietStart': '22:00',
    'quietEnd': '08:00',
    'notificationBatchSeconds': 30,
    'characterName': 'Motchi',
    'temperament': 'friendly',
    'animationIntensity': 'normal',
}
CHOICES = {
    'hermesConnection': ('desktop', 'account'),
    'speakerTolerance': ('relaxed', 'balanced'),
    'voiceEngine': ('system', 'neural', 'expressive'),
    'voiceTone': ('warm', 'calm', 'bright'),
    'voiceExpression': ('subtle', 'natural', 'expressive'),
    'pauseStyle': ('natural', 'patient'),
    'speechLanguage': ('auto', 'en', 'zh'),
    'answerStyle': ('concise', 'balanced', 'detailed'),
    'checklistOrder': ('priority', 'recorded'),
    'answerLanguage': ('auto', 'en', 'zh'),
    'initiative': ('asked', 'suggest'),
    'notificationMode': ('action', 'all', 'off'),
    'temperament': ('friendly', 'calm', 'direct'),
    'animationIntensity': ('off', 'subtle', 'normal'),
}


class Settings:
    def __init__(self, root):
        self.path = Path(root) / 'companion-settings.json'
        self.lock = threading.RLock()
        self.values = copy.deepcopy(DEFAULTS)
        self.learning = {'explicit': [], 'corrections': {}, 'suggestions': {}}
        try:
            saved = json.loads(self.path.read_text())
            self.learning.update(saved.pop('_learning', {}))
            # Earlier saved settings were explicit controls, not learned values.
            self.learning['explicit'] = list(set(self.learning['explicit']) | set(saved))
            self.values.update(self.validate(saved))
        except (OSError, ValueError, TypeError):
            pass

    @staticmethod
    def validate(patch):
        if not isinstance(patch, dict) or set(patch) - DEFAULTS.keys():
            raise ValueError('Choose a supported Motchi setting.')
        for key, value in patch.items():
            if key == 'agentRoles':
                if not isinstance(value, dict) or len(value)>40:raise ValueError('Assign at most 40 agent roles.')
                for agent, role in value.items():
                    if not isinstance(agent,str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,59}',agent):raise ValueError('Choose an agent identity.')
                    if not isinstance(role,dict) or set(role)!={'name','responsibilities','tasks','enabled'}:raise ValueError('Use a complete agent role.')
                    if not isinstance(role['name'],str) or not 1<=len(role['name'].strip())<=60:raise ValueError('Use a role name of 1–60 characters.')
                    if not isinstance(role['responsibilities'],str) or len(role['responsibilities'])>1500:raise ValueError('Keep responsibilities within 1,500 characters.')
                    if type(role['enabled']) is not bool:raise ValueError('Choose whether the role is enabled.')
                    if not isinstance(role['tasks'],list) or len(role['tasks'])>6 or any(not isinstance(t,str) for t in role['tasks']) or len(set(role['tasks']))!=len(role['tasks']) or any(t not in ('coding','review','testing','research','planning','writing') for t in role['tasks']):raise ValueError('Choose supported task categories.')
            elif key == 'appearance':
                choices = {'theme': ('forest','dark','light'), 'textSize': ('normal','large'), 'motion': ('system','full','reduced'), 'character': ('motchi','shiba','husky','cat')}
                if not isinstance(value, dict) or set(value)-choices.keys() or any(v not in choices[k] for k,v in value.items()):
                    raise ValueError('Choose a supported appearance.')
            elif key in ('quietStart', 'quietEnd'):
                if not isinstance(value, str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', value):
                    raise ValueError('Choose a local time in HH:MM format.')
            elif key == 'characterName':
                if not isinstance(value, str) or not 1 <= len(value.strip()) <= 30 or any(ord(c)<32 for c in value):
                    raise ValueError('Use a character name of 1–30 characters.')
            elif key == 'notificationBatchSeconds':
                if type(value) is not int or value not in (0, 30, 120, 300):
                    raise ValueError('Choose an immediate, 30-second, 2-minute or 5-minute batch.')
            elif key == 'voiceSpeed':
                if type(value) not in (int, float) or not 0.75 <= value <= 1.5:
                    raise ValueError('Choose a speaking speed between 0.75× and 1.5×.')
            elif key in CHOICES:
                if not isinstance(value, str) or value not in CHOICES[key]:
                    raise ValueError('Choose a supported value for ' + key + '.')
            elif type(value) is not bool:
                raise ValueError('Use an on/off value for ' + key + '.')
        return patch

    def read(self):
        with self.lock:
            return copy.deepcopy(self.values)

    def update(self, patch):
        clean = copy.deepcopy(self.validate(patch))
        with self.lock:
            previous, previous_learning = self.values, copy.deepcopy(self.learning)
            values = {**self.values, **clean}
            self.values = values
            self.learning['explicit'] = sorted(set(self.learning['explicit']) | set(clean))
            try:
                self._save()
            except OSError:
                self.values, self.learning = previous, previous_learning
                raise
            return self.read()

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix('.tmp')
        temporary.write_text(json.dumps({**self.values, '_learning': self.learning}))
        temporary.chmod(0o600)
        temporary.replace(self.path)

    def correction(self, key, value, event, project):
        """A repeated explicit conversational correction may suggest, never apply."""
        if key not in ('answerLanguage', 'answerStyle', 'temperament') or not event or not project:
            return
        self.validate({key: value})
        identity = hashlib.sha256(json.dumps([project,key,value]).encode()).hexdigest()[:24]
        with self.lock:
            row = self.learning['corrections'].setdefault(identity, {'key': key, 'value': value, 'project': project, 'events': []})
            if event in row['events']:
                return
            row['events'].append(event); del row['events'][:-5]
            if len(row['events']) >= 3 and identity not in self.learning['suggestions']:
                self.learning['suggestions'][identity] = {k:row[k] for k in ('key','value','project')} | {
                    'id': identity, 'count': len(row['events']), 'status': 'suggested', 'at': time.time()}
            # Keep only bounded identifiers and values, never the user's transcript.
            self.learning['corrections'] = dict(list(self.learning['corrections'].items())[-100:])
            self._save()

    def suggestions(self):
        with self.lock:
            return [dict(row, explicit=row['key'] in self.learning['explicit']) for row in self.learning['suggestions'].values()]

    def decide(self, identity, decision):
        with self.lock:
            if decision == 'reset':
                self.learning['corrections'] = {}; self.learning['suggestions'] = {}
            else:
                row = self.learning['suggestions'].get(identity)
                if not row or row['status'] != 'suggested' or decision not in ('accept','reject'):
                    raise ValueError('Choose an available suggestion.')
                if decision == 'accept':
                    # This explicit click, not inference, changes the global setting.
                    self.update({row['key']:row['value']})
                row['status'] = 'accepted' if decision == 'accept' else 'rejected'
            self._save()
            return self.suggestions()


def correction_command(text):
    clean = str(text).strip().rstrip('.。!！').casefold()
    choices = {
        'answerStyle': {'concise': ('be more concise','keep it shorter','shorter please','简短一点','请简短回答'),
                        'detailed': ('more detail please','be more detailed','详细一点','请详细回答')},
        'answerLanguage': {'zh': ('answer in chinese','用中文回答'), 'en': ('answer in english','用英文回答')},
        'temperament': {'direct': ('be more direct','直接一点'), 'friendly': ('be friendlier','亲切一点')}}
    return next(((key,value) for key, values in choices.items() for value, phrases in values.items() if clean in phrases), None)
