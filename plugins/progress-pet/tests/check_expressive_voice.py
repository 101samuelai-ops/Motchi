"""No microphone/model inference: content, cutoff, fallback and cancellation.

Run with the local speech Python (NumPy). Real model results are documented
separately; these checks cannot establish perceived naturalness.
"""
import base64
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/completion-pet/scripts'))
from companion_settings import Settings
from expressive_voice_worker import synthesize, verified_model
from natural_speech import NaturalSpeech
from voice_expression import delivery, speech_text


class Model:
    sample_rate = 24000
    def __init__(self, tokens=12, samples=None):
        self.tokens = tokens
        self.samples = np.zeros(2400) if samples is None else samples
    def generate_custom_voice(self, **kwargs):
        self.body = kwargs
        yield SimpleNamespace(audio=self.samples, token_count=self.tokens)


class VoiceTests(unittest.TestCase):
    def test_read_wording_and_numbers_without_inventing_style_text(self):
        for text in ("We aren't finished: 2 of 3 tasks, 67%. Testing still needs work.",
                     '当前计划完成三项中的两项，67%。还没验证。'):
            model = Model()
            result = synthesize(model, {'text': text, 'tone': 'warm', 'expression': 'expressive'})
            self.assertEqual(model.body['text'], text)
            self.assertNotIn(text, model.body['instruct'])
            with wave.open(io.BytesIO(base64.b64decode(result['wav']))) as audio:
                self.assertEqual(audio.getnframes(), 2400)
                self.assertEqual(audio.getframerate(), 24000)
        self.assertEqual(speech_text("Motchi isn't finished."), "Mochi isn't finished.")

    def test_cutoff_and_invalid_audio_are_never_played_as_complete(self):
        for model in (Model(tokens=900), Model(samples=np.array([np.nan])),
                      Model(samples=np.zeros(0)), Model(samples=np.zeros((2, 3)))):
            with self.assertRaises(ValueError): synthesize(model, {'text': 'A result with an important caveat.'})
        with patch('expressive_voice_worker.time.monotonic', side_effect=(0, 121)):
            with self.assertRaises(ValueError): synthesize(Model(), {'text': 'A slow result.'})

    def test_style_changes_delivery_without_mutating_text(self):
        for text in ('Shall we test it?', '我们试试，好吗？'):
            styles = [delivery(text, 'warm', choice)['instruction'] for choice in ('subtle', 'natural', 'expressive')]
            self.assertEqual(len(set(styles)), 3)
            self.assertEqual(delivery(text, 'bright')['speaker'], 'vivian')
        with self.assertRaises(ValueError): delivery('hello', 'clone')

    def test_settings_persist_and_reject_unknown_styles(self):
        with tempfile.TemporaryDirectory() as root:
            settings = Settings(root)
            self.assertEqual(settings.read()['voiceExpression'], 'expressive')
            settings.update({'voiceExpression': 'natural'})
            self.assertEqual(Settings(root).read()['voiceExpression'], 'natural')
            with self.assertRaises(ValueError): settings.update({'voiceExpression': 'sing'})

    def test_preferred_voice_fallback_and_cancellation(self):
        class Fake:
            configured = True
            def __init__(self, audio): self.audio = audio; self.calls = []; self.warmed = False
            def call(self, body, permitted=lambda:None):
                self.calls.append(body); permitted()
                if body.get('warm'):self.warmed=True;return {'ready':True,'notices':[{'text':'让我看看。','wav':base64.b64encode(b'RIFFnotice').decode()}]}
                if self.audio is None: raise ValueError('unavailable')
                return {'wav': base64.b64encode(self.audio).decode(), 'voice': 'serena'}
            def warm(self): self.warmed = True
        with tempfile.TemporaryDirectory() as root:
            fallback = []
            speech = NaturalSpeech(root, Settings(root), lambda text: fallback.append(text) or b'RIFFsystem')
            speech.settings.update({'voiceEngine':'expressive'})
            speech.expressive, speech.model = Fake(b'RIFFexpressive'), Fake(b'RIFFbasic')
            speech.warm()
            self.assertTrue(speech.expressive.warmed)
            self.assertFalse(speech.model.warmed)
            calls=len(speech.expressive.calls)
            self.assertEqual(speech.notice('让我看看。'),b'RIFFnotice')
            self.assertIsNone(speech.notice('An uncached private answer.'))
            self.assertEqual(len(speech.expressive.calls),calls)
            speech.settings.update({'voiceTone':'calm'})
            self.assertIsNone(speech.notice('让我看看。'))
            speech.settings.update({'voiceTone':'warm'})
            with self.assertRaises(ValueError):speech.notice('让我看看。',lambda:(_ for _ in ()).throw(ValueError('obsolete')))
            self.assertEqual(speech.speak('你好'), b'RIFFexpressive')
            self.assertEqual(speech.expressive.calls[-1]['expression'], 'expressive')
            self.assertEqual(speech.snapshot()['engine'], 'expressive-local')
            speech.expressive.audio = None
            self.assertEqual(speech.speak('Hi'), b'RIFFbasic')
            self.assertIn('simpler', speech.snapshot()['issue'])
            speech.model.configured = False
            self.assertEqual(speech.speak('Hi'), b'RIFFsystem')
            self.assertIn('system', speech.snapshot()['issue'])
            speech.expressive.audio = b'RIFFold'
            calls = 0
            def cancelled_after_result():
                nonlocal calls
                calls += 1
                if calls >= 3: raise ValueError('new question superseded this reply')
            fallback.clear(); speech.model.calls.clear()
            with self.assertRaises(ValueError): speech.speak('Obsolete', cancelled_after_result)
            self.assertFalse(speech.model.calls or fallback)

    def test_assets_must_match_manifest_and_instruction_capable_model(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            files = []
            names = ('config.json', 'model.safetensors', 'tokenizer_config.json', 'vocab.json',
                     'merges.txt', 'speech_tokenizer/model.safetensors', 'speech_tokenizer/config.json')
            for name in names:
                path = root/name; path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'{}')
                files.append({'path': name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
            settings = {'model': str(root), 'files': files}
            with self.assertRaises(ValueError): verified_model(settings)
            config = root/'config.json'
            config.write_text(json.dumps({'tts_model_type': 'custom_voice', 'tts_model_size': '1b7'}))
            files[0]['sha256'] = hashlib.sha256(config.read_bytes()).hexdigest()
            self.assertEqual(verified_model(settings), root)
            (root/'model.safetensors').write_bytes(b'changed')
            with self.assertRaises(ValueError): verified_model(settings)
            files[0]['path'] = '../config.json'
            with self.assertRaises(ValueError): verified_model(settings)


if __name__ == '__main__': unittest.main()
