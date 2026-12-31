/* menu/host-tests/test_onupdate.c -- the adapter's own update, offered between the modem and the call (menu/app/onupdate.c,
 * online/sb/p2upd.h), under the real link and screens. The adapter's lines in full: online/sb/panel/tests/test_update.c. BSD-3-Clause. */
#include "fake_onnet.h"
#include "../app/onupdate.c"

enum { NONE, READY, RUNS, DONE, FAILED };
static int s_adapter, s_is, s_n, s_asks, s_orders, s_laters, s_restarts, s_open_, s_dead, s_knocks, s_speed;
static uint32_t s_back;                                 /* the frame it is back from its restart; 0: it does not restart */
static char s_got[64];

int p2bus_on(void) { return s_adapter && s_open_; }
int modem_is_open(void) { return s_open_; }
void modem_let_go(void) { s_open_ = 0; }
int modem_adapter_open(void)
{
    s_knocks++;
    s_open_ = s_back && g_frames >= s_back;
    return s_open_;
}

static void answers(const char *t)
{
    if (s_rx_at == s_rx_n) s_rx_at = s_rx_n = 0;
    strcpy((char *)s_rx + s_rx_n, t);
    s_rx_n += (int)strlen(t);
}

static void at_line(const uint8_t *b, int len)
{
    char t[24];
    if (*b != '\r') { memcpy(s_got, b, (size_t)len); s_got[len] = 0; return; }
    if (!s_open_ || s_dead || (s_restarts && g_frames < s_back)) return;
    if (!strcmp(s_got, "AT%U?")) {
        s_asks++;
        if (s_is == RUNS && !s_dead && s_speed && (s_n += s_speed) > 99) s_is = DONE;
        if (s_is == READY || s_is == DONE) snprintf(t, sizeof t, "\r\n%%U:%d,0.1.1\r\n", s_is);
        else if (s_is) snprintf(t, sizeof t, "\r\n%%U:%d,%d\r\n", s_is, s_n);
        else strcpy(t, "\r\n%U:0\r\n");
        answers(t);
    } else if (!strcmp(s_got, "AT%U=1")) { s_orders++; s_is = RUNS; s_n = 0; }
    else if (!strcmp(s_got, "AT%U=L")) { s_laters++; s_is = NONE; }
    else if (!strcmp(s_got, "AT%U=R")) { s_restarts++; s_is = NONE; s_back = g_frames + 480u; }
    answers("\r\nOK\r\n");
}

static void starts(int adapter, int is)
{   /* the program is loaded anew */
    reset("WARY");
    memset(&g_upd, 0, sizeof g_upd);
    s_at_line = at_line;
    s_adapter = adapter; s_is = is; s_n = 0; s_open_ = 1; s_dead = 0; s_back = 0; s_speed = 7;
    s_got[0] = 0;
    s_asks = s_orders = s_laters = s_restarts = s_knocks = 0;
}

static uint32_t wait(int (*until)(void), uint32_t most)
{
    uint32_t f = g_frames;
    while (!until() && g_frames - f < most) frames(1);
    return g_frames - f;
}
static int offered(void) { return u.dl == OM_DL_UPDATE; }
static int online(void) { return u.sess.st == OM_SS_ONLINE; }
static int said_sorry(void) { return u.dl == OM_DL_UPDATING && strstr(u.dl_title, "didn't work") != 0; }
static int restarts(void) { return u.dl == OM_DL_UPDATING && !strcmp(u.dl_title, "Restarting the adapter"); }
static void connect_pressed(void) { om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A); }

static void lost(void)
{   /* power or WiFi lost in the middle: what the player reads, then the call */
    int dead;
    for (dead = 0; dead < 2; dead++) {
        uint32_t looked, n;
        starts(1, READY);
        connect_pressed();
        CHECK(wait(offered, 60) < 60);
        CHECK_STR(u.dl_title, "Adapter update 0.1.1 is ready."); CHECK_STR(u.dl_line, "Update now"); CHECK_INT(u.upd_bar, 0);
        frames(200);
        CHECK_INT(u.dl, OM_DL_UPDATE); CHECK_INT(s_dials, 0); CHECK_INT(s_orders, 0);
        om_onui_press(&u, OM_PK_A);
        frames(100);
        CHECK_INT(s_orders, 1); CHECK_INT(u.dl, OM_DL_UPDATING); CHECK_STR(u.dl_title, "Updating the adapter."); CHECK_STR(u.dl_line, "Don't switch off.");
        CHECK(u.upd_bar > 10 && u.upd_bar < 60);
        om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_ST);      /* no key ends it */
        CHECK_INT(u.dl, OM_DL_UPDATING);
        if (dead) s_dead = 1; else s_speed = 0;
        looked = s_modem_at;
        n = wait(said_sorry, 9000);
        CHECK(n > 3400 && n < 3760);
        CHECK_STR(u.dl_title, "The update didn't work."); CHECK_STR(u.dl_line, "Going online with the current version."); CHECK_INT(u.upd_bar, 0);
        CHECK_INT(s_dials, 0); CHECK_INT(s_open_, 0);
        n = wait(online, 1000);
        CHECK(n >= 180 && n < 340);
        CHECK(s_modem_at != looked);                                    /* the modem was looked for again */
        CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(s_dials, 1); CHECK_INT(s_restarts, 0); CHECK_INT(u.sc, OM_SC_LOBBY);
    }
}

