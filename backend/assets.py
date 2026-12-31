"""Pinned model manifest. No network calls during inference."""

import argparse
import subprocess
import sys
import time
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"
TOOLS = ROOT / ".tools"
ASR = "https://huggingface.co/csukuangfj/sherpa-onnx-streaming-zipformer-en-2023-06-21/resolve/9a65b6ea94c311ca770c2bf895b30f456a22d703"
KOKORO = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1"
)
SPEECH = {
    "silero_vad.onnx": (
        "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models",
        "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6",
    ),
    "tokens.txt": (
        ASR,
        "49e3c2646595fd907228b3c6787069658f67b17377c60aeb8619c4551b2316fb",
    ),
    "encoder-epoch-99-avg-1.int8.onnx": (
        ASR,
        "32c98281c7bd8b63e3e142d007251b37f120572e8fdea9a4f5a79ce22b10ec4f",
    ),
    "decoder-epoch-99-avg-1.onnx": (
        ASR,
        "9da02b77cb08826756ec6a88635f35a40374e4164e7c6359121a9145958a6ceb",
    ),
    "joiner-epoch-99-avg-1.int8.onnx": (
        ASR,
        "831477d390e59a61f1b6a6f763b9903e6c6366ff6034f1ddba613be82637122f",
    ),
}
VOICE = {
    "kokoro-v1.0.int8.onnx": (
        KOKORO,
        "ae315a79b623f244700e4afb9246c46a26066782e049ba174bf3ba433970ee9c",
    ),
    "voices-v1.0.bin": (
        KOKORO,
        "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
    ),
}
WHISPER_URL = "https://huggingface.co/csukuangfj/sherpa-onnx-whisper-base/resolve/bb53ee204431c90d314c1cc08d28d23e5b7927cc"
WHISPER = {
    "whisper/base-decoder.int8.onnx": (
        WHISPER_URL,
        "9759d217388a01b3a4c7c15533201067b48ae819c4daafc8624e64b9409dc02d",
    ),
    "whisper/base-encoder.int8.onnx": (
        WHISPER_URL,
        "0b8fb1304b6109976038efff5ace81720e00386f3ff6b54ee8c75291ca0a1e11",
    ),
    "whisper/base-tokens.txt": (
        WHISPER_URL,
        "b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126",
    ),
}
SUPERTONIC_URL = "https://huggingface.co/Supertone/supertonic-3/resolve/724fb5abbf5502583fb520898d45929e62f02c0b"
SUPERTONIC = {
    "supertonic/onnx/duration_predictor.onnx": (
        SUPERTONIC_URL + "/onnx",
        "c3eb91414d5ff8a7a239b7fe9e34e7e2bf8a8140d8375ffb14718b1c639325db",
    ),
    "supertonic/onnx/text_encoder.onnx": (
        SUPERTONIC_URL + "/onnx",
        "c7befd5ea8c3119769e8a6c1486c4edc6a3bc8365c67621c881bbb774b9902ff",
    ),
    "supertonic/onnx/tts.json": (
        SUPERTONIC_URL + "/onnx",
        "42078d3aef1cd43ab43021f3c54f47d2d75ceb4e75f627f118890128b06a0d09",
    ),
    "supertonic/onnx/unicode_indexer.json": (
        SUPERTONIC_URL + "/onnx",
        "9bf7346e43883a81f8645c81224f786d43c5b57f3641f6e7671a7d6c493cb24f",
    ),
    "supertonic/onnx/vector_estimator.onnx": (
        SUPERTONIC_URL + "/onnx",
        "883ac868ea0275ef0e991524dc64f16b3c0376efd7c320af6b53f5b780d7c61c",
    ),
    "supertonic/onnx/vocoder.onnx": (
        SUPERTONIC_URL + "/onnx",
        "085de76dd8e8d5836d6ca66826601f615939218f90e519f70ee8a36ed2a4c4ba",
    ),
    "supertonic/voice_styles/F1.json": (
        SUPERTONIC_URL + "/voice_styles",
        "bbdec6ee00231c2c742ad05483df5334cab3b52fda3ba38e6a07059c4563dbc2",
    ),
    "supertonic/voice_styles/M1.json": (
        SUPERTONIC_URL + "/voice_styles",
        "e35604687f5d23694b8e91593a93eec0e4eca6c0b02bb8ed69139ab2ea6b0a5b",
    ),
}
SPEECH_BY_LANGUAGE = {
    "en": SPEECH,
    "id": {"silero_vad.onnx": SPEECH["silero_vad.onnx"], **WHISPER},
}
VOICE_BY_LANGUAGE = {"en": VOICE, "id": SUPERTONIC}
LLMS = {
    "balanced": (
        "Qwen3.5-2B-Q4_K_M.gguf",
        "unsloth/Qwen3.5-2B-GGUF/resolve/f6d5376be1edb4d416d56da11e5397a961aca8ae",
        "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223",
    ),
    "fast": (
        "LFM2.5-1.2B-Instruct-Q4_K_M.gguf",
        "LiquidAI/LFM2.5-1.2B-Instruct-GGUF/resolve/8ed288026e23958ad9dfa92d53ed773a8eee7125",
        "b1b3de114215d9507409a662a501a631095a479a419584e8a2ded6304b19b4f5",
    ),
    "quality": (
        "Qwen3.5-4B-Q4_K_M.gguf",
        "unsloth/Qwen3.5-4B-GGUF/resolve/e87f176479d0855a907a41277aca2f8ee7a09523",
        "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4",
    ),
    "reference": (
        "qwen2.5-1.5b-instruct-q4_k_m.gguf",
        "Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/91cad51170dc346986eccefdc2dd33a9da36ead9",
        "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
    ),
}


