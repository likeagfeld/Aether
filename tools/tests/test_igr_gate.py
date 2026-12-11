import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sbuild  # noqa: E402

SYMS = {"___igr_stub_start": 0x06002800, "___igr_stub_end": 0x06002D48, "___igr_hook_start": 0x06009700,
        "___igr_hook_end": 0x06009758, "_om_igr_entry": 0x06002800, "_om_igr_run": 0x06002AF4,
        "_om_igr_hook": 0x06009708, "___igr_code_end": 0x06002BC4}

STUB_OK = """
 6002800:\td1 03       \tmov.l\t6002810 <_om_igr_entry+0x10>,r1\t! 6002af4 <_om_igr_run>
 6002802:\td2 03       \tmov.l\t6002814 <_om_igr_entry+0x14>,r2\t! 25890008
 6002804:\taf fc       \tbra\t6002800 <_om_igr_entry>
"""
HOOK_OK = """
 6009708:\td1 0b       \tmov.l\t6009738 <_om_igr_hook+0x30>,r1\t! 6009fa0 <_om_igr_erase>
 600970c:\td3 0c       \tmov.l\t6009740 <_om_igr_hook+0x38>,r3\t! f1 <___igr_stub_longs>
 600972a:\td1 09       \tmov.l\t6009750 <_om_igr_hook+0x48>,r1\t! 6002270
"""


def test_symbol_labelled_literals_are_parsed():
    f = sbuild.igr_facts(STUB_OK)
    assert f["lits"] == [0x06002AF4, 0x25890008]
    assert sbuild.igr_facts(HOOK_OK)["lits"] == [0x06009FA0, 0xF1, 0x06002270]


def test_clean_stub_and_hook_pass():
    sbuild.check_igr(SYMS, sbuild.igr_facts(STUB_OK), sbuild.igr_facts(HOOK_OK))


def test_memcpy_literal_is_rejected():
    leak = STUB_OK + " 6002806:\td0 02       \tmov.l\t6002810 <_om_igr_entry+0x10>,r0\t! 2000c0 <_memcpy>\n"
    with pytest.raises(SystemExit, match=r"stub loads addresses outside.*0x2000c0"):
        sbuild.check_igr(SYMS, sbuild.igr_facts(leak), sbuild.igr_facts(HOOK_OK))


def test_branch_out_of_the_stub_is_rejected():
    leak = STUB_OK + " 6002806:\tbf fe       \tbsr\t6003000 <_far>\n"
    with pytest.raises(SystemExit, match=r"stub branches outside itself"):
        sbuild.check_igr(SYMS, sbuild.igr_facts(leak), sbuild.igr_facts(HOOK_OK))


def test_pool_words_are_not_instructions():
    """the literal 0x0003FFFF's first word decodes as `bsrf r0`; it is data, not a branch."""
    dis = STUB_OK + (" 6002806:\td0 01       \tmov.l\t600280c <_om_igr_entry+0xc>,r0\t! 3ffff\n"
                     " 600280c:\t00 03       \tbsrf\tr0\n"
                     " 600280e:\tff ff       \t.word 0xffff\n")
    f = sbuild.igr_facts(dis)
    assert f["indirect"] == 0 and 0x3FFFF in f["lits"]
    real = STUB_OK + " 6002806:\t00 03       \tbsrf\tr0\n"
    assert sbuild.igr_facts(real)["indirect"] == 1


def test_stub_not_filling_its_home_is_rejected():
    with pytest.raises(SystemExit, match=r"does not fill"):
        sbuild.check_igr(dict(SYMS, ___igr_stub_end=0x06002BC4), sbuild.igr_facts(STUB_OK), sbuild.igr_facts(HOOK_OK))
    with pytest.raises(SystemExit, match=r"runs into the seal word"):
        sbuild.check_igr(dict(SYMS, ___igr_code_end=0x06002D48), sbuild.igr_facts(STUB_OK), sbuild.igr_facts(HOOK_OK))
    with pytest.raises(SystemExit, match=r"first byte"):
        sbuild.check_igr(dict(SYMS, _om_igr_entry=0x06002804), sbuild.igr_facts(STUB_OK), sbuild.igr_facts(HOOK_OK))


