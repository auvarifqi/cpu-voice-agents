"""Run isolated, reproducible model tests. Only synthetic prompts go to disk."""

import argparse
import asyncio
import json
import os
import re
import time

import numpy as np

from backend.assets import LLMS, ROOT
from backend.language import Language, context
from backend.speech import Kokoro, Listener

clock = time.perf_counter
ID = os.getenv("VELA_LANGUAGE") == "id"
ID_PHRASES = [
    "Apa lawan kata panas?",
    "Aku mau pergi ke Bandung besok.",
    "Hari apa setelah hari Jumat?",
    "Harga kopinya dua puluh ribu rupiah.",
    "Gimana cara bikin backup file di laptop?",
    "Hari ini tanggal tujuh belas Agustus.",
]


def stats(values):
    return {f"p{p}": round(float(np.percentile(values, p)), 3) for p in (50, 95)}


def voice(profile):
    if ID:
        from backend.indonesian import Supertonic

        return Supertonic()
    if profile == "reference":
        from backend.pocket import Pocket

        return Pocket()
    return Kokoro()


async def language(profile, count):
    prompts = json.loads(
        (
            ROOT / "benchmarks" / ("prompts-id.json" if ID else "prompts.json")
        ).read_text()
    )
    model = Language(profile, "id" if ID else "en")
    rows = []
    try:
        for agent, prompt, check, *facts in prompts[:count]:
            messages = context(
                agent, [(x, "Baik." if ID else "Got it.") for x in facts], prompt
            )
            text = "".join([chunk async for chunk in model.stream(messages)])
            rows.append(
                {
                    "prompt": prompt,
                    "answer": text,
                    "match": bool(re.search(check, text, re.IGNORECASE))
                    if check
                    else None,
                    "ttft_ms": 1000 * model.ttft,
                    "tokens_per_sec": model.rate,
                }
            )
    finally:
        model.close()
    hits = [r["match"] for r in rows if r["match"] is not None]
    return {
        "first_token_ms": stats([r["ttft_ms"] for r in rows]),
        "tokens_per_sec": stats([r["tokens_per_sec"] for r in rows]),
        "pattern_matches": sum(hits),
        "pattern_checks": len(hits),
        "responses": rows,
    }


def synthesis(profile, count):
    tts = voice(profile)
    phrases = (
        ID_PHRASES
        if ID
        else [
            "Hello, how are you today?",
            "Could you please repeat the last sentence?",
            "I will be in London on Tuesday.",
            "What would you like to learn about next?",
        ]
    )
    start = clock()
    sample = tts.synth(phrases[0], tts.voices[0], 1.0)
    cold = round((clock() - start) * 48000 / len(sample), 3)
    times = []
    for i in range(count):
        t = clock()
        pcm = tts.synth(phrases[i % len(phrases)], tts.voices[0], 1.0)
        times.append((clock() - t) * 48000 / len(pcm))
    return {
        "first_synthesis_rtf": cold,
        "warm_real_time_factor": stats(times),
        "warm_runs": count,
    }


def frames(pcm):
    # 24 to 16 kHz for deterministic, synthetic microphone test inputs.
    audio = np.frombuffer(pcm, dtype="<i2")
    samples = np.interp(
        np.arange(0, len(audio), 1.5), np.arange(len(audio)), audio
    ).astype("<i2")
    samples = np.pad(samples, (4096, 24000))
    for i in range(0, len(samples) - 511, 512):
        yield samples[i : i + 512].tobytes()


def word_error(reference, hypothesis):
    if ID:
        from backend.indonesian import spoken_text

        reference, hypothesis = spoken_text(reference), spoken_text(hypothesis)
    a = re.findall(r"[a-z]+", reference.lower())
    b = re.findall(r"[a-z]+", hypothesis.lower())
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev = row
        row = [i]
        for j, y in enumerate(b, 1):
            row.append(min(prev[j] + 1, row[-1] + 1, prev[j - 1] + (x != y)))
    return row[-1] / max(1, len(a))


async def full(profile, count):
    from backend.app import Settings, reply, runtime

    results = []
    peak = 0
    runtime.load(profile)
    try:
        if not runtime.ready:
            raise RuntimeError(runtime.error)
        for i in range(count):
            prompt = (
                ID_PHRASES[i % len(ID_PHRASES)]
                if ID
                else [
                    "What is the capital of France?",
                    "Please tell me a short joke.",
                    "What is the opposite of hot?",
                ][i % 3]
            )
            settings = Settings(voice=runtime.tts.voices[0])
            voice_id = runtime.tts.voices[i % 2] if ID else settings.voice
            if ID:
                # Supertonic samples noise. Hold each synthetic input fixed across runs.
                np.random.seed(42 + i)
            pcm = runtime.tts.synth(prompt, voice_id, 1.0)
            listener = Listener(runtime.asr)
            packet_list = list(frames(pcm))
            started = clock()
            end = started + 0.256 + len(pcm) / 48000
            interrupt_ms = None
            recognized = ""
            for j, frame in enumerate(packet_list):
                await asyncio.sleep(max(0, started + j * 0.032 - clock()))
                for kind, text in listener.accept(frame):
                    if kind == "interrupt" and interrupt_ms is None:
                        interrupt_ms = round((clock() - started - 0.256) * 1000)
                    if kind == "final":
                        recognized = text
                if recognized:
                    break
            if not recognized:
                raise RuntimeError("Recognition did not produce a transcript")
            asr_delay = clock() - end

            class Sink:
                first = None

                async def send_bytes(self, data):
                    if data and self.first is None:
                        self.first = clock()

                async def send_json(self, event):
                    if event["type"] == "error":
                        raise RuntimeError(event["text"])

            sink = Sink()
            history = []
            task = asyncio.create_task(reply(sink, settings, history, recognized))
            async with asyncio.timeout(120):
                while not task.done():
                    peak = max(peak, runtime.metrics()["Memory (MiB)"])
                    await asyncio.sleep(0.05)
                await task
            if sink.first is None:
                raise RuntimeError("Synthesis returned no audio")
            results.append(
                dict(
                    prompt=prompt,
                    input_voice=voice_id,
                    interrupt_ms=interrupt_ms,
                    recognized=recognized,
                    answer=history[0][1],
                    first_audio_s=round(sink.first - end, 3),
                    recognition_delay_s=round(asr_delay, 3),
                    word_error_rate=word_error(prompt, recognized),
                    **runtime.metrics(),
                )
            )
    finally:
        runtime.close()
    return {
        "first_audio_s": stats([x["first_audio_s"] for x in results]),
        "sampled_peak_mib": peak,
        "turns": results,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["benchmark", "benchmark-tts", "benchmark-llm"])
    p.add_argument("--count", type=int)
    p.add_argument("--profile", choices=LLMS, default=os.getenv("PROFILE", "balanced"))
    a = p.parse_args()
    os.environ["PROFILE"] = a.profile
    if a.mode == "benchmark-tts":
        data = synthesis(a.profile, a.count or 8)
    elif a.mode == "benchmark-llm":
        data = asyncio.run(language(a.profile, a.count or 50))
    else:
        data = asyncio.run(full(a.profile, a.count or (len(ID_PHRASES) if ID else 3)))
    suffix = "-id" if ID else ""
    path = ROOT / "benchmarks" / f"{a.mode}-{a.profile}{suffix}.json"
    path.write_text(json.dumps(data, indent=2))
    print(path, {k: v for k, v in data.items() if not isinstance(v, list)})


if __name__ == "__main__":
    main()
