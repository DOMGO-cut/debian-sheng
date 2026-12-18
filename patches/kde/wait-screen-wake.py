#!/usr/bin/env python3
"""Wait without polling for the display to wake or the lock screen to unlock."""

import signal
import sys
from gi.repository import Gio, GLib

DPMS_PATH = "/sys/class/drm/card0-DSI-1/dpms"
BL_POWER_PATH = "/sys/class/backlight/ktz8866-backlight/bl_power"


def read_stripped(path, default=""):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return default


def screen_is_on():
    return read_stripped(DPMS_PATH) == "On" and read_stripped(BL_POWER_PATH) == "0"


def is_screen_locked(bus):
    try:
        res = bus.call_sync(
            "org.freedesktop.ScreenSaver",
            "/ScreenSaver",
            "org.freedesktop.ScreenSaver",
            "GetActive",
            None,
            GLib.VariantType.new("(b)"),
            Gio.DBusCallFlags.NONE,
            500,
            None,
        )
        return bool(res.unpack()[0])
    except Exception:
        return True


def main():
    signal_only = "--signal-only" in sys.argv[1:]
    loop = GLib.MainLoop()

    def quit_loop(*_):
        if loop.is_running():
            loop.quit()

    signal.signal(signal.SIGTERM, quit_loop)
    signal.signal(signal.SIGINT, quit_loop)

    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    bus.signal_subscribe(
        None,
        "org.kde.LockBacklight",
        "ScreenWoke",
        "/LockBacklight",
        None,
        Gio.DBusSignalFlags.NONE,
        lambda *_: quit_loop(),
    )
    bus.signal_subscribe(
        None,
        "org.freedesktop.ScreenSaver",
        "ActiveChanged",
        "/ScreenSaver",
        None,
        Gio.DBusSignalFlags.NONE,
        lambda _c, _s, _p, _i, _sig, params, *_: quit_loop() if not params.unpack()[0] else None,
    )

    if not is_screen_locked(bus):
        return 0
    if not signal_only and screen_is_on():
        return 0

    loop.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
