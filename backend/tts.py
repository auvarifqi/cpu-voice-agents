import argparse
from pathlib import Path

from .speech import Kokoro, wav


def main():
    p = argparse.ArgumentParser(description="Synthesize a local 24 kHz WAV with Kokoro")
    p.add_argument("--text", required=True)
    p.add_argument("--voice", default="af_heart")
    p.add_argument("--speed", type=float, default=1.0)
    p.add_argument("--output", type=Path, default=Path("speech.wav"))
    a = p.parse_args()
    if not 0.7 <= a.speed <= 1.3 or not a.text.strip():
        p.error("Provide text and a speed between 0.7 and 1.3")
    a.output.write_bytes(wav(Kokoro().synth(a.text, a.voice, a.speed)))
    print(a.output)


if __name__ == "__main__":
    main()
