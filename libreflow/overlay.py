"""The small floating sound-wave pill shown while recording."""

from __future__ import annotations

import math

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

CSS = b"""
#libreflow-overlay {
    background-color: rgba(18, 18, 24, 0.88);
    border-radius: 17px;
    border: 1px solid rgba(255, 255, 255, 0.08);
}
"""


class Wave(Gtk.DrawingArea):
    """Rounded bars that ripple outward from the centre.

    The newest loudness value drives the middle bar and older values move
    outward, so the shape "spreads" while you talk. Bars rise quickly and
    fall slowly, which reads as smooth motion rather than flicker.
    """

    BARS = 15
    BAR_W = 3.0
    GAP = 2.6

    def __init__(self):
        super().__init__()
        width = int(self.BARS * self.BAR_W + (self.BARS - 1) * self.GAP) + 2
        self.set_size_request(width, 22)
        self.half = self.BARS // 2
        self.history = [0.0] * (self.half + 1)
        self.shown = [0.0] * self.BARS
        self.phase = 0.0
        self._tick_id = None
        self.connect("draw", self._draw)
        self.connect("map", self._start)
        self.connect("unmap", self._stop)

    def push(self, level: float) -> None:
        self.history = (self.history + [min(max(level, 0.0), 1.0)])[-(self.half + 1):]

    def reset(self) -> None:
        self.history = [0.0] * (self.half + 1)
        self.shown = [0.0] * self.BARS
        self.queue_draw()

    def _start(self, *_):
        if self._tick_id is None:
            self._tick_id = GLib.timeout_add(16, self._tick)

    def _stop(self, *_):
        if self._tick_id is not None:
            GLib.source_remove(self._tick_id)
            self._tick_id = None

    def _tick(self):
        self.phase += 0.12
        for i in range(self.BARS):
            d = abs(i - self.half)
            target = self.history[-1 - d] * (1.0 - 0.55 * (d / self.half) ** 1.5)
            # faint idle shimmer so it never looks frozen
            target = max(target, 0.06 + 0.04 * math.sin(self.phase + i * 0.7))
            rate = 0.45 if target > self.shown[i] else 0.18
            self.shown[i] += (target - self.shown[i]) * rate
        self.queue_draw()
        return True

    def _draw(self, widget, cr):
        width = widget.get_allocated_width()
        height = widget.get_allocated_height()
        mid = height / 2
        total = self.BARS * self.BAR_W + (self.BARS - 1) * self.GAP
        x0 = (width - total) / 2 + self.BAR_W / 2

        grad = cairo.LinearGradient(0, 0, width, 0)
        grad.add_color_stop_rgba(0.0, 0.48, 0.64, 1.00, 0.95)
        grad.add_color_stop_rgba(0.5, 0.70, 0.60, 1.00, 1.00)
        grad.add_color_stop_rgba(1.0, 0.78, 0.52, 0.98, 0.95)
        cr.set_source(grad)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_width(self.BAR_W)

        usable = height - self.BAR_W - 1
        for i, level in enumerate(self.shown):
            x = x0 + i * (self.BAR_W + self.GAP)
            h = max(0.5, level * usable) / 2
            cr.move_to(x, mid - h)
            cr.line_to(x, mid + h)
        cr.stroke()
        return False


class Overlay(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.set_name("libreflow-overlay")
        self.set_keep_above(True)
        self.set_accept_focus(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)

        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        self.wave = Wave()
        box = Gtk.Box()
        box.set_margin_top(6)
        box.set_margin_bottom(6)
        box.set_margin_start(16)
        box.set_margin_end(16)
        box.pack_start(self.wave, False, False, 0)
        self.add(box)

    def show_near_pointer(self) -> None:
        self.wave.reset()
        self._place()
        self.show_all()
        self._place()  # GTK can restore a hidden popup's old position on show

    def _place(self) -> None:
        """Just above and to the right of the mouse pointer, flipped as needed
        to stay on the pointer's monitor."""
        display = Gdk.Display.get_default()
        _, nat = self.get_preferred_size()
        w, h = max(nat.width, 100), max(nat.height, 30)
        _, px, py = display.get_default_seat().get_pointer().get_position()
        geom = display.get_monitor_at_point(px, py).get_geometry()

        x, y = px + 20, py - h - 20
        if x + w > geom.x + geom.width:
            x = px - w - 20
        if y < geom.y:
            y = py + 24
        x = max(geom.x, min(x, geom.x + geom.width - w))
        y = max(geom.y, min(y, geom.y + geom.height - h))
        self.move(x, y)
