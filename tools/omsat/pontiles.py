"""The Aether Online popup's baked folder tiles (menu/pop/pontiles.h), made at build time from the Card Manager's
shipped bucket logos (manager/VibeMenuCardManager.Core/Online/Art/*_folder.png), so they cannot drift from them.

For each logo: the 160 x 160 hero the Card Manager writes to ART.PAK for it (CoverEncoder.Encode / artpak.encode_cover:
a 160 x 160 image is not resized, each pixel's RGB555 with bit 15 set, big-endian) and its CRC-32 (the row's blob_crc:
folder art is a hero alone), then the 64 x 64 tile pon.c's out_row makes of that hero (a 2 x 2 average at 2.5:1,
undimmed), as a palette (RGB555, 0x0000 transparent) and PackBits-coded palette indices (a byte n < 128: n + 1
literal indices follow; n > 128: the next index 257 - n times).

Pure Python (zlib only): the build image has no Pillow. Only 8-bit RGB / RGBA, non-interlaced, exactly 160 x 160 PNGs
are accepted -- anything else would need the Card Manager's Lanczos fit and fails the build.

  python3 -m omsat.pontiles --c OUT.c [--heroes OUT.inc]
"""
from __future__ import annotations

import argparse
import struct
import sys
import zlib
from pathlib import Path

ART = Path(__file__).resolve().parents[2] / "manager" / "VibeMenuCardManager.Core" / "Online" / "Art"
NAMES = ("aether_online", "classic", "homebrew")   # browse.h OM_BK_* order (the match is by CRC, not by place)
HERO = 160
TILE = 64                                         # ponline.h OM_PO_ART


def png_rgba(data: bytes, name: str = "png") -> tuple[int, int, bytes]:
    """(w, h, RGBA8888) of an 8-bit RGB or RGBA, non-interlaced PNG"""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{name}: not a PNG")
    pos, idat, hdr = 8, bytearray(), None
    while pos + 8 <= len(data):
        n, typ = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if zlib.crc32(typ + body) & 0xFFFFFFFF != struct.unpack(">I", data[pos + 8 + n:pos + 12 + n])[0]:
            raise ValueError(f"{name}: bad {typ!r} chunk CRC")
        if typ == b"IHDR":
            hdr = struct.unpack(">IIBBBBB", body)
        elif typ == b"IDAT":
            idat += body
        elif typ == b"IEND":
            break
        pos += 12 + n
    if not hdr:
        raise ValueError(f"{name}: no IHDR")
    w, h, depth, ctype, _, _, interlace = hdr
    if depth != 8 or ctype not in (2, 6) or interlace:
        raise ValueError(f"{name}: only 8-bit RGB/RGBA non-interlaced PNGs (depth {depth}, colour type {ctype}, "
                         f"interlace {interlace})")
    bpp = 3 if ctype == 2 else 4
    raw = zlib.decompress(bytes(idat))
    stride = w * bpp
    if len(raw) != h * (stride + 1):
        raise ValueError(f"{name}: image data is {len(raw)} B, expected {h * (stride + 1)}")
    out = bytearray(w * h * 4)
    prev = bytearray(stride)
    for y in range(h):
        f = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if f == 0:
                p = 0
            elif f == 1:
                p = a
            elif f == 2:
                p = b
            elif f == 3:
                p = (a + b) >> 1
            elif f == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                p = a if pa <= pb and pa <= pc else b if pb <= pc else c
            else:
                raise ValueError(f"{name}: bad filter {f} on row {y}")
            line[i] = (line[i] + p) & 0xFF
        for x in range(w):
            s = line[x * bpp:x * bpp + bpp]
            out[(y * w + x) * 4:(y * w + x) * 4 + 4] = bytes(s) + (b"\xff" if bpp == 3 else b"")
        prev = line
    return w, h, bytes(out)


def hero(png: bytes, name: str = "png") -> bytes:
    """the 160 x 160 hero the Card Manager writes for a 160 x 160 image (no resize at 1:1: PilResample.ResizeRgba,
    Pillow's resize): RGB555 | 0x8000 where alpha >= 128, else 0x0000, big-endian"""
    w, h, px = png_rgba(png, name)
    if (w, h) != (HERO, HERO):
        raise ValueError(f"{name}: {w} x {h}; a baked tile needs a {HERO} x {HERO} logo (no resize here)")
    out = bytearray()
    for i in range(0, len(px), 4):
        r, g, b, a = px[i:i + 4]
        out += struct.pack(">H", 0x8000 | (b >> 3) << 10 | (g >> 3) << 5 | (r >> 3) if a >= 128 else 0)
    return bytes(out)


