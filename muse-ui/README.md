# Muse GUI on the Pixel 3a

This GTK 3 screen runs on native Debian with Phoc and the existing Muse Gadget service. It provides a conversation, touch keyboard, status, and an optional voice button. It opens a new Muse side chat each time it starts. It sends text through the SDK's local socket and has no token of its own. Pair the gadget before testing replies. For the optional call service, see [native voice setup](voice/README.md). Camera is outside this screen.

This setup runs the panel as `musepanel` with group access to the Muse chat socket. The upstream SDK runs its remote commands as `musegadget`. With voice enabled, only the active local panel may request microphone capture. The DRM shim is specific to the tested Pixel kernel and a single DSI panel. It only fills in the page-flip CRTC when it can identify one connected built-in panel. Disable the virtual connector as in the native console guide before handing ownership of the panel to Phoc.

With the [native Debian and Muse setup](../PIXEL3A-DEBIAN-MUSE.md) working, copy these source files to the Pixel and run the following from that directory.

```sh
sudo apt-get install --no-install-recommends python3-gi-cairo python3-evdev wlopm
if ! id musepanel >/dev/null 2>&1; then
    sudo useradd --system --create-home --home-dir /var/lib/muse-panel --shell /bin/bash musepanel
fi
cc -Wall -Wextra -Werror -O2 -shared -fPIC $(pkg-config --cflags libdrm) \
  pixel_drm_compat.c -o pixel_drm_compat.so -ldrm -ldl
sudo install -d -m 0755 /opt/muse-ui
sudo install -m 0644 muse_ui.py pixel_scene.py pixel_power.py /opt/muse-ui/
sudo install -m 0644 pixel_drm_compat.so /opt/muse-ui/pixel_drm_compat.so
sudo install -m 0644 pixel-muse-ui.service /etc/systemd/system/pixel-muse-ui.service
sudo install -d /etc/systemd/system/pixel-muse-ui.service.d
sudo install -m 0644 voice/panel-user.conf /etc/systemd/system/pixel-muse-ui.service.d/user.conf
sudo install -m 0644 79-pixel-muse-power.rules /etc/udev/rules.d/
sudo tee /etc/systemd/system/pixel-muse-ui.service.d/drm.conf <<'UNIT'
[Service]
UnsetEnvironment=LD_PRELOAD
ExecStart=
ExecStart=/usr/bin/dbus-run-session -- /usr/bin/env LD_PRELOAD=/opt/muse-ui/pixel_drm_compat.so /usr/bin/phoc -E "/usr/bin/env -u LD_PRELOAD /usr/bin/python3 /opt/muse-ui/muse_ui.py"
UNIT
sudo udevadm control --reload-rules
for path in /sys/class/input/event*/device/name; do
    if grep -Eqx 'qpnp_pon|gpio-keys' "$path"; then
        event=$(basename "$(dirname "$(dirname "$path")")")
        sudo udevadm trigger --action=add --subsystem-match=input --sysname-match="$event"
    fi
done
sudo udevadm settle --timeout=5
sudo systemctl daemon-reload
sudo systemctl stop kmsconvt@tty1.service
sudo systemctl start pixel-muse-ui
```

Starting the GUI takes over tty1 and ends its text console session. Without the kiosk drop-in, the service is started on demand. To return to the console from SSH, run `sudo systemctl start kmsconvt@tty1.service`. SSH, Wi-Fi and the Muse daemon remain available while switching the front end.

## Start Muse automatically

The tested kiosk uses the 20-pixel KMSCON service only as a fallback. The UI removes its Close button and rearms the next native Debian boot after the Muse window maps. Install the kiosk drop-in and the rearm helper on the native root:

```sh
sudo install -m 0755 pixel-muse-rearm /usr/local/sbin/pixel-muse-rearm
sudo install -m 0644 pixel-muse-kiosk.conf /etc/systemd/system/pixel-muse-ui.service.d/kiosk.conf
sudo systemctl daemon-reload
sudo systemctl disable kmsconvt@tty1.service
sudo systemctl add-wants multi-user.target pixel-muse-ui.service
sudo systemctl stop kmsconvt@tty1.service
sudo systemctl start pixel-muse-ui.service
sudo test -f /.boot-once
```

If the DRM or application startup fails, KMSCON is the service fallback. For a known-good boot regardless of slot B, enter Fastboot and use the project's recovery script to select slot A. SSH stays available as an administrative path while Muse owns the display.

