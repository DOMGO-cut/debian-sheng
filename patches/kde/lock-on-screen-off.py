#!/usr/bin/env python3
import os
import signal
import subprocess
import sys
import time
from gi.repository import Gio, GLib

TARGETS = {"Turn Off Screen", "PowerOff"}
BL_POWER_PATH = "/sys/class/backlight/ktz8866-backlight/bl_power"
BL_BRIGHTNESS_PATH = "/sys/class/backlight/ktz8866-backlight/brightness"
DRM_DPMS_PATH = "/sys/class/drm/card0-DSI-1/dpms"
RUNTIME_DIR = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
SAVED_BL_STATE = os.path.join(RUNTIME_DIR, "lock_saved_brightness")
PD_BUS = "org.kde.Solid.PowerManagement"
PD_PATH = "/org/kde/Solid/PowerManagement/Actions/BrightnessControl"
PD_IFACE = "org.kde.Solid.PowerManagement.Actions.BrightnessControl"
PP_BUS = "org.freedesktop.UPower.PowerProfiles"
PP_PATH = "/org/freedesktop/UPower/PowerProfiles"
PP_IFACE = "org.freedesktop.UPower.PowerProfiles"
POWER_HELPER = "/usr/local/sbin/screen-power-profile"

COLD_LOCK_RENDER_MS = 1350
FADE_OUT_STEPS = 10
FADE_OUT_STEP_MS = 8   # 80ms
FADE_IN_STEPS = 10
FADE_IN_STEP_MS = 8    # 80ms
DEFAULT_BRIGHTNESS = 1331

KWIN_BRIDGE_NAME = "dpms_wake_bridge"
KWIN_BRIDGE_JS = r"""
const connected = new Set();
function hookOutput(out) {
    if (!out || connected.has(out.name)) return;
    connected.add(out.name);
    out.wakeUp.connect(function() {
        callDBus("org.kde.LockOnScreenOff", "/LockBacklight", "org.kde.LockBacklight", "OnWake");
    });
}
function hookAll() {
    const list = workspace.screens;
    for (let i = 0; i < list.length; i++) {
        hookOutput(list[i]);
    }
}
workspace.screensChanged.connect(hookAll);
hookAll();
"""

guard_source_id = 0
pending_off_id = 0
bl_restore_source_id = 0
fade_source_id = 0
wake_wait_source_id = 0
saved_brightness = DEFAULT_BRIGHTNESS
screen_faded_off = False
dpms_is_off = False
greeter_cold_until = 0.0
saved_power_profile = None
last_wake_emit_ts = 0.0
screen_sleep_profile_active = False


def set_screen_sleep_power(enable, sync=False):
    global screen_sleep_profile_active
    if not sync and enable == screen_sleep_profile_active:
        return
    screen_sleep_profile_active = enable
    cmd = ["sudo", "-n", POWER_HELPER, "sleep" if enable else "wake"]
    try:
        if sync:
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
        else:
            proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            GLib.child_watch_add(GLib.PRIORITY_DEFAULT, proc.pid, lambda *_: None)
    except Exception:
        pass


def emit_screen_woke():
    global last_wake_emit_ts
    now = time.monotonic()
    if now - last_wake_emit_ts < 0.8:
        return
    last_wake_emit_ts = now
    try:
        bus.emit_signal(None, "/LockBacklight", "org.kde.LockBacklight", "ScreenWoke", None)
    except Exception:
        pass


def log(msg):
    print(msg, flush=True)


def read_int(path, default=0):
    try:
        return int(open(path).read().strip())
    except Exception:
        return default


