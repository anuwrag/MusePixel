#!/bin/bash
# Run only with this project's Pixel 3a connected in Fastboot.
set -eu
command -v fastboot >/dev/null || { echo "Install Android platform tools first."; exit 1; }
serial=$(fastboot devices | awk '$2=="fastboot" {print $1}')
if [[ -z "$serial" || "$serial" == *$'\n'* ]]; then
    echo "Connect just the Pixel in Fastboot mode and try again."
    exit 1
fi
pixel() { fastboot -s "$serial" "$@"; }
product=$(pixel getvar product 2>&1)
grep -Eq '^product: *sargo[[:space:]]*$' <<<"$product" || { echo "Expected Pixel 3a (sargo). Stopping."; exit 1; }
slot=$(pixel getvar current-slot 2>&1)
echo "$slot"
if grep -Eq '^current-slot: *b[[:space:]]*$' <<<"$slot"; then
    pixel --set-active=a
    slot=$(pixel getvar current-slot 2>&1)
fi
grep -Eq '^current-slot: *a[[:space:]]*$' <<<"$slot" || { echo "Slot A not confirmed. Stopping."; exit 1; }
pixel reboot
