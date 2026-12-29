/* main.c's pads on the host: run.sh cuts pad_edges, pn_presses, pn_input and pad_line into main_pads.inc; smpcpad.c reads a
 * made-up SMPC. What a direction held over a page change does, and when the 3D pad's line is up. */

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static uint8_t g_smpc[0x80];
#define REG8(a) g_smpc[(a) & 0x7Fu]
#define SB_P2LINK                /* both modems: pad_port2_link is there */
#include "smpcpad.c"
#include "panel.h"
#include "fake_sbc.h"
#include "padline.h"
#include "dirhold.h"

uint32_t g_frames = 1000;
uint16_t sbc_remote_pad(uint32_t now) { (void)now; return 0; }

static panel_t PN;
static panel_host_t host;
static int g_pad_rule;
#include "main_pads.inc"

static int checks, fails;
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; if (fails < 40) { printf("FAIL %s:%d: ", __FILE__, __LINE__); \
                           printf(__VA_ARGS__); printf("\n"); } } } while (0)

/* ---- the SMPC's answer ---- */

/* One port: a pad right in it (id), or a tap of n sockets; 0xFF an empty one. */
static int g_o;
static void port(int tap, const uint8_t* id, int n, uint16_t held)
{
    if (!n) { REG8(SMPC_OREG(g_o++)) = 0xF0; return; }
    REG8(SMPC_OREG(g_o++)) = (uint8_t)(tap ? 0x10 | n : 0xF1);
    for (int i = 0; i < n && g_o < 32; i++) {
        REG8(SMPC_OREG(g_o++)) = id[i];
        for (int k = 0; id[i] != 0xFF && k < (id[i] & 15) && g_o < 32; k++)
            REG8(SMPC_OREG(g_o++)) = k == 0 ? (uint8_t)~held : k == 1 ? (uint8_t)(~held >> 8) : 0x80;
    }
}

static uint16_t pads(uint8_t one, uint8_t two, uint16_t held)
{
    memset(g_smpc, 0, sizeof(g_smpc));
    g_o = 0;
    port(0, &one, one != 0xFF, held);
    port(0, &two, two != 0xFF, 0);
    return pad_take();
}

static uint16_t tapped(int in, const uint8_t* id, int n, uint8_t other)
{
    memset(g_smpc, 0, sizeof(g_smpc));
    g_o = 0;
    if (!in) port(1, id, n, 0);
    port(0, &other, other != 0xFF, 0);
    if (in) port(1, id, n, 0);
    return pad_take();
}

static int up(const char* title)
{
    g_pad_rule = sb_pad_rule(title);
    pad_line();
    return PN.pad_line;
}