static void whole_way(void)
{
    uint8_t bar = 0;
    int ups = 0, n;
    starts(1, READY);
    connect_pressed();
    (void)wait(offered, 60);
    om_onui_press(&u, OM_PK_A);
    for (n = 0; n < 6000 && !restarts(); n++) { frames(1); if (u.upd_bar) { ups += u.upd_bar > bar; CHECK(u.upd_bar >= bar && u.upd_bar <= 100); bar = u.upd_bar; } }
    CHECK(ups > 8); CHECK_INT(u.upd_bar, 0);
    CHECK(wait(online, 900) < 600);
    CHECK_INT(s_restarts, 1); CHECK_INT(s_dials, 1); CHECK_INT(u.dl, OM_DL_NONE);
    starts(1, DONE);                                                    /* installed before: only the restart */
    connect_pressed();
    (void)wait(offered, 60);
    CHECK_STR(u.dl_line, "Restart now");
    om_onui_press(&u, OM_PK_A);
    CHECK(wait(online, 900) < 600);
    CHECK_INT(s_orders, 0); CHECK_INT(s_restarts, 1);
    starts(1, DONE);                                                    /* it never comes back */
    connect_pressed();
    (void)wait(offered, 60);
    om_onui_press(&u, OM_PK_A);
    (void)wait(restarts, 60);
    s_back = 0x7FFFFFFFu;
    CHECK(wait(said_sorry, 9000) <= 3660);
    (void)wait(online, 1000);
    CHECK_INT(s_dials, 1);
}

static void later(void)
{
    int k;
    for (k = 0; k < 2; k++) {
        starts(1, READY);
        connect_pressed();
        (void)wait(offered, 60);
        if (k) { om_onui_press(&u, OM_PK_RIGHT); om_onui_press(&u, OM_PK_A); }
        else om_onui_press(&u, OM_PK_B);
        CHECK(wait(online, 100) < 60);
        CHECK_INT(s_laters, 1); CHECK_INT(s_orders, 0); CHECK_INT(s_dials, 1); CHECK_INT(u.dl, OM_DL_NONE);
        om_onui_press(&u, OM_PK_C); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);     /* Disconnect, and online again */
        frames(2);
        s_is = READY;
        s_asks = 0;
        connect_pressed();
        (void)wait(online, 100);
        CHECK_INT(s_asks, 0); CHECK_INT(s_dials, 2);
    }
}

static uint32_t to_online(int adapter, int is)
{
    starts(adapter, is);
    connect_pressed();
    return wait(online, 1000);
}

static void nothing_said(void)
{
    uint32_t modem, f;
    int is;
    s_at_line = 0;
    reset("WARY");
    s_adapter = 0;
    connect_pressed();
    modem = wait(online, 1000);
    CHECK_INT(to_online(0, READY), modem); CHECK_INT(s_asks, 0); CHECK_INT(s_got[0], 0);          /* a modem: not a byte, not a frame */
    for (is = NONE; is <= FAILED; is++) {
        if (is == READY || is == DONE) continue;
        s_speed = 0;
        CHECK((f = to_online(1, is)) <= modem + 2u); CHECK_INT(s_asks, 1); CHECK_INT(u.dl, OM_DL_NONE);
        (void)f;
    }
    starts(1, READY);                                                   /* back from a room's game */
    om_glue_back(&g, &u, g_frames);
    connect_pressed();
    (void)wait(online, 1000);
    CHECK_INT(s_asks, 0); CHECK_INT(s_dials, 1);
    (void)to_online(1, NONE);                                           /* the call lost: the redial asks nothing */
    s_is = READY;
    s_asks = 0;
    s_dcd = 0; s_silent = 1;
    for (is = 0; is < 600 && g.stage == OM_GS_ONLINE; is++) frames(1);
    CHECK(g.stage != OM_GS_ONLINE);
    s_dcd = 1; s_silent = 0;
    (void)wait(online, 3000);
    CHECK(s_dials > 1); CHECK_INT(s_asks, 0); CHECK_INT(u.sess.st, OM_SS_ONLINE);
}

int main(void)
{
    nothing_said();
    lost();
    whole_way();
    later();
    return th_done("test_onupdate");
}
