# Native Debian and Muse Gadget on the Pixel 3a

This guide reproduces the working setup on a **Google Pixel 3a, codename `sargo`**, starting from a bootable **Droidian/Halium installation** on that phone. The tested system was Debian 13.8 arm64 with the Droidian `4.9-124-google-sargo` kernel, a KMSCON text login, Wi-Fi, SSH, BlueZ and the Muse Gadget SDK. Debian ran systemd as PID 1. An Android container inside Debian supplied the vendor Wi-Fi and Bluetooth services.

The native boot on slot B is **one-shot**. It runs Debian when armed and returns to Droidian on the next normal reboot unless rearmed. Slot A is the recovery boot. There is no factory reset or userdata format in this guide. We verified the native login, Wi-Fi, SSH, Muse service and Bluetooth LE advertising support. Muse pairing and a text reply were verified on the test phone. You will need your own SDK token and the Muse app. A second-device replay, audible full-duplex conversation, and a separate cold start after shutdown remain unverified.

## 1. Prepare the phone and Mac

- Use an unlocked Pixel 3a that already boots Droidian with Wi-Fi and SSH. This guide starts at that point. For a phone on Android or another OS, first follow the device-specific [Droidian install documentation](https://docs.droidian.org/) and confirm that the recovery boot works. The Pixel 3a XL has different boot files.
- Install [Android Platform Tools](https://developer.android.com/tools/releases/platform-tools) and Python 3 on your workstation. Use a data-capable cable. A USB keyboard and OTG adapter are useful for the first native login before SSH comes up.
- Check the working Droidian slot, distribution, and kernel over SSH. Replace `PIXEL_HOST` in these examples with your own verified hostname or DHCP address.

```sh
ssh droidian@PIXEL_HOST
sudo cat /proc/cmdline | tr ' ' '\n' | grep '^androidboot.slot_suffix='
uname -r
findmnt -no SOURCE,FSTYPE /
nmcli device status
```

If slot A has never been tested, verify it boots before installing anything on B. In Fastboot, check `fastboot getvar product` for `sargo` and `fastboot getvar slot-successful:a` for `yes`. Fastboot is entered by holding Volume Down first, then Power. Verify the boot image, firmware and slot on the actual device. The original phone reported bootloader `b4s4-0.1-5653622`.

## 2. Back up before editing slot B

Back up both boot images, DTBO and vbmeta partitions, the Droidian filesystem, and your application data. Review [slot recovery](PUBLIC-RECOVERY.md) first. Record the partitions of your own phone and use only its original backup. Example on the phone:

```sh
sudo -i
umask 077
install -d -m 0700 /root/pixel-backup
cd /root/pixel-backup
for name in boot_a boot_b dtbo_a dtbo_b vbmeta_a vbmeta_b; do
  test -b "/dev/disk/by-partlabel/$name" || exit 1
  dd if="/dev/disk/by-partlabel/$name" of="$name.img" bs=4M status=progress || exit 1
done
vgcfgbackup -f droidian.vg droidian
sha256sum ./*.img droidian.vg > SHA256SUMS
install -d -m 0700 -o droidian -g "$(id -gn droidian)" /home/droidian/pixel-boot-backup
install -m 0600 -o droidian -g "$(id -gn droidian)" ./*.img droidian.vg SHA256SUMS \
  /home/droidian/pixel-boot-backup/
exit
```

On your computer, from the source checkout:

```sh
umask 077
mkdir -p build/backup
chmod 700 build/backup
scp 'droidian@PIXEL_HOST:pixel-boot-backup/*' build/backup/
(cd build/backup && shasum -a 256 -c SHA256SUMS)
```

On Linux, use `sha256sum -c SHA256SUMS` if `shasum` is unavailable. Keep a second private copy and back up userdata separately.

Copy the images to the Mac over SSH or with an encrypted backup tool. Place the copy of the original, bootable slot B image at `build/backup/boot_b.img` relative to this project. Record and compare SHA-256 checksums on both ends. Keep credentials and state backups private. A root filesystem archive and partition copies are useful recovery artifacts but do not constitute a full disk image. Back up personal files separately.

First test the **unmodified** B boot image and confirm that the phone starts Droidian, reconnects to Wi-Fi and accepts SSH. Slot B must be usable with its own vendor partition and DTBO before using its boot image as a base.

## 3. Build a Debian 13 arm64 root

Run the commands in this section as root on the **Droidian host**. The exact path `/srv/hermes-halium-test` is part of the boot image's contract. Use a new directory. If replaying on the existing phone, preserve the working native root and back it up before provisioning another copy.

Use `debootstrap --variant=minbase` to build the native root.

```sh
R=/srv/hermes-halium-test
test ! -e "$R" || exit 1
debootstrap --variant=minbase --arch=arm64 trixie "$R" https://deb.debian.org/debian
cat > "$R/etc/apt/sources.list" <<'APT'
deb https://deb.debian.org/debian trixie main
deb https://deb.debian.org/debian-security trixie-security main
APT
install -m 0644 /etc/resolv.conf "$R/etc/resolv.conf"
printf '#!/bin/sh\nexit 101\n' > "$R/usr/sbin/policy-rc.d"
chmod 0755 "$R/usr/sbin/policy-rc.d"
unshare --mount --propagation private /bin/sh -ec '
  R=/srv/hermes-halium-test
  mount -t proc proc "$R/proc"
  mount --rbind /dev "$R/dev"
  chroot "$R" apt-get update
  chroot "$R" apt-get -y --no-install-recommends install \
    systemd-sysv systemd-timesyncd sudo openssh-server ca-certificates \
    network-manager wpasupplicant iproute2 iputils-ping kmod dbus libcap2-bin \
    git curl fontconfig fonts-dejavu-core \
    gcc libc6-dev make meson ninja-build pkg-config patch \
    libxkbcommon-dev libudev-dev zlib1g-dev libdrm-dev libfreetype-dev \
    libfontconfig-dev libglib2.0-dev libbluetooth-dev \
    phoc wlopm python3-gi python3-gi-cairo python3-evdev gir1.2-gtk-3.0 \
    polkitd libpam-systemd dbus-user-session pulseaudio pulseaudio-utils alsa-utils libpulse0
'
```

Set up a local login and the Mac's authorized public key. The original account was `droidian`, UID 32011. For a fresh root, give it a new local password interactively. Do not put a password, API token, or Wi-Fi password in this project. Example for the tested account layout:

```sh
chroot "$R" useradd -m -U -u 32011 -s /bin/bash droidian
for group in input render netdev; do
    chroot "$R" getent group "$group" >/dev/null || chroot "$R" groupadd --system "$group"
done
chroot "$R" usermod -aG sudo,input,audio,video,render,netdev droidian
chroot "$R" passwd droidian
install -d -m 0700 -o 32011 -g 32011 "$R/home/droidian/.ssh"
install -m 0600 -o 32011 -g 32011 /home/droidian/.ssh/authorized_keys \
  "$R/home/droidian/.ssh/authorized_keys"
printf 'Pixel3a\n' > "$R/etc/hostname"
printf '127.0.0.1 localhost\n127.0.1.1 Pixel3a\n::1 localhost\n' > "$R/etc/hosts"
printf 'Debian GNU/Linux 13 (native slot B) \\n \\l\n\n' > "$R/etc/issue"
systemctl --root="$R" set-default multi-user.target
systemctl --root="$R" enable ssh NetworkManager
```

The original run reused the SSH host keys of the same physical phone so the Mac could verify it across OS boots. To reproduce that, copy `/etc/ssh/ssh_host_*` to the new root preserving ownership and permissions. For a different physical phone, generate its own keys and verify the fingerprints locally before accepting them.

Copy the known-working NetworkManager profile from the phone to the new root with mode `0600`. A profile bound to an old interface name or MAC may fail. Remove stale `interface-name` and `wifi.mac-address` restrictions if needed and pin `wifi.cloned-mac-address` to the working MAC if you need the same DHCP lease. The original settings were `connection.autoconnect=true` and `wifi.powersave=2`. Use normal DHCP and let NetworkManager manage DNS:

```sh
install -d -m 0700 "$R/etc/NetworkManager/system-connections"
cp -a /etc/NetworkManager/system-connections/. "$R/etc/NetworkManager/system-connections/"
find "$R/etc/NetworkManager/system-connections" -type f -exec chmod 0600 {} +
install -d "$R/etc/NetworkManager/conf.d"
printf '[main]\ndns=default\nrc-manager=file\n' \
  > "$R/etc/NetworkManager/conf.d/90-pixel-native-dns.conf"
```

## 4. Install Halium's Android container packages

Use the working Droidian repository already configured on the source phone. Compute the package plan on Droidian against the **native root's** package database. In the tested run this selected 17 packages including `lxc`, `lxc-android`, `halium-wrappers` and `android-system-google-sargo`. The package plan added packages without removing or replacing the Debian base. Do not substitute the full Droidian desktop stack. That package simulation proposed replacing core Debian packages.

```sh
apt-get -s -o Dir::State::status="$R/var/lib/dpkg/status" \
  --no-install-recommends --no-remove install lxc-android android-system-google-sargo
```

Inspect the plan before continuing. Download the exact `Inst` versions into a fresh directory so APT verifies the downloads against the signed indexes. Do not install these packages on the source OS.

```sh
work=$(mktemp -d)
cd "$work"
apt-get -s -o Dir::State::status="$R/var/lib/dpkg/status" \
  --no-install-recommends --no-remove install lxc-android android-system-google-sargo \
  > plan
awk '/^Inst / {for(i=3;i<=NF;i++) if ($i ~ /^\(/) {v=$i; sub(/^\(/,"",v); print $2 "=" v; break}}' \
  plan > packages.list
test -s packages.list || exit 1
xargs apt-get download < packages.list
install -d "$R/tmp/halium-packages"
install -m 0644 ./*.deb "$R/tmp/halium-packages/"
unshare --mount --propagation private --pid --fork --net /bin/sh -ec '
  R=/srv/hermes-halium-test
  mount -t proc proc "$R/proc"
  chroot "$R" /bin/sh -ec "dpkg -i /tmp/halium-packages/*.deb; dpkg --audit; lxc-start --version"
'
```

The tested container used LXC 6.0.6 and the Sargo Android 9 image from Droidian. Compare `$R/var/lib/lxc/android/config` against the working host's configuration. The tested configs matched. The package puts its own `android-rootfs.img` in the native root. Do not aim the container at the live image.

## 5. Configure native Android startup and Wi-Fi

Copy the project's `distro/halium` directory onto the phone. In the examples, `H` is the absolute path to that copied directory. Check that `vendor_b` and `modem_b` exist and correspond to the working B boot before using the supplied fstab lines.

```sh
H=/absolute/path/to/distro/halium
ls -l /dev/disk/by-partlabel/vendor_b /dev/disk/by-partlabel/modem_b
install -d "$R/vendor" "$R/android/data"
cp -a /android/data/. "$R/android/data/"
if ! grep -q '^/dev/disk/by-partlabel/vendor_b ' "$R/etc/fstab"; then
    cat "$H/pixel-native-wlan.fstab" >> "$R/etc/fstab"
fi

install -m 0755 "$H/pixel-native-android-prepare" "$R/usr/local/sbin/"
install -m 0755 "$H/pixel-native-wlan" "$R/usr/local/sbin/"
install -m 0644 "$H/pixel-native-android.service" "$R/etc/systemd/system/"
install -m 0644 "$H/pixel-native-wlan.service" "$R/etc/systemd/system/"
install -D -m 0644 "$H/pixel-native-wlan-android.conf" \
  "$R/etc/systemd/system/pixel-native-wlan.service.d/android.conf"
systemctl --root="$R" mask android-mount.service lxc.service lxc-net.service
systemctl --root="$R" enable pixel-native-android.service pixel-native-wlan.service
```

Append the fstab lines only once. Both vendor and modem partitions stay read-only. The Android data copy is private to the test root and may contain device settings. Do not publish it. **The vendor mount must allow execution** because Android runs `/vendor/bin/cnss-daemon` and other HAL binaries from it. Keep `noexec` on the modem firmware mount. With `noexec` on vendor, the firmware files were visible but Wi-Fi never became ready. This kernel has the older `icnss` driver built in. Nura's newer ath10k stack uses a different kernel and is outside this procedure.

Keep `nosuid` on the vendor partition. The Android preparation script checks whether the stock `pm-service` binary declares exactly `cap_net_bind_service=ep`. If it does, the script uses a read-only bind mount for that executable inside the container root so the kernel can honor its existing file capability. This lets the peripheral manager register its Qualcomm IPC service. See [heat while the display is off](muse-ui/README.md#heat-while-the-display-is-off) for symptoms and verification.

## 6. Build and configure KMSCON

The working kernel has DRM and VT support but no framebuffer console. Plain `getty@tty1` cannot draw a login prompt by itself. KMSCON renders the console through DRM.

Get the [KMSCON v10.0.4 source](https://github.com/kmscon/kmscon/tree/v10.0.4) and [libtsm v4.8.0](https://github.com/kmscon/libtsm/tree/v4.8.0). Extract KMSCON into `$R/opt/kmscon-build` and libtsm into `$R/opt/kmscon-build/subprojects/libtsm`. On the Mac, use `tar --no-xattrs` to transfer source without AppleDouble files. AppleDouble files named `._*.wrap` broke Meson's wrap parsing in the original build.

```sh
install -m 0644 "$H/kmscon-zero-crtc.patch" "$R/opt/kmscon-build/"
install -m 0755 "$H/build-kmscon" "$R/opt/kmscon-build/"
unshare --mount --propagation private /bin/sh -ec '
  R=/srv/hermes-halium-test
  mount -t proc proc "$R/proc"
  chroot "$R" /opt/kmscon-build/build-kmscon
'
```

The build script installs a separate binary at `/usr/local/bin/kmscon-pixel`. With a fresh root, also install the matching libtsm runtime and the systemd unit from the Meson staging output. The original root already had libtsm from the earlier unpatched KMSCON package.

```sh
out="$R/opt/kmscon-build/installed/usr"
cp -a "$out"/lib/aarch64-linux-gnu/libtsm.so.4* "$R/usr/lib/aarch64-linux-gnu/"
install -m 0644 "$out/lib/systemd/system/kmsconvt@.service" "$R/etc/systemd/system/"
install -d "$R/etc/systemd/system/kmsconvt@tty1.service.d" "$R/var/log/journal"
install -m 0755 "$H/pixel-native-console-display" "$R/usr/local/sbin/"
install -m 0644 "$H/pixel-native-console-display.conf" \
  "$R/etc/systemd/system/kmsconvt@tty1.service.d/zz-native-display.conf"
cat > "$R/etc/systemd/system/kmsconvt@tty1.service.d/pixel.conf" <<'UNIT'
[Service]
ExecStartPre=/bin/sh -ec 'for connector in /sys/class/drm/card*-Virtual-*/status; do if test -e "$connector"; then echo off > "$connector"; fi; done'
ExecStart=
ExecStart=/usr/local/bin/kmscon-pixel --vt=tty1 --no-hwaccel --verbose --font-size=20
UNIT
systemctl --root="$R" disable getty@tty1.service || true
systemctl --root="$R" enable kmsconvt@tty1.service
chroot "$R" /usr/local/bin/kmscon-pixel --version
chroot "$R" dpkg --audit
```

The display fixes address three separate failures:

1. Disable the virtual DRM connector so KMSCON drives only the physical DSI panel.
2. For a page-flip event with CRTC ID zero, the patch acknowledges it only when exactly one display is waiting. This fixed a black screen after a successful mode set.
3. Stop Android's `vendor.hwcomposer-2-2` before KMSCON starts. Android can keep providing Wi-Fi and Bluetooth while KMSCON owns the panel. This worked when applied live. Its boot-time ordering was saved but has yet to be reverified across a reboot.

## 7. Build, arm and boot slot B

On the Mac, from the project directory:

```sh
python3 distro/halium/make-standalone-trial.py
```

This uses the verified stock **Droidian boot B backup from this phone**, keeps its kernel and changes the initramfs only. The script expects the tested Android boot-header layout and a gzip cpio ramdisk. If its checks fail, stop and inspect your image format. Do not flash a boot image generated for another device.

For the first test, the included `standalone-proof.service` can be installed and enabled inside the native root. It records Debian PID 1 and automatically reboots. Leave that proof unit disabled when you want the terminal session to stay up.

From the working Droidian shell, arm the one-shot marker and enter the bootloader:

```sh
sudo touch /srv/hermes-halium-test/.boot-once
sync
sudo systemctl reboot --reboot-argument=bootloader
```

On the Mac, verify the device and the recovery slot before flashing **boot_b**:

```sh
fastboot devices
# Continue only with one connected device and a validated same-device backup.
fastboot getvar product 2>&1 | grep -Eq '^product: *sargo[[:space:]]*$' &&
fastboot getvar slot-successful:a 2>&1 | grep -Eq '^slot-successful:a: *yes[[:space:]]*$' &&
fastboot flash boot_b build/halium-standalone-trial.img &&
fastboot --set-active=b &&
fastboot getvar current-slot &&
fastboot reboot
```

The marker is consumed before Debian becomes the root filesystem. A later normal reboot without a new marker goes back to Droidian. Once the native shell is running, `sudo touch /.boot-once` rearms the next native boot. From Droidian, the corresponding path is `/srv/hermes-halium-test/.boot-once`. If the display appears stuck, try SSH before forcing a restart. An earlier test reached Debian behind the Google logo. If a power restart fails, enter Fastboot and use `./recover-pixel.sh` to select A. Do not erase userdata.

After the boot, verify from the Pixel terminal or over SSH:

```sh
cat /etc/debian_version
ps -p 1 -o comm=
sudo grep -o 'androidboot.slot_suffix=[^ ]*' /proc/cmdline
systemctl is-active pixel-native-android kmsconvt@tty1 ssh
systemctl show pixel-native-wlan -p Result
ip -4 -br addr show wlan0
getent ahostsv4 deb.debian.org
```

Expected results are Debian 13, `systemd` as PID 1, slot `_b`, the Android service and KMSCON active, WLAN service result `success`, and a LAN address on `wlan0`. WLAN is a oneshot unit and may show inactive after succeeding. If SSH works but the logo remains, check the display owner:

```sh
sudo cat /sys/kernel/debug/dri/0/clients
sudo lxc-attach -n android -- /system/bin/getprop init.svc.vendor.hwcomposer-2-2
```

If Hardware Composer owns the panel, use `sudo /usr/local/sbin/pixel-native-console-display` followed by `sudo systemctl restart kmsconvt@tty1`. Restarting KMSCON ends any existing on-device console session. Check the Wi-Fi failure with `sudo journalctl -b -u pixel-native-wlan -u pixel-native-android` and the LXC log at `/var/log/pixel-native-lxc.log`. A working kernel log reports the ICNSS QMI connection and WLAN firmware readiness.

## 8. Install the Muse Linux SDK

Run from the **native Debian** session. The [Muse Linux SDK](https://github.com/facebookincubator/muse-gadget-sdk/tree/main/linux) turns the Pixel into a gadget, with a CLI for chat and voice. It does not install the Muse mobile app or a graphical client. Its paired device can invoke shell and file operations, so give it a dedicated account without administrator privileges.

```sh
sudo useradd --system --create-home --home-dir /var/lib/muse-user --shell /bin/bash musegadget
id musegadget
curl -fLsS https://raw.githubusercontent.com/facebookincubator/muse-gadget-sdk/main/linux/install.sh -o muse-install.sh
less muse-install.sh
sudo install -m 0700 muse-install.sh /root/muse-install.sh
sudo bash /root/muse-install.sh --run-as musegadget --no-pair --yes
```

On a repeat install, skip `useradd` if the account exists and check that it has no sudo access. The SDK installer configures BlueZ and installs the service under `/opt/musegadget`. The service handles its own privileged setup and executes Muse commands with the configured gadget account's permissions. If `systemctl list-jobs` shows that Muse is waiting on `systemd-networkd-wait-online` despite active WLAN, ensure NetworkManager provides the online wait for WLAN. The original run cleared the pending networkd wait with `sudo systemctl stop systemd-networkd-wait-online.service`. The current native root uses NetworkManager for Wi-Fi.

## 9. Bridge Android Bluetooth to BlueZ

This kernel exposes `/dev/vhci` and `/dev/hwbinder`, but omits both the Bluetooth HCI UART and USB HCI drivers. BlueZ alone finds no controller. [Bluebinder](https://github.com/mer-hybris/bluebinder) presents the running Android Bluetooth HAL as a Linux virtual HCI controller.

Fetch and review [Bluebinder](https://github.com/mer-hybris/bluebinder), [libgbinder](https://github.com/mer-hybris/libgbinder) and [libglibutil](https://github.com/sailfishos/libglibutil). The original build used the upstream default branches and staged their runtime files separately. Record the source commits you use so later builds can use the same versions. On native Debian, put the three source directories under a non-root build directory and run:

```sh
work="$HOME/muse-ble-build"
stage="$work/stage"
export PKG_CONFIG_PATH="$stage/usr/lib/pkgconfig"
make -C "$work/libglibutil" -j2 release pkgconfig
make -C "$work/libglibutil" install-dev DESTDIR="$stage"
sed -i "s|=/usr/|=$stage/usr/|" "$PKG_CONFIG_PATH/libglibutil.pc"
make -C "$work/libgbinder" -j2 release pkgconfig
make -C "$work/libgbinder" install-dev DESTDIR="$stage"
sed -i "s|=/usr/|=$stage/usr/|" "$PKG_CONFIG_PATH/libgbinder.pc"
make -C "$work/bluebinder" USE_SYSTEMD=0 CFLAGS="-Wl,-rpath-link,$stage/usr/lib"
sudo install -d -m 0755 /opt/muse-ble/lib
sudo install -m 0755 "$work/bluebinder/bluebinder" /opt/muse-ble/bluebinder
sudo install -m 0644 "$stage/usr/lib/libgbinder.so.1" /opt/muse-ble/lib/libgbinder.so.1
sudo install -m 0644 "$stage/usr/lib/libglibutil.so.1" /opt/muse-ble/lib/libglibutil.so.1
```

Use the included `distro/halium/pixel-muse-ble.service`:

```sh
sudo install -m 0644 pixel-muse-ble.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now pixel-muse-ble.service
sudo systemctl start bluetooth musegadget
bluetoothctl list
bluetoothctl show
sudo musegadget info
```

On the tested Pixel, BlueZ reported a powered controller and five supported advertising instances. Verify the running Android service with:

```sh
sudo lxc-attach -n android -- /system/bin/getprop init.svc.vendor.bluetooth-1-0
systemctl is-active pixel-native-android pixel-muse-ble bluetooth musegadget
```

## 10. Pair and use Muse

1. Get a token from [Muse SDK tokens](https://gadgets.muse.ai/settings/sdk-tokens). Use a trusted network for pairing.
2. In an interactive SSH session or on the Pixel terminal, run `sudo bash /root/muse-install.sh --run-as musegadget`. Enter the token at the hidden prompt. Keep it out of command arguments, chat, logs and shared backups.
3. In the Muse app on another phone, enable **Allow community devices** under **Settings → Devices → Developer mode**. Add the advertised **MuseGadget…** device shown by the installer. Follow the [official pairing instructions](https://github.com/facebookincubator/muse-gadget-sdk/tree/main/linux#set-it-up-with-muse).
4. Run `sudo musegadget info` to confirm pairing, then run `musegadget chat` at the Pixel's login shell. Running that command from SSH displays the chat on your Mac. Test a harmless prompt such as asking for the time or requesting a short text reply.
5. Before using it unattended, verify on a second native boot that SSH, KMSCON, the Android display handoff, BlueZ, the bridge and Muse all return. The touch interface and a text reply were verified on the test device. Audible full-duplex voice still needs hands-on verification.

If pairing fails, check `bluetoothctl show`, `sudo musegadget doctor`, and `sudo journalctl -u musegadget -u pixel-muse-ble`. Verify that the SDK token is present without printing it. Use `sudo musegadget pair` to reopen the time-limited pairing window.

## 11. Install the graphical Muse kiosk

Copy the complete `muse-ui/` source directory to the Pixel using SCP from your workstation. The [Muse GUI setup](muse-ui/README.md) installs a full-screen GTK chat window and on-screen keyboard, defines the local display account, and provides commands for both a manual launch and automatic startup. It reuses the running Muse service, and the Pixel-specific display compatibility layer lets Phoc drive the panel on the older kernel. The optional kiosk configuration starts Muse at boot and rearms native Debian after the app maps. KMSCON and slot A remain available for recovery.

### Display, hardware buttons, and voice

The working kiosk uses Phoc on the built-in DSI panel, with display recovery through SSH or the slot A Fastboot procedure. Its display helper stops Android's Hardware Composer while keeping the Android Wi-Fi and Bluetooth services active. The kiosk then rearms the next native boot after its window maps. The installed Bluetooth readiness drop-in waits for the Android Bluetooth HAL before starting Bluebinder.

Install the [Muse GUI and power-key files](muse-ui/README.md#physical-power-button) for a physical-button display toggle. Short-press once to blank the panel and again to wake Muse. The current chat and network connections stay running while the screen is blank.

The [native voice and volume guide](muse-ui/voice/README.md) adds tap-to-start full-duplex sound, a private PulseAudio echo-cancellation path, and physical volume controls. It records what was verified on the Pixel and what still needs an audible call test.

For the Muse-only device, install the [long-press power menu](muse-ui/README.md#install-the-power-menu-and-preserve-direct-boot). Its Restart and Power off actions rearm native slot B after a touch confirmation. The kiosk also rearms itself after a successful startup.

To set the kiosk clock for New York, run `sudo timedatectl set-timezone America/New_York` from native Debian. Check the zone and network synchronization with `timedatectl show -p Timezone -p NTPSynchronized`.

### Verify the whole setup before relying on it

Check these locally or from a separate SSH connection. Retain the A-slot recovery option until all items you use have passed.

| Check | Pass condition |
|---|---|
| Native boot | `/etc/os-release` shows Debian 13, `/proc/cmdline` reports `_b`, and PID 1 is systemd. |
| Wi-Fi and SSH | The Pixel receives a LAN address on `wlan0`, resolves DNS, and your computer can reconnect over SSH. |
| Muse pairing | `sudo musegadget info` reports paired. From the kiosk, type a short message and verify a rendered reply. |
| Kiosk restart | Muse opens automatically after a restart. Reconnect over SSH and verify that `/.boot-once` has been renewed. |
| Physical keys | Short Power blanks and wakes. Volume Up and Down change the displayed level. A long press displays the power menu and Cancel dismisses it. |
| Voice, if enabled | With the user's permission, start a call from the screen. Confirm capture, audible reply, interruptibility and the absence of disruptive echo. Stop the call from the screen. Local stream checks and a successful connection do not establish acoustic quality. |
| Recovery | Know how to return to the text console over SSH or select slot A via Fastboot. Verify the backup on a second storage device. |

## 12. Port to another Debian-compatible device

Start by booting a supported Debian image for **that exact device**. Port the kiosk and SDK first. Treat boot-image changes and vendor hardware enablement as separate device work.

1. **Establish a recoverable base.** Record the model, architecture, kernel, bootloader, partition mapping and available recovery method. Verify SSH and an actual rollback. For a board with a supported Debian installation, use its normal installer or boot media. A/B and Fastboot are Pixel-specific recovery choices, not universal requirements.
2. **Bring up basic hardware.** Make sure the target kernel exposes the display, touch input, Wi-Fi, and the required sound card. On mainline Linux, use its matching firmware and drivers. Keep a local copy of logs, but review and redact them before sharing.
3. **Get Muse working without the kiosk.** Install the [official Muse Gadget Linux SDK](https://github.com/facebookincubator/muse-gadget-sdk/tree/main/linux), use a dedicated non-admin command account, verify a BlueZ LE controller, pair, and send a text message in the SDK CLI. On a device with native Bluetooth, skip Bluebinder. A Halium port can use Bluebinder only if its Android Bluetooth HAL and Linux virtual HCI driver are compatible.
4. **Use the target's display stack.** Start the GTK client inside the working Wayland session or a tested minimal compositor, then add kiosk startup. On a normal DRM device, skip the Pixel compatibility library and the Pixel-specific Android Hardware Composer handoff. Do not copy the Pixel's `DSI-1` or virtual-connector assumptions without checking the target output names.
5. **Map only the needed buttons.** Use `evtest` locally to identify physical key names and event codes. Update the exact-device udev match and UI mapping. Retain the boundary between the remote command account and the local GUI account. Verify any power action you enable, including actual restart and resume behavior.
6. **Bring up audio independently.** List real ALSA and PulseAudio devices and test capture/playback together. Replace the Pixel mixer script with a supported route for your hardware, and check output volume and echo cancellation. Avoid applying the Pixel's gain values to another amplifier. Start with muted or quiet playback and verify the call locally before enabling the Voice button.
7. **Only then adapt boot and recovery.** If the new device needs native boot work, use that kernel, bootloader format, initramfs and filesystem layout. Never flash this repository's Sargo boot image, use its partition labels or carry over its firmware mounts. Prove the new boot can roll back before making Muse the default.
8. **Record the new compatibility matrix.** List what you tested for native boot, recovery, display, touch, wireless, audio, voice and pairing. Keep keys, tokens, vendor binary images and personal data out of any public contribution.
