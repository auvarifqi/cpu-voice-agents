# Vela

Talk to a personal assistant in English or Bahasa Indonesia, or practice English on an Apple Silicon Mac. Vela runs speech recognition, chat and speech synthesis locally on CPU. The web interface also accepts typed messages and exports WAV files.

![Vela conversation workspace](docs/conversation.png)

## Quick start

Use an Apple Silicon Mac with Xcode Command Line Tools installed. The initial installation needs internet access. Allow several GB of free space for tools and models.

```sh
git clone --branch perf/rust-audio https://github.com/auvarifqi/cpu-voice-agents.git
cd cpu-voice-agents
make setup
make download-models
make run
```

Open [Vela](http://127.0.0.1:8000). Select **Start call** and allow microphone access. Speak naturally, then pause for around 600 ms. Talk over a reply to interrupt it. Headphones can reduce echo. Type a message to try the agent without a microphone. Press Ctrl+C in the terminal to stop the server.

The voice selector below the assistant name opens settings. Change the voice, speaking speed or turn delay there. Select the agent name to switch to **English coach**. Changing agents clears the conversation. Ending the call leaves a visible transcript until you clear it or reload. A new WebSocket starts with fresh model context. Conversation data stays in memory. Copying a transcript or downloading audio explicitly saves a copy outside the app.

### Rust audio processing

With Cargo and Rust 1.88 or later, `make setup` builds the optional native extension on Apple Silicon. On an existing installation, run `make native` from the project root and restart the server. The same build target supports Linux. The first build downloads the crates in `native/Cargo.lock`. Rebuild after changing Rust sources. Starting the app does not require Cargo or a network connection once setup and model downloads are complete.

Vela uses Rust for microphone PCM decoding, synthesized audio validation, Supertonic silence trimming and conversion to 16-bit audio. The model weights, sample rates and voice settings are unchanged. The `audio_engine` field in `GET /api/health` reports `rust` or `numpy`. If the extension is missing, NumPy handles these steps. Use `VELA_AUDIO=numpy make run` to force the fallback, or `VELA_AUDIO=rust make run` to require the extension.

Run `make benchmark-audio` to compare identical inputs locally. The following M2 results are medians of nine timed batches.

| Audio operation | NumPy | Rust |
|---|---:|---:|
| Decode one 512-sample microphone frame | 1.13 µs | 0.14 µs |
| Validate and encode three seconds | 86.9 µs | 14.4 µs |
| Trim, validate and encode three seconds | 147.9 µs | 17.1 µs |

For a 60-second synthetic clip, peak allocations traced during trimming and encoding fell from 19.6 MiB to 2.7 MiB. This includes output bytes and excludes the input, model weights and untracked native allocations. These timings isolate audio processing. Model inference and end-of-speech detection still account for most of the time before a reply.

### Bahasa Indonesia

English is the default. To add the Indonesian pack after setup, run

```sh
make download-models LANGUAGE=id
make run LANGUAGE=id
```

The pack adds about 560 MB if the balanced chat model is already installed. For both languages, install the default pack with `make download-models` too. Choose **Settings → Language → Bahasa Indonesia** before a call, or change the language in **Text to speech**. A switch clears the conversation and preserves separate speech drafts. Only the selected speech models stay loaded. The interface stays in English and the English coach is available in English mode.

Try “Hari apa setelah hari Jumat?” or “Hari ini tanggal tujuh belas Agustus.” Silero detects interruptions as you speak. [Whisper Base INT8](https://huggingface.co/csukuangfj/sherpa-onnx-whisper-base) transcribes each complete turn after you pause. Short utterances and mixed English terms can be misheard. The assistant uses the selected chat model and a conversational Indonesian prompt. [Supertonic 3](https://huggingface.co/Supertone/supertonic-3) voices F1 and M1 speak the answer. Vela expands Indonesian numbers and rupiah amounts for speech and resamples to mono 24 kHz. Model weights are downloaded separately under their respective licenses.

Download only the Indonesian voices with `make download-tts LANGUAGE=id`. To launch just the speech playground, run `make run-tts LANGUAGE=id`. To save a file without starting a server after installing the pack, use

```sh
.venv/bin/python -m backend.tts --language id --voice F1 --text 'Harga kopinya Rp20.000.' --output kopi.wav
```

### Speech alone

After setup, run `make run-tts` to download just Kokoro and its voices. Open [**Text to speech**](http://127.0.0.1:8000/#tts) to preview and download a WAV. For command-line synthesis with Kokoro, run the following after the default model download. No chat server is required.

```sh
.venv/bin/python -m backend.tts --text 'Good morning. How can I help?' --voice af_heart --output hello.wav
```

### Model profiles

| Profile | Chat model, Q4_K_M | English voice |
|---|---|---|
| balanced | [Qwen3.5 2B](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF) | Kokoro |
| fast | [LFM2.5 1.2B Instruct](https://huggingface.co/LiquidAI/LFM2.5-1.2B-Instruct-GGUF) | Kokoro |
| quality | [Qwen3.5 4B](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF) | Kokoro |
| reference | [Qwen2.5 1.5B Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) | [Pocket TTS](https://github.com/kyutai-labs/pocket-tts) |

```sh
make download-models PROFILE=fast
make run PROFILE=fast
```

Select an installed profile in settings while idle. For Indonesian, add `LANGUAGE=id` to the model download and run commands. The reference profile is English only. Switching from reference to Indonesian selects balanced. Stop the server before installing the reference profile, which adds PyTorch and caches the predefined Pocket voices. Restart with `make run PROFILE=reference`. Pocket playback speed changes pitch. Only one profile and conversation run at a time.

The default stack uses [Silero VAD](https://github.com/snakers4/silero-vad), [streaming Zipformer](https://huggingface.co/csukuangfj/sherpa-onnx-streaming-zipformer-en-2023-06-21) through sherpa-onnx, [llama.cpp](https://github.com/ggml-org/llama.cpp) with GPU offload disabled, and [Kokoro INT8](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1) on ONNX Runtime's CPU provider. The reference pairing follows the [Myned benchmark](https://github.com/myned-ai/voice-frameworks-cpu-benchmark) with Vela's own recognizer and application. Weights are downloaded separately under their respective licenses. The model manifest and checksums live in `backend/assets.py`.

## Apple M2 results

The balanced profile ran on an 8 GB Mac with CPU inference. These measurements use synthetic speech. [See the browser call](docs/live.png).

### English

| Measurement | Result |
|---|---|
| [End of input to first server audio](benchmarks/benchmark-balanced.json) | 1.36 s median across three turns, range 1.15–1.90 s |
| Peak sampled backend memory | 2,556 MiB |
| [Chat generation](benchmarks/benchmark-llm-balanced.json) | 164 ms median to first token, 41.9 tokens/s median across 50 prompts |
| [Kokoro synthesis](benchmarks/benchmark-tts-balanced.json) | 0.168 s per second of audio, median of eight warm runs |

The first audio timings include turn detection and exclude browser playback. Real microphones, room noise and longer conversations can change these results. The optional profiles have yet to be benchmarked on this Mac.

The language benchmark recorded the original coach prompt. Some responses included the correct phrase alongside a mistaken explanation. The revised prompt asks for the corrected sentence alone by default. Its impact has yet to be measured.

### Bahasa Indonesia

[View the Indonesian Chrome call](docs/live-id.png). The browser test used a simulated microphone with a question synthesized at 0.9× speed. At normal speed a previous run misheard the question and returned the wrong day. The six timed inputs below used normal speed.

| Measurement | Result |
|---|---|
| [End of input to first server audio](benchmarks/benchmark-balanced-id.json) | 1.99 s median across six synthetic turns, range 1.91–2.10 s |
| Peak sampled backend memory | 2,312 MiB |
| Speech onset to interrupt event | 161–258 ms from the start of each synthetic clip, before browser playback handling |
| [Chat generation](benchmarks/benchmark-llm-balanced-id.json) | 184 ms median to first token, 39.0 tokens/s median across 15 prompts |
| [Supertonic synthesis](benchmarks/benchmark-tts-balanced-id.json) | 0.222 s per second of audio, median of eight warm runs |

Treat Indonesian as experimental. Two of six transcripts matched after normalizing numbers, case and punctuation. Whisper combined some words, misheard an amount and transcribed only “di laptop” from a longer mixed-language question. Check the transcript and type important names or amounts. The synthetic loop includes both voice generation and recognition errors. These samples cannot establish accuracy for a real speaker.

Eight of ten language pattern checks passed. The model missed a destination mentioned earlier and failed to ask a requested practice question. The two languages use different prompt sets, so the timings are indicative only.

## Development

- Edit agent prompts in `configs/agents.yaml`. Rebuild the web UI with `make build`.
- Run `make test` for Python and audio tests. Run `make e2e` with Chrome installed for desktop and mobile browser tests using a simulated backend and microphone. With the production server running, use `make test-live` to send a synthetic question through Chrome’s audio worklet, verify the spoken response, interrupt playback and send a follow-up. No physical microphone is used in either suite.
- Run `make benchmark` with the app stopped to replay three synthetic spoken turns through the real pipeline. This reports time from the end of the input clip to the first PCM chunk in the backend. Browser scheduling and physical audio output are excluded.
- Add `LANGUAGE=id` to benchmark commands to run six synthetic voice turns, eight warm synthesis runs or 15 Indonesian prompts. The outputs use an `-id.json` suffix. Run `make benchmark-tts` for synthesis time divided by audio duration and `make benchmark-llm` for 50 fixed prompts. Set `PROFILE=fast` or another installed profile to compare results. Pattern matches are sanity checks. Review the saved answers for accuracy, brevity and natural English. Generated JSON goes into `benchmarks/`.
- On Linux, provide Python 3.11, uv, Node 24 and a CPU build of llama.cpp b9994. Set `LLAMA_SERVER` to the executable, then run `uv sync --frozen`, `npm ci --prefix frontend` and `make build`. The automatic setup script targets macOS arm64.

### Local API

The server binds to loopback. Keep it private. It has no user accounts or remote access controls.

- `GET /api/health`, `/api/metrics`, `/api/agents`, `/api/voices` and `/api/profiles` expose runtime and configuration details.
- `POST /api/profile` accepts `{"name":"balanced","language":"id"}`. Omit `language` to retain the current language. Install the pack first and close the active session. Health reports `language` and installed `languages` for the current profile. The active language applies to both speech and conversation.
- `POST /api/tts` accepts `{"text":"Hello","voice":"af_heart","speed":1}` in English or `{"text":"Halo","voice":"M1","speed":1}` in Indonesian and returns mono 24 kHz WAV.
- `WS /ws/conversation` accepts JSON events for `config`, `text`, `interrupt` and `reset_audio`. Send microphone audio in binary frames of 512 mono 16 kHz signed little-endian PCM16 samples. The server emits `partial`, `user`, `delta`, `interrupt`, `done` and `error` messages plus binary 24 kHz PCM16. Flush playback on interruption.

### Troubleshooting

If a transfer stops, rerun the download target. Model files are verified before use. Rerun `make setup` for missing tools. Check `/api/health` if the status is unavailable. Use the loopback URL for microphone permissions. A small offline model can make mistakes, including inaccurate grammar corrections.
