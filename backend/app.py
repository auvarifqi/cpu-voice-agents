import asyncio
import contextlib
import json
import logging
import os
import time
from urllib.parse import urlparse

import psutil
from fastapi import FastAPI, HTTPException, Response, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .assets import LLMS, MODELS, ROOT, SPEECH, VOICE, assets, checksum
from .language import AGENTS, Language, context, split_phrase
from .speech import VOICES, Kokoro, Listener, recognizer, wav

logger = logging.getLogger(__name__)


class Settings(BaseModel):
    agent: str = "assistant"
    voice: str = "af_heart"
    speed: float = Field(1, ge=0.7, le=1.3)
    silence: int = Field(600, ge=300, le=1500)


class Synthesis(BaseModel):
    text: str = Field(min_length=1, max_length=1500)
    voice: str | None = None
    speed: float = Field(1, ge=0.7, le=1.3)


class Profile(BaseModel):
    name: str


class Runtime:
    def __init__(self):
        self.profile = os.environ.get("PROFILE", "balanced")
        self.language = None
        self.tts = None
        self.asr = None
        self.error = None
        self.busy = False
        self.active = False
        self.rtf = 0.0
        self.proc = psutil.Process()
        self.proc.cpu_percent()
        self.child = None
        self.verified = {}

    def valid(self, manifest):
        for name, (_, digest) in manifest.items():
            f = MODELS / name
            if not f.is_file():
                return False
            marker = f.stat().st_mtime_ns
            if self.verified.get(name) != marker:
                if checksum(f) != digest:
                    return False
                self.verified[name] = marker
        return True

    def installed(self, name):
        if name == "reference" and not (MODELS / "hub/pocket.ready").exists():
            return False
        return self.valid(assets(name))

    def close(self):
        if self.language:
            self.language.close()
        self.language = self.child = None

    def load(self, name):
        self.error = None
        try:
            self.close()
            if (self.profile == "reference") != (name == "reference"):
                self.tts = None
            self.profile = name
            if self.tts is None:
                if name == "reference":
                    from .pocket import Pocket

                    self.tts = Pocket()
                elif self.valid(VOICE):
                    self.tts = Kokoro()
                if self.tts is not None:
                    # English phonemization initializes separately for the two accents.
                    for voice in self.tts.voices[:2]:
                        self.tts.synth("What would you like to practice today?", voice, 1.0)
            if self.asr is None and self.valid(SPEECH):
                self.asr = recognizer()
            if self.installed(name):
                self.language = Language(name)
                self.child = psutil.Process(self.language.proc.pid)
                self.child.cpu_percent()
            else:
                self.error = f"Models incomplete. Run make download-models PROFILE={name} and restart."
        except Exception:
            logger.exception("Could not load local models")
            self.error = (
                "Could not start inference. Check the server log and run make setup."
            )

    @property
    def ready(self):
        return (
            not self.busy
            and self.language is not None
            and self.language.proc.poll() is None
            and self.tts is not None
            and self.asr is not None
        )

    def metrics(self):
        procs = [self.proc]
        if self.child and self.child.is_running():
            procs.append(self.child)
        return {
            "Memory (MiB)": round(sum(p.memory_info().rss for p in procs) / 2**20),
            "CPU (% of one core)": round(sum(p.cpu_percent() for p in procs), 1),
            "First token (ms)": (
                round(self.language.ttft * 1000) if self.language else 0
            ),
            "Tokens per second": round(self.language.rate, 1) if self.language else 0,
            "TTS real-time factor": round(self.rtf, 3),
        }

    def synth(self, text, voice, speed):
        start = time.perf_counter()
        data = self.tts.synth(text, voice, speed)
        self.rtf = (time.perf_counter() - start) * 48000 / max(len(data), 1)
        return data


runtime = Runtime()


@contextlib.asynccontextmanager
async def lifespan(app):
    await asyncio.to_thread(runtime.load, runtime.profile)
    try:
        yield
    finally:
        runtime.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
)


@app.get("/api/health")
async def health():
    installed = await asyncio.to_thread(
        lambda: [p for p in LLMS if runtime.installed(p)]
    )
    return dict(
        ready=runtime.ready,
        profile=runtime.profile,
        profiles=list(LLMS),
        installed=installed,
        voices=runtime.tts.voices if runtime.tts else VOICES,
        tts=runtime.tts is not None,
        error=runtime.error,
        provider="cpu",
    )


@app.get("/api/metrics")
async def metrics():
    return runtime.metrics()


@app.get("/api/agents")
async def agents():
    return AGENTS


@app.get("/api/voices")
async def voices():
    return runtime.tts.voices if runtime.tts else []


@app.get("/api/profiles")
async def profiles():
    return {k: v[0] for k, v in LLMS.items()}


@app.post("/api/profile")
async def profile(request: Profile):
    if request.name not in LLMS:
        raise HTTPException(400, "Unknown profile")
    if not await asyncio.to_thread(runtime.installed, request.name):
        raise HTTPException(409, "Download the profile before switching.")
    if runtime.active or runtime.busy:
        raise HTTPException(409, "End the current session first.")
    runtime.busy = True
    try:
        await asyncio.to_thread(runtime.load, request.name)
        if runtime.error:
            raise HTTPException(503, runtime.error)
    finally:
        runtime.busy = False
    return {"profile": runtime.profile}