def spawn_dpms(mode):
    proc = subprocess.Popen(
        ["kscreen-doctor", "--dpms", mode],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    GLib.child_watch_add(GLib.PRIORITY_DEFAULT, proc.pid, lambda *_: None)


def write_sysfs(path, val):
    try:
        with open(path, "w") as f:
            f.write(str(val))
    except OSError:
        pass


def set_bl_power(val):
    write_sysfs(BL_POWER_PATH, val)


def read_bl_power():
    try:
        return open(BL_POWER_PATH).read().strip()
    except OSError:
        return "0"


def set_brightness(val):
    write_sysfs(BL_BRIGHTNESS_PATH, int(val))


def read_dpms():
    try:
        return open(DRM_DPMS_PATH).read().strip()
    except OSError:
        return "On"


def get_pd_target_brightness():
    """Sync target from PowerDevil slider if user adjusted brightness while awake."""
    try:
        pd_val = bus.call_sync(
            PD_BUS, PD_PATH, PD_IFACE, "brightness",
            None, GLib.VariantType.new("(i)"),
            Gio.DBusCallFlags.NONE, 500, None,
        ).unpack()[0]
        pd_max = bus.call_sync(
            PD_BUS, PD_PATH, PD_IFACE, "brightnessMax",
            None, GLib.VariantType.new("(i)"),
            Gio.DBusCallFlags.NONE, 500, None,
        ).unpack()[0]
        hw_max = read_int("/sys/class/backlight/ktz8866-backlight/max_brightness", 2047)
        if pd_val > 0 and pd_max > 0:
            return max(1, int(round(pd_val * hw_max / pd_max)))
    except Exception:
        pass
    return 0


def load_saved_brightness():
    global saved_brightness
    persisted = read_int(SAVED_BL_STATE, 0)
    if persisted > 0:
        saved_brightness = persisted
        return persisted
    pd_hw = get_pd_target_brightness()
    if pd_hw > 0:
        saved_brightness = pd_hw
        return pd_hw
    return saved_brightness


def save_brightness_state(val):
    global saved_brightness
    if val > 0:
        saved_brightness = val
        try:
            with open(SAVED_BL_STATE, "w") as f:
                f.write(str(val))
        except OSError:
            pass


def get_power_profile():
    try:
        res = sys_bus.call_sync(
            PP_BUS, PP_PATH, "org.freedesktop.DBus.Properties", "Get",
            GLib.Variant("(ss)", (PP_IFACE, "ActiveProfile")),
            GLib.VariantType.new("(v)"), Gio.DBusCallFlags.NONE, 300, None,
        )
        return res.unpack()[0]
    except Exception:
        return None


def set_power_profile(profile):
    if not profile:
        return
    try:
        sys_bus.call(
            PP_BUS, PP_PATH, "org.freedesktop.DBus.Properties", "Set",
            GLib.Variant("(ssv)", (PP_IFACE, "ActiveProfile", GLib.Variant("s", profile))),
            None, Gio.DBusCallFlags.NONE, 500, None, None,
        )
    except Exception:
        pass


def enter_lock_power_saver():
    global saved_power_profile
    cur = get_power_profile()
    if cur and cur != "power-saver":
        saved_power_profile = cur
        set_power_profile("power-saver")


def restore_power_profile():
    global saved_power_profile
    if saved_power_profile:
        set_power_profile(saved_power_profile)
        saved_power_profile = None


def cancel_animations():
    global fade_source_id, wake_wait_source_id
    if fade_source_id:
        GLib.source_remove(fade_source_id)
        fade_source_id = 0
    if wake_wait_source_id:
        GLib.source_remove(wake_wait_source_id)
        wake_wait_source_id = 0


def cancel_pending_off():
    global pending_off_id, bl_restore_source_id
    cancelled = False
    if pending_off_id:
        GLib.source_remove(pending_off_id)
        pending_off_id = 0
        cancelled = True
    if bl_restore_source_id:
        GLib.source_remove(bl_restore_source_id)
        bl_restore_source_id = 0
    return cancelled


def start_fade_in(reason="wake"):
    global fade_source_id, screen_faded_off, dpms_is_off
    cancel_animations()
    screen_faded_off = False
    dpms_is_off = False
    set_screen_sleep_power(False)
    emit_screen_woke()
    tgt = load_saved_brightness()
    if read_bl_power() != "0":
        set_bl_power("0")
    start = read_int(BL_BRIGHTNESS_PATH, 0)
    if start >= tgt:
        set_brightness(tgt)
        return
    log(f"fade_in ({reason}): {start} -> {tgt}")
    step = {"i": 0}

    def tick():
        global fade_source_id
        step["i"] += 1
        t = step["i"] / FADE_IN_STEPS
        eased = 1.0 - ((1.0 - t) ** 3)
        val = int(round(start + (tgt - start) * eased))
        set_brightness(val)
        if step["i"] >= FADE_IN_STEPS:
            set_brightness(tgt)
            fade_source_id = 0
            return False
        return True

    fade_source_id = GLib.timeout_add(FADE_IN_STEP_MS, tick)


def restore_bl_if_aborted():
    global bl_restore_source_id
    bl_restore_source_id = 0
    if not pending_off_id and not fade_source_id:
        if read_dpms() == "On":
            if read_bl_power() != "0" or read_int(BL_BRIGHTNESS_PATH, 0) == 0:
                start_fade_in("aborted")
        elif is_locked(bus):
            set_screen_sleep_power(True)
    return False


def finish_dpms_off(conn):
    global pending_off_id, bl_restore_source_id, dpms_is_off
    pending_off_id = 0
    if not is_locked(conn):
        set_screen_sleep_power(False)
        restore_power_profile()
        start_fade_in("unlocked_before_dpms")
        return False
    log("dpms_off")
    dpms_is_off = True
    spawn_dpms("off")
    set_screen_sleep_power(True)
    if bl_restore_source_id:
        GLib.source_remove(bl_restore_source_id)
    bl_restore_source_id = GLib.timeout_add(1500, restore_bl_if_aborted)
    return False


def greeter_pid():
    res = subprocess.run(["pgrep", "-x", "kscreenlocker_g"], text=True, capture_output=True)
    if res.returncode != 0:
        return None
    lines = res.stdout.strip().splitlines()
    return lines[0] if lines else None


def is_locked(conn):
    return conn.call_sync(
        "org.freedesktop.ScreenSaver",
        "/ScreenSaver",
        "org.freedesktop.ScreenSaver",
        "GetActive",
        None,
        GLib.VariantType.new("(b)"),
        Gio.DBusCallFlags.NONE,
        2000,
        None,
    ).unpack()[0]


def lock_now(conn):
    conn.call(
        "org.freedesktop.ScreenSaver",
        "/ScreenSaver",
        "org.freedesktop.ScreenSaver",
        "Lock",
        None,
        None,
        Gio.DBusCallFlags.NONE,
        5000,
        None,
        None,
    )


def on_wake_signal(source="OnWake"):
    global wake_wait_source_id
    if pending_off_id or fade_source_id:
        return
    if not screen_faded_off and read_int(BL_BRIGHTNESS_PATH, 0) > 0:
        return
    if wake_wait_source_id:
        return

    was_dpms_off = dpms_is_off or (read_dpms() != "On")
    set_screen_sleep_power(False)
    emit_screen_woke()
    if read_bl_power() != "0" or was_dpms_off or time.monotonic() < greeter_cold_until:
        set_brightness(0)
        ticks = {"n": 0, "dpms_on": 0, "need_dpms_ticks": 60 if was_dpms_off else 2}

        def wait_panel_on():
            global wake_wait_source_id
            ticks["n"] += 1
            if time.monotonic() < greeter_cold_until:
                if ticks["n"] >= 160:
                    wake_wait_source_id = 0
                    start_fade_in(source + "_cold_cap")
                    return False
                return True
            if read_bl_power() == "0" and not was_dpms_off:
                wake_wait_source_id = 0
                start_fade_in(source)
                return False
            if read_dpms() == "On":
                ticks["dpms_on"] += 1
                if ticks["dpms_on"] >= ticks["need_dpms_ticks"]:
                    wake_wait_source_id = 0
                    start_fade_in(source + "_dpms_on")
                    return False
            if ticks["n"] >= 180:
                wake_wait_source_id = 0
                start_fade_in(source + "_timeout")
                return False
            return True

        wake_wait_source_id = GLib.timeout_add(8, wait_panel_on)
    else:
        set_brightness(0)
        start_fade_in(source)


def on_active_changed(conn, sender, path, iface, signal, params, *_):
    active = params.unpack()[0]
    if active:
        enter_lock_power_saver()
    else:
        cancel_pending_off()
        set_screen_sleep_power(False)
        restore_power_profile()
        if read_dpms() == "On":
            start_fade_in("unlocked")


def start_fade_out_then_powerdown():
    global fade_source_id, screen_faded_off
    cancel_animations()
    enter_lock_power_saver()
    cur = read_int(BL_BRIGHTNESS_PATH, 0)
    if cur > 0:
        save_brightness_state(cur)
    else:
        cur = load_saved_brightness()
    if read_bl_power() != "0" or cur == 0:
        set_brightness(0)
        set_bl_power("4")
        screen_faded_off = True
        return

    log(f"fade_out: {cur} -> 0")
    step = {"i": 0}

    def tick():
        global fade_source_id, screen_faded_off
        step["i"] += 1
        t = step["i"] / FADE_OUT_STEPS
        val = int(round(cur * ((1.0 - t) ** 2)))
        set_brightness(val)
        if step["i"] >= FADE_OUT_STEPS:
            set_brightness(0)
            set_bl_power("4")
            screen_faded_off = True
            fade_source_id = 0
            return False
        return True

    fade_source_id = GLib.timeout_add(FADE_OUT_STEP_MS, tick)


def on_shortcut(conn, sender, path, iface, signal, params, *_):
    global guard_source_id, pending_off_id, bl_restore_source_id, greeter_cold_until
    action = params.unpack()[1]
    if action not in TARGETS:
        return

    if action == "PowerOff" and (
        pending_off_id
        or fade_source_id
        or screen_faded_off
        or read_dpms() != "On"
        or read_bl_power() != "0"
    ):
        cancel_pending_off()
        if read_dpms() != "On":
            spawn_dpms("on")
            on_wake_signal("second_power_cancel")
        elif time.monotonic() >= greeter_cold_until:
            start_fade_in("second_power_cancel")
        else:
            on_wake_signal("second_power_cancel")
        return

    if guard_source_id:
        GLib.source_remove(guard_source_id)
        guard_source_id = 0

    old_pid = greeter_pid()
    already_locked = is_locked(conn)
    if not already_locked:
        greeter_cold_until = time.monotonic() + 1.10
    start_fade_out_then_powerdown()
    lock_now(conn)

    if action == "PowerOff":
        if pending_off_id:
            GLib.source_remove(pending_off_id)
        fade_ms = FADE_OUT_STEPS * FADE_OUT_STEP_MS
        delay_ms = (fade_ms + 40) if already_locked else max(COLD_LOCK_RENDER_MS, fade_ms + 80)
        pending_off_id = GLib.timeout_add(delay_ms, finish_dpms_off, conn)
    else:
        if bl_restore_source_id:
            GLib.source_remove(bl_restore_source_id)
        bl_restore_source_id = GLib.timeout_add(1500, restore_bl_if_aborted)

    if old_pid is None or already_locked:
        return

    state = {"ticks": 110}

    def retry_if_teardown_blocked():
        global guard_source_id, pending_off_id, greeter_cold_until
        if is_locked(conn):
            guard_source_id = 0
            return False
        cur_pid = greeter_pid()
        if cur_pid is None:
            greeter_cold_until = time.monotonic() + 1.10
            lock_now(conn)
            if action == "PowerOff":
                if pending_off_id:
                    GLib.source_remove(pending_off_id)
                pending_off_id = GLib.timeout_add(COLD_LOCK_RENDER_MS, finish_dpms_off, conn)
            guard_source_id = 0
            return False
        if cur_pid != old_pid:
            guard_source_id = 0
            return False
        state["ticks"] -= 1
        if state["ticks"] <= 0:
            guard_source_id = 0
            return False
        return True

    guard_source_id = GLib.timeout_add(30, retry_if_teardown_blocked)


def on_prepare_for_sleep(conn, sender, path, iface, signal, params, *_):
    if not params.unpack()[0]:
        on_wake_signal("PrepareForSleep")


def install_kwin_wake_bridge():
    js_path = os.path.join(RUNTIME_DIR, "dpms_wake_bridge.js")
    with open(js_path, "w") as f:
        f.write(KWIN_BRIDGE_JS)
    try:
        bus.call_sync(
            "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "unloadScript",
            GLib.Variant("(s)", (KWIN_BRIDGE_NAME,)), None, Gio.DBusCallFlags.NONE, 1000, None,
        )
    except Exception:
        pass
    try:
        sid = bus.call_sync(
            "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "loadScript",
            GLib.Variant("(ss)", (js_path, KWIN_BRIDGE_NAME)), GLib.VariantType.new("(i)"),
            Gio.DBusCallFlags.NONE, 2000, None,
        ).unpack()[0]
        bus.call_sync(
            "org.kde.KWin", f"/Scripting/Script{sid}", "org.kde.kwin.Script", "run",
            None, None, Gio.DBusCallFlags.NONE, 2000, None,
        )
    except Exception as e:
        log(f"install_kwin_wake_bridge failed: {e}")


DBUS_XML = """
<node>
  <interface name="org.kde.LockBacklight">
    <method name="OnWake"/>
    <signal name="ScreenWoke"/>
  </interface>
</node>
"""


def handle_method_call(conn, sender, path, iface, method, params, invocation):
    if method == "OnWake":
        on_wake_signal("OnWake")
        invocation.return_value(None)


def cleanup_and_exit(*_):
    set_screen_sleep_power(False, sync=True)
    restore_power_profile()
    if screen_faded_off or read_int(BL_BRIGHTNESS_PATH, 0) == 0:
        set_bl_power("0")
        set_brightness(load_saved_brightness())
    sys.exit(0)


signal.signal(signal.SIGTERM, cleanup_and_exit)
signal.signal(signal.SIGINT, cleanup_and_exit)

bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
sys_bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
node_info = Gio.DBusNodeInfo.new_for_xml(DBUS_XML)
bus.register_object("/LockBacklight", node_info.interfaces[0], handle_method_call, None, None)
Gio.bus_own_name_on_connection(bus, "org.kde.LockOnScreenOff", Gio.BusNameOwnerFlags.NONE, None, None)

if read_dpms() == "On" and read_bl_power() == "0" and read_int(BL_BRIGHTNESS_PATH, 0) == 0:
    set_brightness(load_saved_brightness())
if read_dpms() == "On":
    set_screen_sleep_power(False, sync=True)

install_kwin_wake_bridge()
bus.signal_subscribe(
    "org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
    "/org/freedesktop/DBus", "org.kde.KWin", Gio.DBusSignalFlags.NONE,
    lambda *a: GLib.timeout_add(500, lambda: (install_kwin_wake_bridge(), False)[1]),
)
bus.signal_subscribe(
    None, "org.kde.kglobalaccel.Component", "globalShortcutPressed",
    "/component/org_kde_powerdevil", None, Gio.DBusSignalFlags.NONE, on_shortcut,
)
bus.signal_subscribe(
    None, "org.freedesktop.ScreenSaver", "ActiveChanged",
    "/ScreenSaver", None, Gio.DBusSignalFlags.NONE, on_active_changed,
)
sys_bus.signal_subscribe(
    "org.freedesktop.login1", "org.freedesktop.login1.Manager", "PrepareForSleep",
    "/org/freedesktop/login1", None, Gio.DBusSignalFlags.NONE, on_prepare_for_sleep,
)
GLib.MainLoop().run()
