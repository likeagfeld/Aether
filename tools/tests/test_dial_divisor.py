"""The menu dials at its modem's speed and joins a call left up at that call's (online/linkspeed.h)."""
import re

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def text(path):
    return (ROOT / path).read_text(encoding="utf-8")


def body(path, head):
    return re.search(re.escape(head) + r"\n\{(.*?)\n\}", text(path), re.S).group(1)


def test_no_fixed_divisor_left_in_our_client():
    for p in ("online/sbc.h", "online/sb/sbc.h", "menu/app/onmodem.c", "menu/app/onglue.c", "menu/app/onglueact.c"):
        assert "SB_UART_DIVISOR" not in text(p), p


def test_the_uart_opens_at_the_divisor_asked_for():
    assert "c.advanced.fixed_baud_divisor = div;" in body("menu/app/onmodem.c", "static int modem_init(uint8_t div)")


def test_the_dial_says_its_divisor():
    b = body("menu/app/onmodem.c", "int om_nh_dial_begin(void)")
    assert b.count("saturn_io_session_begin(s_divisor);") == 1      # 0 is saturn-io's retail 8, whatever was decided


def test_a_call_left_up_is_read_before_the_uart_is_opened():
    b = body("menu/app/onmodem.c", "int om_nh_modem(void)")
    assert b.index("link_held(") < b.index("modem_init(") < b.index("saturn_io_open_at(")


def test_a_call_a_failed_launch_left_up_is_kept():
    b = body("menu/app/onnet.c", "static int n_init(void)")
    assert "om_online_keep.up = 0;" in b and "om_nh_" not in b and "link_drop" not in b      # the next connect joins it
