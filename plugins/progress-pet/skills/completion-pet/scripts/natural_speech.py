"""Optional local bilingual neural speech with a disclosed system fallback."""
import base64
from local_voice_models import LocalVoiceModel


class NaturalSpeech:
    def __init__(self, root, settings, fallback):
        self.model = LocalVoiceModel(root, 'tts')
        self.expressive = LocalVoiceModel(root, 'expressive')
        self.settings = settings
        self.fallback = fallback
        self.engine = 'expressive-local' if self.expressive.configured else 'local-neural' if self.model.configured else 'system'
        self.issue = None
        self.voice = None

    def snapshot(self):
        return {'engine': self.engine, 'tone': self.settings.read().get('voiceTone','warm'),
                'expression': self.settings.read().get('voiceExpression','expressive'),
                'speed': self.settings.read().get('voiceSpeed',1.0),
                'voice': self.voice, 'issue': self.issue, 'local': True}

    def speak(self, text, permitted=lambda: None):
        permitted()
        expressive_issue = None
        if self.expressive.configured:
            try:
                preferences = self.settings.read()
                value = self.expressive.call({'text':text, 'tone':preferences['voiceTone'],
                    'expression':preferences['voiceExpression']}, permitted)
                audio = base64.b64decode(value['wav'], validate=True)
                if not audio.startswith(b'RIFF') or len(audio)>4_000_000: raise ValueError()
                permitted()
                self.engine, self.issue, self.voice = 'expressive-local', None, value.get('voice')
                return audio
            except Exception:
                permitted()
                expressive_issue = 'Expressive voice unavailable; using the simpler local voice.'
        if self.model.configured:
            try:
                value = self.model.call({'text': text, 'tone': self.settings.read()['voiceTone']}, permitted)
                audio = base64.b64decode(value['wav'], validate=True)
                if not audio.startswith(b'RIFF') or len(audio)>4_000_000: raise ValueError()
                permitted()
                self.engine, self.issue, self.voice = 'local-neural', expressive_issue, value.get('voice')
                return audio
            except Exception:
                permitted()  # Cancellation must never turn into fallback speech.
                self.issue = 'Natural voice unavailable; using the system voice.'
        self.engine = 'system'
        self.voice = None
        if expressive_issue and not self.model.configured:
            self.issue = 'Expressive voice unavailable; using the system voice.'
        audio = self.fallback(text)
        permitted()
        return audio

    def warm(self):
        (self.expressive if self.expressive.configured else self.model).warm()

    def close(self):
        self.model.close()
        self.expressive.close()
