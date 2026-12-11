"""Mode 1 CD-ROM sectors from 2,048-byte user data: the sync, header, EDC and ECC of a raw 2,352-byte sector, so a TOSEC
.iso's Track 01 is rebuilt as Redump's raw track (omsat.sourceimage; the Card Manager's Disc/Mode1Sector.cs the same).
"""
from __future__ import annotations

import struct

SECTOR, USER = 2352, 2048

# --- Mode 1 sectors (EDC/ECC: ECM's tables, the CD-ROM standard's polynomials) ---------------------------------------

_ECC_F = [0] * 256
_ECC_B = [0] * 256
_EDC = [0] * 256
for _i in range(256):
    _j = ((_i << 1) ^ (0x11D if _i & 0x80 else 0)) & 0xFF
    _ECC_F[_i] = _j
    _ECC_B[_i ^ _j] = _i
    _e = _i
    for _ in range(8):
        _e = (_e >> 1) ^ (0xD8018001 if _e & 1 else 0)
    _EDC[_i] = _e


def _edc(data) -> int:
    e = 0
    for b in data:
        e = (e >> 8) ^ _EDC[(e ^ b) & 0xFF]
    return e


def _ecc(sec, major_count, minor_count, major_mult, minor_inc, dst):
    size = major_count * minor_count
    for major in range(major_count):
        index = (major >> 1) * major_mult + (major & 1)
        a = b = 0
        for _ in range(minor_count):
            t = sec[12 + index]
            index += minor_inc
            if index >= size:
                index -= size
            a ^= t
            b ^= t
            a = _ECC_F[a]
        a = _ECC_B[_ECC_F[a] ^ b]
        sec[dst + major] = a
        sec[dst + major + major_count] = a ^ b


def mode1_sector(lba: int, user: bytes) -> bytes:
    def bcd(v):
        return ((v // 10) << 4) | (v % 10)
    sec = bytearray(SECTOR)
    sec[0:12] = b"\x00" + b"\xff" * 10 + b"\x00"
    f = lba + 150
    sec[12:16] = bytes([bcd(f // 4500), bcd((f // 75) % 60), bcd(f % 75), 1])
    sec[16:16 + USER] = user
    sec[2064:2068] = struct.pack("<I", _edc(sec[0:2064]))
    _ecc(sec, 86, 24, 2, 86, 0x81C)
    _ecc(sec, 52, 43, 86, 88, 0x8C8)
    return bytes(sec)
