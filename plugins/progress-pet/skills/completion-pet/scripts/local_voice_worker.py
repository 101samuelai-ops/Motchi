"""Local sherpa-onnx models, isolated from the UI/audio capture interpreter."""
import base64
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import wave


def checked_file(entry):
    path = Path(entry['path'])
    if not path.is_absolute() or not path.is_file(): raise ValueError('Voice model is missing.')
    if hashlib.sha256(path.read_bytes()).hexdigest() != entry['sha256']:
        raise ValueError('Voice model checksum changed. Run the local setup again.')
    return str(path)


def load(kind, settings):
    import sherpa_onnx as sherpa
    if kind == 'speaker':
        config = sherpa.SpeakerEmbeddingExtractorConfig(
            model=checked_file(settings['speaker']), num_threads=1, provider='cpu')
        if not config.validate(): raise ValueError('Speaker model configuration is invalid.')
        return sherpa.SpeakerEmbeddingExtractor(config)
    files = {key: checked_file(value) for key, value in settings['tts'].items()}
    config = sherpa.OfflineTtsConfig(model=sherpa.OfflineTtsModelConfig(
        kokoro=sherpa.OfflineTtsKokoroModelConfig(model=files['model'], voices=files['voices'],
            tokens=files['tokens'], lexicon=str(Path(__file__).with_name('voice-pronunciation.txt'))+','+files['english']+','+files['chinese']),
        num_threads=int(settings.get('ttsThreads',2)), provider='cpu'), max_num_sentences=1)
    if not config.validate(): raise ValueError('Speech model configuration is invalid.')
    return sherpa.OfflineTts(config)


def voiced_audio(pcm):
    import numpy as np
    import webrtcvad
    vad = webrtcvad.Vad(2)
    frames = [pcm[i:i+640] for i in range(0, len(pcm)-639, 640)]
    flags = [vad.is_speech(frame, 16000) for frame in frames]
    # Preserve short boundaries around actual voice. Do not enroll silence.
    audio = b''.join(frame for i, frame in enumerate(frames)
                     if any(flags[max(0,i-2):i+3]))
    return np.frombuffer(audio, dtype='<i2').astype(np.float32)/32768, sum(flags)*.02


def speaker_result(model, body):
    import numpy as np
    def embedding(samples):
        stream = model.create_stream()
        stream.accept_waveform(sample_rate=16000, waveform=np.ascontiguousarray(samples))
        stream.input_finished()
        if not model.is_ready(stream): return None
        return list(map(float, model.compute(stream)))
    pcm = base64.b64decode(body.get('pcm', ''), validate=True)
    if len(pcm)>1920000 or len(pcm)%2: raise ValueError('Speaker audio exceeds the capture limit.')
    samples, seconds = voiced_audio(pcm)
    vectors, window_seconds = [], []
    if seconds >= .7:
        vectors.append(embedding(samples))
        window_seconds.append(seconds)
        # A complete utterance provides the strongest reference. Overlapping
        # three-second windows also catch a speaker change within a long turn;
        # very short phonetic fragments are not reliable independent matches.
        if len(samples)>48000:
            for start in range(0, len(samples)-23999, 24000):
                end = min(len(samples), start+48000)
                part = samples[max(0,end-48000):end]
                vectors.append(embedding(part))
                _, voiced = voiced_audio((part * 32768).clip(-32768,32767).astype('<i2').tobytes())
                window_seconds.append(voiced)
    seed, seed_seconds = voiced_audio(base64.b64decode(body.get('seed',''), validate=True))
    # A two-syllable wake name is not a stable voice reference. Do not make
    # a full sentence pass comparison against a sub-second phonetic fragment.
    return {'vectors': vectors, 'windowSeconds': window_seconds, 'voicedSeconds': seconds, 'seedSeconds': seed_seconds,
            'seed': embedding(seed) if seed_seconds >= 1.2 else None}


