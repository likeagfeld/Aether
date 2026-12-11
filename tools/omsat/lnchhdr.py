"""LAUNCHER.BIN 4 KB header (menu/src/handoff.h)."""
from __future__ import annotations

import struct
import zlib

MAGIC = b"OMSATLNC"
VERSION = 1
LOAD = 0x00200000
HDR = 0x1000
MAX_BODY = 0x0007F000


def make_header(body: bytes) -> bytes:
    if not 0 < len(body) <= MAX_BODY:
        raise ValueError(f"launcher body size {len(body)} outside 1..{MAX_BODY}")
    h = MAGIC + struct.pack(">IIII", VERSION, LOAD, len(body), zlib.crc32(body) & 0xFFFFFFFF)
    h += struct.pack(">I", zlib.crc32(h) & 0xFFFFFFFF)
    return h.ljust(HDR, b"\x00")


def parse_header(hdr: bytes, file_size: int) -> dict:
    if len(hdr) < HDR or hdr[:8] != MAGIC:
        raise ValueError("magic")
    if struct.unpack(">I", hdr[24:28])[0] != zlib.crc32(hdr[:24]) & 0xFFFFFFFF:
        raise ValueError("header CRC")
    version, load, size, crc = struct.unpack(">IIII", hdr[8:24])
    if version != VERSION or load != LOAD:
        raise ValueError("version/load")
    if not 0 < size <= MAX_BODY or file_size != HDR + size:
        raise ValueError("size")
    return {"body_size": size, "body_crc": crc}
