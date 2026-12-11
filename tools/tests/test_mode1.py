"""Mode 1 sectors (omsat.mode1): the bytes R11's mkcue writes, so a TOSEC .iso rebuilds as Redump's Track 01."""
import hashlib

from omsat.mode1 import USER, mode1_sector


def test_mode1_sectors_match_r11s_mkcue():
    cases = ((0, bytes(USER), "f1763c7f872304e73caf73a881c34988"),
             (16, bytes(range(256)) * 8, "f2340b3f777df8908075c61c66933b58"),
             (262365, bytes((i * 7 + 3) & 255 for i in range(USER)), "04c52f8c6ee1deea0db5e89355d397ee"))
    for lba, u, md5 in cases:
        assert hashlib.md5(mode1_sector(lba, u)).hexdigest() == md5
