"""Optional local bilingual neural speech with a disclosed system fallback."""
import base64
from local_voice_models import LocalVoiceModel


class NaturalSpeech:
    def __init__(self, root, settings, fallback):
        self.model = LocalVoiceModel(root, 'tts')
        self.settings = settings
        self.fallback = fallback
        self.engine = 'local-neural' if self.model.configured else 'system'
        self.issue = None

    def snapshot(self):
        return {'engine': self.engine, 'tone': self.settings.read().get('voiceTone','warm'),
                'issue': self.issue, 'local': True}

    def speak(self, text, permitted=lambda: None):
        permitted()
        if self.model.configured:
            try:
                value = self.model.call({'text': text, 'tone': self.settings.read()['voiceTone']}, permitted)
                audio = base64.b64decode(value['wav'], validate=True)
                if not audio.startswith(b'RIFF') or len(audio)>4_000_000: raise ValueError()
                permitted()
                self.engine, self.issue = 'local-neural', None
                return audio
            except Exception:
                permitted()  # Cancellation must never turn into fallback speech.
                self.issue = 'Natural voice unavailable; using the system voice.'
        self.engine = 'system'
        audio = self.fallback(text)
        permitted()
        return audio

    def close(self): self.model.close()