def tile(hero_bytes: bytes) -> list[int]:
    """pon.c out_row over the whole hero, undimmed: 64 x 64 RGB555 words (0 transparent)"""
    px = struct.unpack(f">{HERO * HERO}H", hero_bytes)
    out = []
    for y in range(TILE):
        sy = y * 5 // 2
        for x in range(TILE):
            sx = x * 5 // 2
            r = g = b = n = 0
            for k in range(4):
                c = px[(sy + (k >> 1)) * HERO + sx + (k & 1)]
                if not c & 0x8000:
                    continue
                r += c & 31; g += c >> 5 & 31; b += c >> 10 & 31; n += 1
            if not n:
                out.append(0)
                continue
            if n == 4:
                r, g, b = (r + 2) >> 2, (g + 2) >> 2, (b + 2) >> 2
            else:
                r, g, b = (r + n // 2) // n, (g + n // 2) // n, (b + n // 2) // n
            out.append(0x8000 | b << 10 | g << 5 | r)
    return out


def packbits(b: bytes) -> bytes:
    out, i, n = bytearray(), 0, len(b)
    while i < n:
        j = i
        while j < n and j - i < 128 and b[j] == b[i]:
            j += 1
        if j - i >= 2:
            out += bytes([257 - (j - i), b[i]])
            i = j
            continue
        j = i + 1
        while j < n and j - i < 128 and not (j + 1 < n and b[j] == b[j + 1]):
            j += 1
        out += bytes([j - i - 1]) + b[i:j]
        i = j
    return bytes(out)


def unpackbits(b: bytes, n: int) -> bytes:
    out, i = bytearray(), 0
    while len(out) < n:
        c = b[i]
        if c < 128:
            out += b[i + 1:i + 2 + c]
            i += 2 + c
        else:
            out += bytes([b[i + 1]]) * (257 - c)
            i += 2
    if len(out) != n or i != len(b):
        raise ValueError("PackBits stream does not end on the tile")
    return bytes(out)


def bake(png: bytes, name: str = "png") -> dict:
    h = hero(png, name)
    t = tile(h)
    count: dict[int, int] = {}
    for c in t:
        count[c] = count.get(c, 0) + 1
    pal = sorted(count, key=lambda c: (-count[c], c))   # the commonest first: deterministic
    if len(pal) > 256:
        raise ValueError(f"{name}: {len(pal)} colours in the 64 x 64 tile (an 8-bit index holds 256)")
    at = {c: i for i, c in enumerate(pal)}
    idx = bytes(at[c] for c in t)
    rle = packbits(idx)
    assert unpackbits(rle, TILE * TILE) == idx
    return {"name": name, "hero": h, "crc": zlib.crc32(h) & 0xFFFFFFFF, "tile": t, "pal": pal, "rle": rle}


def bakes(art: Path = ART) -> list[dict]:
    return [bake((art / f"{n}_folder.png").read_bytes(), f"{n}_folder.png") for n in NAMES]


def c_source(bs: list[dict]) -> str:
    o = ["/* generated by tools/omsat/pontiles.py from manager/VibeMenuCardManager.Core/Online/Art/ (the *_folder.png logos) at "
         "build time: do not edit */", '#include "pontiles.h"', ""]
    for i, b in enumerate(bs):
        o.append(f"/* {b['name']}: hero CRC-32 {b['crc']:08X}, {len(b['pal'])} colours, {len(b['rle'])} B of indices */")
        o.append(f"static const uint16_t pal{i}[{len(b['pal'])}] = {{")
        for k in range(0, len(b["pal"]), 12):
            o.append("    " + ", ".join(f"0x{c:04X}" for c in b["pal"][k:k + 12]) + ",")
        o.append("};")
        o.append(f"static const uint8_t rle{i}[{len(b['rle'])}] = {{")
        for k in range(0, len(b["rle"]), 20):
            o.append("    " + ", ".join(f"{c}" for c in b["rle"][k:k + 20]) + ",")
        o.append("};")
    o.append(f"const om_pon_bake om_pon_bakes[OM_PON_NBAKE] = {{")
    for i, b in enumerate(bs):
        o.append(f"    {{ 0x{b['crc']:08X}u, {len(b['pal'])}u, {len(b['rle'])}u, pal{i}, rle{i} }},   /* {b['name']} */")
    o.append("};")
    return "\n".join(o) + "\n"


def heroes_inc(bs: list[dict]) -> str:
    """host tests only: the heroes (as ART.PAK carries them) and the expected tiles"""
    o = ["/* generated by tools/omsat/pontiles.py (host tests): the heroes and their 64 x 64 tiles */"]
    for i, b in enumerate(bs):
        o.append(f"static const uint8_t hero{i}[{len(b['hero'])}] = {{")
        for k in range(0, len(b["hero"]), 32):
            o.append("    " + ",".join(str(c) for c in b["hero"][k:k + 32]) + ",")
        o.append("};")
        o.append(f"static const uint16_t tile{i}[{len(b['tile'])}] = {{")
        for k in range(0, len(b["tile"]), 16):
            o.append("    " + ",".join(str(c) for c in b["tile"][k:k + 16]) + ",")
        o.append("};")
    o.append("static const uint8_t *const heroes[] = { " + ", ".join(f"hero{i}" for i in range(len(bs))) + " };")
    o.append("static const uint16_t *const tiles[] = { " + ", ".join(f"tile{i}" for i in range(len(bs))) + " };")
    return "\n".join(o) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--c", required=True, help="the C source to write (pontiles.h's om_pon_bakes)")
    ap.add_argument("--heroes", help="also write the heroes and tiles as a C include (host tests)")
    a = ap.parse_args(argv)
    bs = bakes()
    Path(a.c).parent.mkdir(parents=True, exist_ok=True)
    Path(a.c).write_text(c_source(bs), newline="\n")
    if a.heroes:
        Path(a.heroes).write_text(heroes_inc(bs), newline="\n")
    print("pontiles: " + ", ".join(f"{b['name']} {b['crc']:08X} {len(b['pal'])} colours {len(b['rle'])} B" for b in bs)
          + f"; {sum(2 * len(b['pal']) + len(b['rle']) for b in bs)} B of data", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
