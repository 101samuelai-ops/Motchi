"""Offline Qwen CustomVoice with instructed prosody, isolated from capture."""
import base64
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import time
import wave
from voice_expression import delivery, speech_text


def verified_model(settings):
    root = Path(settings['model'])
    if not root.is_absolute() or not root.is_dir(): raise ValueError('Expressive model is missing.')
    files=settings.get('files', [])
    required={'config.json','model.safetensors','tokenizer_config.json','vocab.json','merges.txt',
              'speech_tokenizer/model.safetensors','speech_tokenizer/config.json'}
    if not required.issubset({f['path'] for f in files}): raise ValueError('Expressive model manifest is incomplete.')
    for entry in files:
        path=(root/entry['path']).resolve()
        if not path.is_relative_to(root.resolve()) or path.suffix not in ('.json','.txt','.md','.safetensors'):
            raise ValueError('Unsupported model resource.')
        digest=hashlib.sha256()
        with path.open('rb') as source:
            for block in iter(lambda:source.read(1024*1024),b''):digest.update(block)
        if digest.hexdigest()!=entry['sha256']:raise ValueError('Expressive model checksum changed.')
    config=json.loads((root/'config.json').read_text())
    if config.get('tts_model_type')!='custom_voice' or config.get('tts_model_size') not in ('1b7','0b6'):
        raise ValueError('Use a supported Qwen CustomVoice model.')
    return root


def synthesize(model, body, on_chunk=None):
    import numpy as np
    text=speech_text(body.get('text',''))
    style=delivery(text,body.get('tone','warm'),body.get('expression','expressive'))
    start=time.monotonic();chunks=[];tokens=0;samples_count=0;sequence=0;first_ms=None
    # Streaming decode is faster on this model; retain a complete bounded WAV
    # until success so a cutoff never reads only half a claim/caveat aloud.
    config=getattr(model,'config',None)
    size=getattr(config,'tts_model_size','1b7')
    for result in model.generate_custom_voice(text=text,speaker=style['speaker'],language=style['language'],
            instruct=style['instruction'] if size=='1b7' else '',temperature=.7,max_tokens=900,
            stream=True,streaming_interval=2.56,verbose=False):
        samples=np.asarray(result.audio)
        if samples.ndim!=1 or not np.isfinite(samples).all():
            raise ValueError('Expressive speech returned invalid audio.')
        samples_count+=len(samples)
        if on_chunk:
            if len(samples):
                if first_ms is None:first_ms=round((time.monotonic()-start)*1000)
                on_chunk({'chunk':True,'sequence':sequence,'sampleRate':model.sample_rate,
                          'pcm':base64.b64encode((np.clip(samples,-1,1)*32767).astype('<i2').tobytes()).decode()})
                sequence+=1
        else:chunks.append(samples)
        tokens+=result.token_count
        if time.monotonic()-start>120 or samples_count*2>3_999_956:
            raise ValueError('Expressive speech exceeded its reply budget.')
    if tokens>=900 or not samples_count:raise ValueError('Expressive speech did not finish.')
    if on_chunk:
        return {'done':True,'sequence':sequence,'voice':style['speaker'],'firstAudioMs':first_ms,
                'duration':samples_count/model.sample_rate,'generationMs':round((time.monotonic()-start)*1000)}
    samples=np.concatenate(chunks)
    output=io.BytesIO()
    with wave.open(output,'wb') as out:
        out.setnchannels(1);out.setsampwidth(2);out.setframerate(model.sample_rate)
        out.writeframes((np.clip(samples,-1,1)*32767).astype('<i2').tobytes())
    return {'wav':base64.b64encode(output.getvalue()).decode(), 'voice':style['speaker'],
            'tone':style['tone'],'expression':style['expression'],'language':style['language'],
            'duration':len(samples)/model.sample_rate,'generationMs':round((time.monotonic()-start)*1000)}


def main():
    _,path=sys.argv[1:]
    settings=json.loads(Path(path).read_text())
    root=verified_model(settings)
    # Library progress must not corrupt the protocol or expose reply text.
    with contextlib.redirect_stdout(sys.stderr):
        import mlx.core as mx
        from mlx_audio.tts.utils import load_model
        mx.set_memory_limit(3_200_000_000);mx.set_cache_limit(128_000_000)
        model=load_model(root)
    print(json.dumps({'ready':True}),flush=True)
    warmed={}
    output=sys.stdout
    def emit_chunk(chunk):print(json.dumps(chunk),file=output,flush=True)
    for line in sys.stdin:
        try:
            if len(line)>20000:raise ValueError('Speech request is too large.')
            body=json.loads(line)
            with contextlib.redirect_stdout(sys.stderr):
                if body.get('warm'):
                    key=(body.get('tone','warm'),body.get('expression','expressive'))
                    if key not in warmed:
                        # These public phrases both warm the language paths
                        # and provide reusable audio; no private answers cache.
                        warmed[key]=[dict(text=text,**synthesize(model,{
                            'text':text,'tone':key[0],'expression':key[1]})) for text in (
                            'Let me check.',
                            '让我看看。')]
                    result={'ready':True,'notices':warmed[key]}
                else:result=synthesize(model,body,emit_chunk if body.get("stream") else None)
        except Exception:
            result={'error':'Expressive speech could not complete this reply.'}
        print(json.dumps(result,ensure_ascii=False),flush=True)
        body=result=line=None


if __name__=='__main__': main()
