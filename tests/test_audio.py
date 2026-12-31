"""Check the production audio path against the original NumPy operations."""

import numpy as np
import pytest

from backend import audio


def test_microphone():
    # All 65,536 signed PCM values, including both clipping extremes.
    frames = np.arange(-32768, 32768, dtype="<i2").reshape(-1, 512)
    for frame in frames:
        raw = frame.tobytes()
        out = audio.microphone(raw)
        assert out.dtype == np.float32
        np.testing.assert_array_equal(out, audio._numpy_microphone(raw))
    with pytest.raises(ValueError):
        audio.microphone(b"short")


@pytest.mark.parametrize("trim", [False, True])
def test_encoding(trim):
    rng = np.random.default_rng(42)
    samples = rng.uniform(-1.5, 1.5, 72000).astype("f")
    samples[:3000] = samples[-3000:] = 0
    for x in [samples, samples[::2], samples[::-1], samples.astype("d")]:
        assert audio.pcm16(x, trim=trim) == audio._numpy_pcm16(x, trim)


def test_trim_at_threshold_and_edges():
    x = np.zeros(10000, dtype="f")
    with pytest.raises(ValueError, match="Silent audio"):
        audio.pcm16(x, trim=True)
    x[1000] = 0.003
    x[5000] = -0.003
    assert audio.pcm16(x, trim=True) == audio._numpy_pcm16(x[280:6920])
    x[0] = x[-1] = 1
    assert audio.pcm16(x, trim=True) == audio._numpy_pcm16(x)


@pytest.mark.parametrize("values", [[], [np.nan], [np.inf], [-np.inf], [1.0, np.nan]])
def test_invalid_samples(values):
    for trim in (True, False):
        with pytest.raises(ValueError, match="No playable audio"):
            audio.pcm16(np.array(values, dtype="f"), trim=trim)
