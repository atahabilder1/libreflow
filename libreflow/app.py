"""Ties hotkeys, recording, transcription, typing and the overlay together.

All state changes happen on the GTK main loop: the key listener and the audio
callback only post events to it. Decoding runs on a worker thread so the
overlay keeps animating while Whisper works.
"""

from __future__ import annotations

import logging
import os
import signal
import threading
import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from libreflow import hotkeys  # noqa: E402
from libreflow.config import Config  # noqa: E402
from libreflow.recorder import SAMPLE_RATE, Recorder, tail_is_quiet  # noqa: E402
from libreflow.transcriber import Transcriber  # noqa: E402
from libreflow.typer import Typer, active_window, needs_leading_space  # noqa: E402

log = logging.getLogger(__name__)

MIN_DURATION = 0.3  # seconds; shorter recordings are almost always accidental


class App:
    def __init__(self, cfg: Config, transcriber: Transcriber):
        self.cfg = cfg
        self.transcriber = transcriber
        self.hotkeys = {h.keycode: h for h in cfg.hotkeys}
        self.recorder = Recorder(device=cfg.microphone, on_level=self._on_level)
        self.typer = Typer(cfg.typing_delay_ms)

        self.overlay = None
        if cfg.overlay:
            from libreflow.overlay import Overlay

            self.overlay = Overlay()

        self.pending_key = None      # hotkey down, hold delay not reached yet
        self.pending_timer = None
        self.active_key = None       # hotkey currently held while recording
        self.recording = False
        self.language = "en"
        self.tail_timer = None       # running after release, until speech stops
        self.tail_start = 0
        self.tail_deadline = 0.0
        self.session = 0

        # For auto-spacing consecutive dictations in the same window.
        self.last_window = None
        self.user_acted = True

    # -- input events (main loop) ---------------------------------------

    def on_key(self, keycode: int, pressed: bool) -> bool:
        hotkey = self.hotkeys.get(keycode)

        if hotkey is None:
            if pressed:
                if not self.typer.busy():
                    self.user_acted = True
                if self.pending_key is not None:
                    # e.g. Alt+Tab: the hotkey was part of a shortcut.
                    self._cancel_pending()
            return False

        if pressed:
            if self.recording and self.active_key is None and self.tail_timer:
                # pressed again during the release tail: keep the same recording
                GLib.source_remove(self.tail_timer)
                self.tail_timer = None
                self.active_key = keycode
            elif self.pending_key is None and self.active_key is None and not self.recording:
                self.pending_key = keycode
                self.recorder.start()
                self.pending_timer = GLib.timeout_add(
                    int(hotkey.hold * 1000), self._hold_reached, keycode
                )
            return False

        # released
        if self.pending_key == keycode:
            self._cancel_pending()
            if keycode == hotkeys.CAPS_LOCK:
                hotkeys.tap_caps_lock()
        elif self.active_key == keycode:
            self.active_key = None
            self.tail_start = len(self.recorder.rms_history())
            self.tail_deadline = time.monotonic() + self.cfg.release_tail
            self.tail_timer = GLib.timeout_add(50, self._tail_tick)
        return False

    def on_click(self, _button: int) -> bool:
        if not self.typer.busy():
            self.user_acted = True
        return False

    # -- recording lifecycle ----------------------------------------------

    def _hold_reached(self, keycode: int) -> bool:
        self.pending_timer = None
        if self.pending_key != keycode:
            return False
        self.pending_key = None
        self.active_key = keycode
        self.recording = True
        self.language = self.hotkeys[keycode].language
        self.session += 1
        if self.overlay:
            self.overlay.show_near_pointer()
        log.debug("recording (%s)", self.language)
        return False

    def _cancel_pending(self) -> None:
        if self.pending_timer:
            GLib.source_remove(self.pending_timer)
            self.pending_timer = None
        self.pending_key = None
        if not self.recording:
            self.recorder.stop()

    def _tail_tick(self) -> bool:
        quiet = tail_is_quiet(
            self.recorder.rms_history(), self.tail_start, self.cfg.quiet_chunks
        )
        if not quiet and time.monotonic() < self.tail_deadline:
            return True
        self.tail_timer = None
        self._finish()
        return False

    def _finish(self) -> None:
        self.recording = False
        audio = self.recorder.stop()
        threading.Thread(
            target=self._transcribe,
            args=(audio, self.language, self.session),
            name="transcribe",
            daemon=True,
        ).start()

    def _on_level(self, level: float) -> None:
        # called from the audio thread
        if self.recording and self.overlay:
            GLib.idle_add(self.overlay.wave.push, level)

    # -- transcription (worker thread) ---------------------------------------

    def _transcribe(self, audio, language: str, session: int) -> None:
        try:
            duration = len(audio) / SAMPLE_RATE
            if duration < MIN_DURATION:
                return

            window = active_window()
            continuing = (
                self.cfg.auto_space
                and window is not None
                and window == self.last_window
                and not self.user_acted
            )

            typed = False
            for text in self.transcriber.transcribe(audio, language):
                if typed:
                    text = " " + text
                elif needs_leading_space(continuing, text):
                    text = " " + text
                self.typer.type(text)
                typed = True

            if typed:
                self.last_window = window
                self.user_acted = False
            log.info("dictation: %.1fs of audio", duration)
        except Exception:
            log.exception("transcription failed")
        finally:
            GLib.idle_add(self._done, session)

    def _done(self, session: int) -> bool:
        if self.overlay and session == self.session and not self.recording:
            GLib.timeout_add(300, self._hide, session)
        return False

    def _hide(self, session: int) -> bool:
        if session == self.session and not self.recording:
            self.overlay.hide()
        return False


def run(cfg: Config) -> int:
    if os.environ.get("XDG_SESSION_TYPE") == "wayland":
        log.error("LibreFlow needs an X11 session (Wayland isn't supported yet).")
        return 1
    if not os.environ.get("DISPLAY"):
        log.error("DISPLAY is not set; is an X session running?")
        return 1

    transcriber = Transcriber(cfg)
    app = App(cfg, transcriber)

    uses_caps = hotkeys.CAPS_LOCK in app.hotkeys
    if uses_caps:
        hotkeys.disable_caps_lock()

    def listener():
        try:
            hotkeys.listen(
                lambda code, pressed: GLib.idle_add(app.on_key, code, pressed),
                lambda button: GLib.idle_add(app.on_click, button),
            )
        except Exception:
            log.exception("key listener stopped")
            GLib.idle_add(Gtk.main_quit)

    threading.Thread(target=listener, name="hotkeys", daemon=True).start()

    for sig in (signal.SIGINT, signal.SIGTERM):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, Gtk.main_quit)

    keys = ", ".join(f"{h.key} -> {h.language}" for h in cfg.hotkeys)
    log.info("Ready. Hold a key and speak (%s).", keys)
    try:
        Gtk.main()
    finally:
        if uses_caps:
            hotkeys.restore_caps_lock()
    return 0
