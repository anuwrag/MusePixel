"""Read the Pixel's chassis keys without taking ownership from the compositor."""
from contextlib import closing
from pathlib import Path
import subprocess
import threading
import time

from evdev import InputDevice, ecodes
from gi.repository import GLib

PANEL = "DSI-1"
WLOPM = "/usr/bin/wlopm"
VOLUME_FILE = Path("/var/lib/pixel-muse-controls/volume")
VOLUME_UNIT = Path("/etc/systemd/system/pixel-muse-volume@.service")
HOLD_SECONDS = 1.2
PANEL_LOCK = threading.Lock()


def set_panel(on, on_state):
    with PANEL_LOCK:
        subprocess.run([WLOPM, "--on" if on else "--off", PANEL],
                       check=True, timeout=4)
    GLib.idle_add(on_state, on)


def toggle_panel(on_state):
    with PANEL_LOCK:
        status = subprocess.check_output([WLOPM], text=True, timeout=3)
        for line in status.splitlines():
            if line.split() in ([PANEL, "on"], [PANEL, "off"]):
                on = line.split()[1] == "off"
                subprocess.run([WLOPM, "--on" if on else "--off", PANEL],
                               check=True, timeout=4)
                break
        else:
            raise OSError(f"{PANEL} was not reported by Phoc")
    GLib.idle_add(on_state, on)


def adjust_volume(direction, on_volume):
    if not VOLUME_UNIT.is_file():
        return
    subprocess.run(["/usr/bin/systemctl", "--no-ask-password", "start",
                    f"pixel-muse-volume@{direction}.service"], check=True, timeout=5)
    GLib.idle_add(on_volume, VOLUME_FILE.read_text().strip())


class PowerPress:
    def __init__(self, on_hold, on_state):
        self.on_hold = on_hold
        self.on_state = on_state
        self.lock = threading.Lock()
        self.timer = None
        self.pressed = False

    def handle(self, value):
        with self.lock:
            if value == 1 and not self.pressed:
                self.pressed = True
                self.timer = threading.Timer(HOLD_SECONDS, self.held)
                self.timer.daemon = True
                self.timer.start()
                return
            if value != 0 or not self.pressed:
                return
            self.pressed = False
            timer = self.timer
            self.timer = None
        if timer is not None:
            timer.cancel()
            toggle_panel(self.on_state)

    def held(self):
        with self.lock:
            if not self.pressed or self.timer is not threading.current_thread():
                return
            self.timer = None
        try:
            set_panel(True, self.on_state)
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"Muse wake for power menu failed: {exc}", flush=True)
        GLib.idle_add(self.on_hold)

    def cancel(self):
        with self.lock:
            self.pressed = False
            if self.timer:
                self.timer.cancel()
                self.timer = None


def read_keys(device, on_volume, on_hold, on_state):
    print(f"Muse hardware keys ready: {device.name}", flush=True)
    power = PowerPress(on_hold, on_state)
    try:
        for event in device.read_loop():
            if event.type != ecodes.EV_KEY:
                continue
            try:
                if event.code == ecodes.KEY_POWER:
                    power.handle(event.value)
                elif event.value == 1 and event.code in (ecodes.KEY_VOLUMEUP, ecodes.KEY_VOLUMEDOWN):
                    adjust_volume("up" if event.code == ecodes.KEY_VOLUMEUP else "down", on_volume)
            except (OSError, subprocess.SubprocessError) as exc:
                print(f"Muse hardware key action failed: {exc}", flush=True)
    finally:
        power.cancel()


def watch_keys(name, on_volume, on_hold, on_state):
    while True:
        try:
            for entry in Path("/sys/class/input").glob("event*/device/name"):
                if entry.read_text().strip() == name:
                    with closing(InputDevice("/dev/input/" + entry.parent.parent.name)) as device:
                        read_keys(device, on_volume, on_hold, on_state)
        except OSError as exc:
            print(f"Muse {name} keys unavailable: {exc}", flush=True)
        time.sleep(5)


def start_power_key(on_volume, on_hold, on_state):
    for name in ("qpnp_pon", "gpio-keys"):
        threading.Thread(target=watch_keys, args=(name, on_volume, on_hold, on_state),
                         name=f"pixel-{name}", daemon=True).start()
