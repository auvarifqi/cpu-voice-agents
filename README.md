# Vela

Talk to a personal assistant or practice English on an Apple Silicon Mac. Vela runs speech recognition, chat and speech synthesis locally on CPU. The web interface also accepts typed messages and exports WAV files.

![Vela conversation workspace](docs/conversation.png)

## Quick start

Use an Apple Silicon Mac with Xcode Command Line Tools installed. The initial installation needs internet access. Allow several GB of free space for tools and models.

```sh
git clone https://github.com/auvarifqi/cpu-voice-agents.git
cd cpu-voice-agents
make setup
make download-models
make run
```

Open [Vela](http://127.0.0.1:8000). Select **Start call** and allow microphone access. Speak naturally, then pause for around 600 ms. Talk over a reply to interrupt it. Headphones can reduce echo. Type a message to try the agent without a microphone. Press Ctrl+C in the terminal to stop the server.

The voice selector below the assistant name opens settings. Change the voice, speaking speed or turn delay there. Select the agent name to switch to **English coach**. Changing agents clears the conversation. Ending the call leaves a visible transcript until you clear it or reload. A new WebSocket starts with fresh model context. Conversation data stays in memory. Copying a transcript or downloading audio explicitly saves a copy outside the app.

### Speech alone

After setup, run `make run-tts` to download just Kokoro and its voices. Open [**Text to speech**](http://127.0.0.1:8000/#tts) to preview and download a WAV. For command-line synthesis with Kokoro, run the following after the default model download. No chat server is required.

```sh
.venv/bin/python -m backend.tts --text 'Good morning. How can I help?' --voice af_heart --output hello.wav
```

### Model profiles

| Profile | Chat model, Q4_K_M | Voice |
|---|---|---|
| balanced | [Qwen3.5 2B](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF) | Kokoro |
| fast | [LFM2.5 1.2B Instruct](https://huggingface.co/LiquidAI/LFM2.5-1.2B-Instruct-GGUF) | Kokoro |
| quality | [Qwen3.5 4B](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF) | Kokoro |
| reference | [Qwen2.5 1.5B Instruct](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) | [Pocket TTS](https://github.com/kyutai-labs/pocket-tts) |

```sh
make download-models PROFILE=fast
make run PROFILE=fast
```

Select an installed profile in settings while idle. Stop the server before installing the reference profile, which adds PyTorch and caches the predefined Pocket voices. Restart with `make run PROFILE=reference`. Pocket playback speed changes pitch. Only one profile and conversation run at a time.

The default stack uses [Silero VAD](https://github.com/snakers4/silero-vad), [streaming Zipformer](https://huggingface.co/csukuangfj/sherpa-onnx-streaming-zipformer-en-2023-06-21) through sherpa-onnx, [llama.cpp](https://github.com/ggml-org/llama.cpp) with GPU offload disabled, and [Kokoro INT8](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1) on ONNX Runtime's CPU provider. The reference pairing follows the [Myned benchmark](https://github.com/myned-ai/voice-frameworks-cpu-benchmark) with Vela's own recognizer and application. Weights are downloaded separately under their respective licenses. The model manifest and checksums live in `backend/assets.py`.

## Apple M2 results

The balanced profile ran on an 8 GB Mac with CPU inference. These measurements use synthetic speech. [See the browser call](docs/live.png).

| Measurement | Result |
|---|---|
| [End of input to first server audio](benchmarks/benchmark-balanced.json) | 1.36 s median across three turns, range 1.15–1.90 s |
| Peak sampled backend memory | 2,556 MiB |
| [Chat generation](benchmarks/benchmark-llm-balanced.json) | 164 ms median to first token, 41.9 tokens/s median across 50 prompts |
| [Kokoro synthesis](benchmarks/benchmark-tts-balanced.json) | 0.168 s per second of audio, median of eight warm runs |

The first audio timings include turn detection and exclude browser playback. Real microphones, room noise and longer conversations can change these results. The optional profiles have yet to be benchmarked on this Mac.

The language benchmark recorded the original coach prompt. Some responses included the correct phrase alongside a mistaken explanation. The revised prompt asks for the corrected sentence alone by default. Its impact has yet to be measured.

## Development

- Edit agent prompts in `configs/agents.yaml`. Rebuild the web UI with `make build`.
- Run `make test` for Python and audio tests. Run `make e2e` with Chrome installed for desktop and mobile browser tests using a simulated backend and microphone. With the production server running, use `make test-live` to send a synthetic question through Chrome’s audio worklet, verify the spoken response, interrupt playback and send a follow-up. No physical microphone is used in either suite.
- Run `make benchmark` with the app stopped to replay three synthetic spoken turns through the real pipeline. This reports time from the end of the input clip to the first PCM chunk in the backend. Browser scheduling and physical audio output are excluded.
- Run `make benchmark-tts` for synthesis time divided by audio duration and `make benchmark-llm` for 50 fixed prompts. Set `PROFILE=fast` or another installed profile to compare results. Pattern matches are sanity checks. Review the saved answers for accuracy, brevity and natural English. Generated JSON goes into `benchmarks/`.
- On Linux, provide Python 3.11, uv, Node 24 and a CPU build of llama.cpp b9994. Set `LLAMA_SERVER` to the executable, then run `uv sync --frozen`, `npm ci --prefix frontend` and `make build`. The automatic setup script targets macOS arm64.

### Local API

The server binds to loopback. Keep it private. It has no user accounts or remote access controls.

- `GET /api/health`, `/api/metrics`, `/api/agents`, `/api/voices` and `/api/profiles` expose runtime and configuration details.
- `POST /api/profile` accepts `{"name":"balanced"}`. Install the profile before selecting it.
- `POST /api/tts` accepts `{"text":"Hello","voice":"af_heart","speed":1}` and returns mono 24 kHz WAV.
- `WS /ws/conversation` accepts JSON events for `config`, `text`, `interrupt` and `reset_audio`. Send microphone audio in binary frames of 512 mono 16 kHz signed little-endian PCM16 samples. The server emits `partial`, `user`, `delta`, `interrupt`, `done` and `error` messages plus binary 24 kHz PCM16. Flush playback on interruption.

### Troubleshooting

If a transfer stops, rerun the download target. Model files are verified before use. Rerun `make setup` for missing tools. Check `/api/health` if the status is unavailable. Use the loopback URL for microphone permissions. A small offline model can make mistakes, including inaccurate grammar corrections.
