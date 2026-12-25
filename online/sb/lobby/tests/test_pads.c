/* lobby/pads.h on scripted pads into the panel, a field at a time as main.c's loop goes: the turn first, on what was read
 * by then, and the field's own read after it. */

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "panel.h"
#include "smpcpad.h"
#include "fake_sbc.h"

static uint32_t g_frames = 1000;
static unsigned g_step[64];                          /* what the panel was given, and in which field */
static uint32_t g_when[64];
static int g_steps, g_to_panel;
static int step(panel_t* p, unsigned b)
{
    if (b && g_steps < 64) { g_step[g_steps] = b; g_when[g_steps++] = g_frames; }
    return g_to_panel ? panel_input(p, b) : PANEL_EV_NONE;
}
#define panel_input step
#include "../pads.h"
#undef panel_input
#ifndef PRESSES                                      /* 64dec274c's */
static int pad_turn(panel_t* p) { return step(p, pad_presses()); }
static void pad_forget(void) {}
#endif

static int checks, fails;
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; if (fails < 40) { printf("FAIL %s:%d: ", __FILE__, __LINE__); \
                           printf(__VA_ARGS__); printf("\n"); } } } while (0)

static panel_t P;
static panel_host_t host;
static int g_ev;
static void field(uint16_t now) { g_frames++; int ev = pad_turn(&P); if (ev) g_ev = ev; pad_seen(now); }
static void rest(int n) { while (n--) field(0); }
static void clear(void) { rest(12); g_steps = g_ev = 0; }

/* n buttons, each down from field on[i] for len[i] fields. */
static void play(const uint16_t* b, const int* on, const int* len, int n)
{
    for (int f = 0; f < 40; f++) {
        uint16_t now = 0;
        for (int i = 0; i < n; i++) if (f >= on[i] && f < on[i] + len[i]) now |= b[i];
        field(now);
    }
}

static const uint16_t k_pad[10] = { PAD_A, PAD_B, PAD_C, PAD_START, PAD_UP, PAD_DOWN, PAD_LEFT, PAD_RIGHT, PAD_X, PAD_Y };
static const unsigned k_to[10] = { PANEL_A, PANEL_B, PANEL_C, PANEL_START, PANEL_UP, PANEL_DOWN, PANEL_LEFT, PANEL_RIGHT, PANEL_X, PANEL_Y };

static void combination(void)
{
    static const uint16_t four[4] = { PAD_B, PAD_C, PAD_A, PAD_START };
    clear();
    for (int i = 0; i < 10; i++) field(PAD_ABCS);
    rest(8);
    for (int s = 0; s < 625; s++) {                  /* each button 0 to 4 fields after the start */
        int on[4] = { s % 5, s / 5 % 5, s / 25 % 5, s / 125 }, len[4] = { 20, 21, 22, 20 }, lo = 9, hi = 0;
        for (int i = 0; i < 4; i++) { if (on[i] < lo) lo = on[i]; if (on[i] > hi) hi = on[i]; }
        clear();
        play(four, on, len, 4);
        /* main.c's turn comes before the field's read, so one that completes 4 fields on is just too late */
        if (hi - lo < 4) CHECK(!g_steps, "the combination at %d %d %d %d: %X acted", on[0], on[1], on[2], on[3], g_step[0]);
        else for (int i = 0; i < g_steps; i++)
            for (int k = 0; k < 4; k++)
                if (k_to[k] == g_step[i]) CHECK(on[k == 0 ? 2 : k == 3 ? 3 : k - 1] == lo, "of 4 fields apart only the first acts: %X", g_step[i]);
    }
}

static void alone(void)
{
    for (int i = 0; i < 10; i++)
        for (int len = 1; len < 9; len++) {
            int on = 0, want = i > 3 ? 1 : len < 4 ? len + 1 : 4;
            clear();
            uint32_t t = g_frames + 1;
            play(&k_pad[i], &on, &len, 1);
            CHECK(g_steps == 1 && g_step[0] == k_to[i] && (int)(g_when[0] - t) == want, "button %d for %d fields: %d steps, at %d", i, len,
                  g_steps, (int)(g_when[0] - t));
        }
    clear();                                         /* a held direction repeats after 30 fields */
    for (int i = 0; i < 60; i++) field(PAD_DOWN);
    CHECK(g_steps > 5 && g_steps < 12, "the repeat: %d steps", g_steps);
    int n = g_steps;
    for (int i = 0; i < 9; i++) field(PAD_DOWN | PAD_A);
    CHECK(g_step[n] == PANEL_A || (g_step[n] == PANEL_DOWN && g_step[n + 1] == PANEL_A && g_when[n] < g_when[n + 1] - 3), "A before the repeat goes on: %X %X", g_step[n], g_step[n + 1]);
    CHECK(g_step[g_steps - 1] == PANEL_DOWN, "and it goes on");
}

