"""Compare the same audio buffers and check byte equivalence, without model inference."""

import json
import tracemalloc
from statistics import median
from timeit import repeat

import numpy as np

from backend import audio


def compare(reference, optimized, count):
    expected, actual = reference(), optimized()
    if isinstance(expected, bytes):
        assert actual == expected
    else:
        np.testing.assert_array_equal(actual, expected)

    def measure(fn):
        return median(repeat(fn, number=count, repeat=9)) * 1e6 / count

    old, new = measure(reference), measure(optimized)
    return {
        "numpy_us": round(old, 3),
        "rust_us": round(new, 3),
        "speedup": round(old / new, 2),
    }


def peak_kib(fn):
    # Input is allocated before tracing. Include output and temporary allocations.
    tracemalloc.start()
    try:
        fn()
        return round(tracemalloc.get_traced_memory()[1] / 1024)
    finally:
        tracemalloc.stop()


def main():
    if audio.ENGINE != "rust":
        raise SystemExit("Build with make native and enable Rust audio first.")
    rng = np.random.default_rng(42)
    frame = rng.integers(-32768, 32768, 512, dtype="<i2").tobytes()
    samples = rng.normal(0, 0.2, 72000).astype(np.float32)
    samples[:7200] = samples[-7200:] = 0
    results = {
        "microphone_512": compare(
            lambda: audio._numpy_microphone(frame),
            lambda: audio.microphone(frame),
            10000,
        )
    }
    for trim in (False, True):
        results["trim_pcm_3s" if trim else "pcm_3s"] = compare(
            lambda trim=trim: audio._numpy_pcm16(samples, trim),
            lambda trim=trim: audio.pcm16(samples, trim=trim),
            300,
        )
    long_clip = np.tile(samples, 20)
    results["trim_pcm_60s_peak_traced_kib"] = {
        "numpy": peak_kib(lambda: audio._numpy_pcm16(long_clip, True)),
        "rust": peak_kib(lambda: audio.pcm16(long_clip, trim=True)),
    }
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
