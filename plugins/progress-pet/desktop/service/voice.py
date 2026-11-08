"""Opt-in local audio pipeline. The renderer supplies 16 kHz mono PCM.

Only addressed turns reach ASR; only text reaches the answer provider. Audio
buffers are bounded in RAM and temporary recognition files are removed.
"""
import base64
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import importlib
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import wave

LEGACY = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "legacy"
if str(LEGACY) not in sys.path:
    sys.path.insert(0, str(LEGACY))


def wav(pcm):
    import io
    output = io.BytesIO()
    with wave.open(output, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(pcm)
    return output.getvalue()


class Whisper:
    def __init__(self, root):
        config = json.loads((Path(root) / "whisper.json").read_text(encoding='utf8'))
        self.exe = Path(config["executable"])
        self.model = Path(config["model"])
        if not self.exe.is_absolute() or not self.exe.is_file() or not self.model.is_absolute() or not self.model.is_file():
            raise ValueError("Choose an installed whisper.cpp executable and multilingual model.")

    def recognize(self, audio, language="auto", permitted=lambda: None):
        permitted()
        with tempfile.TemporaryDirectory(prefix="motchi-speech-") as folder:
            source = Path(folder) / "question.wav"
            source.write_bytes(audio)
            source.chmod(0o600)
            output = Path(folder) / "transcript"
            command = [str(self.exe), "-m", str(self.model), "-f", str(source), "-l", language,
                       "-nt", "-otxt", "-of", str(output)]
            child = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            deadline = time.monotonic() + 45
            try:
                while child.poll() is None:
                    permitted()
                    if time.monotonic() > deadline:
                        raise ValueError("Local transcription timed out. Try a shorter question.")
                    time.sleep(.05)
                if child.returncode:
                    raise ValueError("Local transcription failed. Check the model and microphone.")
                permitted()
                return (output.with_suffix(".txt")).read_text(encoding='utf8').strip()[:3000]
            finally:
                if child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        child.kill()

    def close(self):
        pass


class Voice:
    def __init__(self, root, emit, clock=time.monotonic):
        self.root = Path(root)
        self.emit = emit
        self.clock = clock
        self.lock = threading.RLock()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="motchi-local-asr")
        self.enabled = False
        self.open = False
        self.playback = False
        self.sequence = -1
        self.generation = 0
        self.turn = 0
        self.pcm = bytearray()
        self.preroll = deque(maxlen=8)
        self.last_speech = 0
        self.last_speech_bytes = 0
        self.last_caption_bytes = 0
        self.last_asr = 0
        self.started = 0
        self.caption = ""
        self.manual_finish = False
        self.future = None
        self.detector = None
        self.recognizer = None
        self.rules = None
        self.language = "auto"
        self.pause_style = "natural"
        self.keep_open = True
        self.suppress_until = 0
        self.stop = threading.Event()
        self.worker = threading.Thread(target=self.tick, daemon=True, name="motchi-voice-turns")
        self.worker.start()

    def event(self, kind, **data):
        self.emit({"event": "voice", "kind": kind, "generation": self.generation, **data})

    def call(self, name, args):
        if name == "voice_setup":
            return self.setup(args)
        with self.lock:
            if name == "voice_preferences":
                self.preferences(args)
            elif name == "voice_end":
                self.end()
            if name == "voice_pause":
                self.end()
                self.enabled = False
                self.event("paused")
                return {"enabled": False}
            if name == "voice_activate":
                if not self.enabled:
                    raise ValueError("Enable the microphone first.")
                self.activate()
            elif name == "voice_finish":
                self.manual_finish = True
            elif name == "voice_playback":
                self.playback = args.get("playing") is True
                self.pcm.clear()
                self.preroll.clear()
                self.caption = ""
                self.last_speech_bytes = 0
                self.last_caption_bytes = 0
                if not self.playback:
                    if not self.keep_open:
                        self.end()
                    self.event("paused" if not self.enabled else "listening" if self.open else "idle")
            elif name == "audio":
                self.feed(args)
            return {"enabled": self.enabled, "open": self.open}

    def setup(self, args):
        # Invoked only through trusted companion IPC, not an MCP tool.
        with self.lock:
            self.enabled = False
            self.end()
            source = args.get("model_root")
            if source:
                source = Path(source).resolve(strict=True)
                for name in ("wake.json", "qwen.json", "whisper.json", "smart-turn.json"):
                    p = source / name
                    if p.is_file():
                        json.loads(p.read_text(encoding='utf8'))
                        if p.resolve() != (self.root / name).resolve():
                            shutil.copyfile(p, self.root / name)
                            (self.root / name).chmod(0o600)
            self.rules = importlib.import_module("voice_companion")
            self.preferences(args)
            if self.recognizer:
                self.recognizer.close()
            if sys.platform == "darwin" and (self.root / "qwen.json").is_file():
                self.recognizer = importlib.import_module("qwen_speech").Recognizer(self.root)
            elif (self.root / "whisper.json").is_file():
                self.recognizer = Whisper(self.root)
            else:
                raise ValueError("Install local speech models in Settings. Microphone remains paused.")
            if self.detector:
                self.detector.close()
            self.detector = None
            if (self.root / "wake.json").is_file():
                self.detector = importlib.import_module("wake_detector").WakeDetector(self.root)
                self.detector.start()
                if not self.detector.started.wait(12) or not self.detector.ready:
                    self.detector.close()
                    raise ValueError("The local wake model could not start. Check its Python runtime and model configuration.")
            self.enabled = True
            self.sequence = -1
            self.generation += 1
            self.pcm.clear()
            self.preroll.clear()
            self.event("idle", wake_available=bool(self.detector),
                       message="Listening for Motchi / 莫奇" if self.detector else "Microphone ready. Use Talk; wake model is not configured.")
            if hasattr(self.recognizer, "warm"):
                self.pool.submit(self.recognizer.warm)
            return {"enabled": True, "wake_configured": bool(self.detector), "local_audio": True}

    def preferences(self, args):
        language = args.get("language", self.language)
        if language not in ("auto", "en", "zh"):
            raise ValueError("Choose auto, English or Chinese.")
        self.language = language
        self.pause_style = "patient" if args.get("pause_style", self.pause_style) == "patient" else "natural"
        self.keep_open = args.get("keep_conversation_open", self.keep_open) is True

    def end(self):
        self.open = False
        self.playback = False
        self.generation += 1
        self.turn += 1
        self.pcm.clear()
        self.preroll.clear()
        self.caption = ""
        self.manual_finish = False
        self.last_speech_bytes = self.last_caption_bytes = 0
        self.suppress_until = self.clock() + .8
        if self.detector:
            self.detector.clear()

    def activate(self):
        if self.open:
            return  # Saying the name again must not reset the current turn.
        self.open = True
        self.generation += 1
        self.turn += 1
        self.pcm.clear()
        self.caption = ""
        self.last_speech_bytes = self.last_caption_bytes = 0
        self.last_speech = self.clock()
        self.started = self.clock()
        self.event("activated", message="I'm listening. / 我在听。")

    def feed(self, args):
        if not self.enabled:
            return
        seq = args.get("sequence")
        if type(seq) is not int or seq <= self.sequence:
            return
        self.sequence = seq
        pcm = base64.b64decode(args.get("pcm", ""), validate=True)
        if len(pcm) < 2 or len(pcm) > 16000 or len(pcm) % 2:
            raise ValueError("Audio must be bounded 16 kHz mono PCM16.")
        samples = struct.unpack("<" + "h" * (len(pcm) // 2), pcm)
        level = math.sqrt(sum(v*v for v in samples) / len(samples)) / 32768
        self.event("level", level=min(1, level * 8))
        if self.playback:
            return  # Capture is alive, but playback cannot become a new turn.
        self.preroll.append(pcm)
        keyword = None
        if self.detector:
            for start in range(0, len(pcm), 640):
                frame = pcm[start:start+640]
                if len(frame) == 640:
                    keyword = self.detector.feed(frame) or keyword
        if keyword and not self.open and self.clock() >= self.suppress_until:
            self.activate()
        if not self.open:
            return
        if not self.pcm and level >= .006:
            self.started = self.clock()
            self.pcm.extend(b"".join(self.preroll))
        elif self.pcm:
            self.pcm.extend(pcm)
        speech = self.detector.speech() if self.detector else None
        speech = level >= .009 if speech is None else speech
        if speech and level >= .003:
            self.last_speech = self.clock()
            self.last_speech_bytes = len(self.pcm)
        if len(self.pcm) > 60 * 32000:
            self.turn += 1
            self.pcm.clear()
            self.caption = ""
            self.last_speech_bytes = self.last_caption_bytes = 0
            self.event("error", message="Recording reached 60 seconds. Please ask a shorter question.")

    def recognize(self, pcm, generation, turn):
        def permitted():
            if not self.enabled or self.generation != generation or self.turn != turn or self.playback:
                raise ValueError("Voice turn was cancelled.")
        permitted()
        started = self.clock()
        result = self.recognizer.recognize(wav(pcm), self.language, permitted)
        return result, round((self.clock()-started)*1000)

    def tick(self):
        while not self.stop.wait(.08):
            try:
                with self.lock:
                    self.advance()
            except Exception:
                self.event("error", message="Local speech processing failed. Check speech setup or use typing.")

    def advance(self):
        if not self.enabled or not self.open or self.playback or not self.recognizer:
            return
        now = self.clock()
        if self.future and self.future.done():
            future, generation, turn, captured = self.future, self.job_generation, self.job_turn, self.job_bytes
            self.future = None
            try:
                result = future.result()
                caption, recognition_ms = (result[0].strip(), result[1]) if isinstance(result, tuple) else (result.strip(), None)
            except Exception:
                if self.generation == generation and self.turn == turn:
                    self.event("error", message="No clear speech recognized. Try Talk again or check the input device.")
                caption = ""
            if caption and self.generation == generation and self.turn == turn:
                self.caption = caption
                self.last_caption_bytes = captured
                self.event("caption", text=caption, recognition_ms=recognition_ms)
        if not self.pcm or not self.last_speech_bytes:
            return
        quiet = now - self.last_speech
        changed = self.last_caption_bytes < self.last_speech_bytes
        if self.future is None and changed and now - self.last_asr >= .8:
            end = min(len(self.pcm), self.last_speech_bytes + 6400)
            self.job_generation, self.job_turn, self.job_bytes = self.generation, self.turn, self.last_speech_bytes
            self.future = self.pool.submit(self.recognize, bytes(self.pcm[:end]), self.generation, self.turn)
            self.last_asr = now
        if not self.caption or changed or self.future is not None:
            return
        goodbye = self.rules.ends_conversation(self.caption)
        cue = self.rules.turn_text(self.caption)
        threshold = 2 if self.pause_style == "patient" else 1.2
        complete = cue["state"] == "request" or (quiet >= 2.5 and cue["state"] == "unknown")
        finish = self.manual_finish or (quiet >= threshold and (goodbye or complete))
        if not finish:
            return
        self.manual_finish = False
        addressed = self.rules.addressed(self.caption)
        question = self.caption if addressed is None else addressed
        self.pcm.clear()
        self.preroll.clear()
        self.caption = ""
        self.last_caption_bytes = self.last_speech_bytes = 0
        self.turn += 1
        if goodbye:
            self.end()
            self.event("dismissed")
        elif cue["state"] not in ("greeting", "filler", "acknowledgment"):
            self.event("question", text=question, endpoint_ms=round(quiet*1000))
        else:
            self.event("listening")

    def close(self):
        self.stop.set()
        self.enabled = False
        self.generation += 1
        if self.detector:
            self.detector.close()
        if self.recognizer:
            self.recognizer.close()
        self.pool.shutdown(wait=False, cancel_futures=True)
