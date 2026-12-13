#!/usr/bin/python3
"""Touch-friendly chat client for the local Muse Gadget service."""
import json
import os
import socket
import subprocess
import threading
import time
import uuid

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_foreign("cairo")
from gi.repository import Gdk, GLib, Gtk, Pango
from pathlib import Path

import cairo
from pixel_scene import WIDTH, HEIGHT, render

BINARY = "/usr/local/bin/musegadget"
MUSE_SOCKET = os.environ.get("MUSEGADGET_SOCKET") or "/run/musegadget/musegadget.sock"
VOICE_UNIT = "pixel-muse-voice.service"
VOICE_INSTALLED = Path("/etc/systemd/system", VOICE_UNIT).is_file()
MAX_MESSAGE = 4096
SPEECH_MARK = Path("/run/pixel-muse-voice-activity/speaking")
CAPTION_FILE = SPEECH_MARK.with_name("caption")


def idle_seconds():
    try:
        return max(0, int(os.environ.get("MUSE_SCREEN_IDLE_SECONDS", "90")))
    except ValueError:
        return 90

CSS = b"""
window, scrolledwindow, textview, textview text { background: #10131e; color: #f4dfda; }
#telemetry { color: #9ed2d1; font-family: monospace; font-size: 11px; font-weight: bold; }
#status { color: #ffd09b; background: #272031; border: 1px solid #765567;
          padding: 5px 10px; border-radius: 4px; font-size: 13px; font-weight: bold; }
entry, button { color: #f6e1e0; background: #222936; background-image: none;
                border: 1px solid #46546c; border-radius: 4px; padding: 5px; min-height: 36px; }
entry { min-width: 80px; }
button:active { background: #455575; }
#caption, #caption text { background: #191d2c; color: #f9e5ce; font-size: 16px; }
#voice { color: #ffb8da; border-color: #98648b; }
#send { background: #a5d9d0; color: #182432; font-weight: bold; border-color: #a5d9d0; }
#keys button { padding: 2px; min-width: 0; min-height: 31px; }
textview { font-size: 15px; }
dialog, dialog box { background: #171c2a; color: #f4dfda; }
#power-actions button { min-height: 43px; }
"""


