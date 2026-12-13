"""Build a one-shot slot B image from the Pixel's working Halium boot image."""
import gzip
import hashlib
from pathlib import Path
import struct

source = Path("build/backup/boot_b.img").read_bytes()
assert source[:8] == b"ANDROID!"
kernel_size, _, ramdisk_size, _, second_size, _, _, page, version = struct.unpack_from("<9I", source, 8)
assert page == 4096 and second_size == version == 0

def aligned(size, boundary):
    return (size + boundary - 1) // boundary * boundary

offset = page + aligned(kernel_size, page)
archive = gzip.decompress(source[offset:offset + ramdisk_size])
pos = 0
while True:
    assert archive[pos:pos + 6] == b"070701"
    size = int(archive[pos + 54:pos + 62], 16)
    namesize = int(archive[pos + 94:pos + 102], 16)
    name = archive[pos + 110:pos + 109 + namesize]
    start = aligned(pos + 110 + namesize, 4)
    end = aligned(start + size, 4)
    if name == b"init":
        break
    assert name != b"TRAILER!!!"
    pos = end

init = archive[start:start + size]
anchor = b"maybe_break bottom\n"
assert init.count(anchor) == 1
hook = b'''
# Consume the request before switching roots so a forced restart returns to Droidian.
trial="$rootmnt/srv/hermes-halium-test"
if grep -qw androidboot.slot_suffix=_b /proc/cmdline &&
   [ -f "$trial/.boot-once" ] &&
   [ -x "$trial/lib/systemd/systemd" ]; then
    mkdir -p /standalone
    if mount -o bind "$trial" /standalone; then
        if mv "$trial/.boot-once" "$trial/.initramfs-reached"; then
            sync
            rootmnt=/standalone
            init=/lib/systemd/systemd
        else
            umount /standalone
        fi
    fi
fi

'''
init = init.replace(anchor, hook + anchor)
archive = (archive[:pos + 54] + f"{len(init):08x}".encode() + archive[pos + 62:start]
           + init + bytes(-len(init) % 4) + archive[end:])
ramdisk = gzip.compress(archive, mtime=0)
head = bytearray(source[:offset])
struct.pack_into("<I", head, 16, len(ramdisk))
digest = hashlib.sha1()
for blob in (source[page:page + kernel_size], ramdisk, b""):
    digest.update(blob)
    digest.update(struct.pack("<I", len(blob)))
head[576:608] = digest.digest().ljust(32, b"\0")
image = head + ramdisk + bytes(-len(ramdisk) % page)
assert image[page:offset] == source[page:offset]
assert len(image) < len(source) - 4096
# Retain the original partition-size AVB footer and update the image offsets.
footer = bytearray(source[-64:])
assert footer[:4] == b"AVBf"
struct.pack_into(">QQ", footer, 12, len(image), len(image))
image += bytes(len(source) - len(image) - len(footer)) + footer
Path("build/halium-standalone-trial.img").write_bytes(image)
print(hashlib.sha256(image).hexdigest())