def assets(profile, language="en"):
    if profile == "reference" and language != "en":
        raise ValueError("The reference profile supports English only.")
    name, path, digest = LLMS[profile]
    return {
        **SPEECH_BY_LANGUAGE[language],
        **({} if profile == "reference" else VOICE_BY_LANGUAGE[language]),
        name: ("https://huggingface.co/" + path, digest),
    }


def checksum(file):
    h = sha256()
    with file.open("rb") as stream:
        for block in iter(lambda: stream.read(2**20), b""):
            h.update(block)
    return h.hexdigest()


def download(file, base, digest):
    if file.exists() and checksum(file) == digest:
        return
    part = file.with_name(file.name + ".part")
    print("Fetching", file.name, flush=True)
    for attempt in range(8):
        result = subprocess.run(
            [
                "curl",
                "-fL",
                "-C",
                "-",
                "--connect-timeout",
                "25",
                "--speed-limit",
                "512",
                "--speed-time",
                "60",
                "-o",
                str(part),
                base + "/" + file.name,
            ],
            check=False,
        )
        if result.returncode == 0:
            break
        if result.returncode in (22, 33) and part.exists():
            part.unlink()
        if attempt == 7:
            result.check_returncode()
        time.sleep(2 + attempt)
    if checksum(part) != digest:
        part.unlink()
        raise ValueError(f"Failed integrity check for {file.name}. Retry the download.")
    part.replace(file)


def prepare(profile, language="en"):
    MODELS.mkdir(exist_ok=True)
    manifest = (
        VOICE_BY_LANGUAGE[language] if profile == "tts" else assets(profile, language)
    )
    for name, (base, digest) in manifest.items():
        (MODELS / name).parent.mkdir(parents=True, exist_ok=True)
        download(MODELS / name, base, digest)
    if profile == "reference" and not (MODELS / "hub/pocket.ready").exists():
        subprocess.run([sys.executable, "-m", "backend.pocket", "prepare"], check=True)
    print(profile, "ready")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("profile", choices=[*LLMS, "tts"], default="balanced", nargs="?")
    p.add_argument("--language", choices=VOICE_BY_LANGUAGE, default="en")
    args = p.parse_args()
    if args.profile == "reference" and args.language == "id":
        p.error("Use PROFILE=balanced for Indonesian.")
    prepare(args.profile, args.language)