class MuseWindow(Gtk.Window):
    def __init__(self):
        super().__init__(title="Muse")
        self.kiosk = os.environ.get("MUSE_KIOSK") == "1"
        self.session = str(uuid.uuid4())
        self.pending = None
        self.closing = False
        self.power_dialog = None
        self.voice_active = False
        self.voice_pending = False
        self.shift = False
        self.symbols = False
        self.frame = 0
        self.scene_state = "idle"
        self.has_messages = False
        self.temporary_status_until = 0.0
        self.network_polling = False
        self.muse_connected = None
        self.panel_on = True
        self.panel_changing = False
        self.last_activity = time.monotonic()
        self.idle_limit = idle_seconds()
        self.caption_stamp = None
        self.last_caption = ""
        self.set_default_size(360, 690)
        if os.environ.get("MUSE_FULLSCREEN") == "1":
            self.fullscreen()
        self.connect("destroy", self.on_close)
        self.connect("event", self.on_input_event)

        self.root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=12)
        self.add(self.root)
        head = Gtk.Box(spacing=8)
        self.root.pack_start(head, False, False, 0)
        self.clock = Gtk.Label(xalign=0)
        self.clock.set_name("telemetry")
        head.pack_start(self.clock, True, True, 0)
        self.device = Gtk.Label(xalign=1)
        self.device.set_name("telemetry")
        head.pack_end(self.device, False, False, 0)
        if not self.kiosk:
            head.pack_end(self.button("Close", lambda *_: self.destroy()), False, False, 0)
        network = Gtk.Box(spacing=8)
        self.wifi = Gtk.Label(label="Wi-Fi …", xalign=0)
        self.wifi.set_name("telemetry")
        self.wifi.set_ellipsize(Pango.EllipsizeMode.END)
        self.wifi.set_max_width_chars(25)
        network.pack_start(self.wifi, True, True, 0)
        self.cellular = Gtk.Label(label="Cell band: —", xalign=1)
        self.cellular.set_name("telemetry")
        self.cellular.set_tooltip_text("No active cellular band is reported by this Debian setup.")
        network.pack_end(self.cellular, False, False, 0)
        self.root.pack_start(network, False, False, 0)
        self.update_header()
        GLib.timeout_add_seconds(10, self.update_header)

        self.hero = Gtk.DrawingArea()
        self.hero.set_size_request(-1, 210)
        self.hero.connect("draw", self.draw_scene)
        self.show_muse_connection(None)
        self.root.pack_start(self.hero, True, True, 0)
        self.refresh_network()
        GLib.timeout_add_seconds(15, self.refresh_network)

        self.status = Gtk.Label(label="Ready to chat")
        self.status.set_name("status")
        self.status.set_halign(Gtk.Align.CENTER)
        self.root.pack_start(self.status, False, False, 0)

        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.root.pack_start(self.scroll, True, True, 0)
        self.view = Gtk.TextView(editable=False, cursor_visible=False,
                                 wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                 left_margin=6, right_margin=6,
                                 pixels_above_lines=3)
        self.scroll.add(self.view)
        self.buffer = self.view.get_buffer()
        self.buffer.create_tag("you", foreground="#9ed2d1", weight=700)
        self.buffer.create_tag("muse", foreground="#ffd09b", weight=700)
        self.buffer.create_tag("notice", foreground="#dfa9ca", weight=700)
        self.end = self.buffer.create_mark(None, self.buffer.get_end_iter(), False)

        self.caption_scroll = Gtk.ScrolledWindow()
        self.caption_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.caption_scroll.set_size_request(-1, 96)
        self.caption_view = Gtk.TextView(editable=False, cursor_visible=False,
                                         wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                         left_margin=9, right_margin=9,
                                         top_margin=6, bottom_margin=6)
        self.caption_view.set_name("caption")
        self.caption_scroll.add(self.caption_view)
        self.root.pack_start(self.caption_scroll, False, True, 0)

        row = Gtk.Box(spacing=5)
        self.root.pack_start(row, False, False, 0)
        key_button = self.button("⌨", self.toggle_keyboard)
        key_button.set_tooltip_text("On-screen keyboard")
        row.pack_start(key_button, False, False, 0)
        self.entry = Gtk.Entry(max_length=MAX_MESSAGE, placeholder_text="Ask Coco…")
        self.entry.connect("activate", self.send)
        self.entry.connect("changed", self.note_activity)
        self.entry.connect("button-press-event", self.reveal_keyboard)
        row.pack_start(self.entry, True, True, 0)
        self.send_button = self.button("Send", self.send)
        self.send_button.set_name("send")
        row.pack_start(self.send_button, False, False, 0)
        if VOICE_INSTALLED and self.kiosk:
            self.voice_button = self.button("Voice", self.toggle_voice)
            self.voice_button.set_name("voice")
            row.pack_start(self.voice_button, False, False, 0)
            GLib.timeout_add_seconds(2, self.poll_voice)
        self.keys = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.keys.set_name("keys")
        self.root.pack_start(self.keys, False, False, 0)
        self.make_keys()
        self.show_all()
        self.scroll.hide()
        self.caption_scroll.hide()
        self.keys.hide()
        self.entry.grab_focus()
        self.animation_timer = GLib.timeout_add(200, self.animate)
        print("Muse GUI mapped", self.get_mapped(), flush=True)
        if self.kiosk and self.get_mapped():
            Path("/run/pixel-muse-ui/ready").touch()
            from pixel_power import start_power_key
            start_power_key(self.show_volume, self.show_power_menu, self.panel_changed)
            if self.idle_limit:
                GLib.timeout_add_seconds(2, self.check_idle)

    def button(self, label, handler):
        button = Gtk.Button(label=label, can_focus=False)
        def clicked(widget):
            self.note_activity()
            handler(widget)
        button.connect("clicked", clicked)
        return button

    def note_activity(self, *_):
        self.last_activity = time.monotonic()

    def on_input_event(self, _widget, event):
        if event.type in (Gdk.EventType.BUTTON_PRESS, Gdk.EventType.TOUCH_BEGIN,
                          Gdk.EventType.KEY_PRESS, Gdk.EventType.SCROLL):
            self.note_activity()
        return False

    def panel_changed(self, on):
        self.panel_changing = False
        if self.closing:
            return False
        self.panel_on = on
        if on:
            self.note_activity()
            self.update_header()
            self.show_muse_connection(None)
            self.refresh_network()
            self.hero.queue_draw()
            if self.animation_timer is None:
                self.animation_timer = GLib.timeout_add(200, self.animate)
        elif self.animation_timer is not None:
            GLib.source_remove(self.animation_timer)
            self.animation_timer = None
        return False

    def check_idle(self):
        if self.closing:
            return False
        busy = self.voice_active or self.voice_pending or self.pending is not None or self.power_dialog
        if busy:
            self.note_activity()
        elif (self.panel_on and not self.panel_changing and
              time.monotonic() - self.last_activity >= self.idle_limit):
            from pixel_power import set_panel
            self.panel_changing = True
            def blank():
                try:
                    set_panel(False, self.panel_changed)
                except (OSError, subprocess.SubprocessError) as exc:
                    print(f"Muse idle blank failed: {exc}", flush=True)
                    GLib.idle_add(self.panel_changed, True)
            threading.Thread(target=blank, name="muse-idle-blank", daemon=True).start()
        return True

    def show_caption(self):
        try:
            stamp = CAPTION_FILE.stat().st_mtime_ns
            if stamp == self.caption_stamp:
                return
            text = CAPTION_FILE.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError):
            return
        self.caption_stamp = stamp
        if text == self.last_caption:
            return
        self.last_caption = text
        buffer = self.caption_view.get_buffer()
        buffer.set_text(text)
        self.caption_scroll.set_visible(bool(text))
        self.update_layout()
        if text:
            self.caption_view.scroll_to_iter(buffer.get_end_iter(), 0.0, False, 0.0, 1.0)

    def clear_caption(self):
        self.caption_stamp = None
        self.last_caption = ""
        self.caption_view.get_buffer().set_text("")
        self.caption_scroll.hide()
        self.update_layout()

    def show_power_menu(self):
        if self.closing or self.power_dialog is not None:
            return False
        dialog = Gtk.Dialog(title="Power", transient_for=self, modal=True,
                            destroy_with_parent=True)
        self.power_dialog = dialog
        dialog.set_decorated(False)
        dialog.set_default_size(260, 160)
        box = dialog.get_content_area()
        box.set_spacing(8)
        box.set_border_width(14)
        heading = Gtk.Label(label="Power", xalign=0)
        hint = Gtk.Label(label="Muse opens again on startup.", xalign=0)
        hint.set_line_wrap(True)
        box.pack_start(heading, False, False, 0)
        box.pack_start(hint, False, False, 0)
        choices = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        choices.set_name("power-actions")
        box.pack_start(choices, True, True, 0)
        choices.add(self.button("Restart", lambda *_: self.confirm_power("reboot")))
        choices.add(self.button("Power off", lambda *_: self.confirm_power("poweroff")))
        choices.add(self.button("Cancel", lambda *_: dialog.destroy()))
        dialog.connect("destroy", self.clear_power_dialog)
        dialog.show_all()
        return False

    def clear_power_dialog(self, dialog):
        if self.power_dialog is dialog:
            self.power_dialog = None

    def confirm_power(self, action):
        labels = {"reboot": ("Restart the Pixel?", "Restart now"),
                  "poweroff": ("Power off the Pixel?", "Power off now")}
        title, button = labels[action]
        self.power_dialog.destroy()
        dialog = Gtk.MessageDialog(
            transient_for=self, modal=True, destroy_with_parent=True,
            message_type=Gtk.MessageType.QUESTION, text=title)
        self.power_dialog = dialog
        dialog.format_secondary_text("Any active call will end.")
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button(button, Gtk.ResponseType.ACCEPT)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        dialog.connect("destroy", self.clear_power_dialog)
        dialog.connect("response", self.handle_power_response, action)
        dialog.show_all()

    def handle_power_response(self, dialog, response, action):
        dialog.destroy()
        if response != Gtk.ResponseType.ACCEPT:
            return
        self.status.set_text("Restarting…" if action == "reboot" else "Powering off…")

        def run():
            try:
                result = subprocess.run(
                    ["/usr/bin/systemctl", "--no-ask-password", "--no-block", "start",
                     f"pixel-muse-system-power@{action}.service"],
                    capture_output=True, text=True, timeout=8,
                )
                error = result.stderr if result.returncode else ""
            except (OSError, subprocess.SubprocessError) as exc:
                error = str(exc)
            if error:
                print(f"Muse power action failed: {error.strip()}", flush=True)
                GLib.idle_add(self.status.set_text, "Power action failed. Try again.")

        threading.Thread(target=run, daemon=True).start()

    def update_header(self):
        if not self.panel_on:
            return not self.closing
        self.clock.set_text(time.strftime("%a, %-d %b %Y · %-I:%M %p"))
        try:
            charge = int(Path("/sys/class/power_supply/battery/capacity").read_text())
            self.device.set_text(f"MUSE / {charge}%")
        except (OSError, ValueError):
            self.device.set_text("MUSE / COCO")
        return not self.closing

    def refresh_network(self):
        if self.closing:
            return False
        if not self.panel_on or self.network_polling:
            return True
        self.network_polling = True

        def query():
            connected = False
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                    client.settimeout(2)
                    client.connect(MUSE_SOCKET)
                    # The daemon answers OK only when its registered Muse session is routable.
                    client.sendall(b'{"op":"muse_name"}\n')
                    with client.makefile("rb") as response:
                        reply = json.loads(response.readline(4096))
                    connected = isinstance(reply, dict) and reply.get("ok") is True
            except (OSError, ValueError):
                pass
            GLib.idle_add(self.show_muse_connection, connected)

            label = "Wi-Fi unavailable"
            try:
                output = subprocess.check_output(
                    ["/usr/bin/nmcli", "-t", "--escape", "no", "-f", "IN-USE,SSID",
                     "device", "wifi", "list", "--rescan", "no"],
                    text=True, encoding="utf-8", errors="replace", timeout=3,
                    stderr=subprocess.DEVNULL,
                )
                active = next((line[2:] for line in output.splitlines()
                               if line.startswith("*:")), None)
                label = ("Wi-Fi: " + (active or "Hidden network")
                         if active is not None else "Wi-Fi disconnected")
            except (OSError, subprocess.SubprocessError):
                pass
            GLib.idle_add(self.show_wifi, label)

        threading.Thread(target=query, name="muse-network-status", daemon=True).start()
        return True

    def show_muse_connection(self, connected):
        if self.panel_on and not self.closing:
            self.muse_connected = connected
            label = {None: "Checking Muse connection", True: "Muse connected",
                     False: "Muse connection unavailable"}[connected]
            self.hero.set_tooltip_text(label)
            self.hero.get_accessible().set_description(label)
            self.hero.queue_draw()
        return False

    def show_wifi(self, label):
        self.network_polling = False
        if not self.closing:
            self.wifi.set_text(label)
            self.wifi.set_tooltip_text(label)
        return False

    def animate(self):
        if self.voice_active:
            self.show_caption()
            try:
                speaking = time.time() - SPEECH_MARK.stat().st_mtime < 0.65
            except OSError:
                speaking = False
            state = "speaking" if speaking else "listening"
        elif self.pending is not None:
            state = "reading"
        elif self.entry.get_text():
            state = "chatting"
        else:
            state = "idle"
        changed = state != self.scene_state
        self.scene_state = state
        self.frame += 1
        if changed and time.monotonic() >= self.temporary_status_until and self.voice_active:
            self.status.set_text("Speaking" if state == "speaking" else "Listening")
        if changed or state != "idle" or self.frame % 3 == 0 or self.frame % 24 in (0, 23):
            self.hero.queue_draw()
        return not self.closing

    def draw_scene(self, widget, cr):
        area = widget.get_allocation()
        scale = min(area.width // WIDTH, area.height // HEIGHT, 5)
        if scale < 1:
            return False
        art = render(self.scene_state, self.frame, self.muse_connected)
        cr.save()
        cr.translate((area.width - WIDTH*scale)//2, (area.height - HEIGHT*scale)//2)
        cr.scale(scale, scale)
        cr.set_source_surface(art)
        cr.get_source().set_filter(cairo.FILTER_NEAREST)
        cr.paint()
        cr.restore()
        return False

    def update_layout(self):
        compact = self.has_messages or self.keys.get_visible() or self.caption_scroll.get_visible()
        self.hero.set_size_request(-1, 128 if compact else 210)
        self.root.set_child_packing(self.hero, not self.has_messages, not self.has_messages, 0, Gtk.PackType.START)

    def show_volume(self, percent):
        self.note_activity()
        self.temporary_status_until = time.monotonic() + 2.5
        self.status.set_text(f"Volume {percent}%")
        GLib.timeout_add(2500, self.restore_status)
        return False

    def restore_status(self):
        if not self.closing and time.monotonic() >= self.temporary_status_until:
            if self.voice_active:
                self.status.set_text("Speaking" if self.scene_state == "speaking" else "Listening")
            elif self.pending is not None:
                self.status.set_text("Reading your message…")
            else:
                self.status.set_text("Ready to chat")
        return False

    def reveal_keyboard(self, *_):
        self.keys.show()
        self.update_layout()
        return False

    def toggle_keyboard(self, *_):
        self.keys.set_visible(not self.keys.get_visible())
        self.update_layout()

    def make_keys(self):
        for child in self.keys.get_children():
            child.destroy()
        rows = ("1234567890", "@#$%&*()-", "_+=!?.,/:") if self.symbols else (
            "qwertyuiop", "asdfghjkl", "zxcvbnm,.")
        for letters in rows:
            line = Gtk.Box(spacing=3, homogeneous=True)
            for char in letters:
                key = char.upper() if self.shift else char
                line.add(self.button(key, lambda _, value=key: self.insert(value)))
            self.keys.add(line)
        controls = Gtk.Box(spacing=4)
        for label, action in (
            ("ABC" if self.symbols else "123", self.change_layout),
            ("Shift", self.toggle_shift), ("Space", lambda: self.insert(" ")),
            ("⌫", self.backspace),
        ):
            controls.pack_start(self.button(label, lambda _, fn=action: fn()), True, True, 0)
        self.keys.add(controls)
        self.keys.show_all()

    def change_layout(self):
        self.symbols = not self.symbols
        self.make_keys()

    def toggle_shift(self):
        self.shift = not self.shift
        self.make_keys()

    def backspace(self):
        selection = self.entry.get_selection_bounds()
        if selection:
            self.entry.delete_text(*selection)
        else:
            pos = self.entry.get_position()
            if pos:
                self.entry.delete_text(pos - 1, pos)

    def insert(self, value):
        selection = self.entry.get_selection_bounds()
        if selection:
            self.entry.delete_text(*selection)
        pos = self.entry.get_position()
        self.entry.insert_text(value, pos)
        self.entry.set_position(pos + len(value))
        if self.shift and not self.symbols:
            self.shift = False
            self.make_keys()

    def append(self, label, message, tag):
        if not self.has_messages:
            self.has_messages = True
            self.scroll.show()
            self.update_layout()
        self.buffer.insert_with_tags_by_name(self.buffer.get_end_iter(), label + "\n", tag)
        self.buffer.insert(self.buffer.get_end_iter(), message + "\n\n")
        # Limit retained visible history on the phone.
        count = self.buffer.get_char_count()
        if count > 38000:
            self.buffer.delete(self.buffer.get_start_iter(), self.buffer.get_iter_at_offset(count - 34000))
        self.view.scroll_mark_onscreen(self.end)

    def send(self, *_):
        message = self.entry.get_text().strip()
        if not message or self.pending is not None:
            return
        try:
            proc = subprocess.Popen(
                [BINARY, "send-user-msg", "--session-id", self.session, "--wait", "90", "-"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace",
            )
        except OSError:
            self.status.set_text("Muse Gadget could not start.")
            return
        self.pending = proc
        self.clear_caption()
        self.entry.set_text("")
        self.send_button.set_sensitive(False)
        self.keys.hide()
        self.status.set_text("Reading your message…")
        self.append("You", message, "you")

        def wait_for_reply():
            try:
                output, error = proc.communicate(message, timeout=100)
            except subprocess.TimeoutExpired:
                proc.kill()
                output, error = proc.communicate()
            GLib.idle_add(self.reply, output.strip(), error.strip(), proc.returncode)

        threading.Thread(target=wait_for_reply, daemon=True).start()

    def reply(self, output, error, code):
        if self.closing:
            return
        self.pending = None
        self.send_button.set_sensitive(True)
        if output and code in (0, 3):
            self.append("Coco", output, "muse")
        if code == 0:
            self.status.set_text("Ready")
        elif code == 3:
            self.status.set_text("Muse didn’t finish in time.")
        else:
            message = (error or output or "No response from the Muse service.")[-1000:]
            self.status.set_text("Check pairing and the Muse service.")
            self.append("Muse unavailable", message, "notice")

    def toggle_voice(self, *_):
        if self.voice_pending:
            return
        action = "stop" if self.voice_active else "start"
        if action == "start":
            self.clear_caption()
        self.voice_pending = True
        self.voice_button.set_sensitive(False)
        self.status.set_text("Ending voice call…" if action == "stop" else "Starting voice call…")

        def run():
            try:
                result = subprocess.run(
                    ["/usr/bin/systemctl", "--no-ask-password", action, VOICE_UNIT],
                    capture_output=True, text=True, timeout=18,
                )
                error = result.stderr.strip() if result.returncode else ""
            except (OSError, subprocess.SubprocessError) as exc:
                error = str(exc)
            GLib.idle_add(self.voice_action_done, action, error)

        threading.Thread(target=run, daemon=True).start()

    def voice_action_done(self, action, error):
        if not self.closing:
            self.voice_pending = False
            self.voice_button.set_sensitive(True)
            if error:
                self.status.set_text("Voice call could not be changed.")
                self.append("Voice", error[-600:], "notice")
            else:
                self.voice_active = action == "start"
                self.voice_button.set_label("End call" if self.voice_active else "Voice")
                self.status.set_text("Voice call running" if self.voice_active else "Voice call ended")
        return False

    def poll_voice(self):
        if self.closing:
            return False
        if self.voice_pending:
            return True
        try:
            status = subprocess.run(
                ["/usr/bin/systemctl", "is-active", VOICE_UNIT],
                capture_output=True, text=True, timeout=0.5,
            ).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return True
        active = status in {"active", "activating"}
        if active != self.voice_active:
            self.voice_active = active
            self.voice_button.set_label("End call" if active else "Voice")
            if status == "failed":
                self.status.set_text("Voice could not connect. Check the service log.")
            else:
                self.status.set_text("Voice call running" if active else "Voice call ended")
        return True

    def on_close(self, *_):
        self.closing = True
        if self.pending is not None and self.pending.poll() is None:
            self.pending.terminate()
        Gtk.main_quit()


def main():
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS)
    screen = Gdk.Screen.get_default()
    if screen is None:
        raise SystemExit("A graphical session is required.")
    Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    MuseWindow()
    Gtk.main()


if __name__ == "__main__":
    main()
