"""Global key and mouse listening via the X RECORD extension.

RECORD lets us observe input without grabbing it, so every other app keeps
receiving keys normally.
"""

from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable

log = logging.getLogger(__name__)

CAPS_LOCK = 66


def listen(on_key: Callable[[int, bool], None], on_click: Callable[[int], None]) -> None:
    """Block forever, calling on_key(keycode, pressed) and on_click(button)."""
    from Xlib import X
    from Xlib import display as xdisplay
    from Xlib.ext import record
    from Xlib.protocol import rq

    dpy = xdisplay.Display()
    if not dpy.has_extension("RECORD"):
        raise RuntimeError("X server has no RECORD extension")

    ctx = dpy.record_create_context(
        0,
        [record.AllClients],
        [{
            "core_requests": (0, 0),
            "core_replies": (0, 0),
            "ext_requests": (0, 0, 0, 0),
            "ext_replies": (0, 0, 0, 0),
            "delivered_events": (0, 0),
            # KeyPress, KeyRelease, ButtonPress
            "device_events": (X.KeyPress, X.ButtonPress),
            "errors": (0, 0),
            "client_started": False,
            "client_died": False,
        }],
    )

    def callback(reply):
        if reply.category != record.FromServer or reply.client_swapped:
            return
        data = reply.data
        while data:
            event, data = rq.EventField(None).parse_binary_value(data, dpy.display, None, None)
            if event.type == X.KeyPress:
                on_key(event.detail, True)
            elif event.type == X.KeyRelease:
                on_key(event.detail, False)
            elif event.type == X.ButtonPress and event.detail in (1, 2, 3):
                on_click(event.detail)  # ignore 4/5 (scroll wheel)

    try:
        dpy.record_enable_context(ctx, callback)
    finally:
        dpy.record_free_context(ctx)


def _xmodmap(*exprs: str) -> None:
    for expr in exprs:
        subprocess.run(["xmodmap", "-e", expr], check=False, stderr=subprocess.DEVNULL)


def disable_caps_lock() -> None:
    """Stop Caps Lock from toggling while it's being used as a push-to-talk key.
    A quick tap still toggles it (we send a real Caps_Lock in that case)."""
    _xmodmap("remove Lock = Caps_Lock", f"keycode {CAPS_LOCK} = Hyper_L")


def restore_caps_lock() -> None:
    _xmodmap(f"keycode {CAPS_LOCK} = Caps_Lock", "add Lock = Caps_Lock")


def tap_caps_lock() -> None:
    subprocess.Popen(["xdotool", "key", "Caps_Lock"])
