"""CPU speech models for Bahasa Indonesia. Only load weights from the local manifest."""

import re
import threading

import numpy as np

from .assets import MODELS
from .speech import pcm16

DIGITS = [
    "nol",
    "satu",
    "dua",
    "tiga",
    "empat",
    "lima",
    "enam",
    "tujuh",
    "delapan",
    "sembilan",
]


def number(n):
    if n < 10:
        return DIGITS[n]
    if n < 12:
        return "sepuluh" if n == 10 else "sebelas"
    if n < 20:
        return DIGITS[n - 10] + " belas"
    for scale, unit in [
        (10**12, "triliun"),
        (10**9, "miliar"),
        (10**6, "juta"),
        (1000, "ribu"),
        (100, "ratus"),
        (10, "puluh"),
    ]:
        if n >= scale:
            head, tail = divmod(n, scale)
            prefix = (
                "se" + unit
                if head == 1 and scale in (100, 1000)
                else number(head) + " " + unit
            )
            return prefix + (" " + number(tail) if tail else "")


def spoken_text(text):
    # Keep the displayed transcript verbatim. Expand amounts only for speech.
    def expand(m):
        digits = m["whole"].replace(".", "")
        if len(digits) > 15 or (digits.startswith("0") and len(digits) > 1):
            result = " ".join(DIGITS[int(x)] for x in digits)
        else:
            result = number(int(digits))
        if m["fraction"]:
            result += " koma " + " ".join(DIGITS[int(x)] for x in m["fraction"])
        return result + (" rupiah" if m["rp"] else "")

    return re.sub(
        r"(?<!\w)(?P<rp>Rp\.?\s*)?(?P<whole>\d{1,3}(?:\.\d{3})+|\d+)(?:,(?P<fraction>\d+))?(?!\w)",
        expand,
        text,
        flags=re.IGNORECASE,
    )


class Supertonic:
    voices = ("F1", "M1")

    def __init__(self):
        from supertonic import TTS

        self.engine = TTS(
            model="supertonic-3",
            model_dir=MODELS / "supertonic",
            auto_download=False,
            intra_op_num_threads=3,
            inter_op_num_threads=1,
        )
        self.styles = {v: self.engine.get_voice_style(v) for v in self.voices}
        self.lock = threading.Lock()

    def synth(self, text, voice, speed):
        import soxr

        if voice not in self.styles:
            raise ValueError("Unknown Indonesian voice")
        with self.lock:
            samples, _ = self.engine.synthesize(
                spoken_text(text),
                voice_style=self.styles[voice],
                lang="id",
                speed=speed,
                total_steps=4,
            )
        audio = soxr.resample(samples.reshape(-1), self.engine.sample_rate, 24000)
        if not audio.size or not np.isfinite(audio).all():
            raise ValueError("No playable audio")
        # Leave a small margin around audible samples to preserve soft consonants.
        active = np.flatnonzero(np.abs(audio) >= 0.003)
        if not active.size:
            raise ValueError("Silent audio")
        return pcm16(audio[max(0, active[0] - 720) : active[-1] + 1920])


class Whisper:
    def __init__(self):
        import sherpa_onnx as so

        folder = MODELS / "whisper"
        self.engine = so.OfflineRecognizer.from_whisper(
            tokens=str(folder / "base-tokens.txt"),
            encoder=str(folder / "base-encoder.int8.onnx"),
            decoder=str(folder / "base-decoder.int8.onnx"),
            language="id",
            task="transcribe",
            num_threads=4,
            provider="cpu",
        )
        self.lock = threading.Lock()

    def transcribe(self, samples):
        with self.lock:
            stream = self.engine.create_stream()
            # Indonesian words can use several tokens per syllable. The default
            # six tokens/second truncates short questions before the last word.
            stream.set_option("max_tokens_per_second", "16")
            stream.accept_waveform(16000, samples)
            self.engine.decode_stream(stream)
            return stream.result.text.strip()