The Pixel Bluetooth bridge may start before Android initializes its Bluetooth HAL. Install `distro/halium/pixel-muse-ble-ready.conf` as `/etc/systemd/system/pixel-muse-ble.service.d/ready.conf` to wait for the HAL and retry failed bridge starts.

## Physical power button

In kiosk mode, a short press of the Pixel's physical power button blanks the built-in panel. The next short press wakes it back to the same Muse window. The GUI, network, paired Muse service and conversation remain active while the panel is off. This is display power management and leaves the system awake. Hold the power button for about 1.2 seconds to open a **Power** menu with **Restart**, **Power off**, and **Cancel**. Release when the menu appears. Restart and Power off each require a second tap to confirm. The kernel’s forced-restart behavior remains available for a much longer hold.

Install `python3-evdev` and `wlopm` on native Debian if missing. This deployment adds a udev rule granting the voice-enabled kiosk account `musepanel` read access to the Pixel's chassis-key event devices `qpnp_pon` and `gpio-keys`. The rule does not grant direct access to the touchscreen or headset event devices.

```sh
sudo apt-get install --no-install-recommends python3-evdev wlopm
sudo install -m 0644 muse_ui.py pixel_power.py /opt/muse-ui/
sudo install -m 0644 79-pixel-muse-power.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
for name in /sys/class/input/event*/device/name; do
    if grep -Eqx 'qpnp_pon|gpio-keys' "$name"; then
        event=$(basename "$(dirname "$(dirname "$name")")")
        sudo udevadm trigger --action=add --subsystem-match=input --sysname-match="$event"
    fi
done
sudo udevadm settle --timeout=5
sudo systemctl stop pixel-muse-ui.service
sudo systemctl stop kmsconvt@tty1.service
sudo systemctl start pixel-muse-ui.service
```

