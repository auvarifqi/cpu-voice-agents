"""All audio entering the app is mono 16 kHz. All audio leaving is mono 24 kHz."""

import io
import threading
import wave
from collections import deque

import numpy as np

from .assets import MODELS

VOICES = [
    "af_heart",
    "bf_emma",
    "af_bella",
    "af_sarah",
    "am_michael",
    "am_fenrir",
    "bm_george",
    "bf_isabella",
]


def wav(pcm: bytes) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as f:
        f.setparams((1, 2, 24000, 0, "NONE", "NONE"))
        f.writeframes(pcm)
    return buf.getvalue()


def pcm16(samples):
    return (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()


class Kokoro:
    def __init__(self):
        import onnxruntime as ort
        from kokoro_onnx import Kokoro as Engine

        opt = ort.SessionOptions()
        opt.intra_op_num_threads = 3
        opt.inter_op_num_threads = 1
        opt.add_session_config_entry("session.intra_op.allow_spinning", "0")
        session = ort.InferenceSession(
            str(MODELS / "kokoro-v1.0.int8.onnx"),
            sess_options=opt,
            providers=["CPUExecutionProvider"],
        )
        self.engine = Engine.from_session(session, str(MODELS / "voices-v1.0.bin"))
        self.voices = [v for v in VOICES if v in self.engine.get_voices()]
        self.lock = threading.Lock()

    def synth(self, text, voice, speed):
        if voice not in self.voices:
            raise ValueError("Unknown voice")
        with self.lock:
            lang = "en-gb" if voice.startswith("b") else "en-us"
            try:
                samples, rate = self.engine.create(
                    text, voice=voice, speed=speed, lang=lang
                )
            except ValueError as exc:
                # kokoro-onnx can trim very short utterances to an empty pause window.
                if "zero-size array" not in str(exc):
                    raise
                samples, rate = self.engine.create(
                    text,
                    voice=voice,
                    speed=speed,
                    lang=lang,
                    trim=False,
                    sentence_pause=0,
                    clause_pause=0,
                )
        if rate != 24000 or not samples.size or not np.isfinite(samples).all():
            raise ValueError("No playable audio")
        return pcm16(samples)


def recognizer():
    import sherpa_onnx as so

    return so.OnlineRecognizer.from_transducer(
        tokens=str(MODELS / "tokens.txt"),
        encoder=str(MODELS / "encoder-epoch-99-avg-1.int8.onnx"),
        decoder=str(MODELS / "decoder-epoch-99-avg-1.onnx"),
        joiner=str(MODELS / "joiner-epoch-99-avg-1.int8.onnx"),
        num_threads=2,
        sample_rate=16000,
        feature_dim=80,
        decoding_method="greedy_search",
        provider="cpu",
    )


class Listener:
    """Use Silero for turn boundaries and barge-in. Feed Zipformer while speech is active."""

    def __init__(self, asr, silence=600):
        import sherpa_onnx as so

        cfg = so.VadModelConfig()
        cfg.silero_vad.model = str(MODELS / "silero_vad.onnx")
        cfg.silero_vad.threshold = 0.5
        cfg.silero_vad.min_silence_duration = silence / 1000
        cfg.silero_vad.min_speech_duration = (
            0.10 if hasattr(asr, "transcribe") else 0.13
        )
        cfg.silero_vad.max_speech_duration = 25
        cfg.sample_rate = 16000
        cfg.provider = "cpu"
        self.vad = so.VoiceActivityDetector(cfg, buffer_size_in_seconds=40)
        self.asr = asr
        self.segment = []
        self.lead = deque(maxlen=12)
        self.stream = None
        self.last = ""

    def accept(self, raw):
        if len(raw) != 1024:
            raise ValueError("Expected 512 PCM16 samples")
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
        events = []
        self.vad.accept_waveform(x)
        # Offline recognizers need a complete segment, but interruption must
        # happen immediately on speech onset, before decoding the utterance.
        if hasattr(self.asr, "transcribe"):
            # Preserve soft leading consonants and the trailing pause for Whisper.
            if self.segment:
                self.segment.append(x)
            else:
                self.lead.append(x)
                if self.vad.is_speech_detected():
                    events.append(("interrupt", ""))
                    self.segment = list(self.lead)
                    self.lead.clear()
            if not self.vad.empty():
                samples = (
                    np.concatenate(self.segment)
                    if self.segment
                    else self.vad.front.samples
                )
                self.vad.pop()
                self.segment.clear()
                events.append(("final", self.asr.transcribe(samples)))
            return events
        if self.stream is None:
            self.lead.append(x)
            if self.vad.is_speech_detected():
                events.append(("interrupt", ""))
                self.stream = self.asr.create_stream()
                x = np.concatenate(self.lead)
                self.lead.clear()
        final = not self.vad.empty()
        if final:
            self.vad.pop()
        if self.stream is not None:
            self.stream.accept_waveform(16000, x)
            if final:
                self.stream.accept_waveform(16000, np.zeros(6000, dtype=np.float32))
                self.stream.input_finished()
            while self.asr.is_ready(self.stream):
                self.asr.decode_stream(self.stream)
            text = self.asr.get_result(self.stream).strip()
            if text and text.isupper():
                text = text.capitalize()
            if final:
                events.append(("final", text))
                self.last = ""
                self.stream = None
            elif text != self.last:
                events.append(("partial", text))
                self.last = text
        return events