@app.post("/api/tts")
async def synthesize(request: Synthesis):
    if runtime.active:
        raise HTTPException(409, "Close the active conversation first.")
    if runtime.busy or not runtime.tts:
        raise HTTPException(
            503, "Speech model unavailable. Complete the model download."
        )
    voice = request.voice or runtime.tts.voices[0]
    if not any(x.isalnum() for x in request.text) or voice not in runtime.tts.voices:
        raise HTTPException(400, "Check voice and text.")
    runtime.busy = True
    try:
        audio = await asyncio.to_thread(
            runtime.synth, request.text.strip(), voice, request.speed
        )
        return Response(wav(audio), media_type="audio/wav")
    finally:
        runtime.busy = False


async def reply(ws, settings, history, prompt):
    # Backpressure prevents the synthesizer from running many sentences ahead.
    queue = asyncio.Queue(maxsize=3)

    async def speak():
        while (phrase := await queue.get()) is not None:
            clean = phrase.translate(str.maketrans("", "", "*#_`"))
            if any(x.isalnum() for x in clean):
                pcm = await asyncio.to_thread(
                    runtime.synth, clean, settings.voice, settings.speed
                )
                await ws.send_bytes(pcm)

    answer = ""
    pending = ""
    try:
        await ws.send_json({"type": "user", "text": prompt})
        async with asyncio.TaskGroup() as group:
            group.create_task(speak())
            async for token in runtime.language.stream(
                context(settings.agent, history, prompt)
            ):
                answer += token
                pending += token
                await ws.send_json({"type": "delta", "text": token})
                phrase, pending = split_phrase(pending)
                if phrase:
                    await queue.put(phrase)
            if pending.strip():
                await queue.put(pending.strip())
            await queue.put(None)
        if not answer.strip():
            raise RuntimeError("Empty model response")
        history.append((prompt, answer))
        del history[:-8]
        await ws.send_json({"type": "done"})
    except Exception:
        logger.exception("Inference failed")
        with contextlib.suppress(Exception):
            await ws.send_json(
                {
                    "type": "error",
                    "text": "Inference failed. Check the local service and try again.",
                }
            )


@app.websocket("/ws/conversation")
async def conversation(ws: WebSocket):
    origin = ws.headers.get("origin")
    if origin and urlparse(origin).hostname not in ("localhost", "127.0.0.1"):
        await ws.close(code=1008)
        return
    await ws.accept()
    if not runtime.ready or runtime.active:
        await ws.send_json(
            {
                "type": "error",
                "text": runtime.error
                or "Voice server busy. Close other sessions and retry.",
            }
        )
        await ws.close()
        return
    runtime.active = True
    task = None
    history = []
    settings = Settings(voice=runtime.tts.voices[0])
    listener = None

    async def cancel():
        nonlocal task
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            task = None

    try:
        while True:
            packet = await ws.receive()
            if packet["type"] == "websocket.disconnect":
                break
            if packet.get("bytes") is not None:
                if len(packet["bytes"]) != 1024:
                    raise ValueError()
                if listener is None:
                    listener = await asyncio.to_thread(
                        Listener, runtime.asr, settings.silence
                    )
                events = await asyncio.to_thread(listener.accept, packet["bytes"])
            else:
                data = json.loads(packet["text"])
                if not isinstance(data, dict):
                    raise ValueError()
                kind = data.get("type")
                if kind == "config":
                    cfg = Settings.model_validate(data)
                    if cfg.agent not in AGENTS or cfg.voice not in runtime.tts.voices:
                        raise ValueError()
                    if cfg.agent != settings.agent:
                        await cancel()
                        history.clear()
                    if cfg.silence != settings.silence:
                        listener = None
                    settings = cfg
                    continue
                if kind == "reset_audio":
                    listener = None
                    continue
                if kind == "interrupt":
                    events = [("interrupt", "")]
                elif (
                    kind == "text"
                    and isinstance(data.get("text"), str)
                    and 0 < len(data["text"].strip()) <= 650
                ):
                    listener = None
                    events = [("final", data["text"].strip())]
                else:
                    raise ValueError()
            for kind, text in events:
                if kind == "interrupt":
                    await cancel()
                if kind == "final" and text:
                    await cancel()
                    task = asyncio.create_task(reply(ws, settings, history, text))
                else:
                    await ws.send_json(
                        {"type": "partial" if kind == "final" else kind, "text": text}
                    )
    except (ValidationError, ValueError):
        await ws.send_json(
            {"type": "error", "text": "Invalid audio frame or conversation settings."}
        )
        await ws.close(code=1008)
    except WebSocketDisconnect:
        pass
    finally:
        await cancel()
        runtime.active = False


if (ROOT / "frontend/dist").is_dir():
    app.mount("/", StaticFiles(directory=ROOT / "frontend/dist", html=True), name="web")