static void line(void)
{
    static const char *const first[] = { "CHO ANIKI", "DIE HARD ARCADE", "RADIANT SILVERGUN" }, *const oasis = "THE LEGEND OF OASIS",
                      *const any[] = { "STREET FIGHTER ALPHA", "THREE DIRTY DWARVES" },
                      *const none[] = { "BLAST CHAMBER", "SATURN BOMBERMAN", "GUARDIAN HEROES", "", "CHO ANIKI 2" };
    static const uint8_t t1[6] = { 0x16, 0x02, 0xFF, 0xFF, 0xFF, 0xFF }, t2[6] = { 0xFF, 0x16, 0xFF, 0xFF, 0xFF, 0xFF },
                         t3[6] = { 0x02, 0x16, 0xFF, 0xFF, 0xFF, 0xFF };
    panel_init(&PN, &host);
    CHECK(pads(0x16, 0xFF, PAD_A) == PAD_A && g_pad_ids == 2 && g_pad_id[0] == 0x16 && g_pad_id[1] == 0xFF, "our own pages take it");
    pad_port2_link = true;                           /* the WiFi adapter has port 2: asked for port 1 only */
    pad_begin();
    CHECK(pads(0x16, 0x02, PAD_A) == PAD_A && g_pad_ids == 1 && g_pad_id[0] == 0x16, "nothing is read as port 2's");
    pad_port2_link = false;
    pad_begin();
    CHECK(pads(0x16, 0x02, PAD_A) == PAD_A && g_pad_ids == 2 && g_pad_id[1] == 0x02, "port 2 again");
    for (int i = 0; i < 3; i++) {                    /* port 1 alone */
        (void)pads(0x16, 0xFF, 0); CHECK(up(first[i]), "%s: analog", first[i]);
        (void)pads(0x16, 0x02, 0); CHECK(up(first[i]), "%s: port 2 does not play", first[i]);
        (void)pads(0x02, 0x16, 0); CHECK(!up(first[i]), "%s: port 1 is digital", first[i]);
        (void)pads(0xFF, 0x16, 0); CHECK(!up(first[i]), "%s: port 2 is not read, whatever its mode", first[i]);
        (void)tapped(0, t1, 6, 0xFF); CHECK(up(first[i]), "%s: a tap's first socket", first[i]);
        (void)tapped(0, t3, 6, 0x16); CHECK(!up(first[i]), "%s: a tap's first socket is digital", first[i]);
    }
    (void)pads(0x16, 0x02, 0); CHECK(up(oasis), "the first device");
    (void)pads(0xFF, 0x16, 0); CHECK(up(oasis), "port 2 with port 1 empty");
    (void)pads(0x02, 0x16, 0); CHECK(!up(oasis), "port 1 first");
    (void)tapped(0, t2, 6, 0x02); CHECK(up(oasis), "past a tap's empty socket");
    (void)tapped(1, t1, 6, 0x02); CHECK(!up(oasis), "a tap in port 2 comes after port 1's pad");
    for (int i = 0; i < 2; i++) {                    /* the first pad the game takes, in any port */
        (void)pads(0x16, 0xFF, 0); CHECK(up(any[i]), "%s: analog", any[i]);
        (void)pads(0xFF, 0x16, 0); CHECK(up(any[i]), "%s: in port 2", any[i]);
        (void)pads(0x16, 0x02, 0); CHECK(!up(any[i]), "%s: the other pad plays", any[i]);
        (void)pads(0x16, 0x15, 0); CHECK(!up(any[i]), "%s: a Mission Stick plays", any[i]);
        (void)tapped(0, t1, 6, 0xFF); CHECK(!up(any[i]), "%s: a pad on the tap plays", any[i]);
        (void)tapped(0, t2, 6, 0xFF); CHECK(up(any[i]), "%s: a tap with it alone", any[i]);
    }
    for (int i = 0; i < 5; i++) { (void)pads(0x16, 0x16, 0); CHECK(!up(none[i]), "'%s' takes it, or is not known", none[i]); }
    static const uint8_t other[] = { 0x02, 0xFF, 0x15, 0x13, 0xE3, 0x34 };
    for (unsigned k = 0; k < sizeof(other); k++)
        for (int i = 0; i < 3; i++) {
            (void)pads(other[k], 0xFF, 0);
            CHECK(!up(first[i]) && !up(oasis) && !up(any[0]), "ID %02X is no 3D pad in analog mode", other[k]);
        }

    /* switched while a page is up: drawn again at each change and not else */
    PN.dirty = 0;
    static const struct { uint8_t id; int line; } k[] = { { 0x02, 0 }, { 0x16, 1 }, { 0x16, 1 }, { 0xFF, 0 }, { 0x02, 0 }, { 0x16, 1 }, { 0x02, 0 } };
    (void)pads(0x02, 0xFF, 0);
    (void)up(first[0]);
    for (unsigned i = 0, was = 0; i < sizeof(k) / sizeof(k[0]); was = (unsigned)k[i++].line) {
        PN.dirty = 0;
        (void)pads(k[i].id, 0xFF, 0);
        pad_line();
        CHECK(PN.pad_line == k[i].line && PN.dirty == ((int)was != k[i].line), "step %u: line %d, dirty %d", i, PN.pad_line, PN.dirty);
    }
}

