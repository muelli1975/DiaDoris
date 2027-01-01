"""Play the existing 48 kHz stereo mix through PortAudio's default device."""

import numpy as np
from .audio import RATE


class Playback:
    def __init__(self, path, start):
        import sounddevice as sd

        self.samples = np.memmap(path, dtype="<i2", mode="r").reshape(-1, 2)
        self.cursor = min(len(self.samples), round(start * RATE))
        self.first_dac = None

        def supply(out, frames, timing, status):
            if self.first_dac is None:
                self.first_dac = timing.outputBufferDacTime
            count = min(frames, len(self.samples) - self.cursor)
            out[:count] = self.samples[self.cursor : self.cursor + count]
            out[count:] = 0
            self.cursor += count

        try:
            self.stream = sd.OutputStream(
                channels=2, samplerate=RATE, dtype="int16", callback=supply
            )
            self.stream.start()
        except Exception:
            if hasattr(self, "stream"):
                self.stream.close()
            self.samples._mmap.close()
            raise

    def elapsed(self):
        return (
            max(0, self.stream.time - self.first_dac)
            if self.first_dac is not None
            else 0
        )

    def close(self):
        self.stream.abort()
        self.stream.close()
        self.samples._mmap.close()