def spoken_numbers(text, language):
    """Preserve counts/percentages; the lexicon alone drops Arabic digits."""
    en = ('zero one two three four five six seven eight nine ten eleven twelve '
          'thirteen fourteen fifteen sixteen seventeen eighteen nineteen').split()
    tens = 'zero ten twenty thirty forty fifty sixty seventy eighty ninety'.split()
    zh = '零一二三四五六七八九'
    def english(n):
        if n < 20: return en[n]
        if n < 100: return tens[n//10]+(' '+en[n%10] if n%10 else '')
        for unit, name in ((1_000_000_000,'billion'),(1_000_000,'million'),(1000,'thousand'),(100,'hundred')):
            if n >= unit: return english(n//unit)+' '+name+(' '+english(n%unit) if n%unit else '')
    def chinese(n):
        if n < 10: return zh[n]
        if n >= 10000:
            unit = 100000000 if n >= 100000000 else 10000
            remainder=n%unit
            return chinese(n//unit)+('亿' if unit==100000000 else '万')+(('零' if remainder<unit//10 else '')+chinese(remainder) if remainder else '')
        result='';zero=False
        for unit, name in ((1000,'千'),(100,'百'),(10,'十'),(1,'')):
            digit=n//unit%10
            if digit:
                if zero: result+='零'
                result+=('' if digit==1 and unit==10 and not result else zh[digit])+name
                zero=False
            elif result:zero=True
        return result
    def replace(match):
        raw=match[0].replace(',','');percent=raw.endswith('%');raw=raw.rstrip('%')
        integer, dot, decimal=raw.partition('.')
        if len(integer)>10 or (len(integer)>1 and integer.startswith('0')):
            word=(' '.join(en[int(c)] for c in integer) if language=='en' else ''.join(zh[int(c)] for c in integer))
        else:word=english(int(integer)) if language=='en' else chinese(int(integer))
        if dot:word+=(' point '+' '.join(en[int(c)] for c in decimal) if language=='en' else '点'+''.join(zh[int(c)] for c in decimal))
        if percent:word=word+' percent' if language=='en' else '百分之'+word
        return word
    return re.sub(r'\d+(?:,\d{3})*(?:\.\d+)?%?',replace,text)


def speech_result(model, settings, body):
    import numpy as np
    text = str(body.get('text', '')).strip()
    if not text or len(text)>10000: raise ValueError('Reply is empty or too long to speak.')
    tone = body.get('tone', 'warm')
    if tone not in ('warm', 'calm', 'bright'): raise ValueError('Choose a supported voice tone.')
    language = 'zh' if re.search(r'[\u3400-\u9fff]', text) else 'en'
    choice = settings['tones'][tone][language]
    text = spoken_numbers(text, language)
    # Curly apostrophes and an unknown product name otherwise disappear in
    # the lexicon frontend. Expand contractions and spell unknown identifiers
    # instead of silently dropping part of the answer.
    text = text.replace('’', "'").replace('‘', "'")
    contractions = {"i'm":"I am", "let's":"let us", "it's":"it is", "you're":"you are",
                    "we're":"we are", "they're":"they are", "that's":"that is",
                    "there's":"there is", "don't":"do not", "can't":"cannot",
                    "won't":"will not", "isn't":"is not", "i'll":"I will"}
    text = re.sub(r"[A-Za-z]+(?:'[A-Za-z]+)?", lambda m: contractions.get(m[0].lower(),m[0]), text)
    lexicon = settings['_englishWords']
    text = re.sub(r"[A-Za-z]+(?:'[A-Za-z]+)?", lambda m: m[0] if m[0].lower() in lexicon
                  else ' '.join(m[0]), text)
    audio = model.generate(text, sid=choice['id'], speed=choice['speed'])
    samples = np.asarray(audio.samples)
    if not samples.size or samples.size*2>4_000_000: raise ValueError('Spoken reply exceeds the playback limit.')
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as out:
        out.setnchannels(1); out.setsampwidth(2); out.setframerate(audio.sample_rate)
        out.writeframes((np.clip(samples,-1,1)*32767).astype('<i2').tobytes())
    return {'wav': base64.b64encode(buffer.getvalue()).decode(), 'language': language,
            'voice': choice['name'], 'tone': tone, 'duration': samples.size/audio.sample_rate}


def main():
    kind, path = sys.argv[1:]
    settings = json.loads(Path(path).read_text())
    sys.path.insert(0, str(Path(path).parent/'speech-python'))
    model = load(kind, settings)
    if kind == 'tts':
        settings['_englishWords'] = {line.split(' ',1)[0] for line in Path(settings['tts']['english']['path']).read_text().splitlines()} | {'motchi','mochi'}
    print(json.dumps({'ready': True}), flush=True)
    for line in sys.stdin:
        try:
            if len(line)>2_700_000: raise ValueError('Voice request too large.')
            body = json.loads(line)
            result = ({'ready': True} if body.get('warm') else speaker_result(model, body)
                      if kind == 'speaker' else speech_result(model, settings, body))
        except Exception:
            # Model errors may contain text/audio/path arguments. Keep them out
            # of logs and responses; only a generic local failure is returned.
            result = {'error': 'Local voice model could not process this request.'}
        print(json.dumps(result, ensure_ascii=False), flush=True)
        body = result = line = None  # No idle worker retains the last voice request.


if __name__ == '__main__':
    main()
