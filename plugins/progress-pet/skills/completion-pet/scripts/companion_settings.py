"""Small, validated preferences for the shared Mac companion service."""
import json
from pathlib import Path
import threading

DEFAULTS = {
    'keepConversationOpen': True,
    'pauseStyle': 'natural',
    'speechLanguage': 'auto',
    'spokenReplies': True,
    'speakerFocus': True,
    'voiceTone': 'warm',
    'voiceExpression': 'expressive',
    'voiceSpeed': 1.0,
    'answerStyle': 'concise',
    'checklistOrder': 'priority',
    'unfinishedOnly': True,
}
CHOICES = {
    'voiceTone': ('warm', 'calm', 'bright'),
    'voiceExpression': ('subtle', 'natural', 'expressive'),
    'pauseStyle': ('natural', 'patient'),
    'speechLanguage': ('auto', 'en', 'zh'),
    'answerStyle': ('concise', 'balanced'),
    'checklistOrder': ('priority', 'recorded'),
}


class Settings:
    def __init__(self, root):
        self.path = Path(root) / 'companion-settings.json'
        self.lock = threading.RLock()
        self.values = dict(DEFAULTS)
        try:
            saved = json.loads(self.path.read_text())
            self.values.update(self.validate(saved))
        except (OSError, ValueError, TypeError):
            pass

    @staticmethod
    def validate(patch):
        if not isinstance(patch, dict) or set(patch) - DEFAULTS.keys():
            raise ValueError('Choose a supported Motchi setting.')
        for key, value in patch.items():
            if key == 'voiceSpeed':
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
            return dict(self.values)

    def update(self, patch):
        clean = self.validate(patch)
        with self.lock:
            values = {**self.values, **clean}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix('.tmp')
            temporary.write_text(json.dumps(values))
            temporary.chmod(0o600)
            temporary.replace(self.path)
            self.values = values
            return self.read()
