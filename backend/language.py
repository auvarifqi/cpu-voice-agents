"""One local, CPU-only llama.cpp worker with a private loopback port."""

import json
import os
import re
import secrets
import socket
import subprocess
import time
from contextlib import closing

import httpx
import yaml

from .assets import LLMS, MODELS, ROOT, TOOLS

AGENTS = yaml.safe_load((ROOT / "configs/agents.yaml").read_text())


def context(agent, history, prompt):
    # Bound history by turns and UTF-8 bytes, including the next utterance.
    result = []
    remaining = 3200 - len(prompt.encode())
    for pair in reversed(history[-8:]):
        size = sum(len(s.encode()) for s in pair)
        if size > remaining:
            break
        result[:0] = [
            {"role": "user", "content": pair[0]},
            {"role": "assistant", "content": pair[1]},
        ]
        remaining -= size
    return [
        {"role": "system", "content": AGENTS[agent]["prompt"]},
        *result,
        {"role": "user", "content": prompt},
    ]


def split_phrase(text, limit=75):
    # Avoid splitting decimals. Bound wait time for punctuation-free generations.
    boundary = re.search(r"(?<=[.!?])\s+|(?<=,\s)(?=\S)", text)
    if boundary and (boundary.start() >= 16 or text[boundary.start() - 1] != " "):
        end = boundary.end()
    elif len(text) >= limit and " " in text[:limit]:
        end = text.rfind(" ", 0, limit) + 1
    else:
        return "", text
    return text[:end].strip(), text[end:]


class Language:
    def __init__(self, profile, locale="en"):
        self.profile = profile
        self.key = secrets.token_hex(24)
        with closing(socket.socket()) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        args = [
            os.environ.get("LLAMA_SERVER", str(TOOLS / "llama/llama-server")),
            "-m",
            str(MODELS / LLMS[profile][0]),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "-t",
            "4",
            "-c",
            "4096",
            "-np",
            "1",
            "--device",
            "none",
            "-ngl",
            "0",
            "--no-op-offload",
            "--no-kv-offload",
            "--no-webui",
            "--reasoning",
            "off",
            "--jinja",
            "--no-mmproj",
            "--api-key",
            self.key,
        ]
        self.proc = subprocess.Popen(
            args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        self.rate = 0
        self.ttft = 0
        try:
            with httpx.Client(timeout=1, trust_env=False) as client:
                for _ in range(450):
                    if self.proc.poll() is not None:
                        raise RuntimeError(
                            "llama-server exited. Check its version and model files."
                        )
                    try:
                        ready = client.get(self.url + "/health").is_success
                    except httpx.HTTPError:
                        ready = False
                    if ready:
                        self.prime(locale)
                        return
                    time.sleep(0.2)
            raise RuntimeError("Timed out loading llama.cpp.")
        except BaseException:
            self.close()
            raise

    def prime(self, locale):
        # Refresh the cached prompt without loading a second language model.
        self.locale = locale
        with httpx.Client(timeout=60, trust_env=False) as client:
            client.post(
                self.url + "/v1/chat/completions",
                headers={"Authorization": "Bearer " + self.key},
                json={
                    "messages": context("assistant_id", [], "Halo")
                    if locale == "id"
                    else context("assistant", [], "Hello"),
                    "max_tokens": 1,
                    "cache_prompt": True,
                    "chat_template_kwargs": {"enable_thinking": False},
                },
            ).raise_for_status()

    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()

    async def stream(self, messages):
        params = {
            "messages": messages,
            "stream": True,
            "max_tokens": 96,
            "cache_prompt": True,
            "temperature": 0.1
            if self.profile == "fast" or self.locale == "id"
            else 0.7,
            "chat_template_kwargs": {"enable_thinking": False},
            "seed": 42,
        }
        start = time.monotonic()
        first = True
        async with httpx.AsyncClient(timeout=60, trust_env=False) as client:
            async with client.stream(
                "POST",
                self.url + "/v1/chat/completions",
                json=params,
                headers={"Authorization": "Bearer " + self.key},
            ) as r:
                r.raise_for_status()
                async for line in r.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        break
                    data = json.loads(payload)
                    timing = data.get("timings", {})
                    if timing.get("predicted_per_second"):
                        self.rate = timing["predicted_per_second"]
                    for choice in data.get("choices", []):
                        token = choice["delta"].get("content")
                        if token:
                            if first:
                                self.ttft = time.monotonic() - start
                                first = False
                            yield token