/* Any two buttons, the second 0 to 5 fields after the first, the first held on or let go. */
static void pairs(void)
{
    for (int a = 0; a < 10; a++)
        for (int b = 0; b < 10; b++)
            for (int gap = a < b ? 0 : 1; gap < 6; gap++)
                for (int len = 1; len < 12; len += 3) {
                    uint16_t two[2] = { k_pad[a], k_pad[b] };
                    int on[2] = { 0, gap }, l[2] = { len, 9 };
                    if (a == b) continue;
                    clear();
                    uint32_t t = g_frames + 1;
                    play(two, on, l, 2);
                    CHECK(g_steps == 2 && g_step[0] == k_to[a] && g_step[1] == k_to[b], "%d, then %d after %d fields (held %d): %d steps, %X %X",
                          a, b, gap, len, g_steps, g_step[0], g_step[1]);
                    if (b > 3) CHECK((int)(g_when[1] - t) == gap + 1, "the direction at once: %d", (int)(g_when[1] - t));
                }
}

static void open_panel(void)
{
    fake_reset();
    fake_rooms_on();
    memset(&host, 0, sizeof(host));
    host.can_rename = 2;
    fake.st.lobby = SB_LB_IN;
    fake_game(1, SB_GAME_HERE | SB_GAME_PLAYABLE, "WWWWWWWWWWW3WWWWWWWWWWWW");
    fake_room(1, 0, 1, 12, "WWWWWWWWWWWW", 1);
    fake_room(2, 0, 1, 12, "ANNA", 2);
    fake_rooms_changed();
    panel_init(&P, &host);
    panel_set_online(&P, 1, 0, "WWWWWWWWWWWW");
    (void)panel_poll(&P);
}

static void keyboard(void)
{
    for (int gap = 0; gap < 6; gap++)
        for (int hold = 2; hold < 12; hold += 3) {
            static const uint16_t two[2] = { PAD_A, PAD_RIGHT }, owt[2] = { PAD_RIGHT, PAD_A };
            int on[2] = { 0, gap }, len[2] = { hold, 3 };
            for (int k = 0; k < 2; k++) {
                if (k && !gap) continue;             /* at one instant: A first */
                clear();
                panel_rename(&P);
                P.edit[0] = '\0';
                P.edit_pos = 0;
                P.key = 10;                          /* A */
                play(k ? owt : two, on, len, 2);
                CHECK(!strcmp(P.edit, k ? "B" : "A") && P.key == 11, "%s %d fields apart: typed '%s', key %d", k ? "RIGHT, A" : "A, RIGHT",
                      gap, P.edit, P.key);
                P.screen = PANEL_S_LOBBY;
            }
        }
    for (int pace = 2; pace < 8; pace++) {           /* a run of letters, each key's A still down as the next button goes */
        clear();
        panel_rename(&P);
        P.edit[0] = '\0';
        P.edit_pos = 0;
        P.key = 10;
        for (int i = 0; i < 9; i++) {
            for (int f = 0; f < pace; f++) field(f == 0 && i ? PAD_A | PAD_RIGHT : PAD_A);
            for (int f = 0; f < pace; f++) field(f == 0 ? PAD_A | PAD_RIGHT : PAD_RIGHT);
        }
        rest(12);
        CHECK(!strcmp(P.edit, "ABCDEFGHI"), "typed every %d fields: '%s'", 2 * pace, P.edit);
        P.screen = PANEL_S_LOBBY;
    }
}

static void lobby(void)
{
    static const uint16_t two[2] = { PAD_A, PAD_DOWN }, owt[2] = { PAD_DOWN, PAD_A };
    for (int gap = 0; gap < 6; gap++)
        for (int k = 0; k < 2; k++) {                /* on the first room: A opens its question, DOWN goes to Watch */
            int on[2] = { 0, gap }, len[2] = { 9, 3 };
            if (k && !gap) continue;
            open_panel();
            clear();
            g_to_panel = 1;
            field(PAD_DOWN); rest(3);
            fake.log[0] = '\0';
            play(k ? owt : two, on, len, 2);
            CHECK(P.screen == PANEL_S_RJOIN && P.sel_room == (k ? 2 : 1) && (P.row[P.sel].text[0] == 'W') == !k,
                  "%s %d fields apart: screen %d, room %d, on '%s'", k ? "DOWN, A" : "A, DOWN", gap, P.screen, P.sel_room, P.row[P.sel].text);
        }
    open_panel();                                    /* an event stops the turn; the press after it comes the next field */
    clear();
    play(two, (const int[2]){ 0, 1 }, (const int[2]){ 9, 3 }, 2);
    CHECK(g_ev == PANEL_EV_POLL && g_steps == 2 && g_when[1] == g_when[0] + 1, "New room, then DOWN: %d, %d steps", g_ev, g_steps);
}

