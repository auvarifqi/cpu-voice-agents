"""Shared PCM boundaries for the speech engines and microphone."""

import os

import numpy as np

_native = None
if os.getenv("VELA_AUDIO", "auto") != "numpy":
    try:
        from . import _vela_audio as _native
    except ImportError:
        if os.getenv("VELA_AUDIO") == "rust":
            raise

ENGINE = "rust" if _native else "numpy"


def _numpy_microphone(raw):
    if len(raw) != 1024:
        raise ValueError("Expected 512 PCM16 samples")
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768


microphone = _native.microphone if _native else _numpy_microphone


def _numpy_pcm16(samples, trim=False):
    if not samples.size or not np.isfinite(samples).all():
        raise ValueError("No playable audio")
    if trim:
        active = np.flatnonzero(np.abs(samples) >= 0.003)
        if not active.size:
            raise ValueError("Silent audio")
        samples = samples[max(0, active[0] - 720) : active[-1] + 1920]
    return (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()


def pcm16(samples, *, trim=False):
    # Preserve the original precision for engines returning float64.
    if _native and samples.dtype == np.float32:
        return _native.pcm16(np.ascontiguousarray(samples).reshape(-1), trim)
    return _numpy_pcm16(samples, trim)
