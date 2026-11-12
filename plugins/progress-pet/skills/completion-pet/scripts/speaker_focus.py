"""Ephemeral conversation-speaker matching. Not identity or authentication."""
import base64
import hashlib
import math
import threading
from local_voice_models import LocalVoiceModel


class SpeakerNotMatched(ValueError):
    pass


class SpeakerPending(SpeakerNotMatched):
    """Keep the current audio buffer; more addressed speech is needed."""


def cosine(a, b):
    norm = math.sqrt(sum(x*x for x in a)*sum(x*x for x in b))
    return sum(x*y for x,y in zip(a,b))/norm if norm and len(a)==len(b) else -1


class SpeakerFocus:
    def __init__(self, root, model=None):
        self.model = model or LocalVoiceModel(root, 'speaker')
        self.lock = threading.RLock()
        self.reset()

    def reset(self):
        with self.lock:
            self.generation = object()
            self.reference = None
            self.seed = b''
            self.manual = False
            self.checked = None
            self.state = 'waiting'
            self.score = None
            self.reference_source = None
            self.voiced_seconds = 0
            self.awaiting_phrase = False
            self.rejections = 0

    def begin(self, seed=b'', manual=False):
        self.reset()
        with self.lock:
            self.seed = bytes(seed[-51200:])
            self.manual = manual
            self.state = 'learning'

    def snapshot(self, enabled=True):
        state = self.state if self.model.configured else 'unavailable'
        if not enabled: state = 'off'
        messages = {
            'waiting': 'Say Motchi to choose the speaker for this conversation.',
            'learning': 'Learning the caller’s voice from the first question. Speak on your own.',
            'matched': 'Following the caller’s voice for this conversation.',
            'rejected': 'That voice sample was not a clear match. Say Motchi or tap Talk to try again.',
            'uncertain': 'I need a clearer phrase. Keep speaking, or tap Talk to learn your voice again.',
            'error': 'Voice comparison is unavailable. Try Talk again or type your question.',
            'unavailable': 'Speaker filtering unavailable; voice matching is not active.',
            'off': 'Speaker filtering is off.',
        }
        message = ('Keep speaking so I can compare a complete phrase.'
                   if state == 'uncertain' and self.awaiting_phrase else messages[state])
        return {'state': state, 'message': message, 'local': True,
                'persistentReference': False, 'similarity': self.score,
                'referenceSource': self.reference_source,
                'voicedSeconds': self.voiced_seconds, 'rejections': self.rejections}

    def check(self, pcm, permitted=lambda: None, tolerance='balanced', enroll=True):
        # Preserve existing installations lacking the optional model, while
        # publishing unavailable (never claiming to filter their microphone).
        if not self.model.configured: return
        digest = (hashlib.sha256(pcm).digest(), tolerance, enroll)
        # Conversational tolerance allows changes of language, pitch and distance.
        # Keep the original stricter mode available; neither mode authenticates identity.
        match_at, reject_below = (.30, .18) if tolerance == 'relaxed' else (.50, .35)
        with self.lock:
            token, seed, reference, manual = self.generation, self.seed, self.reference, self.manual
            cached = self.checked == digest
        if cached:
            permitted()
            with self.lock:
                if self.generation is not token: raise SpeakerNotMatched('Speaker conversation ended.')
            return
        def current():
            permitted()
            with self.lock:
                if self.generation is not token: raise ValueError('Speaker conversation ended.')
        try:
            response = self.model.call({'pcm': base64.b64encode(pcm[:1920000]).decode(),
                                        'seed': ''}, current)
            vectors = response.get('vectors', [])
            seconds = response.get('voicedSeconds', 0)
            if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds < 0:
                raise SpeakerNotMatched('Speaker comparison did not return a usable duration.')
            def valid(vector):
                return (isinstance(vector, list) and len(vector) == 192 and
                        all(type(v) in (float, int) and math.isfinite(v) for v in vector) and
                        sum(v*v for v in vector) > 0)
            if not vectors:
                raise SpeakerPending('Too little clear speech to compare speakers.')
            if any(not valid(v) for v in vectors):
                raise SpeakerNotMatched('Speaker comparison did not return a usable result.')
            if reference is None:
                if seconds >= 1.2:
                    # A short name alone cannot supply a stable voiceprint.
                    # Learn from the first clearly addressed sentence after
                    # that wake (or Talk), never from later room conversation.
                    reference = vectors[0]
                else: raise SpeakerPending('Please finish your first question so I can learn your voice.')
            # Check every bounded speech window, including a different speaker
            # at the end. Never average a second voice into the reference.
            score = cosine(reference, vectors[0])
            durations = response.get('windowSeconds')
            if (not isinstance(durations, list) or len(durations) != len(vectors) or
                    any(type(n) not in (int,float) or not math.isfinite(n) or n < 0 for n in durations)):
                durations = [seconds] * len(vectors)  # Older workers remain conservative.
            scores = [cosine(reference, vector) for vector, duration in zip(vectors[1:], durations[1:]) if duration >= 1.2]
            changed = any(value < reject_below for value in scores)
            # A changed pitch or bilingual phrase can weaken the whole-utterance
            # embedding. Accept a clear complete window only when every other
            # usable window is compatible; do not adapt the stored reference.
            if tolerance == 'relaxed' and reject_below <= score < match_at and scores and max(scores) >= match_at and not changed:
                score = max(scores)
            current()
            with self.lock:
                if self.generation is not token: raise SpeakerNotMatched('Speaker conversation ended.')
                self.score = score
                self.voiced_seconds = round(seconds, 2)
                self.awaiting_phrase = False
                self.state = 'rejected' if changed or score < reject_below else 'matched' if score >= match_at else 'uncertain'
                # Short phonetic fragments are poor comparison material. Keep
                # their audio until the sentence grows; do not discard the
                # caller's first words on an ambiguous early preview.
                if score < match_at and not changed and seconds < 1.2:
                    raise SpeakerPending('Keep speaking so I can compare a complete phrase.')
                if score < match_at or changed: raise SpeakerNotMatched('The caller’s voice was not clear enough.')
                if self.reference is None and not enroll:
                    # Live captions are not a completed first question. Early
                    # phonemes must not become the reference for its later words.
                    self.state = 'learning'
                    return
                if self.reference is None:
                    self.reference_source = 'question'
                self.reference = reference
                self.rejections = 0
                self.seed = b''
                self.checked = digest
        except SpeakerPending:
            with self.lock:
                if self.generation is token:
                    self.state = 'learning' if self.reference is None else 'uncertain'
                    self.awaiting_phrase = True
            raise
        except SpeakerNotMatched:
            with self.lock:
                if self.generation is token:
                    self.awaiting_phrase = False
                    self.rejections += 1
                    if self.state not in ('rejected', 'uncertain'): self.state = 'uncertain'
            raise
        except Exception:
            with self.lock:
                if self.generation is token:
                    self.state = 'error'
                    self.awaiting_phrase = False
            raise SpeakerNotMatched('Speaker comparison unavailable. Try again or use typing.') from None

    def close(self):
        self.reset()
        self.model.close()