/* ---- the directions ---- */

static int g_moves;                                  /* directions the panel was given */
static void field(uint16_t held)
{
    g_frames++;
    pad_edges(pads(0x02, 0xFF, held));
    unsigned in = pn_presses();
    g_moves += (in & (PANEL_UP | PANEL_DOWN | PANEL_LEFT | PANEL_RIGHT)) != 0;
    (void)pn_input(in);
}
static void hold(uint16_t held, int n) { while (n--) field(held); }
static const char* on(void) { return PN.row[PN.sel].text; }

static void lobby(void)
{
    fake_reset();
    fake_rooms_on();
    memset(&host, 0, sizeof(host));
    host.only_game = 1;
    host.can_rename = 2;
    fake.st.lobby = SB_LB_IN;
    fake_game(1, SB_GAME_HERE | SB_GAME_PLAYABLE, "CHO ANIKI");
    fake_room(1, 0, 1, 2, "ANNA", 1);
    fake_room(2, 0, 1, 2, "KAZ", 2);
    fake_rooms_changed();
    panel_init(&PN, &host);
    panel_set_online(&PN, 1, 0, "MIKA");
    (void)panel_poll(&PN);
    hold(0, 3);
    g_moves = 0;
}

static void directions(void)
{
    static const uint16_t k_dir[2] = { PAD_UP, PAD_DOWN };
    for (int d = 0; d < 2; d++)
        for (int held = 2; held < 34; held++) {      /* held before A for so long, with or without the repeat: on a room */
            lobby();
            for (int i = 0; !d && i < 3; i++) { hold(PAD_DOWN, 1); hold(0, 1); }
            hold(k_dir[d], held);
            hold((uint16_t)(k_dir[d] | PAD_A), 6);
            CHECK(PN.screen == PANEL_S_RJOIN && !strcmp(on(), "Play"), "%d fields, then A: '%s' on %d", held, on(), PN.screen);
            hold(k_dir[d], 90);
            CHECK(!strcmp(on(), "Play"), "still held: '%s'", on());
            hold(0, 1);
            hold(k_dir[d], 1);
            CHECK(!strcmp(on(), d ? "Watch" : "Cancel"), "let go once, it counts: '%s'", on());
        }

    lobby();                                         /* the repeat brings the cursor to a room, A follows in it */
    g_moves = 0;
    hold(PAD_DOWN, 32);
    CHECK(g_moves == 2 && on()[0] == ' ', "a press and a repeat: %d, '%s'", g_moves, on());
    hold(PAD_DOWN | PAD_A, 60);
    CHECK(PN.screen == PANEL_S_RJOIN && !strcmp(on(), "Play") && g_moves == 2, "the question's cursor stands: '%s', %d", on(), g_moves);

    lobby();                                         /* pressed after the A that opened the question: the question's */
    hold(PAD_DOWN, 1); hold(0, 1);
    g_frames++;
    pad_edges(pads(0x02, 0xFF, PAD_A));
    unsigned in = pn_presses();
    pad_edges(pads(0x02, 0xFF, PAD_A));
    (void)panel_input(&PN, in);
    pad_edges(pads(0x02, 0xFF, PAD_A | PAD_DOWN));   /* while the request ran */
    (void)pn_input(0);
    field(PAD_A | PAD_DOWN);
    CHECK(PN.screen == PANEL_S_RJOIN && !strcmp(on(), "Watch"), "A, then DOWN: '%s'", on());
    hold(PAD_DOWN, 31);
    CHECK(!strcmp(on(), "Cancel"), "and held on it repeats: '%s'", on());
    lobby();                                         /* and so does one let go and pressed again */
    hold(PAD_DOWN, 1); hold(PAD_DOWN | PAD_A, 2); hold(0, 1);
    hold(PAD_DOWN, 31);
    CHECK(PN.screen == PANEL_S_RJOIN && !strcmp(on(), "Cancel"), "a press and its repeat: '%s'", on());

    for (int late = 0; late < 2; late++) {           /* a question that comes by itself: DOWN held long, or down since the poll */
        lobby();
        if (!late) hold(PAD_DOWN, 40);
        else { g_frames++; pad_edges(pads(0x02, 0xFF, PAD_DOWN)); }
        fake.rooms.room[1].flags |= SB_RF_INVITED;
        fake_rooms_changed();
        (void)panel_poll(&PN);
        CHECK(PN.screen == PANEL_S_ASK && !strcmp(on(), "Accept"), "the invite: '%s'", on());
        hold(PAD_DOWN, 60);
        CHECK(!strcmp(on(), "Accept"), "%d: DOWN held on: '%s'", late, on());
        hold(0, 1); hold(PAD_DOWN, 1);
        CHECK(!strcmp(on(), "Decline"), "pressed again: '%s'", on());
        hold(PAD_DOWN, 2);
        fake.rooms.room[1].flags &= (uint8_t)~SB_RF_INVITED;      /* that one ends, another room asks at once */
        fake.rooms.room[0].flags |= SB_RF_INVITED;
        fake_rooms_changed();
        (void)panel_poll(&PN);
        CHECK(PN.screen == PANEL_S_ASK && PN.prompt_arg == 1, "the next invite: %d", PN.prompt_arg);
        hold(PAD_DOWN, 60);
        CHECK(!strcmp(on(), "Accept"), "a new question, DOWN still held: '%s'", on());
    }

    lobby();                                         /* a message stays up under it, a button takes it away */
    hold(PAD_DOWN, 40);
    panel_message(&PN, "Online", "The host did not take it.");
    hold(PAD_DOWN, 90);
    CHECK(PN.screen == PANEL_S_MESSAGE, "the message stands: %d", PN.screen);
    hold(PAD_DOWN | PAD_A, 1);
    CHECK(PN.screen == PANEL_S_LOBBY, "A takes it away: %d", PN.screen);

    lobby();                                         /* the room's popup is a question of the same screen */
    fake_room(3, SB_RF_MINE | SB_RF_HOST, 1, 2, "MIKA", 0);
    fake_member(0, 0, SB_M_HOST, "MIKA");
    fake_member(1, 1, 0, "ANNA");
    fake_rooms_changed();
    PN.opening = 1;
    (void)panel_poll(&PN);
    hold(0, 2);
    CHECK(PN.screen == PANEL_S_ROOM, "our room: %d", PN.screen);
    CHECK(PN.row[PN.sel].arg == 0, "on our seat: '%s'", on());
    hold(PAD_DOWN, 1);
    hold(PAD_DOWN | PAD_A, 3);
    if (PN.ldl == PANEL_LDL_ACTS) {
        int sel = PN.ldl_sel;
        hold(PAD_DOWN, 80);
        CHECK(PN.ldl_sel == sel, "the popup's cursor stands: %d", PN.ldl_sel);
        hold(0, 1); hold(PAD_DOWN, 1);
        CHECK(PN.ldl_sel == sel + 1, "and goes on a new press: %d", PN.ldl_sel);
    } else CHECK(0, "no popup: %d", PN.ldl);

    lobby();                                         /* on one page as before: a press, 30 fields, then every 4 */
    hold(PAD_DOWN, 30);
    CHECK(g_moves == 1, "no repeat yet: %d", g_moves);
    hold(PAD_DOWN, 5);
    CHECK(g_moves == 3, "every fourth field: %d", g_moves);
    hold(0, 1); hold(PAD_B, 1);
    lobby();                                         /* the buttons never wait */
    hold(PAD_DOWN, 1); hold(0, 1);
    hold(PAD_A, 1); hold(PAD_A | PAD_B, 1);
    CHECK(PN.screen == PANEL_S_LOBBY, "B on the question while A is down: %d", PN.screen);
}

int main(void)
{
    line();
    directions();
    printf("test_main_pads: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
