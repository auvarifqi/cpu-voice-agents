import asyncio
import io
import wave
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend import app as api
from backend.assets import LLMS, assets
from backend.language import context, split_phrase
from backend.speech import pcm16, wav


def test_manifests():
    assert len(LLMS) == 4
    for p in LLMS:
        for name, (base, sha) in assets(p).items():
            assert (
                name and base.startswith("https://") and len(bytes.fromhex(sha)) == 32
            )


def test_wav_header_and_clipping():
    samples = pcm16(np.array([-1.8, 0.0, 1.5]))
    with wave.open(io.BytesIO(wav(samples))) as f:
        assert f.getframerate() == 24000 and f.getnchannels() == 1
        assert np.frombuffer(f.readframes(3), dtype="<i2").tolist() == [
            -32767,
            0,
            32767,
        ]


def test_context():
    past = [(str(i), "ok") for i in range(11)]
    messages = context("assistant", past, "next")
    assert len(messages) == 18 and messages[1]["content"] == "3"
    assert len(context("coach", [("a" * 3200, "b")], "hey")) == 2
    assert "English conversation coach" in context("coach", [], "hey")[0]["content"]


def test_boundaries():
    assert split_phrase("It costs 3.5 dollars. Next") == (
        "It costs 3.5 dollars.",
        "Next",
    )
    assert split_phrase("A partial")[0] == ""
    assert split_phrase("word " * 18)[0]
    assert split_phrase("Tell me more! Yes") == ("Tell me more!", "Yes")


class FakeLanguage:
    def __init__(self):
        self.proc = SimpleNamespace(poll=lambda: None)
        self.inputs = []

    async def stream(self, messages):
        self.inputs.append(messages)
        yield "Here is a test. "
        if messages[-1]["content"] == "slow":
            await asyncio.sleep(15)
        yield "Done."


@pytest.fixture
def service(monkeypatch):
    monkeypatch.setenv("VELA_LANGUAGE", "en")
    monkeypatch.delenv("VELA_TTS_ONLY", raising=False)
    r = api.Runtime()
    r.language = FakeLanguage()
    r.asr = object()
    r.tts = SimpleNamespace(
        voices=["af_heart", "bf_emma"], synth=lambda *args: b"\x00\x00" * 1200
    )
    monkeypatch.setattr(api, "runtime", r)
    monkeypatch.setattr(r, "load", lambda name: None)
    monkeypatch.setattr(r, "close", lambda: None)
    monkeypatch.setattr(r, "installed", lambda name, locale=None: name == "balanced")
    with TestClient(api.app) as client:
        yield client, r


def test_api(service):
    client, _ = service
    assert client.get("/api/health").json()["ready"]
    assert client.post("/api/tts", json={"text": "..."}).status_code == 400
    assert client.post("/api/tts", json={"text": "Hello"}).content.startswith(b"RIFF")
    assert (
        client.post("/api/tts", json={"text": "Hi", "voice": "invalid"}).status_code
        == 400
    )
    assert client.post("/api/tts", json={"text": "Hi", "speed": 0}).status_code == 422
    assert client.post("/api/profile", json={"name": "quality"}).status_code == 409


def get_answer(ws, msg):
    ws.send_json({"type": "text", "text": msg})
    assert ws.receive_json() == {"type": "user", "text": msg}
    audio = []
    while True:
        data = ws.receive()
        if data.get("bytes"):
            audio.append(data["bytes"])
        elif '"done"' in data.get("text", ""):
            break
    assert len(audio) == 2


def test_conversation_and_isolation(service):
    client, r = service
    with client.websocket_connect("/ws/conversation") as ws:
        get_answer(ws, "Hello")
        get_answer(ws, "Again")
        assert len(r.language.inputs[-1]) == 4
        ws.send_json({"type": "config", "agent": "coach", "voice": "bf_emma"})
        get_answer(ws, "Start over")
        assert len(r.language.inputs[-1]) == 2
    assert not r.active


def test_interrupt_cancels_stale_audio(service):
    client, r = service
    with client.websocket_connect("/ws/conversation") as ws:
        ws.send_json({"type": "text", "text": "slow"})
        assert ws.receive_json()["type"] == "user"
        assert ws.receive_json()["type"] == "delta"
        assert ws.receive_bytes()
        ws.send_json({"type": "interrupt"})
        assert ws.receive_json()["type"] == "interrupt"
        get_answer(ws, "New topic")
        assert len(r.language.inputs[-1]) == 2


def test_invalid_pcm(service):
    client, _ = service
    with client.websocket_connect("/ws/conversation") as ws:
        ws.send_bytes(b"bad")
        assert ws.receive_json()["type"] == "error"


def test_foreign_websocket_origin(service):
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect):
        with service[0].websocket_connect(
            "/ws/conversation", headers={"Origin": "https://example.org"}
        ):
            pass


def test_indonesian_pack():
    from backend.indonesian import spoken_text

    pack = assets("balanced", "id")
    assert set(pack) & set(assets("balanced")) == {
        "silero_vad.onnx",
        LLMS["balanced"][0],
    }
    assert "whisper/base-decoder.int8.onnx" in pack
    assert "supertonic/voice_styles/M1.json" in pack
    assert all(len(bytes.fromhex(sha)) == 32 for _, sha in pack.values())
    with pytest.raises(ValueError):
        assets("reference", "id")
    assert (
        spoken_text("Rp50.000 dan Rp 1.100.")
        == "lima puluh ribu rupiah dan seribu seratus rupiah."
    )
    assert (
        spoken_text("17 Agustus 2026") == "tujuh belas Agustus dua ribu dua puluh enam"
    )
    assert spoken_text("2,5 dan 011") == "dua koma lima dan nol satu satu"


def test_indonesian_conversation(service, monkeypatch):
    client, r = service

    def switch(name, locale):
        r.locale = locale
        r.tts.voices = ["F1", "M1"] if locale == "id" else ["af_heart"]

    monkeypatch.setattr(r, "load", switch)
    assert (
        client.post(
            "/api/profile", json={"name": "reference", "language": "id"}
        ).status_code
        == 400
    )
    assert client.post(
        "/api/profile", json={"name": "balanced", "language": "id"}
    ).is_success
    health = client.get("/api/health").json()
    assert health["language"] == "id" and health["voices"] == ["F1", "M1"]
    assert "reference" not in health["profiles"]
    assert list(client.get("/api/agents").json()) == ["assistant"]
    assert (
        client.post("/api/tts", json={"text": "Pagi", "voice": "af_heart"}).status_code
        == 400
    )
    assert client.post(
        "/api/tts", json={"text": "Pagi", "voice": "M1"}
    ).content.startswith(b"RIFF")
    with client.websocket_connect("/ws/conversation") as ws:
        ws.send_json({"type": "config", "agent": "assistant", "voice": "M1"})
        get_answer(ws, "Halo")
        assert "Bahasa Indonesia" in r.language.inputs[-1][0]["content"]
        assert (
            client.post(
                "/api/profile", json={"name": "balanced", "language": "en"}
            ).status_code
            == 409
        )
        ws.send_json({"type": "config", "agent": "coach", "voice": "F1"})
        assert ws.receive_json()["type"] == "error"
    assert client.post(
        "/api/profile", json={"name": "balanced", "language": "en"}
    ).is_success
    assert client.get("/api/voices").json() == ["af_heart"]
