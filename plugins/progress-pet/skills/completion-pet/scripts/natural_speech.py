"""Optional local bilingual neural speech with a disclosed system fallback."""
import base64
import threading
from local_voice_models import LocalVoiceModel


class NaturalSpeech:
    def __init__(self, root, settings, fallback):
        self.model = LocalVoiceModel(root, 'tts')
        self.expressive = LocalVoiceModel(root, 'expressive')
        self.settings = settings
        self.fallback = fallback
        self.engine = 'system' if self.settings.read().get('voiceEngine','system') == 'system' else 'expressive-local' if self.expressive.configured else 'local-neural' if self.model.configured else 'system'
        self.issue = None
        self.voice = None
        self.notices = {}
        self.warm_lock = threading.Lock()
        self.generation_ms = None

    def snapshot(self):
        return {'engine': self.engine, 'tone': self.settings.read().get('voiceTone','warm'),
                'expression': self.settings.read().get('voiceExpression','expressive'),
                'speed': self.settings.read().get('voiceSpeed',1.0),
                'voice': self.voice, 'issue': self.issue, 'local': True,
                'generationMs': self.generation_ms, 'firstAudioMs':getattr(self,'first_audio_ms',None)}

    def notice(self, text, permitted=lambda: None):
        """Never queue reassurance synthesis ahead of the actual answer."""
        permitted()
        settings=self.settings.read()
        audio=self.notices.get((settings['voiceTone'],settings['voiceExpression'],text))
        permitted()
        return audio

    def speak(self, text, permitted=lambda: None):
        permitted()
        expressive_issue = None
        selected=self.settings.read().get('voiceEngine','system')
        if selected == 'system':
            self.engine,self.issue,self.voice='system',None,None
            audio=self.fallback(text)
            permitted()
            return audio
        if selected == 'expressive' and self.expressive.configured:
            try:
                preferences = self.settings.read()
                value = self.expressive.call({'text':text, 'tone':preferences['voiceTone'],
                    'expression':preferences['voiceExpression']}, permitted)
                audio = base64.b64decode(value['wav'], validate=True)
                if not audio.startswith(b'RIFF') or len(audio)>4_000_000: raise ValueError()
                permitted()
                self.engine, self.issue, self.voice = 'expressive-local', None, value.get('voice')
                self.generation_ms = value.get('generationMs')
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

    def stream(self, text, on_chunk, permitted=lambda: None):
        """One continuous local utterance. Never change voice after audio starts."""
        if self.settings.read().get('voiceEngine','system') != 'expressive' or not self.expressive.configured:return False
        preferences=self.settings.read();sequence=0
        def chunk(value):
            nonlocal sequence
            permitted()
            pcm=base64.b64decode(value.get('pcm',''),validate=True)
            if value.get('sequence')!=sequence or value.get('sampleRate')!=24000 or not pcm or len(pcm)%2 or len(pcm)>480000:
                raise ValueError('Speech stream was incomplete.')
            on_chunk({'pcm':value['pcm'],'sampleRate':24000,'sequence':sequence})
            sequence+=1
        try:
            value=self.expressive.call({'text':text,'tone':preferences['voiceTone'],
                'expression':preferences['voiceExpression'],'stream':True},permitted,on_chunk=chunk)
            permitted()
            if value.get('done') is not True or value.get('sequence')!=sequence or sequence==0:
                raise ValueError('Speech stream did not finish.')
            self.engine,self.issue,self.voice='expressive-local',None,value.get('voice')
            self.generation_ms=value.get('generationMs')
            self.first_audio_ms=value.get('firstAudioMs')
            on_chunk({'final':True,'sequence':sequence})
            return True
        except Exception:
            permitted()
            self.issue='Speech stopped before finishing. The full answer is on screen.'
            if sequence:
                on_chunk({'final':True,'failed':True,'sequence':sequence})
                return True
            raise

    def warm(self):
        selected=self.settings.read().get('voiceEngine','system')
        if selected == 'system':return
        if not self.warm_lock.acquire(blocking=False): return
        try:
            if selected == 'expressive' and self.expressive.configured:
                settings=self.settings.read();tone=settings['voiceTone'];expression=settings['voiceExpression']
                value=self.expressive.call({'warm':True,'tone':tone,'expression':expression})
                for row in value.get('notices',[]):
                    if row.get('text') not in ('Let me check.','让我看看。'):continue
                    audio=base64.b64decode(row['wav'],validate=True)
                    if audio.startswith(b'RIFF') and len(audio)<=4_000_000:
                        self.notices[(tone,expression,row['text'])]=audio
            else:self.model.warm()
        finally:self.warm_lock.release()

    def close(self):
        self.model.close()
        self.expressive.close()