def test_hook_literal_into_itself_is_rejected():
    own = HOOK_OK + " 600970e:\td1 0b       \tmov.l\t6009738 <_om_igr_hook+0x30>,r1\t! 6009758 <___igr_hook_end>\n"
    with pytest.raises(SystemExit, match=r"position-free"):
        sbuild.check_igr(SYMS, sbuild.igr_facts(STUB_OK), sbuild.igr_facts(own))


ERASE_OK = """
 6009fa0:\te0 00       \tmov\t#0,r0
 6009fa2:\t21 02       \tmov.l\tr0,@r1
 6009fa4:\t42 10       \tdt\tr2
 6009fa6:\t8f fc       \tbf.s\t6009fa2 <_om_igr_erase+0x2>
 6009fa8:\t71 04       \tadd\t#4,r1
 6009faa:\td0 02       \tmov.l\t6009fb4 <_om_igr_erase+0x14>,r0\t! 6000284
"""


def test_the_eraser_loads_only_the_bios_read_vector():
    """0.2 (large IPs): the eraser (.igrerase) zeroes the window and jumps through *(0x06000284), nothing else"""
    syms = dict(SYMS, ___igr_erase_start=0x06009FA0, ___igr_erase_end=0x06009FB8)
    sbuild.check_igr(syms, sbuild.igr_facts(STUB_OK), sbuild.igr_facts(HOOK_OK), erase=sbuild.igr_facts(ERASE_OK))
    leak = ERASE_OK + " 6009fac:\td1 02       \tmov.l\t6009fb8 <_om_igr_erase+0x18>,r1\t! 600026c\n"
    with pytest.raises(SystemExit, match=r"eraser loads"):
        sbuild.check_igr(syms, sbuild.igr_facts(STUB_OK), sbuild.igr_facts(HOOK_OK), erase=sbuild.igr_facts(leak))
    out = ERASE_OK + " 6009fac:\taf fe       \tbra\t6009700 <_om_igr_hook>\n"
    with pytest.raises(SystemExit, match=r"eraser branches"):
        sbuild.check_igr(syms, sbuild.igr_facts(STUB_OK), sbuild.igr_facts(HOOK_OK), erase=sbuild.igr_facts(out))


RETURN_LITS = """
 6002806:\td2 4d       \tmov.l\t6002d04 <_om_igr_run+0x220>,r2\t! 25d00004
 6002808:\td2 4c       \tmov.l\t6002d0c <_om_igr_run+0x228>,r2\t! 25fe0010
 600280a:\tdd 3e       \tmov.l\t6002d1c <_om_igr_run+0x238>,r13\t! 20200000
 600280c:\td1 2e       \tmov.l\t6002d24 <_om_igr_run+0x240>,r1\t! 2027f000
 600280e:\td2 2c       \tmov.l\t6002d2c <_om_igr_run+0x248>,r2\t! 200000 <_lstart>
 6002810:\td1 2c       \tmov.l\t6002d30 <_om_igr_run+0x24c>,r1\t! 6000000
"""


def test_the_return_without_sysres_names_only_its_registers():
    sbuild.check_igr(SYMS, sbuild.igr_facts(STUB_OK + RETURN_LITS), sbuild.igr_facts(HOOK_OK))
    for asr0 in ("25fe00b0", "5fe00b0"):
        leak = STUB_OK + f" 6002812:\td1 2c       \tmov.l\t6002d30 <_om_igr_run+0x24c>,r1\t! {asr0}\n"
        with pytest.raises(SystemExit, match=r"0x25FE00B0|outside"):
            sbuild.check_igr(SYMS, sbuild.igr_facts(leak), sbuild.igr_facts(HOOK_OK))
    far = STUB_OK + " 6002812:\td1 2c       \tmov.l\t6002d30 <_om_igr_run+0x24c>,r1\t! 20240000\n"
    with pytest.raises(SystemExit, match=r"outside"):                 # LWRAM elsewhere: not on the list
        sbuild.check_igr(SYMS, sbuild.igr_facts(far), sbuild.igr_facts(HOOK_OK))
