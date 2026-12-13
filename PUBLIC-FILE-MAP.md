# Public project map

Start with the [installation tutorial](PIXEL3A-DEBIAN-MUSE.md). This map shows where to find the source and setup instructions for each part of the build.

| Path | Purpose |
|---|---|
| `README.md` | Supported starting point, features verified on the test phone, and links to installation and porting |
| `PIXEL3A-DEBIAN-MUSE.md` | Native Debian provisioning, Pixel-specific hardware, SDK pairing, kiosk setup and porting |
| `PUBLIC-RECOVERY.md`, `recover-pixel.sh`, `check-boot.sh` | Slot recovery instructions, guarded Fastboot helper and parameterized SSH status check |
| `distro/halium/make-standalone-trial.py` | Creates the trial boot image using the owner's own Droidian slot B backup |
| `distro/halium/build-kmscon`, `kmscon-zero-crtc.patch` | Build and patch for the Pixel's text console |
| `distro/halium/pixel-native-android*` | Private Android container image setup and native systemd service |
| `distro/halium/pixel-native-wlan*` | Slot B firmware mount sources, Wi-Fi trigger and boot ordering |
| `distro/halium/pixel-native-console-display*` | Releases the built-in display from Android's compositor |
| `distro/halium/pixel-muse-ble*` | Bluebinder systemd integration. The bridge itself is obtained from upstream. |
| `muse-ui/muse_ui.py`, `pixel_scene.py` | GTK chat and original Cairo pixel art |
| `muse-ui/pixel_drm_compat.c` | Display event compatibility layer for the tested Pixel kernel and one active panel |
| `muse-ui/pixel_power.py`, `79-pixel-muse-power.rules`, `power/` | Physical-button logic, narrowly scoped input rules and confirmed local shutdown/restart |
| `muse-ui/pixel-muse-ui.service`, `pixel-muse-kiosk.conf`, `pixel-muse-rearm` | Native kiosk service, automatic startup and rearming of the next boot |
| `muse-ui/voice/` | On-demand SDK voice call, PulseAudio and echo cancellation, saved volume and local authorization |
| `.gitignore` | Keeps device state, build artifacts and backups out of working copies |
| `THIRD-PARTY.md` | Upstream projects and license review notes |

Some names are shared by multiple deployment stages. The `pixel-muse-ui.service` unit runs the GTK GUI. The SDK installs `musegadget.service` separately. The native phone uses `/opt/muse-ui` and `/opt/musegadget` for those installed components. Its `/var/lib/musegadget` contains private runtime information and must not be copied into a repository.
