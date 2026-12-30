"""Optional reference engine. Only preparation may contact the model hub."""

import os
import sys
import threading

from .assets import MODELS
from .speech import pcm16


class Pocket:
    voices = ("alba", "marius")

    def __init__(self, prepare=False):
        os.environ["HF_HOME"] = str(MODELS / "hub")
        os.environ["HF_HUB_OFFLINE"] = "0" if prepare else "1"
        import torch
        from pocket_tts import TTSModel

        torch.set_num_threads(3)
        self.net = TTSModel.load_model().to("cpu")
        self.states = {
            name: self.net.get_state_for_audio_prompt(name) for name in self.voices
        }
        self.lock = threading.Lock()

    def synth(self, text, voice, speed):
        from scipy.signal import resample_poly

        with self.lock:
            x = (
                self.net.generate_audio(self.states[voice], text)
                .detach()
                .cpu()
                .numpy()
                .reshape(-1)
            )
        return pcm16(resample_poly(x, 24000, round(self.net.sample_rate * speed)))


if __name__ == "__main__" and sys.argv[1:] == ["prepare"]:
    Pocket(True)
    (MODELS / "hub/pocket.ready").touch()
