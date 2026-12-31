import argparse
from pathlib import Path

from .speech import Kokoro, wav


def main():
    p = argparse.ArgumentParser(description="Synthesize a local 24 kHz WAV offline")
    p.add_argument("--text", required=True)
    p.add_argument("--language", choices=["en", "id"], default="en")
    p.add_argument("--voice")
    p.add_argument("--speed", type=float, default=1.0)
    p.add_argument("--output", type=Path, default=Path("speech.wav"))
    a = p.parse_args()
    if not 0.7 <= a.speed <= 1.3 or not a.text.strip():
        p.error("Provide text and a speed between 0.7 and 1.3")
    if a.language == "id":
        from .indonesian import Supertonic

        engine = Supertonic()
    else:
        engine = Kokoro()
    if a.voice and a.voice not in engine.voices:
        p.error("Choose a voice from " + ", ".join(engine.voices))
    a.output.write_bytes(
        wav(engine.synth(a.text, a.voice or engine.voices[0], a.speed))
    )
    print(a.output)


if __name__ == "__main__":
    main()