If the screen toggles but the phone also suspends or shuts down, check the native logind configuration. This installation already uses `HandlePowerKey=ignore` and `HandlePowerKeyLongPress=ignore`. The kiosk handles a short key press itself, and its helper uses `wlopm` to target the built-in `DSI-1` output. The kiosk log at `/var/log/pixel-muse-ui.log` should report `Muse hardware keys ready` for both devices. See [physical volume buttons](voice/README.md#physical-volume-buttons) for the volume service and verification.

The updated deployment was verified by reading the physical power key and by toggling the panel off and back on. The user also confirmed both physical button presses brought the same Muse screen back. Startup with the rule after a fresh reboot has not been replayed since this change.

## Coco pixel-art interface

The Coco theme draws its logo and woodland companion in `pixel_scene.py` onto a 96 × 72 Cairo surface, then scales it with nearest-neighbor filtering. It needs no sprite packs, video, or additional compositor. On the Pixel, install `python3-gi-cairo` and copy `pixel_scene.py` beside `muse_ui.py` in `/opt/muse-ui/`.

The small dot beside **COCO** is green when the local Muse Gadget daemon confirms it has a registered session with Muse. Gray means the check is pending. Pink means the Muse connection is unavailable, even if the Wi-Fi row still shows a network. The kiosk checks the daemon's `muse_name` socket operation on wake and every 15 seconds while visible. The check sends no chat message and pauses while the panel is off.

If the Muse daemon can list the account's VM but logs an HTTP 502 when opening its WebSocket, try opening the paired chat in the official Muse app. A suspended VM can produce this error. Leave the app open while the gadget retries, which can take about a minute. [Muse SDK workaround](https://github.com/facebookincubator/muse-gadget-sdk/pull/715)

The scene blinks while idle, shows a small chat cue as you type, opens a book during a text request, and has separate listening and speaking states during a voice call. The keyboard opens from the composer and the scene becomes smaller when the transcript is visible. Volume feedback still appears in the status line.

The speaking state uses only a short-lived timestamp from the voice adapter, written when non-silent reply audio is queued for playback. It never writes audio or a transcript to that file. For this animation, deploy the current `voice/pulse_audio.py` and install `voice/activity.conf` as `/etc/systemd/system/pixel-muse-voice.service.d/activity.conf`, then reload systemd. The directory exists only for the duration of the voice unit. If there is no marker, the scene shows the voice call as listening.

### Install the power menu and preserve direct boot

From the `muse-ui/` directory, install the updated GUI and key listener, then the narrowly scoped power-action helper and authorization rule. This assumes the kiosk already uses the local `musepanel` account and the native rearm helper.

```sh
sudo install -m 0644 muse_ui.py pixel_power.py /opt/muse-ui/
sudo install -m 0755 power/pixel-muse-system-power /usr/local/sbin/
sudo install -m 0644 power/pixel-muse-system-power@.service /etc/systemd/system/
sudo install -m 0644 power/51-pixel-muse-system-power.rules /etc/polkit-1/rules.d/
sudo systemctl daemon-reload
sudo systemctl stop pixel-muse-ui.service
sudo systemctl stop kmsconvt@tty1.service
sudo systemctl start pixel-muse-ui.service
```

Both menu actions check for native Debian on slot B and a running kiosk, then arm the next native boot before invoking systemd shutdown. After **Power off**, turn the phone back on with the physical button. As long as slot B stays selected, the phone should boot directly into the Muse GUI. The marker is renewed after a successful kiosk startup. Slot A and the text console remain available for recovery. If the native kiosk fails to start, use SSH or select slot A in Fastboot.

The restart test returned to native Debian with the Muse kiosk, Muse daemon, Bluetooth bridge, and Wi-Fi active. The boot marker was renewed. The power-off action passed the local authorization check; a separate shutdown and cold-start cycle was not performed during that test.

The top strip displays the Pixel's local date and 12-hour clock, for example `Sun, 13 Dec 2026 · 11:45 AM`, followed by battery and network status. Wi-Fi shows the active SSID reported by NetworkManager. `Cell band: —` means the native Debian setup is not reporting an active cellular band.

## Idle screen and battery use

The kiosk blanks the panel after 90 seconds with no touch or typing. It waits for an active voice call, pending text request, or power menu to finish before starting the idle countdown. Press Power briefly to wake it. The sprite stops redrawing and the header pauses its display updates while the screen is dark. Wi-Fi, SSH, and the Muse connection remain available. Audio services start on demand and stop after a call.

Set `MUSE_SCREEN_IDLE_SECONDS` in a `pixel-muse-ui.service.d` drop-in to choose another delay or use `0` to disable automatic blanking. Restart the kiosk after changing the setting. The native kernel supports CPU frequency scaling, and this build uses `schedutil`. System suspend targets are masked on the tested root and resume with Wi-Fi, Bluetooth and the display has not been validated. This setting saves display power without putting the whole phone to sleep. Power off from the power menu for the lowest power use.

Voice reply text appears in the [caption panel](voice/README.md#captions-for-spoken-replies) when Muse supplies it.

The idle timeout was verified on the Pixel. Phoc reported the panel off while the kiosk, Muse service, and SSH were still running. Full system suspend and resume are separate tests.

### Heat while the display is off

If the phone gets too hot, disconnect the charger and let it cool before testing again. Use the long-press Power menu to shut down if the phone is responsive. [Google Pixel heat guidance](https://support.google.com/pixelphone/answer/3333708)

With the kiosk idle and the screen blank, compare two CPU samples and check recent kernel messages over SSH. The battery temperature is in tenths of a degree Celsius on this Pixel.

```sh
cat /sys/class/power_supply/battery/temp
top -b -d 2 -n 2 -w 120 | tail -n 30
sudo journalctl -k -b -n 120 --no-pager | grep -F 'msm_ipc_router_bind'
```

On one native slot B boot, Phoc reported `DSI-1 off` while Qualcomm's peripheral manager (`vendor.per_mgr`, process `pm-service`) was busy retrying a rejected IPC router bind. Android `logd` and Debian `systemd-journald` also showed high CPU usage. Wi-Fi became unreachable during a temporary stop attempt, so treat the peripheral manager as a possible connectivity dependency. A fix needs to eliminate the retry and keep Wi-Fi, Bluetooth, Muse text and voice working after a restart and a screen-off idle test.

The [native Android setup](../PIXEL3A-DEBIAN-MUSE.md#5-configure-native-android-startup-and-wi-fi) restores the stock file capability for this executable with a read-only bind mount. On the tested Pixel, `pm-service` then showed `CapEff: 0000000000000400` in `/proc/<pid>/status`. The bind errors stopped, CPU idle rose from about 50% to 97%, and Wi-Fi, Bluetooth and the Muse services came back after reboot.

The battery stayed near 40 °C while charging. During a 100-second unplugged test, Phoc reported `DSI-1 off`, SSH stayed connected, and the battery cooled from 39.5 °C to 36.3 °C. The hottest CPU sensor reached about 42 °C, down from about 65 °C before the fix.
