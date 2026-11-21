"""Private local MLX worker. Input/output is a bounded JSON-lines pipe."""
import contextlib
import inspect
import json
from pathlib import Path
import sys
import time


def main():
    # Diagnostics cannot mix with the private result protocol.
    with contextlib.redirect_stdout(sys.stderr):
        from mlx_audio.stt import load
        model=load(sys.argv[1])
    protocol = sys.stdout
    can_stream = 'stream' in inspect.signature(model.generate).parameters
    for line in sys.stdin:
        if len(line)>8192:break
        try:
            request=json.loads(line)
            if request.get('warm') is True:
                import numpy as np
                silence = np.zeros(16000,dtype=np.float32)
                with contextlib.redirect_stdout(sys.stderr):
                    model.generate(silence,language='Chinese',max_tokens=1)
                    if can_stream:
                        for _ in model.generate(silence,language='English',max_tokens=1,stream=True):
                            pass
                print(json.dumps({'ready':True}),flush=True)
                continue
            audio=Path(request['audio'])
            language={'en':'English','zh':'Chinese','auto':None}.get(request.get('language','auto'))
            with contextlib.redirect_stdout(sys.stderr):
                if request.get('preview') is True and can_stream:
                    text = ''
                    next_update = 0.
                    for delta in model.generate(str(audio), language=language, max_tokens=512, stream=True):
                        text += delta.text
                        if len(text) > 12000: raise ValueError('Invalid transcript')
                        now = time.monotonic()
                        if text.strip() and now >= next_update:
                            print(json.dumps({'partial':text.strip()[:3000]},ensure_ascii=False),
                                  file=protocol,flush=True)
                            next_update = now + .12
                else:
                    text=model.generate(str(audio),language=language,max_tokens=512).text
            text=text.strip()
            if len(text)>12000:raise ValueError('Invalid transcript')
            print(json.dumps({'text':text[:3000]},ensure_ascii=False),flush=True)
        except Exception:
            print(json.dumps({'error':'Local Qwen recognition failed. Try a shorter question near your Mac.'}),flush=True)

if __name__=='__main__':main()
