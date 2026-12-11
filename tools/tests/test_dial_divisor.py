"""Aether dials at switchboard's UART divisor: the NetLink locks its DTE rate at the dial and every disc re-attaches."""
import re

from omsat import sbvendor as V


def divisor(path):
    return int(re.search(r"(?m)^#define SB_UART_DIVISOR\s+(\d+)", (V.ROOT / path).read_text(encoding="utf-8")).group(1))


def test_our_clients_use_the_vendored_divisor():
    sb = divisor("online/switchboard/sbc.h")
    assert divisor("online/sbc.h") == divisor("online/front/sbc.h") == sb == 8          # main 2c536ec: every disc at 14400


def test_every_dial_and_reattach_sets_it():
    io_init = re.search(r"static int io_init\(void\)\n\{(.*?)\n\}", (V.ROOT / "menu/app/onnet.c").read_text(encoding="utf-8"), re.S)
    assert "c.advanced.fixed_baud_divisor = SB_UART_DIVISOR;" in io_init.group(1)
    front = (V.ROOT / "online/front/main.c").read_text(encoding="utf-8")
    assert front.count("SATURN_IO_DEFAULTS;") == front.count("cfg.advanced.fixed_baud_divisor = SB_UART_DIVISOR;") == 3