/* A direction held over from the page before, however long, is not the question's until it has come up. */
static void held_over(void)
{
    open_panel();
    clear();
    g_to_panel = 1;
    for (int i = 0; i < 50; i++) field(PAD_UP);      /* it repeats */
    CHECK(g_steps > 3, "the repeat: %d", g_steps);
    for (int i = 0; i < 100 && P.row[P.sel].text[0] != ' '; i++) field(PAD_UP);
    for (int i = 0; i < 60; i++) field(PAD_UP | PAD_A);
    CHECK(P.screen == PANEL_S_RJOIN && !strcmp(P.row[P.sel].text, "Play"), "UP held on: '%s' on %d", P.row[P.sel].text, P.screen);
    rest(2);
    field(PAD_UP); rest(2);
    CHECK(!strcmp(P.row[P.sel].text, "Cancel"), "pressed again: '%s'", P.row[P.sel].text);
    for (int i = 0; i < 34; i++) field(PAD_UP);
    CHECK(!strcmp(P.row[P.sel].text, "Play"), "and it repeats there: '%s'", P.row[P.sel].text);

    open_panel();                                    /* DOWN pressed after A is the question's, its repeat too */
    clear();
    field(PAD_DOWN); rest(3);
    field(PAD_A); field(PAD_A | PAD_DOWN);
    for (int i = 0; i < 34; i++) field(PAD_DOWN);
    CHECK(P.screen == PANEL_S_RJOIN && !strcmp(P.row[P.sel].text, "Cancel"), "A, then DOWN held: '%s'", P.row[P.sel].text);

    open_panel();                                    /* a question the program opens: DOWN went down just before, or is held */
    for (int late = 0; late < 2; late++) {
        clear();
        for (int i = 0; !late && i < 40; i++) field(PAD_DOWN);
        if (late) { g_frames++; pad_seen(PAD_DOWN); }
        fake.rooms.room[late].flags |= SB_RF_INVITED;
        fake_rooms_changed();
        (void)panel_poll(&P);
        CHECK(P.screen == PANEL_S_ASK && !strcmp(P.row[P.sel].text, "Accept"), "the invite: %d", P.screen);
        for (int i = 0; i < 50; i++) field(PAD_DOWN);
        CHECK(!strcmp(P.row[P.sel].text, "Accept"), "%d: DOWN held on: '%s'", late, P.row[P.sel].text);
        rest(2);
        field(PAD_DOWN); rest(2);
        CHECK(!strcmp(P.row[P.sel].text, "Decline"), "pressed again: '%s'", P.row[P.sel].text);
        field(PAD_B); rest(6);
    }

    clear();                                         /* a message is not taken away by it */
    for (int i = 0; i < 40; i++) field(PAD_DOWN);
    panel_message(&P, "Online", "The host did not take it.");
    for (int i = 0; i < 90; i++) field(PAD_DOWN);
    CHECK(P.screen == PANEL_S_MESSAGE, "the message stands: %d", P.screen);
    field(PAD_DOWN | PAD_A); rest(6);
    CHECK(P.screen != PANEL_S_MESSAGE, "A takes it away");
}

/* Read while the program waits for the helper, with no turn between. */
static void busy(void)
{
    static const uint16_t type[8] = { PAD_A, PAD_A | PAD_RIGHT, PAD_RIGHT, PAD_RIGHT | PAD_A, PAD_A, 0, PAD_A, 0 };
    clear();
    for (int i = 0; i < 8; i++) { g_frames++; pad_seen(type[i]); }
    rest(6);
    CHECK(g_steps == 4 && g_step[0] == PANEL_A && g_step[1] == PANEL_RIGHT && g_step[2] == PANEL_A && g_step[3] == PANEL_A,
          "four presses: %d", g_steps);
    clear();
    g_frames++; pad_seen(PAD_A); g_frames += 2; pad_seen(PAD_ABCS); g_frames += 9; pad_seen(0);
    rest(6);
    CHECK(!g_steps, "the combination: %d", g_steps);
    clear();
    g_frames++; pad_seen(PAD_A); g_frames++; pad_seen(PAD_A | PAD_RIGHT); g_frames++; pad_seen(PAD_ABCS); g_frames += 9; pad_seen(0);
    rest(6);
    CHECK(g_steps == 2 && g_step[0] == PANEL_A && g_step[1] == PANEL_RIGHT, "A, RIGHT, then the combination: A stays: %d", g_steps);
    clear();
    for (int i = 0; i < 100; i++) { g_frames++; pad_seen(i & 1 ? PAD_X : 0); }
    pad_forget();
    pad_seen(0);
    rest(6);
    CHECK(!g_steps, "a card's presses are not the next page's: %d", g_steps);
}

int main(void)
{
    combination();
    alone();
    pairs();
    busy();
    open_panel();
    g_to_panel = 1;
    keyboard();
    lobby();
    held_over();
    printf("test_pads: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
