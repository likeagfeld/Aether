/* menu/host-tests/test_onini.c -- ONLINE.INI, one key-based reader and writer (onini.h; the per-console divisor plan,
 * task A1, #20): the bytes older Aether builds read stay where they are (at_start 9, pop_all 19, ret 25), new keys
 * after them, every key kept on a rewrite. BSD-3-Clause. */
#include <string.h>
#include "th.h"
#include "onini.h"

static void t_compose_layout(void)
{
    om_onini i;
    char b[OM_INI_MAX];
    uint32_t n;
    om_onini_defaults(&i); i.at_start = 1; i.ret = 1; i.dte = 4; i.modem = 8; i.ati = 0x1234ABCDu;
    n = om_onini_compose(&i, b);
    CHECK_INT(n, 54);
    CHECK_INT(memcmp(b, "at_start=1\npop_all=1\nret=1\ndte=4\nmodem=8\nati=1234ABCD\n", 54), 0);
    CHECK_INT(b[9], '1'); CHECK_INT(b[19], '1'); CHECK_INT(b[25], '1');   /* the old readers' bytes */
}

static void t_parse_old_files(void)
{
    om_onini i;
    om_onini_defaults(&i); om_onini_parse(&i, "at_start=1\npop_all=0\n", 21);
    CHECK_INT(i.at_start, 1); CHECK_INT(i.pop_all, 0); CHECK_INT(i.ret, 0); CHECK_INT(i.dte, 8); CHECK_INT(i.modem, 0);
    om_onini_defaults(&i); om_onini_parse(&i, "at_start=0\npop_all=1\nret=1\n", 27);
    CHECK_INT(i.ret, 1); CHECK_INT(i.dte, 8);
}

static void t_parse_rejects_bad_values(void)
{
    om_onini i;
    om_onini_defaults(&i); om_onini_parse(&i, "dte=6\nmodem=2\nati=xyz\n", 22);
    CHECK_INT(i.dte, 8); CHECK_INT(i.modem, 0); CHECK_INT(i.ati, 0);
    om_onini_defaults(&i); om_onini_parse(&i, "at_start=7\nret=", 15);
    CHECK_INT(i.at_start, 0); CHECK_INT(i.ret, 0);
}

static void t_round_trip_keeps_every_key(void)
{
    om_onini a, b;
    char t[OM_INI_MAX];
    uint32_t n;
    om_onini_defaults(&a); a.pop_all = 0; a.dte = 4; a.modem = 4; a.ati = 0xDEADBEEFu;
    n = om_onini_compose(&a, t);
    om_onini_defaults(&b); om_onini_parse(&b, t, n);
    CHECK_INT(memcmp(&a, &b, sizeof a), 0);
}

int main(void)
{
    t_compose_layout();
    t_parse_old_files();
    t_parse_rejects_bad_values();
    t_round_trip_keeps_every_key();
    return th_done("test_onini");
}
