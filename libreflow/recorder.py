"""Microphone capture.

Recording starts the moment a hotkey goes down (before the hold delay has
passed), so the first word isn't lost. If the press turns out to be a tap,
the buffered audio is simply thrown away.
"""

from __future__ import annotations

import threading
from collections.abc import Callable

import numpy as np

SAMPLE_RATE = 16000
BLOCK = 1600  # 100 ms


class Recorder:
    def __init__(
        self,
        device: str | int | None = None,
        on_level: Callable[[float], None] | None = None,
    ):
        self.device = device
        self.on_level = on_level
        self._stream = None
        self._chunks: list[np.ndarray] = []
        self._rms: list[float] = []
        self._lock = threading.Lock()

    @property
    def active(self) -> bool:
        return self._stream is not None

    def start(self) -> None:
        if self._stream is not None:
            return
        import sounddevice as sd

        with self._lock:
            self._chunks = []
            self._rms = []
        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            blocksize=BLOCK,
            device=self.device,
            callback=self._callback,
        )
        self._stream.start()

    def _callback(self, indata, frames, time_info, status) -> None:
        chunk = indata[:, 0].copy()
        rms = float(np.sqrt(np.mean(chunk**2)))
        with self._lock:
            self._chunks.append(chunk)
            self._rms.append(rms)
        if self.on_level:
            self.on_level(min(1.0, rms * 15))

    def rms_history(self) -> list[float]:
        with self._lock:
            return list(self._rms)

    def stop(self) -> np.ndarray:
        """Close the mic and return everything recorded since start()."""
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        with self._lock:
            chunks, self._chunks, self._rms = self._chunks, [], []
        if not chunks:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(chunks)


def tail_is_quiet(rms: list[float], since: int, quiet_chunks: int) -> bool:
    """Decide whether the speaker has gone quiet after releasing the key.

    `rms` is the loudness of every 100 ms chunk so far and `since` is how many
    chunks there were when the key was released. "Quiet" is judged relative to
    this recording's own background noise and speaking level, so it works the
    same with a loud headset or a distant webcam mic.
    """
    if len(rms) - since < quiet_chunks or len(rms) < 5:
        return False
    noise = float(np.percentile(rms, 15))
    speech = float(np.percentile(rms, 90))
    threshold = noise + 0.25 * (speech - noise)
    return all(r < threshold for r in rms[-quiet_chunks:])
