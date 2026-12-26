/* menu/host-tests/test_ondte.c -- the speed of the menu's own dial (ondte.h) and the lines that report it
 * (online/linkspeed.h). BSD-3-Clause. */
#include "th.h"
#include "ondte.h"

#define NETLINK "SEGA NetLink Adapter MP1.00"

static void t_rule_table(void)
{
    om_onini i;
    char s;
    om_onini_defaults(&i);
    CHECK_INT(om_dte_decide(&i, NETLINK, &s), 4); CHECK_INT(s, 'A');
    CHECK_INT(om_dte_decide(&i, "  " NETLINK " ", &s), 4);
    CHECK_INT(om_dte_decide(&i, "", &s), 8); CHECK_INT(s, 'D');                 /* no answer */
    CHECK_INT(om_dte_decide(&i, "RC144ACL", &s), 8); CHECK_INT(s, 'D');          /* an unknown modem */
    CHECK_INT(om_dte_decide(&i, "NetLink", &s), 8);                              /* the exact list, not a substring */
    CHECK_INT(om_dte_decide(&i, "SEGA NetLink Adapter MP1.01", &s), 8);
    CHECK_INT(om_dte_decide(&i, "NetLink (MiSTer)", &s), 8); CHECK_INT(s, 'A');
    i.modem = 8; CHECK_INT(om_dte_decide(&i, NETLINK, &s), 8); CHECK_INT(s, 'M');
    i.modem = 4; CHECK_INT(om_dte_decide(&i, "", &s), 4); CHECK_INT(s, 'M');   /* the manual setting wins */
}

static void t_reattach(void)
{
    om_onini i;
    om_onini_defaults(&i);
    CHECK_INT(om_dte_reattach_div(&i), 8);
    i.dte = 4; i.modem = 8;
    CHECK_INT(om_dte_reattach_div(&i), 4);                                      /* the dial's, not the manual */
    CHECK_INT(link_other(4), 8); CHECK_INT(link_other(8), 4);
}

static void t_ati_keep(void)
{
    char a[LINK_ATI_MAX + 1u];
    CHECK_INT(link_ati_keep(a, "  " NETLINK "  "), 1); CHECK_STR(a, NETLINK);
    CHECK_INT(link_ati_keep(a, "ATI0"), 0); CHECK_STR(a, "");                    /* its echo, its end */
    CHECK_INT(link_ati_keep(a, "OK"), 0); CHECK_INT(link_ati_keep(a, ""), 0);
    CHECK_INT(link_ati_keep(a, "+++ATH}\x01\x7F\xC3"), 1); CHECK_STR(a, "???ATH????");
    CHECK_INT(link_ati_keep(a, "0123456789012345678901234567890123456789ABC"), 1);
    CHECK_INT(strlen(a), LINK_ATI_MAX);
}

static unsigned sum(const char *t, int n)
{
    unsigned s = 0;
    int i;
    for (i = 0; i < n; i++) s += (uint8_t)t[i];
    return s & 0xFFu;
}

static void t_lines(void)
{
    char t[LINK_LINE_MAX], hx[3];
    int n = link_line(t, 4, 'A', 0, 37);
    CHECK_INT(n, 19);
    CHECK_INT(memcmp(t, "SBDTE 4 A 0 37 ", 15), 0);
    snprintf(hx, sizeof hx, "%02X", sum(t, 14));
    CHECK_INT(memcmp(t + 15, hx, 2), 0);
    CHECK_INT(memcmp(t + 17, "\r\n", 2), 0);
    n = link_line(t, 8, 'C', 2, 65535);
    CHECK_INT(memcmp(t, "SBDTE 8 C 2 65535 ", 18), 0);
    n = link_ati_line(t, "");
    CHECK_INT(n, 11);
    CHECK_INT(memcmp(t, "SBATI  ", 7), 0);                                       /* no answer: two spaces */
    n = link_ati_line(t, "0123456789012345678901234567890123456789");
    CHECK(n <= (int)LINK_LINE_MAX);
}

static void t_crc(void)
{
    CHECK_INT(om_dte_crc(""), 0);
    CHECK(om_dte_crc(NETLINK) != om_dte_crc("SEGA NetLink Adapter MP1.01"));
}

#include "linkrtt.h"
/* "SBRTT <ms> <sum>": nothing before four answers, the third of them, again only when it moved */
static void own_line(void)
{
    link_rtt_t r = { { 0 }, 0, 0 };
    char t[LINK_RTT_MAX + 1];
    int n, k;
    CHECK_INT(link_rtt(&r, t, 7, 60), 0); CHECK_INT(link_rtt(&r, t, 200, 60), 0); CHECK_INT(link_rtt(&r, t, 8, 60), 0);
    n = link_rtt(&r, t, 6, 60);                            /* one slow answer is not the line's */
    CHECK(n > 0 && n <= (int)LINK_RTT_MAX); t[n] = 0;
    CHECK(!strncmp(t, "SBRTT 133 ", 10) && !strcmp(t + n - 2, "\r\n"));
    for (k = 0; k < 20; k++) CHECK_INT(link_rtt(&r, t, 7 + (k & 1), 60), 0);
    for (n = k = 0; k < 4 && !n; k++) n = link_rtt(&r, t, 300, 50);
    t[n] = 0;
    CHECK(!strncmp(t, "SBRTT 5100 ", 11));                 /* what a frame counter of a byte holds, PAL */
}

int main(void)
{
    own_line();
    t_rule_table();
    t_reattach();
    t_ati_keep();
    t_lines();
    t_crc();
    return th_done("test_ondte");
}
