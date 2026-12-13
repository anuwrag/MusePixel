#!/bin/bash
# Poll a known phone over SSH while preserving normal host-key verification.
set -eu
if [ "$#" -lt 1 ] || [ "$#" -gt 2 ] || ! [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9.:-]*$ ]] ||
   ! [[ "${2:-droidian}" =~ ^[a-zA-Z_][a-zA-Z0-9_-]*$ ]]; then
    printf 'Usage: %s PIXEL_HOST [SSH_USER]\n' "$0" >&2
    exit 2
fi
host=$1
user=${2:-droidian}
for attempt in $(seq 1 44); do
    if ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=3 \
        -l "$user" "$host" 'hostname; uname -r; head -2 /etc/os-release; ip -br addr; systemctl is-active pixel-muse-ui musegadget ssh || true'; then
        printf 'Connected via %s\n' "$host"
        exit 0
    fi
    sleep 3
done
exit 1
