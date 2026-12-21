"""Writes nebula.ico: one still picture of the live icon at 16, 32, 48 and 256 pixels.
Run it again only if the icon's look changes (the .ico is kept in the repo)."""

import struct
import sys
import zlib
from pathlib import Path

import orb

SIZES = (16, 32, 48, 256)


def picture(size: int) -> bytes:
    """Straight (not premultiplied) RGBA rows of one calm, tilted pose."""
    anim = orb.Anim(size)
    t = 0.0
    for _ in range(30):  # let the rings settle into the "listen" sway
        t += 0.07
        anim.frame("listen", t)
    anim.invert.p = 0.5  # a middle gray inner ring: seen on light and dark desktops
    bgra = anim._draw(t)
    rgba = bytearray(len(bgra))
    for o in range(0, len(bgra), 4):
        b, g, r, a = bgra[o:o + 4]
        k = 255 / a if a else 0
        rgba[o:o + 4] = bytes((min(255, int(r * k)), min(255, int(g * k)), min(255, int(b * k)), a))
    return bytes(rgba)


def png(size: int, rgba: bytes) -> bytes:
    rows = b"".join(b"\0" + rgba[y * size * 4:(y + 1) * size * 4] for y in range(size))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def ico(images: list[tuple[int, bytes]]) -> bytes:
    """An .ico holding PNG pictures (Windows Vista and later read these)."""
    head = struct.pack("<HHH", 0, 1, len(images))
    offset, table, body = 6 + 16 * len(images), b"", b""
    for size, data in images:
        side = 0 if size >= 256 else size  # 0 means 256
        table += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(data), offset)
        body += data
        offset += len(data)
    return head + table + body


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("nebula.ico")
    out.write_bytes(ico([(s, png(s, picture(s))) for s in SIZES]))
    print(f"wrote {out} ({out.stat().st_size} bytes)")
