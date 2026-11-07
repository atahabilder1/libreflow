"""Typing text into the focused window with xdotool."""

from __future__ import annotations

import logging
import queue
import re
import subprocess
import threading
import time

log = logging.getLogger(__name__)

_NO_SPACE_BEFORE = re.compile(r"[.,!?;:)\]}।]")


class Typer:
    """Types chunks strictly one after another.

    Whisper hands us text segment by segment. Starting a new xdotool process
    for each segment without waiting makes long dictation come out with the
    letters of two segments interleaved, so everything goes through a queue.
    """

    def __init__(self, delay_ms: int = 20):
        self.delay_ms = delay_ms
        self._queue: queue.Queue[str] = queue.Queue()
        self._pending = 0
        self._last_done = 0.0
        self._lock = threading.Lock()
        threading.Thread(target=self._run, name="typer", daemon=True).start()

    def type(self, text: str) -> None:
        if not text:
            return
        with self._lock:
            self._pending += 1
        self._queue.put(text)

    def busy(self, grace: float = 0.6) -> bool:
        """True while we are typing (plus a short grace period, since key events
        reach the listener with a small delay). Used to tell our own synthetic
        keystrokes apart from the user's."""
        with self._lock:
            return self._pending > 0 or time.monotonic() - self._last_done < grace

    def _run(self) -> None:
        while True:
            text = self._queue.get()
            try:
                subprocess.run(
                    ["xdotool", "type", "--clearmodifiers", "--delay", str(self.delay_ms), text],
                    check=False,
                )
            except OSError as e:
                log.error("xdotool failed: %s", e)
            finally:
                with self._lock:
                    self._pending -= 1
                    self._last_done = time.monotonic()


def active_window() -> str | None:
    try:
        out = subprocess.run(
            ["xdotool", "getactivewindow"], capture_output=True, text=True, timeout=1
        ).stdout.strip()
        return out or None
    except (OSError, subprocess.TimeoutExpired):
        return None


def needs_leading_space(continuing: bool, text: str) -> bool:
    """When a new dictation continues where the last one stopped, separate the
    two with a space, unless the new text starts with punctuation."""
    return continuing and bool(text) and not _NO_SPACE_BEFORE.match(text)
