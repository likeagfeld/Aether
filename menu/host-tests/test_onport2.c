/* menu/host-tests/test_onport2.c -- who has controller port 2 while the menu goes online: SGL until it says the port is out of its
 * reading, the adapter only if it answers, SGL again in every other case and at the end. BSD-3-Clause. */
#include "th.h"
#include "sgl.h"
#include "onparts.h"

static uint8_t s_sr, s_nl, s_held;                      /* s_sr: the last answer's; s_nl: a NetLink: none, there, with a call */
static uint8_t sr_now(void);
static unsigned s_nl_reads;
#define PORT2_SR sr_now()

/* SGL: the mode it was told, what its next requests ask for, how often it refuses */
static uint8_t s_mode, s_kept, s_refuse, s_lag;
int slSetPortMode2(unsigned char mode) { if (s_refuse) { s_refuse--; return -1; } s_mode = mode; return 0; }
int host_get_status(void) { s_kept = s_mode; s_lag = 2; return 0; }

/* the link: an adapter there or not, its call, and that it never touches the port while SGL asks it */
static uint8_t s_there, s_older, s_from, s_call, s_late, s_on, s_knocks, s_wrong, s_ends;
static void touch(void) { if (s_sr != 0xCC) s_wrong++; }
int p2bus_choose(void) { touch(); s_knocks++; s_on = s_there && s_knocks > s_from; return s_on; }
int p2bus_older(void) { return s_older; }
int p2bus_on(void) { return s_on; }
int p2bus_asks(void) { if (!s_on) return 0; touch(); if (!s_late) return 0; s_late--; return 1; }
void p2bus_end(void) { if (s_on) { touch(); s_ends++; } s_on = 0; }
int p2bus_netlink(void) { s_nl_reads++; return s_nl; }
int p2bus_waits(void)
{   /* p2bus.c's rule: online/sb/panel/tests/test_p2bus.c */
    if (p2bus_asks()) return 1;
    if (s_on && !s_call && p2bus_netlink() == 2) { p2bus_end(); s_held = 1; }
    return 0;
}
int p2bus_held(void) { return s_held; }

#include "../app/onport2.c"

static uint32_t s_vb, s_look;
static void field(void);
uint32_t om_v2_vblanks(void) { return s_vb; }
static uint8_t sr_now(void)
{   /* a frame of looks: SGL asks the status first, so the pads' answer stands only shortly before the next V-blank */
    if (++s_look > 60u) { s_look = 1; s_vb++; field(); }
    return s_look < 50u ? 0x6Fu : s_sr;
}
static void field(void)
{   /* SGL's request of the last frame is answered */
    if (s_lag && --s_lag) return;
    s_sr = s_kept == 3 ? 0xCC : 0xC0;
}
static void console(uint8_t there, uint8_t call)
{
    port2_give();
    s_look = 0; s_sr = 0xC0; s_mode = s_kept = s_refuse = s_lag = 0;
    s_there = there; s_call = call; om_call_goes_over(OM_VIA_NETLINK); s_older = s_from = s_late = s_knocks = s_wrong = s_ends = 0;
    s_nl = s_held = 0;
}
static int s_late_ask;
static int choose(int most)
{   /* frames until the modem is chosen */
    int n = 1;
    while (!port2_step(s_late_ask)) { if (++n > most) return -1; s_look = 0; s_vb++; field(); }
    return n;
}
static void plug_netlink(uint8_t call) { s_nl = call ? 2 : 1; }

int main(void)
{
    int n;
    console(0, 0); plug_netlink(0);                     /* a NetLink, nothing or a pad in port 2: SGL has the port again */
    n = choose(20); CHECK(n > 0 && n <= 5);
    CHECK_INT(s_knocks, 1); CHECK_INT(s_mode, 0); CHECK_INT(s_kept, 0); CHECK_INT(s_wrong, 0); CHECK_INT(s_on, 0);

    console(1, 0);                                      /* an adapter: it keeps the port until it is given back */
    s_late = 3;
    n = choose(20); CHECK(n > 0 && n <= 9);
    CHECK_INT(om_call_via(), OM_VIA_ADAPTER);
    CHECK_INT(s_on, 1); CHECK_INT(s_kept, 3); CHECK_INT(s_wrong, 0);
    CHECK_INT(port2_step(0), 1); CHECK_INT(s_knocks, 1); /* asked again: not knocked again */
    port2_give();
    CHECK_INT(s_ends, 1); CHECK_INT(s_mode, 0); CHECK_INT(s_kept, 0); CHECK_INT(s_wrong, 0);
    port2_give(); CHECK_INT(s_ends, 1);

    console(1, 0);                                      /* SGL busy with a request of its own: again a frame later */
    s_refuse = 2;
    n = choose(20); CHECK(n > 0 && n <= 8); CHECK_INT(s_on, 1);

    console(1, 0);                                      /* SGL never says so: no knock, the NetLink */
    port2_step(0); s_kept = 0;
    n = choose(20); CHECK(n > 0 && n <= 11);
    CHECK_INT(s_knocks, 0); CHECK_INT(s_on, 0); CHECK_INT(s_mode, 0); CHECK_INT(s_wrong, 0);

    console(1, 0);                                      /* the player goes back before it is chosen */
    port2_step(0); port2_give();
    CHECK_INT(s_knocks, 0); CHECK_INT(s_mode, 0);

    console(1, 0); plug_netlink(0); choose(20);         /* both, no call: the adapter */
    CHECK_INT(s_on, 1); CHECK_INT(om_call_via(), OM_VIA_BOTH);
    port2_give(); om_call_goes_over(OM_VIA_PICKED);            /* X Use the modem: at once, and SGL keeps the port */
    s_knocks = 0; CHECK_INT(port2_step(0), 1);
    CHECK_INT(s_knocks, 0); CHECK_INT(s_mode, 0); CHECK_INT(om_call_via(), OM_VIA_PICKED);
    console(1, 1); plug_netlink(1); choose(20); CHECK_INT(s_on, 1);    /* both with one: the adapter */
    console(1, 1); plug_netlink(0); choose(20); CHECK_INT(s_on, 1);

    console(0, 0); s_late_ask = 1; n = choose(400);     /* no NetLink either: asked for about 3 s */
    CHECK(n > 150 && n < 220); CHECK_INT(s_mode, 0); CHECK_INT(om_call_via(), OM_VIA_NETLINK);
    console(1, 0); s_from = 40; choose(400);            /* it answers late */
    CHECK_INT(s_on, 1); CHECK_INT(om_call_via(), OM_VIA_ADAPTER);
    s_late_ask = 0;                                     /* else nobody waits for it, and the NetLink is not looked at */
    console(1, 0); s_from = 40; s_nl_reads = 0; n = choose(400);
    CHECK_INT(s_nl_reads, 0);
    CHECK(n > 0 && n <= 5); CHECK_INT(s_on, 0);
    console(0, 0); s_older = 1; n = choose(400);        /* older firmware */
    CHECK(n > 0 && n <= 5); CHECK_INT(om_call_via(), OM_VIA_OLD); CHECK_INT(s_mode, 0);

    console(1, 0); plug_netlink(1); choose(20);         /* the call is the NetLink's */
    CHECK_INT(om_call_via(), OM_VIA_HELD);
    CHECK_INT(s_on, 0); CHECK_INT(s_mode, 0); CHECK_INT(s_wrong, 0);
    return th_done("test_onport2");
}
