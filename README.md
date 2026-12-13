# Muse kiosk on native Debian for the Pixel 3a

Use a Google Pixel 3a (`sargo`) as a single-screen Muse gadget. A native Debian 13 arm64 root runs the Muse Linux SDK and a lightweight GTK 3 interface with a pixel-art companion, touch keyboard, and voice controls. The device keeps its working Droidian kernel and runs Android vendor services in a Halium container for hardware support.

## Read this first

- **Supported starting point:** a bootloader-unlocked Pixel 3a that already boots a compatible Droidian/Halium installation with working Wi-Fi and SSH. A stock Android phone must be prepared with a compatible Droidian install first. This guide does not cover bootloader unlocking or restoring stock Android.
- **Tested:** one `sargo` on Debian 13.8 arm64 with Droidian kernel `4.9-124-google-sargo`. Native boot, KMSCON recovery console, Wi-Fi, SSH, Bluetooth LE and Muse pairing, touch chat, automatic kiosk start, screen wake and blank, volume buttons, and restart to Muse were verified.
- **Still to verify:** a clean replay on a second device, an audible full-duplex call with interruption, and a separate shutdown and cold-start cycle. Cellular band reporting and camera capture are outside the verified configuration.

## Install in order

1. **Prepare and back up.** Verify that your own slot A and unmodified slot B can boot. Save your original boot, DTBO and vbmeta images and personal data privately. Check the model in Fastboot.
2. **Build Debian and bring up hardware.** Create the Debian 13 root, install the matching Sargo Android image and Halium container components, and configure the slot B firmware mounts. Build KMSCON before flashing.
3. **Test the native boot.** Build the slot B trial image from your own boot backup. Boot one time into Debian, then verify the text console, Wi-Fi and SSH. Retain the working slot A boot.
4. **Install and pair Muse.** Install the upstream Linux SDK under its dedicated command account, bring up BlueZ through Bluebinder, and use an SDK token and the Muse app on a second device to pair.
5. **Install the kiosk.** Add the GUI, display handoff, on-demand audio, and physical key controls. Test a text reply before enabling automatic startup. Then verify a restart returns directly to Muse.

Follow the [full Pixel 3a tutorial](PIXEL3A-DEBIAN-MUSE.md) for commands and verification gates. The [kiosk guide](muse-ui/README.md) and [voice and volume guide](muse-ui/voice/README.md) cover the front end and on-device controls. Use the [recovery guide](PUBLIC-RECOVERY.md) if the phone stops responding.

## Source and project layout

The source release includes text code, service definitions, patches, and installation guides. Build the boot image from your own device. See the [project map](PUBLIC-FILE-MAP.md) for the files used at each stage.

Muse and the Muse Gadget SDK are upstream projects. This is an independent integration. See [third-party source and license notes](THIRD-PARTY.md).

## Port to another Debian-compatible device

Start with an already-bootable Debian installation that has a supported display, touch input, and network. Install and pair the Muse SDK for that device before adapting the kiosk. Use its own kernel, firmware, and recovery procedure. The Pixel boot builder is specific to `sargo`; the DRM shim, Android Bluetooth bridge, power-key mapping, and audio mixer routes also need device-by-device review. See [the full porting checklist](PIXEL3A-DEBIAN-MUSE.md#12-port-to-another-debian-compatible-device).
