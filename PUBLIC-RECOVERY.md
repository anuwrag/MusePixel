# Recover the Pixel 3a without wiping userdata

This procedure assumes you preserved a known-good Droidian installation on slot A before testing native Debian on slot B. It uses only the bootloader's slot selector and does not restore overwritten partitions.

1. Shut the phone down if possible. Hold Volume Down, then hold Power until Fastboot appears. Release both buttons and connect a USB data cable to your computer.
2. Run `fastboot devices` and confirm that only the target device is connected. Check `fastboot getvar product` for `sargo` and `fastboot getvar slot-successful:a` for `yes`.
3. Run `./recover-pixel.sh` from this project. It validates the device model, selects slot A if needed, confirms the selected slot, and reboots.
4. Wait for the working OS to connect to Wi-Fi again. Confirm it from the phone screen or by running `./check-boot.sh PIXEL_HOST` using the hostname or IP you verified previously.

If the phone still has SSH but its display is blank, first verify which OS and slot are running. The native KMSCON can be started with `sudo systemctl start kmsconvt@tty1.service`. On other systems that do not use this kiosk unit, use their documented console recovery instead.

In native Debian on B, the one-shot marker is `/.boot-once`. The same file is `/srv/hermes-halium-test/.boot-once` when inspecting the native root from Droidian. The kiosk re-arms a subsequent native boot after mapping its window. On this layout, selecting slot A bypasses the experimental B path. It does not delete the native root, change the Muse pairing, or alter any firmware contents.

If Fastboot is absent, resolve the physical USB connection first, using a known working data cable and a charged phone. Do not use an image or partition backup from someone else's Pixel. A slot switch can recover only a working slot. For other recovery, follow the applicable device instructions and use your privately verified backups.
