import importlib.util
from pathlib import Path

import pytest

from omsat import rawdisc
from omsat.mode1 import USER

HELPER = Path(__file__).resolve().parents[2] / "online" / "helper" / "sbhelper.py"


def test_the_helper_knows_the_disc_as_aethers(tmp_path):
    ip = bytearray(3 * USER)
    ip[:16] = b"SEGA SEGASATURN "
    ip[0x20:0x2A] = b"OMSAT-MENU"
    ip[2 * USER] = 0x5A
    (tmp_path / "autoboot.iso").write_bytes(ip)
    cue = rawdisc.write(tmp_path / "autoboot.iso", tmp_path / "Aether")
    raw = (tmp_path / "Aether" / "AETHER.bin").read_bytes()
    assert len(raw) == 3 * 2352 and raw[2 * 2352 + 16] == 0x5A
    spec = importlib.util.spec_from_file_location("sbhelper", HELPER)
    sb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sb)
    assert sb.lobby_disc(str(cue)) == 2


def test_another_file_is_refused(tmp_path):
    (tmp_path / "x.iso").write_bytes(bytes(USER))
    with pytest.raises(SystemExit):
        rawdisc.write(tmp_path / "x.iso", tmp_path)
