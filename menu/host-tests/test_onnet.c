/* menu/host-tests/test_onnet.c -- Aether Online's link (menu/app/onglue.c) against R11's real client (online/sbc.c,
 * sbframe.c) over a fake UART: the helper's side is scripted here, frame by frame, in sbc.c's own wire format (the
 * pattern of the switchboard's helper/tests/csbc_main.c (online/helper), with its saturn_io stub header). The screens are the real onui.
 * BSD-3-Clause. */
#include "th.h"
#define OM_GLUE_CAP_SEATS 0x01000000u    /* a stand-in for the helper's bit (onglue.h: Rudger's to name; 0 there) */
#include <saturn_io/net.h>
#include "nlc.h"
#include "sbframe.h"
#include "onglue.h"
#include "browse.h"
#include "ongames.h"
#include "onart.h"
#include "ondraw.h"
#include "onstamp.h"

/* the client's clock and the UART (csbc_main.c's stand-ins) */
uint32_t g_frames, g_fps = 60;
void tick_quiet(void) { g_frames++; }
bool before(uint32_t deadline) { return (int32_t)(g_frames - deadline) < 0; }
void nlc_drain(void) { }

static uint8_t s_rx[8192];
static int s_rx_at, s_rx_n;
static int s_dcd = 1;
int saturn_io_modem_dcd(void) { return s_dcd; }
static uint32_t s_lag, s_lag_from, s_lag_got;                  /* a real line: an answer this many frames away, then at most
                                                                * 16 bytes (the UART's) a frame. 0: at once */
static int s_cut, s_cuts;                                      /* a modem that sends on while the FIFO is full: the step's
                                                                * first read finds 16 bytes of an answer, the rest is gone */
static uint32_t s_step_at;
int saturn_io_read_raw(uint8_t *buf, int max)
{
    int n = s_rx_n - s_rx_at < max ? s_rx_n - s_rx_at : max;
    if (s_lag && n) {
        if (!s_lag_from) s_lag_from = g_frames;
        if (g_frames < s_lag_from + s_lag || g_frames == s_lag_got) return 0;
        s_lag_got = g_frames;
        if (n > 16) n = 16;
        if (s_cut && g_frames <= s_step_at + 1u && s_rx_n - s_rx_at > 16) {
            memcpy(buf, s_rx + s_rx_at, 16);
            s_rx_at = s_rx_n = 0; s_lag_from = 0; s_cuts++;
            return 16;
        }
        if (s_rx_at + n == s_rx_n) s_lag_from = 0;
    }
    memcpy(buf, s_rx + s_rx_at, (size_t)n);
    s_rx_at += n;
    if (s_rx_at == s_rx_n) s_rx_at = s_rx_n = 0;
    return n;
}

/* the modem (om_nh_*): found or not; the call up after 3 steps, or failing */
static int s_modem = 1, s_call = 1, s_dial_steps, s_hangups, s_dials;
static int s_held;                                             /* a call a disc left up (DCD) when the modem is opened */
static uint32_t s_modem_at;
/* the UART's divisor; a held call's (0: any rate gets through) and what its latch or ONLINE.INI says it is */
static uint8_t s_div = 8, s_lock, s_hint;
static int s_redivs, s_drops, s_reports, s_silents, s_report_tries = -1;
static uint8_t s_redived[4];
static uint32_t s_redived_at;
int om_nh_modem(void)
{
    s_modem_at = g_frames;
    s_div = s_held && s_hint == 4 ? 4 : 8;
    return !s_modem ? -1 : s_held ? 1 : 0;
}
int om_nh_redivide(uint8_t d) { if (s_redivs < 4) s_redived[s_redivs] = d; s_redivs++; s_div = d; s_redived_at = g_frames; return 0; }
uint8_t om_nh_div(void) { return s_div; }
void om_nh_drop(void) { s_drops++; }
void om_nh_silent(void) { s_silents++; }
void om_nh_report(uint8_t tries) { s_reports++; s_report_tries = tries; }
static int s_at_wait, s_at_waited;                             /* frames the modem takes to answer AT */
int om_nh_dial_begin(void)
{
    if (s_at_waited < s_at_wait) { s_at_waited++; return 0; }
    s_at_waited = 0; s_dial_steps = 0; s_dials++;
    return 1;
}
int om_nh_dial_step(void) { return !s_call ? -1 : ++s_dial_steps >= 3 ? 1 : 0; }
void om_nh_hangup(void) { s_hangups++; s_held = s_lock = 0; }
static int s_handovers, s_loadings, s_loadings_at_handover;
static uint8_t s_loading[5];                                  /* the last LOADING's body: the game, failed */
int om_nh_handover(void) { s_handovers++; s_loadings_at_handover = s_loadings; return 1; }

/* --- the helper ---------------------------------------------------------------------------------------------- */
static sb_decoder_t s_hd;
static int s_silent, s_taken;
static uint32_t s_caps = SB_CAPS | SB_CAP_MENU | SB_CAP_ROOMS | SB_CAP_ROOM_STATUS;
static uint8_t s_players = 3, s_rooms_gen = 1, s_room_gen = 1, s_load, s_load_sticky;   /* sticky: every POLL a LOAD,
                                                                   * as sbhelper.py's T_POLL while self.load is set */
static uint8_t s_touched = 0xFFu;
static uint32_t s_load_game = 0x12345678u;                         /* LOAD's game */
static uint8_t s_load_why = 2, s_bye_reason = 0xFFu;               /* LOAD's why (a room's start: 2); the last BYE's */
static uint8_t s_pad[4];                                         /* a PAD (seq, pad BE, fields) before the next reply */
static int s_pad_due;
static const char *s_me = "ANNA";                               /* our own ROOM row's name (reset's) */
static uint8_t s_mayu_where = SB_W_IN_ROOM;                     /* MAYU's ROOM row state */
static uint8_t s_note, s_refuse, s_ok_arg;                         /* s_ok_arg: ROOM_DO OK's arg */
static const char *s_news = "";                                    /* ROOM's news line */
static uint8_t s_news_seq = 1;                                   /* ROOM's note; ROOM_DO answered ERROR s_refuse */                                  /* the last POLL's touched byte */
static uint8_t s_hello[64], s_name[16];
static int s_hello_n, s_name_n;
static uint32_t s_poll_at[512];
static int s_polls;
static uint8_t s_do[32][6];
static uint8_t s_do_b[32][SB_MAX_BODY];                         /* each ROOM_DO whole, and its length */
static int s_do_n[32];
static uint32_t s_room_game = 0x12345678u;                      /* ROOM's game (the host changes it) */
static int s_game_real;                                         /* a GAME taken is the room's at once, its gen moved
                                                                 * (sbhelper.py set_game, _changed) */
static int s_dos, s_byes;
/* the rooms list: one room by RUDGER (handle 5) when s_invited; ROOM: RUDGER P1 host, WARY watching and first in
 * the wait line, MAYU P2 */
static int s_invited, s_in_room;
/* s_two: the room is ours instead -- we host on P1, BEN (peer 7) on P2 while s_ben; a KICK of peer 7 takes him out,
 * and a GAME of s_lack_game is refused with NOT_IN_GAME while he is in (sbhelper.py kick, set_game) */
static int s_two, s_ben;
static const char *s_other = "BEN";                              /* ... or whoever took his place (peer s_other_idx) */
static uint8_t s_other_idx = 7;
static uint32_t s_lack_game;
static int s_state_first, s_first_n, s_room_lost, s_room_qs;   /* sbhelper.py's _room_first: a call's first POLL, and
                                                                * every third until a LOAD is taken, gets STATE; ROOM
                                                                * answers to lose; the ROOM?s asked */
static int s_ready_tail, s_mayu_ready;
static int s_phase = SB_PH_IDLE;
static int s_ms = -1;                                          /* the start's ms left in ROOM (-1: an older helper) */                               /* the room's start (ROOM's tail) */                         /* the ROOM tail's Ready bytes (a helper with ROOM_DO 19) */
static uint8_t s_sent[16][2];                                  /* HELLO and POLL frames as they came: type, seq */
static int s_nsent;
static int s_hello_any, s_a5;                                  /* a HELLO came; 0xA5 bytes before the first one */
static uint32_t s_a5_at;                                       /* the frame the first of them went out */
static int s_mg_total, s_mg_n, s_mg_bad;                       /* MY_GAMES as it came: the total, the games */
static int s_mg_unread, s_mg_lose, s_mg_past;                  /* the bodies that say "not read"; the ones to lose, of those
                                                                * that start at game s_mg_past or later */
static int s_mg_tries;                                         /* the bodies that went out, heard or not */
static uint32_t s_mg_id[64];
static char s_mg_title[64][25];
/* the lobby's rows (s_nrows > 0), paged 5 at a time as sbhelper.py pages them. A roster client (SB_CAP_ROSTER in its
 * HELLO and our WELCOME) gets the gen after the trailer and a ping per row; its POLL holding s_rgen gets no rows */
static int s_nrows, s_roster_client, s_last_rows, s_load_page1;    /* s_load_page1: a POLL past page 0 gets a LOAD */
static uint8_t s_rgen = 1, s_rgen_after_p0;                        /* the gen moves to s_rgen_after_p0 after page 0 */
static uint16_t s_rping[16];
static char s_rname[16][13];
static uint8_t s_poll_b[512][3];
static int s_poll_n[512];
/* frames lost on the line: the next s_drop_do ROOM_DOs never reach the helper, the next s_drop_room ROOMs never come
 * back; s_leave_real: a LEAVE that arrives takes us out of the room (its gen moves; none to leave: NO_ROOM), as
 * sbhelper.py's leave() does; every request that reached us, counted by type */
static int s_drop_do, s_drop_room, s_leave_real;
/* s_drop_op: only that op's ROOM_DOs are lost (0: any); s_mute_do: the next ones reach the helper, their answers are
 * lost; s_refuse_op: only that op is refused (0: any) */
static int s_drop_op, s_mute_do, s_refuse_op;
static int s_leave_polls;                                     /* the POLLs that had come when the last LEAVE did */
static int s_cnt[256];

static void reply(uint8_t type, uint8_t seq, const uint8_t *body, int n)
{
    uint8_t f[SB_FRAME_MAX];
    int len = sb_encode(type, seq, body, n, f);
    memcpy(s_rx + s_rx_n, f, (size_t)len);
    s_rx_n += len;
}

static int lenstr(uint8_t *o, const char *s)
{
    int n = (int)strlen(s);
    o[0] = (uint8_t)n;
    memcpy(o + 1, s, (size_t)n);
    return 1 + n;
}

static void helper(uint8_t type, uint8_t seq, const uint8_t *b, int n)
{
    uint8_t r[SB_MAX_BODY];
    int k = 0;
    memset(r, 0, sizeof r);
    if (s_pad_due && type != SB_T_HELLO && !s_silent) { s_pad_due = 0; reply(SB_T_PAD, 0, s_pad, 4); }   /* --debug-remote */
    if (type == SB_T_HELLO) s_hello_any = 1;
    if ((type == SB_T_HELLO || type == SB_T_POLL) && s_nsent < 16) {
        s_sent[s_nsent][0] = type;
        s_sent[s_nsent++][1] = seq;
    }
    if (type == SB_T_MY_GAMES) s_mg_tries++;
    if (s_silent) return;
    s_cnt[type]++;
    switch (type) {
    case SB_T_HELLO:
        memcpy(s_hello, b, (size_t)n); s_hello_n = n;
        s_roster_client = n >= 5 && ((uint32_t)b[1] << 24 | (uint32_t)b[2] << 16 | (uint32_t)b[3] << 8 | b[4])
                                    & s_caps & SB_CAP_ROSTER;
        r[k++] = SB_VERSION;
        r[k++] = (uint8_t)(s_caps >> 24); r[k++] = (uint8_t)(s_caps >> 16); r[k++] = (uint8_t)(s_caps >> 8);
        r[k++] = (uint8_t)s_caps;
        r[k++] = 0;                                        /* no stored name */
        reply(SB_T_WELCOME, seq, r, k);
        break;
    case SB_T_SET_NAME:
        memcpy(s_name, b, (size_t)n); s_name_n = n;
        if (s_taken) { r[0] = SB_E_BAD_NAME; reply(SB_T_ERROR, seq, r, 1); }
        else reply(SB_T_OK, seq, r, 2);
        break;
    case SB_T_POLL:
        s_touched = n >= 2 ? b[1] : 0xFFu;
        s_poll_n[s_polls < 512 ? s_polls : 511] = n;
        memcpy(s_poll_b[s_polls < 512 ? s_polls : 511], b, (size_t)(n < 3 ? n : 3));
        s_poll_at[s_polls < 512 ? s_polls++ : 511] = g_frames;
        if (s_load_page1 && b[0]) { s_load_page1 = 0; s_load = 1; }
        if (s_load && !(s_state_first && s_first_n++ % 3 == 0)) {   /* a LOAD instead of the STATE */
            r[0] = (uint8_t)(s_load_game >> 24); r[1] = (uint8_t)(s_load_game >> 16);
            r[2] = (uint8_t)(s_load_game >> 8); r[3] = (uint8_t)s_load_game; r[4] = s_load_why; k = 5;
            k += lenstr(r + k, "SEGA RALLY");
            k += lenstr(r + k, "RUDGER");
            if (!s_load_sticky) s_load = 0;
            reply(SB_T_LOAD, seq, r, k);
            break;
        }
        if (s_nrows) {
            int i, start = b[0], rows = s_nrows - start < 5 ? s_nrows - start : 5;
            if (s_roster_client && !start && n >= 3 && b[2] && b[2] == s_rgen) rows = 0;
            r[0] = 0; r[1] = (uint8_t)rows; k = 2;
            for (i = 0; i < rows; i++, k += 20) {
                r[k] = (uint8_t)(10 + start + i); r[k + 1] = SB_W_MENU;
                memcpy(r + k + 8, s_rname[start + i], strlen(s_rname[start + i]));
            }
            r[k++] = (uint8_t)s_nrows; r[k++] = (uint8_t)(rows ? start : 0); r[k++] = SB_LB_IN; r[k++] = 0;
            k += 6;
            r[k++] = s_rooms_gen; r[k++] = s_room_gen; r[k++] = 0xFF;
            if (s_roster_client) r[k++] = s_rgen;
            else r[k++] = (uint8_t)rows;
            for (i = 0; i < rows; i++) { r[k++] = (uint8_t)(s_rping[start + i] >> 8); r[k++] = (uint8_t)s_rping[start + i]; }
            s_last_rows = rows;
            if (!start && s_rgen_after_p0) { s_rgen = s_rgen_after_p0; s_rgen_after_p0 = 0; }
            reply(SB_T_STATE, seq, r, k);
            break;
        }
        r[0] = 0; r[1] = 0;                                /* flags, rows */
        k = 2;
        r[k++] = s_players; r[k++] = 0; r[k++] = SB_LB_IN; r[k++] = 0;   /* total, page, lobby, partner */
        k += 4; r[k++] = 0; r[k++] = 0;                    /* want, want_flags, games_gen */
        r[k++] = s_rooms_gen; r[k++] = s_room_gen; r[k++] = 0xFF;
        reply(SB_T_STATE, seq, r, k);
        break;
    case SB_T_ROOMS_Q:
        r[0] = s_rooms_gen; r[1] = (uint8_t)s_invited; r[2] = 0; r[3] = (uint8_t)s_invited; k = 4;
        if (s_invited) {
            r[k++] = 5; r[k++] = SB_RF_INVITED; r[k++] = 0x12; r[k++] = 0x34; r[k++] = 0x56; r[k++] = 0x78;
            r[k++] = 2; r[k++] = 1; r[k++] = 1; r[k++] = 3; /* seats, taken, members, host idx */
            r[k++] = 1; r[k++] = 3;                        /* idx: RUDGER */
            k += lenstr(r + k, "RUDGER");
        }
        reply(SB_T_ROOMS, seq, r, k);
        break;
    case SB_T_ROOM_Q:
        s_room_qs++;
        if (s_room_lost) { s_room_lost--; break; }
        if (s_drop_room) { s_drop_room--; break; }
        r[0] = s_room_gen; r[1] = s_in_room ? 5 : 0; r[2] = 0; r[3] = (uint8_t)(s_room_game >> 24);
        r[4] = (uint8_t)(s_room_game >> 16); r[5] = (uint8_t)(s_room_game >> 8); r[6] = (uint8_t)s_room_game;
        r[7] = 2; r[8] = SB_SEAT_NONE; r[9] = 3; r[10] = s_note; r[11] = s_in_room ? 3 : 0; r[12] = 0;
        r[13] = s_in_room ? 3 : 0; k = 14;
        if (s_in_room && s_two) {
            int st = (s_caps & SB_CAP_ROOM_STATUS) != 0;
            r[8] = 0; r[9] = 0; r[11] = r[13] = (uint8_t)(1 + s_ben);
            r[k++] = 0; r[k++] = 0; r[k++] = SB_M_HOST; r[k++] = SB_SEAT_NONE; if (st) r[k++] = SB_W_IN_ROOM;
            k += lenstr(r + k, s_me);
            if (s_ben) {
                r[k++] = s_other_idx; r[k++] = 1; r[k++] = 0; r[k++] = SB_SEAT_NONE; if (st) r[k++] = SB_W_IN_ROOM;
                k += lenstr(r + k, s_other);
            }
            r[k++] = (uint8_t)s_phase; r[k++] = 2; r[k++] = 0; r[k++] = 0;   /* phase, used, no news */
            r[k++] = 0xFF; r[k++] = SB_DM_ADAPTIVE;
            r[k++] = (uint8_t)(1 + s_ben); r[k++] = 0; if (s_ben) r[k++] = 0;   /* nobody in the wait line */
        } else
        if (s_in_room) {
            int st = (s_caps & SB_CAP_ROOM_STATUS) != 0;               /* an older helper's rows have no status byte */
            r[k++] = 3; r[k++] = 0; r[k++] = SB_M_HOST; r[k++] = SB_SEAT_NONE; if (st) r[k++] = SB_W_IN_ROOM;
            k += lenstr(r + k, "RUDGER");
            r[k++] = 0; r[k++] = SB_SEAT_NONE; r[k++] = 0; r[k++] = SB_SEAT_NONE; if (st) r[k++] = SB_W_IN_ROOM;
            k += lenstr(r + k, s_me);
            r[k++] = 7; r[k++] = 1; r[k++] = 0; r[k++] = SB_SEAT_NONE; if (st) r[k++] = s_mayu_where;
            k += lenstr(r + k, "MAYU");
            r[k++] = (uint8_t)s_phase; r[k++] = 2; r[k++] = (uint8_t)(*s_news ? s_news_seq : 0);   /* phase, used, news seq, */
            k += lenstr(r + k, s_news);                                                   /* news */
            r[k++] = 0xFF; r[k++] = SB_DM_ADAPTIVE;                    /* next host, delay mode */
            r[k++] = 3; r[k++] = 0; r[k++] = 1; r[k++] = 0;            /* each row's place in the wait line */
            if (s_ready_tail) {                                        /* (Aether) pings: none; Ready a row */
                r[k++] = 0;
                r[k++] = 3; r[k++] = 0; r[k++] = (uint8_t)(s_mayu_ready << 2);   /* count, BE mask: row 2 */
                if (s_ms >= 0) { r[k++] = (uint8_t)(s_ms >> 8); r[k++] = (uint8_t)s_ms; }   /* 75830ff: start's ms */
            }
        }
        reply(SB_T_ROOM, seq, r, k);
        break;
    case SB_T_GAMES_Q: {                                   /* in a room: the room's games (sbhelper.py room_rows) */
        static const struct { uint32_t id; uint8_t fl; const char *t; } gm[6] = {
            { 0x12345678u, 0x05, "SEGA RALLY" }, { 0xAAAA0001u, 0x05, "DIE HARD ARCADE 2P" },
            { 0xAAAA0002u, 0x01, "WINTER HEAT 4P" }, { 0xAAAA0003u, 0x05, "SATURN BOMBERMAN" },
            { 0xAAAA0004u, 0x03, "DEATH TANK" }, { 0xAAAA0005u, 0x02, "DAYTONA" } };   /* someone else's; not ours */
        int i;
        r[0] = 1; r[1] = 0; r[2] = 6; r[3] = 0; r[4] = 6; k = 5;   /* gen, flags, total, start, rows */
        for (i = 0; i < 6; i++) {
            r[k++] = (uint8_t)(gm[i].id >> 24); r[k++] = (uint8_t)(gm[i].id >> 16); r[k++] = (uint8_t)(gm[i].id >> 8);
            r[k++] = (uint8_t)gm[i].id; r[k++] = gm[i].fl; k += lenstr(r + k, gm[i].t);
        }
        reply(SB_T_GAMES, seq, r, k);
        break;
    }
    case SB_T_ROOM_DO:
        if (s_drop_do && (!s_drop_op || b[0] == s_drop_op)) { s_drop_do--; s_cnt[type]--; break; }
        if (s_dos < 32) { memcpy(s_do_b[s_dos], b, (size_t)n); s_do_n[s_dos] = n; memcpy(s_do[s_dos++], b, 6); }
        if (b[0] == SB_RO_LEAVE) s_leave_polls = s_cnt[SB_T_POLL];
        if (s_leave_real && b[0] == SB_RO_LEAVE) {
            if (!s_in_room) { r[0] = SB_E_NO_ROOM; reply(SB_T_ERROR, seq, r, 2); break; }
            s_in_room = 0; s_room_gen++;
        }
        if (s_mute_do) { s_mute_do--; break; }
        if (s_refuse && (!s_refuse_op || b[0] == s_refuse_op)) { r[0] = s_refuse; reply(SB_T_ERROR, seq, r, 2); break; }
        if (s_two && b[0] == SB_RO_KICK && b[1] == s_other_idx && s_ben) { s_ben = 0; s_room_gen++; }
        if (s_two && s_ben && b[0] == SB_RO_GAME && s_lack_game &&
            s_lack_game == ((uint32_t)b[2] << 24 | (uint32_t)b[3] << 16 | (uint32_t)b[4] << 8 | b[5])) {
            r[0] = SB_E_NOT_IN_GAME; reply(SB_T_ERROR, seq, r, 2); break;
        }
        if (s_game_real && b[0] == SB_RO_GAME) {
            s_room_game = (uint32_t)b[2] << 24 | (uint32_t)b[3] << 16 | (uint32_t)b[4] << 8 | b[5];
            s_room_gen++;
        }
        r[0] = 0; r[1] = s_ok_arg;
        reply(SB_T_OK, seq, r, 2);
        break;
    case SB_T_LOADING:
        if (n == 5) memcpy(s_loading, b, 5);
        s_loadings++;
        reply(SB_T_OK, seq, r, 2);
        break;
    case SB_T_BYE:
        s_byes++;
        s_bye_reason = n ? b[0] : 0xFFu;
        reply(SB_T_OK, seq, r, 2);
        break;
    case SB_T_MY_GAMES: {                                  /* gen, 0, total, start, k, then k (id, title) */
        int at = 5, i;
        if (s_mg_lose && b[3] >= s_mg_past) { s_mg_lose--; break; }
        if (b[1] & SB_MYG_UNREAD) { s_mg_unread++; s_mg_bad += b[2] || b[4]; reply(SB_T_OK, seq, r, 2); break; }
        if (!b[3]) s_mg_n = 0;
        s_mg_total = b[2];
        if (b[3] != s_mg_n) s_mg_bad++;                    /* each body starts where the last one ended */
        for (i = 0; i < b[4] && at + 5 <= n && s_mg_n < 64; i++) {
            s_mg_id[s_mg_n] = (uint32_t)b[at] << 24 | (uint32_t)b[at + 1] << 16 | (uint32_t)b[at + 2] << 8 | b[at + 3];
            memcpy(s_mg_title[s_mg_n], b + at + 5, b[at + 4]);
            s_mg_title[s_mg_n++][b[at + 4]] = 0;
            at += 5 + b[at + 4];
        }
        reply(SB_T_OK, seq, r, 2);
        break;
    }
    default:
        reply(SB_T_OK, seq, r, 2);
        break;
    }
}

int saturn_io_write_raw(const uint8_t *buf, int len)
{
    int i;
    if (s_lock && s_div != s_lock) return len;                 /* the wrong rate: nothing the helper can read */
    for (i = 0; i < len; i++) {
        if (!s_hello_any && buf[i] == 0xA5u && !s_a5++) s_a5_at = g_frames;
        if (sb_dec_feed(&s_hd, buf[i])) helper(sb_type(&s_hd), sb_seq(&s_hd), sb_body(&s_hd), sb_body_len(&s_hd));
    }
    return len;
}

/* --- the tests ----------------------------------------------------------------------------------------------- */
static om_glue g;
static om_onui u;

static int s_connects;                         /* frames that began with onui's CONNECT request (a player's press) */
static void frames(int n)
{
    while (n-- > 0) { s_step_at = ++g_frames; s_connects += u.act.kind == OM_LA_CONNECT; om_glue_step(&g, &u, g_frames); }
}

static void reset(const char *name)
{
    s_rx_at = s_rx_n = 0; s_silent = s_taken = 0; s_modem = s_call = 1; s_polls = s_dos = s_byes = 0;
    s_invited = s_in_room = 0; s_hangups = s_dials = 0; s_load = 0; s_load_why = 2; s_load_game = 0x12345678u; s_bye_reason = 0xFFu; s_pad_due = 0;
    memset(s_loading, 0, sizeof s_loading);
    s_handovers = s_loadings = s_loadings_at_handover = 0;
    s_held = s_hello_any = s_a5 = 0; s_nsent = 0; s_at_wait = s_at_waited = 0;
    s_div = 8; s_lock = s_hint = 0; s_redivs = s_drops = s_reports = s_silents = 0; s_report_tries = -1;
    s_caps = SB_CAPS | SB_CAP_MENU | SB_CAP_ROOMS | SB_CAP_ROOM_STATUS;
    s_nrows = s_last_rows = s_load_page1 = 0; s_rgen = 1; s_rgen_after_p0 = 0;
    s_drop_do = s_drop_room = s_leave_real = 0; s_drop_op = s_mute_do = s_refuse_op = 0; s_refuse = 0; s_note = 0; s_load_sticky = 0; s_phase = SB_PH_IDLE; s_ms = -1; s_dcd = 1;
    memset(s_cnt, 0, sizeof s_cnt);
    s_mg_total = -1; s_mg_n = s_mg_bad = s_mg_unread = s_mg_lose = s_mg_past = 0;
    s_state_first = s_first_n = s_room_lost = s_room_qs = 0;
    s_room_game = 0x12345678u; s_game_real = 0; s_two = s_ben = 0; s_lack_game = 0; s_other = "BEN"; s_other_idx = 7;
    sb_dec_reset(&s_hd);
    om_glue_init(&g);
    om_onui_init(&u, name);
    if (*name) s_me = name;
}

static void go_online(void)
{
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);       /* "Go online?" A */
    frames(20);
}

static void connect(void)
{
    static const uint8_t hello[] = { SB_VERSION, 0x02, 0x08, 0x43, 0x5F, 0, 0, 0, 0, 6, 'A', 'E', 'T', 'H', 'E', 'R' };
    reset("WARY");
    go_online();
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sess.st, OM_SS_ONLINE);
    CHECK_INT(g.st, OM_GS_ONLINE); CHECK_INT(s_dials, 1);
    CHECK_INT(s_hello_n, (int)sizeof hello); CHECK(!memcmp(s_hello, hello, sizeof hello));   /* caps 0x208435F (PINGS, ROSTER, LINKS), AETHER */
    CHECK_INT(s_name_n, 5); CHECK(!memcmp(s_name, "\x04WARY", 5));
    CHECK_INT(om_glue_players(&g), 4);                            /* the 3 others in STATE, and us */
    {   /* a POLL at least every 2 s (120 frames at 60 Hz) */
        int i, worst = 0;
        frames(1200);
        CHECK(s_polls >= 10);
        for (i = 1; i < s_polls; i++)
            if ((int)(s_poll_at[i] - s_poll_at[i - 1]) > worst) worst = (int)(s_poll_at[i] - s_poll_at[i - 1]);
        CHECK(worst <= 100);
    }
    om_onui_press(&u, OM_PK_C); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);   /* Disconnect */
    frames(1);
    CHECK_INT(s_byes, 1); CHECK_INT(s_hangups, 1); CHECK_INT(g.st, OM_GS_OFF);
    CHECK_INT(u.sess.st, OM_SS_OFF);
    {   /* offline: nothing goes out */
        int p = s_polls;
        frames(300);
        CHECK_INT(s_polls, p);
    }
}

static void failures(void)
{
    reset("WARY"); s_modem = 0;                                    /* no modem */
    go_online();
    CHECK_INT(u.sc, OM_SC_CONNECT); CHECK_INT(u.check_step, OM_STEP_MODEM); CHECK_INT(u.sess.st, OM_SS_OFF);
    CHECK_INT(g.st, OM_GS_OFF);
    reset("WARY"); s_call = 0;                                     /* the call failed */
    go_online();
    CHECK_INT(u.check_step, OM_STEP_PC); CHECK_INT(u.sess.st, OM_SS_OFF); CHECK(s_hangups >= 1);
    reset("WARY"); s_silent = 1;                                   /* nobody answers HELLO */
    go_online();
    frames(600);
    CHECK_INT(u.check_step, OM_STEP_LOBBY); CHECK_INT(u.sess.st, OM_SS_OFF);
    reset("WARY"); s_caps = SB_CAPS | SB_CAP_MENU;                 /* a helper with no rooms: too old */
    go_online();
    CHECK_INT(u.check_step, OM_STEP_LOBBY); CHECK_INT(u.sess.st, OM_SS_OFF);
    reset("WARY"); s_taken = 1;                                    /* the name is taken: the name step */
    go_online();
    CHECK_INT(u.sc, OM_SC_NAME); CHECK_INT(u.dl, OM_DL_NAME_TAKEN); CHECK_INT(g.st, OM_GS_NAME);
    CHECK_STR(u.edit, "WARY"); CHECK_INT(u.cur, 4);                /* the keyboard starts from the taken name */
    om_onui_press(&u, OM_PK_A);
    s_taken = 0;
    strcpy(u.me, "WARY2");
    u.act.kind = OM_LA_NAME;                                       /* the name step's OK (plan Task 6 edits it) */
    frames(2);
    CHECK_INT(s_name_n, 6); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sess.st, OM_SS_ONLINE);
    CHECK_INT(g.st, OM_GS_ONLINE);
}

static void rooms(void)
{
    static const om_ongame card[] = { { "Sega Rally Plus", 1, { 2, 2, 1 }, { 0 } } };
    static const uint32_t ids[] = { 0x12345678u };
    int i;
    reset("WARY");
    om_onui_set_card(card, 1);
    om_glue_set_games(&g, ids, 1);
    go_online();
    s_invited = 1; s_rooms_gen++;                                  /* RUDGER invites */
    frames(120);
    CHECK_INT(u.badge, 1); CHECK_INT(u.dl, OM_DL_INVITE); CHECK_STR(u.inv, "RUDGER");
    frames(240);
    CHECK_INT(u.badge, 1);                                         /* announced once */
    om_onui_press(&u, OM_PK_A);                                    /* Accept */
    frames(1);
    CHECK(s_dos >= 1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_ANSWER); CHECK_INT(s_do[s_dos - 1][1], 5); CHECK_INT(s_do[s_dos - 1][5], 1);
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.is_host, 0);
    CHECK_STR(om_room_host(&u.room), "RUDGER");
    i = om_room_find(&u.room, "WARY");
    CHECK(i >= 0); CHECK_INT(u.room.m[i].role, OM_RM_WATCHER); CHECK_INT(u.room.m[i].queue, 1);
    i = om_room_find(&u.room, "MAYU");
    CHECK(i >= 0); CHECK_INT(om_member_seat(&u.room.m[i]), 2);
    CHECK_INT(u.room.g.seats, 2);
    u.sel = (uint8_t)(u.room.g.seats + 0); om_onui_press(&u, OM_PK_A);   /* our place (in the line): its one action
                                                                   * at once, Watch instead (ROOM_DO 18) */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_UNWAIT);
    om_onui_press(&u, OM_PK_A);                                    /* Join the wait line (17) */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_WAIT);
    om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);   /* Leave */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_LEAVE);
    s_in_room = 0; s_room_gen++;
    frames(120);
    u.sel = 0; u.hl.kind = OM_HL_CREATE; om_onui_press(&u, OM_PK_A);   /* New room: CREATE alone, no game */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_CREATE); CHECK_INT(s_do[s_dos - 1][1], 0);
    CHECK_INT(u.nogame, 1);
    u.act.kind = OM_LA_CREATE; u.act.b = 0;                       /* a card row's game (Host online): CREATE, GAME */
    frames(1);
    CHECK_INT(s_do[s_dos - 2][0], SB_RO_CREATE);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_GAME);
    CHECK_INT(s_do[s_dos - 1][2], 0x12); CHECK_INT(s_do[s_dos - 1][5], 0x78);   /* the game's id */
    u.nogame = 0;                                                  /* (this fake helper sends no ROOM for it) */
    u.act.kind = OM_LA_DELAY; u.act.a = OM_DM_BREAKS;              /* the host's Input delay: ROOM_DO 16 */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_DELAY); CHECK_INT(s_do[s_dos - 1][1], SB_DM_BREAKS);
    u.sel = 1; om_onui_press(&u, OM_PK_A);                         /* P2 open: A Take seat P2: SEAT 1, us */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_SEAT); CHECK_INT(s_do[s_dos - 1][1], 1); CHECK_INT(s_do[s_dos - 1][5], 0);
    om_onui_press(&u, OM_PK_ST);
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_START);
    u.act.kind = OM_LA_INVITE; u.act.a = 0; u.act.b = 9;           /* the player's peer idx goes as it is */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_INVITE); CHECK_INT(s_do[s_dos - 1][1], 9);
    u.act.kind = OM_LA_JOIN; u.act.a = 3; u.act.b = 1;             /* join room 3 to watch: one JOIN with b 1 (the
                                                                   * audit's B2: a JOIN, then SEAT none, was seated) */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_JOIN); CHECK_INT(s_do[s_dos - 1][1], 3); CHECK_INT(s_do[s_dos - 1][5], 1);
    s_load = 1;                                                    /* the helper: mount it */
    frames(120);
    CHECK_INT(g.load.game, 0x12345678); CHECK_STR(g.load.title, "SEGA RALLY");
}

static void link_lost(void)
{
    int k, c;
    reset("WARY");
    c = s_connects;
    go_online();
    CHECK_INT(s_connects - c, 1);                                  /* the press: onui's one CONNECT request */
    c = s_connects;
    s_silent = 1;                                                  /* OM_GLUE_MISSES POLLs go unanswered */
    for (k = 0; k < 2000 && u.sess.st != OM_SS_RECONNECTING; k++) frames(1);
    CHECK_INT(u.sess.st, OM_SS_RECONNECTING); CHECK_INT(u.sc, OM_SC_LOBBY);   /* the screen is kept */
    CHECK_INT(s_hangups, 1);
    s_silent = 0;
    frames(60);
    CHECK_INT(u.sess.st, OM_SS_ONLINE); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(g.st, OM_GS_ONLINE);
    CHECK_INT(s_dials, 2);
    s_dcd = 0; s_silent = 1;                                       /* the call drops (DCD), and redials fail */
    s_call = 0;
    frames(1200);
    s_dcd = 1; s_silent = 0;
    CHECK_INT(u.sess.st, OM_SS_OFF); CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(g.st, OM_GS_OFF);
    k = s_dials;
    frames(300);
    CHECK_INT(s_dials, k);                                         /* no more redials */
    CHECK_INT(k, 2 + OM_RECONNECT_TRIES);
    CHECK_INT(s_connects - c, 0);                                  /* ... and none of them a CONNECT request: onnet.c
                                                                    * (my_connect) gives the card's one free try and
                                                                    * the recount to a connect the player started */
}

/* plan Task 7: a silent helper holds the menu's frame for one try (g_fps frames) at most, not the request's every try;
 * the next frame resends the same frame with its seq (R11's resend), and the request fails when its tries run out */
static int step_frames(void)
{
    uint32_t f0 = g_frames;
    frames(1);
    return (int)(g_frames - f0);
}

static void stepping(void)
{
    int k, worst = 0, n;
    reset("WARY"); s_silent = 1;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);       /* "Go online?" A */
    for (k = 0; k < 20 && g.st != OM_GS_HELLO; k++) frames(1);    /* the modem, the call */
    CHECK_INT(g.st, OM_GS_HELLO);
    s_nsent = 0;
    for (k = 0; k < 3; k++) {                                      /* HELLO's tries 1-3: one a frame */
        if ((n = step_frames()) > worst) worst = n;
        CHECK_INT(g.st, OM_GS_HELLO); CHECK_INT(u.sess.st, OM_SS_CONNECTING);
    }
    if ((n = step_frames()) > worst) worst = n;                    /* the 4th: the step fails */
    CHECK_INT(worst, (int)g_fps + 1);
    CHECK_INT(u.check_step, OM_STEP_LOBBY); CHECK_INT(u.sess.st, OM_SS_OFF); CHECK_INT(g.st, OM_GS_OFF);
    CHECK_INT(s_nsent, 4);
    for (k = 0; k < s_nsent; k++) {
        CHECK_INT(s_sent[k][0], SB_T_HELLO); CHECK_INT(s_sent[k][1], s_sent[0][1]);   /* one seq */
    }
    /* online, then the helper falls silent: each POLL try a frame, resent with its seq; a POLL whose tries all go
     * unanswered is one miss, OM_GLUE_MISSES of them the link lost; the rest of the screen ran in between */
    reset("WARY");
    go_online();
    CHECK_INT(g.st, OM_GS_ONLINE);
    s_silent = 1; s_nsent = 0; worst = 0;
    for (k = 0; k < 400 && u.sess.st == OM_SS_ONLINE; k++)
        if ((n = step_frames()) > worst) worst = n;
    CHECK_INT(u.sess.st, OM_SS_RECONNECTING);
    CHECK(worst <= 3);                                             /* a POLL never holds the screen: RED 61 */
    CHECK_INT(s_nsent, 2 * (int)OM_GLUE_MISSES);
    for (k = 0; k + 1 < s_nsent; k += 2) {
        CHECK_INT(s_sent[k][0], SB_T_POLL); CHECK_INT(s_sent[k + 1][1], s_sent[k][1]);   /* a try resent: its seq */
        if (k) CHECK(s_sent[k][1] != s_sent[k - 1][1]);                                  /* a new POLL: a new seq */
    }
    s_silent = 0;
}

/* plan Task 7: before LAUNCHER.BIN's body is read, LOADING names the game starting -- the helper's LOAD, or the disc
 * launched from the library; none: no LOADING (the room's game alone is no load: the helper would hold our seat for a
 * game nobody loads) -- and only then is the UART let go with the call up; the link is off */
static uint32_t loading_game(void)
{
    return (uint32_t)s_loading[0] << 24 | (uint32_t)s_loading[1] << 16 | (uint32_t)s_loading[2] << 8 | s_loading[3];
}

static void prelaunch(void)
{
    uint32_t game = 1;
    /* online, in the lobby, no LOAD: no LOADING, the call kept up */
    reset("WARY");
    go_online();
    CHECK_INT(om_glue_prelaunch(&g, &game), 1);
    CHECK_INT(game, 0); CHECK_INT(s_loadings, 0); CHECK_INT(s_handovers, 1); CHECK_INT(g.st, OM_GS_OFF);
    CHECK_INT(s_hangups, 0);                                       /* the call is the game's now */
    frames(300);
    CHECK_INT(s_polls, 1);                                         /* the link is off: no POLL after it */
    /* in a room, no LOAD: its game is not loading */
    reset("WARY");
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(g.rhandle, 5);
    g.rgame = 0xAABBCCDDu;
    CHECK_INT(om_glue_prelaunch(&g, &game), 1);
    CHECK_INT(game, 0); CHECK_INT(s_loadings, 0); CHECK_INT(s_handovers, 1);
    /* the helper's LOAD wins over the room's game */
    reset("WARY");
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    g.rgame = 0xAABBCCDDu;
    s_load = 1;
    frames(120);
    CHECK_INT(g.load.game, 0x12345678u);
    CHECK_INT(om_glue_prelaunch(&g, &game), 1);
    CHECK_INT(game, 0x12345678u); CHECK_INT(loading_game(), 0x12345678u);
    CHECK_INT(s_loading[4], 0);                                    /* loading, not failed */
    CHECK_INT(s_loadings_at_handover, 1);                          /* LOADING went out before the UART was let go */
    /* offline: nothing sent, nothing to hand over */
    reset("WARY");
    CHECK_INT(om_glue_prelaunch(&g, &game), 0);
    CHECK_INT(s_loadings, 0); CHECK_INT(s_handovers, 0);
}

/* return to the room: a call a disc left up (DCD at the modem's open) is re-attached as R11's integrating-a-menu.md
 * step 3 says -- quiet, eight 0xA5, HELLO -- with no hang-up and no dial. The quiet is OM_GLUE_REATTACH_QUIET_MS (1.2 s),
 * at least the helper's REATTACH_QUIET_S 1.0: on a kept relay call a HELLO after less goes to the peer as game data, and
 * Aether cannot tell a relay call from a lockstep one here (R11 #20 2026-12-11; 0.3 s was lockstep-only); a re-attach
 * nobody answers is hung up and the helper dialled as before */
static void reattach(void)
{
    int k;
    reset("WARY");
    s_held = 1;
    go_online();
    frames(100);
    CHECK_INT(u.sess.st, OM_SS_ONLINE); CHECK_INT(g.st, OM_GS_ONLINE); CHECK_INT(u.sc, OM_SC_LOBBY);
    CHECK_INT(s_dials, 0); CHECK_INT(s_hangups, 0);                /* the call kept: no ATH0, no dial */
    CHECK(s_a5 >= 8);                                              /* the marker before HELLO */
    CHECK(OM_GLUE_REATTACH_QUIET_MS >= 1000u + 200u);              /* the helper's 1.0 s and a margin */
    CHECK((int)(s_a5_at - s_modem_at) >= (int)(g_fps * OM_GLUE_REATTACH_QUIET_MS / 1000u));   /* RED before: 0.3 s */
    CHECK((int)(s_a5_at - s_modem_at) <= (int)(g_fps * OM_GLUE_REATTACH_QUIET_MS / 1000u) + 1);   /* and no more */
    CHECK_INT(s_hello_n, 16); CHECK(!memcmp(s_hello + 10, "AETHER", 6));
    /* nobody answers the re-attach: hung up, then the dial */
    reset("WARY");
    s_held = 1; s_silent = 1;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    for (k = 0; k < 400 && !s_hangups; k++) frames(1);
    CHECK_INT(s_hangups, 1); CHECK_INT(s_dials, 0); CHECK_INT(u.sess.st, OM_SS_CONNECTING);
    s_silent = 0;
    frames(60);
    CHECK_INT(s_dials, 1); CHECK_INT(g.st, OM_GS_ONLINE); CHECK_INT(u.sess.st, OM_SS_ONLINE);
}

/* a call left up is re-attached at the speed read for it, then at 14400: never faster, the second try with its own quiet
 * and marker; no second try once the call ended. A call we dialled that answers nothing is told to the dial (c) */
static void reattach_divisor(void)
{
    int k;
    reset("GARY");                                                 /* right: one try, no re-open */
    s_held = 1; s_hint = 4; s_lock = 4;
    go_online(); frames(100);
    CHECK_INT(g.st, OM_GS_ONLINE); CHECK_INT(s_redivs, 0); CHECK_INT(s_report_tries, 1); CHECK_INT(s_reports, 1);
    CHECK_INT(s_dials, 0); CHECK_INT(s_hangups, 0); CHECK_INT(s_drops, 0);
    reset("GARY");                                                 /* a stale 4 on a call at 8: try 2 at 8 */
    s_held = 1; s_hint = 4; s_lock = 8;
    go_online();
    for (k = 0; k < 400 && g.st != OM_GS_ONLINE; k++) frames(1);
    CHECK_INT(g.st, OM_GS_ONLINE); CHECK_INT(s_redivs, 1); CHECK_INT(s_redived[0], 8); CHECK_INT(s_report_tries, 2);
    CHECK_INT(s_dials, 0); CHECK_INT(s_hangups, 0); CHECK_INT(s_drops, 0);
    CHECK(s_a5 >= 8);                                              /* the marker again, at 8 */
    CHECK((int)(s_a5_at - s_redived_at) >= (int)(g_fps * OM_GLUE_REATTACH_QUIET_MS / 1000u));
    reset("GARY");                                                 /* 8 on a call at 4: never tried faster */
    s_held = 1; s_hint = 8; s_lock = 4;
    go_online();
    for (k = 0; k < 400 && !s_hangups; k++) frames(1);
    CHECK_INT(s_redivs, 0); CHECK_INT(s_drops, 1); CHECK_INT(s_hangups, 1); CHECK_INT(s_dials, 0);
    frames(60);
    CHECK_INT(s_dials, 1); CHECK_INT(g.st, OM_GS_ONLINE); CHECK_INT(s_report_tries, 0);   /* dialled here */
    reset("GARY");                                                 /* nobody answers at either: one re-open */
    s_held = 1; s_hint = 4; s_silent = 1;
    go_online();
    for (k = 0; k < 600 && !s_hangups; k++) frames(1);
    CHECK_INT(s_redivs, 1); CHECK_INT(s_drops, 1); CHECK_INT(s_hangups, 1); CHECK_INT(s_reports, 0);
    CHECK_INT(s_silents, 0);
    for (k = 0; k < 600 && !s_silents; k++) frames(1);             /* the dialled call answers nothing either */
    CHECK_INT(s_dials, 1); CHECK_INT(s_silents, 1); CHECK_INT(s_reports, 0);
    s_silent = 0;
    reset("GARY");                                                 /* the call ended under the first try: no re-open */
    s_held = 1; s_hint = 4; s_lock = 8;
    go_online();
    s_dcd = 0;
    for (k = 0; k < 400 && !s_hangups; k++) frames(1);
    CHECK_INT(s_redivs, 0); CHECK_INT(s_hangups, 1);
    s_dcd = 1;
}

/* after a room's game (onnet.c sets back when Aether boots from it): Online opens on our room, not the lobby; not in a
 * room any more: the lobby; back is used once */
static void back_to_room(void)
{
    reset("WARY");
    s_in_room = 1; s_room_gen++;
    g.back = 1;
    go_online();
    frames(120);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(g.back, 0);
    reset("WARY");                                                 /* a plain redial in a room the helper held: asked,
                                                                   * never dropped in (2026-12-03) */
    s_in_room = 1; s_room_gen++;
    go_online();
    frames(120);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.dl, OM_DL_REJOIN);
    om_onui_press(&u, OM_PK_A);                                    /* Rejoin */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_NONE);
    reset("WARY");
    s_in_room = 1; s_room_gen++;
    go_online();
    frames(120);
    CHECK_INT(u.dl, OM_DL_REJOIN);
    om_onui_press(&u, OM_PK_RIGHT); om_onui_press(&u, OM_PK_A);     /* Leave it: the room left, the next one hosts */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_LEAVE); CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);
    s_in_room = 0; s_room_gen++;
    frames(60);
    reset("WARY");                                                 /* back after a start that ended (R11's #8: the disc
                                                                   * returns, the helper's news says why): the room and
                                                                   * the news */
    s_in_room = 1; s_room_gen++; s_news = "Cancelled by the host";
    g.back = 1;
    go_online();
    frames(120);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Cancelled by the host");
    om_onui_press(&u, OM_PK_A);
    reset("WARY");                                                 /* the same, with an invite already waiting in the
                                                                   * call's first ROOMS: the room and the news first,
                                                                   * then the invite once the news is closed */
    s_in_room = 1; s_room_gen++; s_invited = 1; s_rooms_gen++;
    g.back = 1;
    go_online();
    frames(120);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Cancelled by the host");
    CHECK_INT(u.badge, 1);
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_INVITE); CHECK_STR(u.dl_line, "RUDGER");
    om_onui_press(&u, OM_PK_B);                                    /* Decline */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.badge, 0);
    s_invited = 0; s_rooms_gen++;
    s_news = "";
    reset("WARY");                                                 /* back, but the room is gone: the lobby */
    s_room_gen++;
    g.back = 1;
    go_online();
    frames(120);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(g.back, 0);
}

/* the room's news while we are in it (host changed, start cancelled, someone left): on the room's head for
 * OM_GLUE_NEWS_S, each new one (news_seq) once, never a dialog; back from a game with a dialog open: on the head */
static void room_news(void)
{
    reset("WARY");
    s_in_room = 1; s_room_gen++;
    g.back = 1;                                                    /* on the room at once */
    go_online();
    frames(120);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.news_n, 0); CHECK_INT(u.dl, OM_DL_NONE);
    s_news = "R11 left - BOT6 is host now"; s_news_seq = 2; s_room_gen++;
    frames(91);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK(u.news_n > 0); CHECK_STR(u.news, "R11 left - BOT6 is host now");
    frames((int)(g_fps * OM_GLUE_NEWS_S));
    CHECK_INT(u.news_n, 0);                                        /* gone after its seconds */
    s_room_gen++;                                                  /* the same news again: not shown again */
    frames(91);
    CHECK_INT(u.news_n, 0);
    s_news = "R11 left - BOT6 is host now"; s_news_seq = 3; s_room_gen++;   /* the same words, a new event: shown */
    frames(91);
    CHECK(u.news_n > 0);
    u.dl = OM_DL_HELP;                                             /* over a dialog: the head, the dialog kept */
    s_news = "Cancelled by the host"; s_news_seq = 4; s_room_gen++;
    frames(91);
    CHECK_INT(u.dl, OM_DL_HELP); CHECK_STR(u.news, "Cancelled by the host");
    u.dl = OM_DL_NONE;
    reset("WARY");                                                 /* back from a game with a dialog open: not lost */
    s_in_room = 1; s_room_gen++;
    g.back = 1;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);       /* go_online's presses, a dialog open before its reads */
    u.dl = OM_DL_HELP;
    frames(140);
    CHECK_INT(u.dl, OM_DL_HELP); CHECK(u.news_n > 0); CHECK_STR(u.news, "Cancelled by the host");
    u.dl = OM_DL_NONE;
    s_news = ""; s_news_seq = 1; s_in_room = 0; s_room_gen++;
}

static void translate(void)
{
    sb_room_t s;
    om_room r;
    memset(&s, 0, sizeof s);
    memset(&r, 0, sizeof r);
    r.g.min_players = 3; r.g.per_saturn = 2;
    s.handle = 2; s.seats = 4; s.flags = SB_RF_PRIVATE; s.phase = SB_PH_PLAYING; s.n = 5;
    s.row[0].seat = 0; s.row[0].flags = SB_M_HOST; strcpy(s.row[0].name, "AL"); s.row[0].ping = 24;
    s.row[1].seat = 1; strcpy(s.row[1].name, "BO");
    s.row[2].seat = 2; strcpy(s.row[2].name, "BO");               /* a second seat, the same Saturn */
    s.row[3].seat = SB_SEAT_NONE; s.row[3].line = 2; strcpy(s.row[3].name, "CY");
    s.row[4].seat = SB_SEAT_INVITED; strcpy(s.row[4].name, "DI");
    om_glue_room_of(&s, &r);
    CHECK_INT(r.n, 4); CHECK_INT(r.g.seats, 4); CHECK_INT(r.g.min_players, 3); CHECK_INT(r.g.per_saturn, 2);
    CHECK_INT(r.priv, 1); CHECK_INT(r.phase, OM_PH_PLAYING); CHECK_STR(om_room_host(&r), "AL");
    CHECK_INT(r.m[0].role, OM_RM_PLAYER); CHECK_INT(om_member_seat(&r.m[0]), 1);
    CHECK_INT(r.m[1].role, OM_RM_PLAYER); CHECK_INT(r.m[1].seats, 6); CHECK_INT(om_member_seat_count(&r.m[1]), 2);
    CHECK_INT(r.m[2].role, OM_RM_WATCHER); CHECK_INT(r.m[2].queue, 2);
    CHECK_INT(r.m[3].role, OM_RM_INVITED);
    CHECK_INT(r.m[0].st, OM_ST_PLAYING);
    CHECK_INT(r.m[0].ping, 24);                                    /* the helper's ping for the row */
    s.dmode = SB_DM_NONE; om_glue_room_of(&s, &r); CHECK_INT(r.dmode, OM_DM_ADAPTIVE);   /* an older helper's: adaptive */
    s.dmode = SB_DM_FIXED; om_glue_room_of(&s, &r); CHECK_INT(r.dmode, OM_DM_FIXED);
    s.dmode = SB_DM_EDGE; om_glue_room_of(&s, &r); CHECK_INT(r.dmode, OM_DM_EDGE);   /* Per player, as the page's */
    s.seats = 12; s.used = 10; om_glue_room_of(&s, &r);           /* hardware 2026-12-02: a Bomberman room is 12, */
    CHECK_INT(r.g.seats, 10);                                      /* its game 10 seats (the rest watch or wait) */
    {   /* hardware 2026-12-02 (Bomberman, room 716E48A3): EMUSAT hosted, our room screen said "WARY's room". The head's
         * host (its peer idx; 0 is us) names the host, whichever row comes first and whatever the rows' flags say */
        sb_room_t e;
        om_room q;
        memset(&e, 0, sizeof e); memset(&q, 0, sizeof q);
        e.seats = 2; e.n = 2; e.host = 5;
        e.row[0].idx = 0; e.row[0].seat = 0; strcpy(e.row[0].name, "WARY");
        e.row[1].idx = 5; e.row[1].seat = 1; strcpy(e.row[1].name, "EMUSAT");
        om_glue_room_of(&e, &q);
        CHECK_STR(om_room_host(&q), "EMUSAT");
        e.host = 0xFF; e.row[1].flags = SB_M_HOST;                 /* the host's idx unknown: its row's flag */
        om_glue_room_of(&e, &q);
        CHECK_STR(om_room_host(&q), "EMUSAT");
        e.host = 0; e.row[1].flags = 0;                            /* we host */
        om_glue_room_of(&e, &q);
        CHECK_STR(om_room_host(&q), "WARY");
    }
}

/* --- /aether/ONLINE.IDX streamed (om_idx_scan, om_idx_at): no cap on its lines, folders or titles ------------- */
static char s_file[16384];
static uint32_t s_fsize, s_read_bytes;
static int s_reads, s_misaligned;
static int f_rd(uint32_t off, void *dst, uint32_t len)
{   /* the Satiator's reads: om_sd_read_seq's 4-aligned buffer, never past the end */
    if ((uintptr_t)dst & 3u) s_misaligned++;
    if (off + len > s_fsize || !len) return -1;
    memcpy(dst, s_file + off, len);
    s_reads++;
    s_read_bytes += len;
    return 0;
}
#define IDX_N 40
static char s_dir[IDX_N][260], s_title[IDX_N][40];
static void idx_file(void)
{   /* 40 discs: folders up to 230 bytes, 32-byte titles, and between them lines that are no disc (no id, no seats, no
     * tab, a line longer than any card path) */
    int i, k;
    char *o = s_file;
    for (i = 0; i < IDX_N; i++) {
        int dl = 10 + (i * 37) % 221;
        strcpy(s_dir[i], "AetherOnlineGames/");
        for (k = (int)strlen(s_dir[i]); k < dl; k++) s_dir[i][k] = (char)('a' + (i + k) % 26);
        s_dir[i][dl] = '/'; s_dir[i][dl + 1] = 0;
        sprintf(s_title[i], "GAME %02d %s", i, i % 3 ? "WITH A LONG TITLE HERE.." : "X");
        if (i % 3) s_title[i][32] = 0;
        o += sprintf(o, "%08X %d 2 %d %s\t%s", 0x10000u + (unsigned)i, i == 7 ? 10 : 2, i == 7 ? 2 : 1, s_dir[i],
                     s_title[i]);
        if (i % 4 == 1) o += sprintf(o, "\tGame %02d shown", i);     /* 2026-12-03: the display name, a third column */
        if (i % 5 == 1 || i % 5 == 3)                              /* a fourth: the room's loader (an empty display) */
            o += sprintf(o, "%s%s", i % 4 == 1 ? "\t" : "\t\t", i % 5 == 1 ? "CWX" : "JHL");
        if (i % 4 == 2) o += sprintf(o, "\r");                       /* a CR before the newline: not in the title */
        *o++ = '\n';
        if (i == 5) o += sprintf(o, "00000000 2 2 1 AetherOnlineGames/NOID/\tNO ID\n");
        if (i == 9) o += sprintf(o, "0000ABCD 0 2 1 AetherOnlineGames/NOSEATS/\tNO SEATS\n");
        if (i == 11) o += sprintf(o, "0000ABCE 2 2 1 AetherOnlineGames/NOTAB/ NO TAB\n");
        if (i == 20) {                                             /* 600 bytes: skipped whole, the next line read */
            o += sprintf(o, "0000ABCF 2 2 1 ");
            for (k = 0; k < 600; k++) *o++ = 'L';
            o += sprintf(o, "/\tTOO LONG\n");
        }
    }
    s_fsize = (uint32_t)(o - s_file);
}
static int s_seen[IDX_N], s_nseen, s_bad_line;
static int each_line(const om_idx_line *l, void *ctx)
{
    int i = (int)(l->id - 0x10000u);
    (void)ctx;
    char d[24];
    sprintf(d, "Game %02d shown", i);
    if (i < 0 || i >= IDX_N || l->k != s_nseen || strcmp(l->dir, s_dir[i]) || strcmp(l->title, s_title[i])) s_bad_line++;
    else if (strcmp(l->display, i % 4 == 1 ? d : s_title[i])) s_bad_line++;   /* the third column, else the title */
    else if (l->cwx != (i % 5 == 1)) s_bad_line++;                 /* CWX only when it says so */
    else s_seen[i]++;
    if (i == 7 && (l->g.seats != 10 || l->g.min_players != 2 || l->g.per_saturn != 2)) s_bad_line++;
    if (i == 8 && (l->g.seats != 2 || l->g.min_players != 2 || l->g.per_saturn != 1)) s_bad_line++;
    s_nseen++;
    return 0;
}
static int stop_at_3(const om_idx_line *l, void *ctx) { *(uint32_t *)ctx = l->next; return l->k == 3; }

static void idx_stream(void)
{
    int i, bad = 0;
    om_idx_cur c;
    uint32_t id, next = 0;
    idx_file();
    CHECK(s_fsize > 6000u);                                        /* far past the old 319 bytes */
    s_nseen = s_bad_line = 0; memset(s_seen, 0, sizeof s_seen);
    CHECK_INT(om_idx_scan(f_rd, s_fsize, 0, 0, each_line, 0), 0);
    CHECK_INT(s_nseen, IDX_N); CHECK_INT(s_bad_line, 0);          /* every disc, whole; nothing else */
    for (i = 0; i < IDX_N; i++) bad += s_seen[i] != 1;
    CHECK_INT(bad, 0);
    CHECK_INT(s_misaligned, 0);
    CHECK_INT(om_idx_scan(f_rd, s_fsize, 0, 0, stop_at_3, &next), 0);   /* stopped at line 3, then on from there */
    s_nseen = 4; s_bad_line = 0; memset(s_seen, 0, sizeof s_seen);
    CHECK_INT(om_idx_scan(f_rd, s_fsize, next, 4, each_line, 0), 0);
    CHECK_INT(s_nseen, IDX_N); CHECK_INT(s_bad_line, 0); CHECK_INT(s_seen[3], 0); CHECK_INT(s_seen[4], 1);
    CHECK_INT(om_idx_scan(f_rd, s_fsize + 1u, 0, 0, each_line, 0) < 0, 1);   /* a read that fails: an error */
    /* by index, as sbc_my_games asks (the same index again after a full body): once through the file, not once a game */
    om_idx_cur_init(&c, f_rd, s_fsize);
    s_read_bytes = 0; bad = 0;
    for (i = 0; i < IDX_N; i++) {
        const char *t = om_idx_at(&c, i, &id);
        bad += id != 0x10000u + (uint32_t)i || strcmp(t, s_title[i]);
        t = om_idx_at(&c, i, &id);
        bad += id != 0x10000u + (uint32_t)i || strcmp(t, s_title[i]);
    }
    CHECK_INT(bad, 0);
    CHECK(s_read_bytes <= 2u * s_fsize);
    CHECK_INT((int)strlen(om_idx_at(&c, 2, &id)), (int)strlen(s_title[2]));   /* back: from the start again */
    CHECK_INT(id, 0x10002u);
    CHECK_STR(om_idx_at(&c, IDX_N, &id), ""); CHECK_INT(id, 0);   /* past the last */
}

/* MY_GAMES after HELLO: every game the card has (the protocol's count is a byte: 255 at most), its bodies in order */
static om_idx_cur s_mgc;
static const char *mg_at(int i, uint32_t *id) { return om_idx_at(&s_mgc, i, id); }
static void my_games(void)
{
    int i, bad = 0;
    idx_file();
    om_idx_cur_init(&s_mgc, f_rd, s_fsize);
    reset("WARY");
    s_mg_total = s_mg_n = s_mg_bad = 0;
    om_glue_set_my_games(&g, IDX_N, mg_at);
    go_online();
    CHECK_INT(g.st, OM_GS_ONLINE);
    CHECK_INT(s_mg_total, IDX_N); CHECK_INT(s_mg_n, IDX_N); CHECK_INT(s_mg_bad, 0);
    CHECK_INT(s_cnt[SB_T_MY_GAMES] > 1, 1);
    for (int k = 0; k < 3; k++) {                                  /* a card with no online games: said too, in one */
        reset("ANNA");                                             /* empty list -- not to a MiSTer's helper */
        s_mg_total = -1; s_mg_n = s_mg_bad = 0;
        om_glue_set_my_games(&g, 0, k == 1 ? 0 : mg_at);           /* 1: no list to send at all */
        if (k == 2) s_caps |= SB_CAP_LAUNCH;
        go_online();
        CHECK_INT(s_cnt[SB_T_MY_GAMES], k == 0); CHECK_INT(s_mg_total, k == 0 ? 0 : -1); CHECK_INT(s_mg_n + s_mg_bad, 0);
        CHECK_INT(g.st, OM_GS_ONLINE);
    }
    for (i = 0; i < IDX_N; i++) bad += s_mg_id[i] != 0x10000u + (uint32_t)i || strncmp(s_mg_title[i], s_title[i], 24);
    CHECK_INT(bad, 0);
    reset("ANNA");                                                 /* a card with games: to a helper with its own folder too */
    s_caps |= SB_CAP_LAUNCH;
    om_glue_set_my_games(&g, IDX_N, mg_at);
    go_online();
    CHECK_INT(s_mg_total, IDX_N); CHECK_INT(s_mg_n, IDX_N); CHECK_INT(s_mg_bad, 0);
    om_glue_set_my_games(&g, 0, 0);
}

/* the card did not answer for its games: said as that, never as an empty list; the real one goes out once it is read */
static int s_mg_stop;                                              /* from this game on, nothing is read */
static const char *mg_stops(int i, uint32_t *id)
{
    if (i < s_mg_stop) return mg_at(i, id);
    *id = 0;
    return "";
}
static void my_games_unread(void)
{
    int k, n;
    idx_file();
    om_idx_cur_init(&s_mgc, f_rd, s_fsize);
    for (k = 0; k < 2; k++) {                                      /* not read at all; read as far as game 20 */
        reset("ANNA");
        s_mg_stop = k ? 20 : 0;
        om_glue_set_my_games(&g, k ? IDX_N : 0, mg_stops);
        if (!k) g.my_unread = 1;
        go_online();
        frames(300);
        CHECK_INT(g.st, OM_GS_ONLINE); CHECK_INT(s_mg_unread, 1); CHECK_INT(s_mg_bad, 0);   /* once */
        CHECK(k ? s_mg_n < 20 && s_mg_total == IDX_N : s_mg_total == -1);   /* never a whole list, nor an empty one */
        g.my_unread = 1;                                           /* (as onnet.c's my_at) */
        s_mg_stop = IDX_N;
        n = s_polls;
        om_glue_my_games_read(&g, IDX_N);
        frames(200);
        CHECK_INT(s_mg_n, IDX_N); CHECK_INT(s_mg_total, IDX_N); CHECK_INT(s_mg_unread, 1); CHECK(s_polls > n);
        n = s_cnt[SB_T_MY_GAMES];
        om_glue_my_games_read(&g, IDX_N);                          /* read again later: the helper has it */
        frames(400);
        CHECK_INT(s_cnt[SB_T_MY_GAMES], n);
    }
    reset("ANNA");                                                 /* a helper with its own folder: not told */
    s_caps |= SB_CAP_LAUNCH;
    om_glue_set_my_games(&g, 0, mg_at);
    g.my_unread = 1;
    go_online();
    frames(200);
    CHECK_INT(s_cnt[SB_T_MY_GAMES], 0); CHECK_INT(g.my_due, 0);
    reset("ANNA");                                                 /* nor when the list stops part-way */
    s_caps |= SB_CAP_LAUNCH;
    s_mg_stop = 20;
    om_glue_set_my_games(&g, IDX_N, mg_stops);
    go_online();
    frames(200);
    CHECK_INT(s_mg_unread, 0); CHECK(s_mg_n < 20);
    sbc_error = SB_E_PENDING;                                      /* an entry not read is not a page lost */
    s_mg_stop = 0;
    CHECK(!sbc_my_games(1, IDX_N, mg_stops)); CHECK_INT(sbc_error, SB_E_NONE);
    reset("ANNA");                                                 /* never while a POLL is unanswered (it would be */
    om_glue_set_my_games(&g, 0, mg_at);                            /* forgotten), nor on a line that answers none */
    go_online();
    frames(100);
    CHECK_INT(g.due, 0);
    s_silent = 1;
    g.my_unread = 1;
    om_glue_my_games_read(&g, IDX_N);
    s_mg_tries = 0;
    for (k = 0; k < 2000 && g.st == OM_GS_ONLINE; k++) frames(1);
    CHECK(g.st != OM_GS_ONLINE); CHECK_INT(s_mg_tries, 0);
    /* a redial says it again and asks the card for nothing; the player's own connect asks it again */
    reset("ANNA");
    s_mg_stop = 0;
    om_glue_set_my_games(&g, IDX_N, mg_stops);
    go_online();
    CHECK_INT(s_mg_unread, 1);
    g.my_unread = 1;
    s_mg_stop = IDX_N;
    s_silent = 1;
    for (k = 0; k < 2000 && g.st == OM_GS_ONLINE; k++) frames(1);
    s_silent = 0; frames(600);
    CHECK_INT(g.st, OM_GS_ONLINE); CHECK(s_dials > 1); CHECK_INT(s_mg_unread, 2); CHECK_INT(s_mg_n, 0);
    u.act.kind = OM_LA_CONNECT;
    frames(30);
    CHECK_INT(g.st, OM_GS_ONLINE); CHECK_INT(s_mg_unread, 2); CHECK_INT(s_mg_n, IDX_N);
    om_glue_set_my_games(&g, 0, 0);
}

/* a page of MY_GAMES lost on every try: the whole list again after a POLL's answer, OM_GLUE_LIST_TRIES times in all */
static void my_games_page_lost(void)
{
    int k;
    idx_file();
    om_idx_cur_init(&s_mgc, f_rd, s_fsize);
    for (k = 0; k < 2; k++) {                                      /* the second page; the "not read" */
        reset("ANNA");
        om_glue_set_my_games(&g, k ? 0 : IDX_N, mg_at);
        g.my_unread = (uint8_t)k;
        s_mg_lose = 3;                                             /* sbc.c's three tries of one body, */
        s_mg_past = k ? 0 : 1;                                     /* the list's second */
        go_online();
        frames(500);
        CHECK_INT(g.st, OM_GS_ONLINE); CHECK_INT(s_mg_lose, 0);
        if (k) CHECK_INT(s_mg_unread, 1);
        else { CHECK_INT(s_mg_n, IDX_N); CHECK_INT(s_mg_total, IDX_N); CHECK_INT(s_mg_bad, 0); }
        reset("ANNA");
        om_glue_set_my_games(&g, k ? 0 : IDX_N, mg_at);
        g.my_unread = (uint8_t)k;
        s_mg_lose = 1000;
        go_online();
        frames(3000);
        CHECK_INT(g.st, OM_GS_ONLINE);
        CHECK_INT(1000 - s_mg_lose, 3 * (int)OM_GLUE_LIST_TRIES);  /* then no more */
        CHECK_INT(s_mg_unread, 0); CHECK_INT(s_mg_total, -1);      /* and nothing said that is not so */
    }
    om_glue_set_my_games(&g, 0, 0);
}

/* the overlay reads the card only while no reply is due (between POLLs): a POLL unanswered is not quiet */
static void quiet(void)
{
    int k;
    reset("WARY");
    CHECK_INT(om_glue_quiet(&g), 1);                               /* offline */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(om_glue_quiet(&g), 0);                               /* the modem, the call */
    frames(20);
    CHECK_INT(g.st, OM_GS_ONLINE); CHECK_INT(om_glue_quiet(&g), 1);
    s_silent = 1;
    for (k = 0; k < 200 && om_glue_quiet(&g); k++) frames(1);
    CHECK_INT(om_glue_quiet(&g), 0);                               /* a POLL's try unanswered: its reply is due */
    s_silent = 0;
    for (k = 0; k < 200 && !om_glue_quiet(&g); k++) frames(1);
    CHECK_INT(om_glue_quiet(&g), 1); CHECK_INT(g.st, OM_GS_ONLINE);
}

/* hardware 2026-12-02 (card cb68cdb): the Lobby's players listed everyone but us, though the count has us; and Ready on
 * our seat showed "Not ready" again (no ROOM_DO carries it: the helper has no ready op, so each ROOM refresh reset it) */
/* 2026-12-10 hardware (RT12 idle in the Aether menu): "Online \xC2\xB7 2" but the Lobby listed only us. An idle player
 * (SB_W_IDLE: in the lobby, untouched 2 min) is in the lobby, not in a room. */
static void idle_is_in_the_lobby(void)
{
    om_glue_row r;
    int i, lobby = 0;
    reset("WARY");
    go_online();
    g.state.n = 1;
    g.state.peer[0].idx = 5; strcpy(g.state.peer[0].name, "RT12"); g.state.peer[0].where = SB_W_IDLE;
    CHECK_INT(om_glue_peer(&g, u.me, 0, 1, &r), 1);
    CHECK_STR(r.name, "RT12");
    CHECK_INT(r.where, OM_HLP_LOBBY);                              /* idle: in the lobby */
    for (i = 0; i < 30; i++) lobby += om_glue_peer(&g, u.me, 0, i, &r) && r.where == OM_HLP_LOBBY;
    CHECK_INT(lobby, om_glue_players(&g));                         /* nobody in a room: every counted player listed */
}

/* every where the helper sends has its own place; a gone peer is not listed, an offline one is but is not counted */
static void every_where_has_its_place(void)
{
    static const struct { uint8_t where; int place; } want[] = {
        { SB_W_CONNECTING, OM_HLP_LOBBY }, { SB_W_MENU, OM_HLP_LOBBY }, { SB_W_IDLE, OM_HLP_LOBBY },
        { SB_W_WITH_ME, OM_HLP_PLAYING }, { SB_W_WITH_OTHER, OM_HLP_PLAYING }, { SB_W_AWAY, OM_HLP_OFFLINE },
        { SB_W_SWITCHING, OM_HLP_LOADING }, { SB_W_LOADING, OM_HLP_LOADING }, { SB_W_RETURNING, OM_HLP_RETURNING },
        { SB_W_RECONNECTING, OM_HLP_RECONNECTING }, { SB_W_OFFLINE, OM_HLP_OFFLINE }, { SB_W_LOST, OM_HLP_OFFLINE },
        { SB_W_IN_ROOM, OM_HLP_ROOM },
    };
    om_glue_row r;
    unsigned k;
    int i, listed;
    for (k = 0; k < sizeof want / sizeof want[0]; k++) {
        reset("WARY");
        go_online();
        g.state.n = 1;
        g.state.peer[0].idx = 5; strcpy(g.state.peer[0].name, "RT12"); g.state.peer[0].where = want[k].where;
        CHECK_INT(om_glue_peer(&g, u.me, 0, 1, &r), 1);
        CHECK_INT(r.where, want[k].place);                         /* RED before: WITH_ME/OTHER, RETURNING "in a room" */
    }
    reset("WARY");
    go_online();
    g.state.n = 3;                                                 /* one offline, one gone, one in the lobby */
    g.state.peer[0].idx = 5; strcpy(g.state.peer[0].name, "OFF"); g.state.peer[0].where = SB_W_OFFLINE;
    g.state.peer[1].idx = 6; strcpy(g.state.peer[1].name, "GONE"); g.state.peer[1].where = SB_W_GONE;
    g.state.peer[2].idx = 7; strcpy(g.state.peer[2].name, "RT12"); g.state.peer[2].where = SB_W_MENU;
    CHECK_INT(om_glue_peer(&g, u.me, 0, 1, &r), 1);
    CHECK_STR(r.name, "OFF"); CHECK_INT(r.where, OM_HLP_OFFLINE);
    CHECK_INT(om_glue_peer(&g, u.me, 0, 2, &r), 1);
    CHECK_STR(r.name, "RT12");
    CHECK_INT(om_glue_peer(&g, u.me, 0, 3, &r), 0);
    for (i = listed = 0; i < 30; i++) listed += om_glue_peer(&g, u.me, 0, i, &r);
    CHECK_INT(listed, 3);
    CHECK_INT(om_glue_players(&g), 2);                             /* "Online · 2": us and RT12 */
    g.rooms.n = 1;                                                 /* in a room: its host named from ROOMS (handle) */
    g.rooms.room[0].handle = 9; strcpy(g.rooms.room[0].host_name, "RUDGER");
    g.state.peer[2].where = SB_W_IN_ROOM; g.state.peer[2].game = 9;
    CHECK_INT(om_glue_peer(&g, u.me, 0, 2, &r), 1);
    CHECK_INT(r.where, OM_HLP_ROOM); CHECK_STR(r.host ? r.host : "", "RUDGER"); CHECK_INT(r.game, 0);
}

/* a room row's status byte sets its member's state, so its seat's dot */
static void go_online_again(void)
{
    reset("ANNA");                                                 /* (every cap) */
    s_phase = SB_PH_PLAYING;
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
}
static void room_rows_carry_state(void)
{
    static const struct { uint8_t where; int st; } want[] = {
        { SB_W_OFFLINE, OM_ST_OFFLINE }, { SB_W_LOST, OM_ST_OFFLINE }, { SB_W_AWAY, OM_ST_OFFLINE },
        { SB_W_LOADING, OM_ST_LOADING }, { SB_W_SWITCHING, OM_ST_LOADING }, { SB_W_RETURNING, OM_ST_RETURNING },
        { SB_W_IN_ROOM, OM_ST_NOT_READY }, { SB_W_WITH_OTHER, OM_ST_PLAYING } };
    int i;
    reset("ANNA");
    go_online();
    s_mayu_where = SB_W_RECONNECTING | SB_W_UPDATE | SB_W_CANT_START;
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 1);
    i = om_room_find(&u.room, "MAYU");
    CHECK_INT(i >= 0, 1);
    if (i >= 0) CHECK_INT(u.room.m[i].st, OM_ST_RECONNECTING);
    for (unsigned k = 0; k < sizeof want / sizeof want[0]; k++) {
        for (int bit = 0; bit <= 0xC0; bit += 0x40) {    /* the reserved status bits change nothing */
            s_mayu_where = (uint8_t)(want[k].where | bit); s_room_gen++;
            frames(120);
            if (i >= 0) CHECK_INT(u.room.m[i].st, want[k].st);
        }
    }
    reset("ANNA");                                                 /* an older helper: read as ever, no status */
    s_caps &= ~SB_CAP_ROOM_STATUS;
    s_mayu_where = SB_W_OFFLINE;
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.room.n, 3);
    i = om_room_find(&u.room, "MAYU");
    CHECK_INT(i >= 0, 1);
    if (i >= 0) { CHECK_INT(u.room.m[i].st, OM_ST_NOT_READY); CHECK_INT(u.room.m[i].seats, 2); }
    s_phase = SB_PH_PLAYING; s_room_gen++;
    frames(120);
    if (i >= 0) CHECK_INT(u.room.m[i].st, OM_ST_PLAYING);          /* the room plays: so does its seat */
    s_caps |= SB_CAP_ROOM_STATUS; s_mayu_where = SB_W_IN_ROOM;     /* a new one says who does not */
    go_online_again();
    if (i >= 0) CHECK_INT(u.room.m[i].st, OM_ST_NOT_READY);
    s_phase = SB_PH_IDLE;
    s_mayu_where = SB_W_IN_ROOM;
}

static void lobby_self_and_ready(void)
{
    om_glue_row r;
    int i, n = 0;
    reset("WARY");
    go_online();
    CHECK_INT(om_glue_peer(&g, u.me, 0, 0, &r), 1);
    CHECK_STR(r.name, "WARY"); CHECK_INT(r.where, OM_HLP_LOBBY); CHECK_INT(r.idx, 0);   /* we come first */
    g.state.n = 2;
    g.state.peer[0].idx = 4; strcpy(g.state.peer[0].name, "JOE"); g.state.peer[0].where = SB_W_MENU;
    g.state.peer[1].idx = 7; strcpy(g.state.peer[1].name, "MAYU"); g.state.peer[1].where = SB_W_LOADING;
    for (i = 0; i < 30; i++) n += om_glue_peer(&g, u.me, 1, i, &r);
    CHECK_INT(n, om_glue_players(&g));                             /* the rows agree with the count */
    om_glue_peer(&g, u.me, 1, 0, &r); CHECK_INT(r.where, OM_HLP_ROOM);
    om_glue_peer(&g, u.me, 1, 2, &r); CHECK_STR(r.name, "MAYU"); CHECK_INT(r.where, OM_HLP_LOADING); CHECK_INT(r.idx, 7);
    s_in_room = 1; s_room_gen++;                                   /* in RUDGER's room: MAYU on P2 */
    frames(120);
    CHECK_INT(u.sess.in_room, 1);
    i = om_room_find(&u.room, "MAYU");
    om_room_set_ready(&u.room, "MAYU", 1);
    CHECK_INT(u.room.m[i].st, OM_ST_READY);
    s_room_gen++;                                                  /* the room again from the helper */
    frames(120);
    i = om_room_find(&u.room, "MAYU");
    CHECK(i >= 0); CHECK_INT(u.room.m[i].st, OM_ST_READY);         /* still ready */
    om_room_set_ready(&u.room, "MAYU", 0);
    s_room_gen++;
    frames(120);
    CHECK_INT(u.room.m[om_room_find(&u.room, "MAYU")].st, OM_ST_NOT_READY);
}

/* the helper's Ready (ROOM_DO 19 / 20, eeaa35f's successor): every member's is the ROOM's (a switchboard player's still
 * shows); Aether sends none since 2026-12-06 */
static void ready_op(void)
{
    int i;
    reset("WARY");
    go_online();
    s_ready_tail = 1; s_mayu_ready = 1;
    s_in_room = 1; s_room_gen++;
    frames(120);
    i = om_room_find(&u.room, "MAYU");
    CHECK(i >= 0); CHECK_INT(u.room.m[i].st, OM_ST_READY);         /* MAYU's Ready, from her helper */
    s_mayu_ready = 0; s_room_gen++;
    frames(120);
    CHECK_INT(u.room.m[om_room_find(&u.room, "MAYU")].st, OM_ST_NOT_READY);
    u.act.kind = OM_LA_PRIVATE; u.act.a = 1;               /* the host's Make private: ROOM_DO 7, a 1 */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_PRIVATE); CHECK_INT(s_do[s_dos - 1][1], 1);
    u.act.kind = OM_LA_PRIVATE; u.act.a = 0;
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_PRIVATE); CHECK_INT(s_do[s_dos - 1][1], 0);
    s_ready_tail = 0;
}

/* the boot after a room's game goes straight to the modem and the call (user, 2026-12-10: the return is too slow;
 * no "B Stay offline" hold before it): no press, on to the call, then the room within a few frames */
static void back_no_hold(void)
{
    reset("WARY");
    om_glue_back(&g, &u, g_frames);
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);       /* the AUTO press's "Go online?" A, yes */
    frames(2);
    CHECK_INT(u.ret, 0); CHECK_INT(s_dials, 1);                    /* the modem at once: no 3 s hold */
    frames(20);
    CHECK_INT(g.st, OM_GS_ONLINE);
}

/* the room's start counts down (OM_DL_COUNT, OM_GLUE_COUNT_S): shown when its phase is LOADING, on the room over any
 * screen or dialog, the seconds follow the start's end, the host's B cancels it (ROOM_DO 12 cancel), a guest's B leaves
 * the room (ROOM_DO 3), and it ends by itself */
static void countdown(void)
{
    reset("WARY");
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.count, 0);
    s_phase = SB_PH_LOADING; s_room_gen++;
    frames(91);                                                    /* the next POLL brings the ROOM */
    CHECK_INT(u.dl, OM_DL_COUNT); CHECK(u.count >= 4 && u.count <= OM_GLUE_COUNT_S);
    frames((int)g_fps * 2);
    CHECK(u.count >= 2 && u.count <= 3);                           /* two seconds on */
    om_onui_press(&u, OM_PK_A);                                    /* a guest's A: nothing */
    frames(1);
    CHECK_INT(u.dl, OM_DL_COUNT);
    frames((int)g_fps * 4);
    CHECK_INT(u.count, 0); CHECK_INT(u.dl, OM_DL_NONE);            /* over: on to the launch */
    s_phase = SB_PH_IDLE; s_room_gen++;                            /* the start over */
    frames(120);
    u.sc = OM_SC_PLAYERS; u.dl = OM_DL_LEAVE_ROOM;                 /* a new start over another screen and a dialog: */
    s_phase = SB_PH_LOADING; s_room_gen++;
    frames(91);
    CHECK_INT(u.dl, OM_DL_COUNT); CHECK_INT(u.sc, OM_SC_ROOM);     /* the count, on the room */
    om_onui_press(&u, OM_PK_B);                                    /* a guest's B: out of the room, as Leave's */
    frames(1);
    CHECK_INT(s_dos ? s_do[s_dos - 1][0] : 0, SB_RO_LEAVE); CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.count, 0); CHECK_INT(g.cd_end, 0);
    s_load = 1;                                                    /* the helper's LOAD, before it has our LEAVE */
    frames(120);
    CHECK_INT(g.load.game, 0); CHECK_INT(g.cd, 0); CHECK_INT(u.count, 0);   /* RED before: launched from the lobby */
    frames((int)g_fps * 6);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.count, 0);            /* never shown again in the lobby */
    s_in_room = 0; s_phase = SB_PH_IDLE; s_room_gen++;
    frames(120);
    s_in_room = 1; s_room_gen++;                                   /* back in, a new start, and we host it */
    frames(120);
    s_phase = SB_PH_LOADING; s_room_gen++;
    frames(91);
    CHECK_INT(u.dl, OM_DL_COUNT);
    u.is_host = 1;
    om_onui_press(&u, OM_PK_B);
    frames(1);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.count, 0);
    CHECK(s_dos > 0 && s_do[s_dos - 1][0] == SB_RO_DECIDE && s_do[s_dos - 1][1] == SB_DEC_CANCEL);
    s_phase = SB_PH_IDLE;
}

/* 75830ff: the helper's countdown. Its ms in every ROOM re-anchor the count (the phase stays IDLE meanwhile); 0 with
 * the phase IDLE is a cancel, 0 with LOADING the load begun; the helper's LOAD never starts a local 5 s count then */
static void helper_countdown(void)
{
    reset("WARY");
    go_online();
    s_ready_tail = 1; s_ms = 0;
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.count, 0);
    s_ms = 3000; s_room_gen++;                                     /* the host pressed Start: 3 s left */
    frames(91);
    CHECK_INT(u.dl, OM_DL_COUNT); CHECK(u.count >= 1 && u.count <= 3);
    s_ms = 4500; s_room_gen++;                                     /* re-anchored to the helper's clock */
    frames(91);
    CHECK(u.count >= 3 && u.count <= 5);
    s_ms = 0; s_room_gen++;                                        /* the host cancelled: back to the room */
    frames(91);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.count, 0);
    s_ms = 1; s_room_gen++;                                        /* again, due now */
    frames(91);
    CHECK_INT(u.dl, OM_DL_COUNT);
    s_ms = 0; s_phase = SB_PH_LOADING; s_room_gen++;               /* the load began */
    frames(91);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.count, 0);
    s_load = 1;                                                    /* its LOAD: no local count after it */
    frames(120);
    CHECK_INT(u.count, 0); CHECK_INT(g.load.game, 0x12345678u);
    s_ms = -1; s_ready_tail = 0; s_phase = SB_PH_IDLE;
}

/* live test 2026-12-03 (stuck at "starting in 1", the helper listing us not loaded): the helper's count ran out ("1",
 * due), then its LOAD -- which it sends on every POLL, ahead of any STATE, until we say LOADING. The LOAD must end the
 * count by itself (no ROOM can come to end it), so the launch's check (count 0) runs. And the other order: the ROOM
 * saying the load began, then the LOAD */
static void load_ends_count(void)
{
    int i;
    reset("WARY");
    go_online();
    s_ready_tail = 1; s_ms = 0;
    s_in_room = 1; s_room_gen++;
    frames(120);
    s_ms = 1; s_room_gen++;                                        /* the host's Start, due now */
    frames(91);
    CHECK_INT(u.dl, OM_DL_COUNT); CHECK_INT(u.count, 1);
    s_load = 1; s_load_sticky = 1;                                 /* LOAD on every POLL, no ROOM gen after it */
    for (i = 0; i < 300 && u.count; i++) frames(1);
    CHECK_INT(u.count, 0); CHECK_INT(u.dl, OM_DL_NONE);            /* RED before: "1" for ever */
    CHECK_INT(g.load.game, 0x12345678u);
    s_load = s_load_sticky = 0;
    /* the other order: the ROOM (phase LOADING, no ms) first, then the LOAD */
    s_ms = 1; s_phase = SB_PH_IDLE; s_room_gen++;
    frames(91);
    CHECK_INT(u.count, 1);
    s_ms = 0; s_phase = SB_PH_LOADING; s_room_gen++;
    frames(91);
    CHECK_INT(u.count, 0);
    s_load = 1;
    frames(60);
    CHECK_INT(u.count, 0); CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(g.load.game, 0x12345678u);
    s_ms = -1; s_ready_tail = 0; s_phase = SB_PH_IDLE; s_load = 0;
}

/* live test 2026-12-03: our Saturn showed "Idle" in the helper's lobby -- every POLL said touched 0, so its 120 s idle
 * timer ran out. A press (onnet.c n_press sets g.touched) rides the next POLL, once */
static void touched_poll(void)
{
    uint32_t p0;
    reset("WARY");
    go_online();
    frames(120);
    CHECK_INT(s_touched, 0);                                       /* no press: not touched */
    g.touched = 1;
    p0 = (uint32_t)s_polls;
    while ((uint32_t)s_polls == p0) frames(1);
    CHECK_INT(s_touched, 1);                                       /* the next POLL carries it */
    p0 = (uint32_t)s_polls;
    while ((uint32_t)s_polls == p0) frames(1);
    CHECK_INT(s_touched, 0);                                       /* and only that one */
    CHECK_INT(g.touched, 0);
}

/* audit B1 (ghost room) and B3 (silent refusals), 2026-12-03 */
static void left_and_refused(void)
{
    reset("WARY");
    go_online();
    s_in_room = 1; s_room_gen++;                                   /* in RUDGER's room */
    frames(120);
    CHECK_INT(u.sess.in_room, 1);
    u.sc = OM_SC_ROOM; u.sel = 0;                                  /* on its screen */
    s_in_room = 0; s_room_gen++;                                   /* removed, or the room closed: no room now */
    frames(120);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);    /* RED before: the room screen, stale members */
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "You're no longer in the room");
    om_onui_press(&u, OM_PK_A);
    s_note = SB_E_PRIVATE;                                         /* a JOIN, refused by the host */
    u.sel = 1; u.hl.kind = OM_HL_ROOM; u.hl.id = 5; strcpy(u.hl.name, "RUDGER"); u.sc = OM_SC_LOBBY;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);        /* Play */
    CHECK_INT(u.sess.in_room, 1);
    s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 0); CHECK_STR(u.dl_title, "That room is by invite only");
    om_onui_press(&u, OM_PK_A);
    s_room_gen++;                                                  /* the same note again (kept 10 s): no second dialog */
    frames(60);
    CHECK_INT(u.dl, OM_DL_NONE);
    s_note = 0;
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 1);                                  /* (the ROOM put us in) */
    u.sc = OM_SC_ROOM; u.is_host = 1;
    s_refuse = SB_E_NOBODY;                                        /* Start refused */
    om_onui_press(&u, OM_PK_ST);
    frames(2);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Not enough players have the game");
    om_onui_press(&u, OM_PK_A);
    frames(2);
    u.sc = OM_SC_ROOM; u.is_host = 1;
    s_refuse = SB_E_NOT_IN_GAME;                                   /* a seat without the game */
    om_onui_press(&u, OM_PK_ST);
    frames(2);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Not everyone here has the game");
    s_refuse = 0;
    om_onui_press(&u, OM_PK_A);
    /* a Per player start with a member whose DreamPi or PC is too old (the helper's code 29): its own words, and the
     * room's news, which names the player, is still there to read after a box left open longer than the news' seconds */
    frames(2);
    u.sc = OM_SC_ROOM; u.is_host = 1;
    s_refuse = 29;
    om_onui_press(&u, OM_PK_ST);
    frames(2);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN);
    CHECK_STR(u.dl_title, OM_ONUI_OLD_HELPER); CHECK_STR(u.dl_line, OM_ONUI_OLD_HELPER_2);
    s_refuse = 0;
    s_news = "Per player: update BOT6's helper"; s_news_seq = 77; s_room_gen++;
    frames(91 + 2 * (int)(g_fps * OM_GLUE_NEWS_S));
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.news, "Per player: update BOT6's helper");
    CHECK(u.news_n + 2u >= g_fps * OM_GLUE_NEWS_S);               /* RED: 0, run out behind the box */
    om_onui_press(&u, OM_PK_A);                                    /* OK */
    CHECK_INT(u.dl, OM_DL_NONE);
    frames(30);
    CHECK(u.news_n > 0);
    frames((int)(g_fps * OM_GLUE_NEWS_S));
    CHECK_INT(u.news_n, 0);                                        /* and gone after its seconds, as any news */
    s_news = ""; s_news_seq = 1;
    s_in_room = 0; s_room_gen++;
    frames(60);
}

/* Change game (2026-12-03, the user's two-Saturn test): the link's list is the room's games everyone has (sbc_games in
 * a room: HERE and PLAYABLE), row 0 the room's own; onui's CHANGE_GAME shows it in the library (onnet.c); a row's pick
 * sends ROOM_DO GAME with its id, the room's own sends nothing, the room stays */
static void change_game(void)
{
    int n0;
    reset("WARY");
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(g.rgame, 0x12345678u);                                 /* the room plays Sega Rally */
    u.sc = OM_SC_CHANGE_GAME; u.is_host = 1;                       /* onnet.c asks GAMES with the list shown */
    u.act.kind = OM_LA_GAMES;
    n0 = g.games_gen;
    frames(1);
    CHECK_INT(g.games_gen, n0 + 1);
    CHECK_INT(g.ngames, 3);                                        /* not Winter Heat: not everyone has it */
    CHECK_INT(g.gid[0], 0x12345678u); CHECK_INT(g.gid[1], 0xAAAA0001u); CHECK_INT(g.gid[2], 0xAAAA0003u);
    CHECK_INT(u.sc, OM_SC_CHANGE_GAME); CHECK_INT(u.n_games, 3); CHECK_INT(u.dl, OM_DL_NONE);
    CHECK_INT(g.nnot, 2); CHECK_INT(g.nid[0], 0xAAAA0002u); CHECK_INT(g.nid[1], 0xAAAA0004u);   /* ours, not everyone's */
    CHECK_INT(g.nthr, 2);                                          /* Death Tank: someone else has it */
    {   /* who lacks it: Winter Heat, nobody else (the room's RUDGER and MAYU); Death Tank, not said who; not listed */
        char t[64];
        CHECK_STR(om_glue_missing(&g, &u, 0, t, sizeof t), "RUDGER, MAYU don't have this game");
        CHECK_STR(om_glue_missing(&g, &u, 1, t, sizeof t), "Not everyone here has this game");
        CHECK_STR(om_glue_missing(&g, &u, -1, t, sizeof t), "Not available online");   /* not in the helper's list */
        CHECK_STR(om_glue_missing(&g, &u, 2, t, sizeof t), "Not available online");
        CHECK_STR(om_glue_missing(&g, &u, 0, t, 32), "Not everyone here has this game");   /* no room for the names */
        CHECK(om_glue_lacker(&g, &u, 0) == 0);                     /* two others lack it: nobody to ask about (the
                                                                    * helper names them only in its news) */
        CHECK(om_glue_lacker(&g, &u, 1) == 0);
    }
    n0 = s_dos;
    u.sel = 2; om_onui_press(&u, OM_PK_A);                          /* the library's A on Bomberman (onnet.c room_pick) */
    frames(1);
    CHECK_INT(s_dos, n0 + 1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_GAME);
    CHECK_INT(s_do[s_dos - 1][2], 0xAA); CHECK_INT(s_do[s_dos - 1][5], 0x03);   /* Bomberman's id */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sess.in_room, 1);
    u.sc = OM_SC_CHANGE_GAME; u.act.kind = OM_LA_GAMES;
    frames(1);
    n0 = s_dos;
    u.sel = 0; om_onui_press(&u, OM_PK_A);                          /* the room's own: nothing sent */
    frames(1);
    CHECK_INT(s_dos, n0); CHECK_INT(u.sc, OM_SC_ROOM);
    u.act.kind = OM_LA_SETGAME; u.act.b = 0;                          /* row 0 from the link's side too */
    frames(1);
    CHECK_INT(s_dos, n0);
    s_in_room = 0; s_room_gen++;
    frames(60);
}

/* the user, 2026-12-23: the host picks a game a player lacks -- "BEN doesn't have X. Remove BEN and play it?"; the
 * HOST decides, nobody is moved unasked. Who lacks it is known to the menu only when the helper's flags leave no
 * doubt (nobody else has it, one other member); Remove is KICK then GAME, the member found again by name */
static const char *lacker(int k) { const char *w = om_glue_lacker(&g, &u, k); return w ? w : "(none)"; }
static void two_room(void)
{
    reset("WARY");
    go_online();
    s_two = s_ben = 1; s_in_room = 1; s_room_gen++; s_game_real = 1; s_lack_game = 0xAAAA0002u;
    frames(120);
    CHECK_INT(u.is_host, 1); CHECK_INT(u.room.n, 2); CHECK_INT(g.rgame, 0x12345678u);
    u.sc = OM_SC_CHANGE_GAME; u.act.kind = OM_LA_GAMES;
    frames(1);
    CHECK_INT(g.nnot, 2); CHECK_INT(g.nid[0], 0xAAAA0002u); CHECK_INT(g.nthr, 2);
}
static void remove_and_play(void)
{
    int n0;
    two_room();
    CHECK_STR(lacker(0), "BEN");                                   /* Winter Heat: nobody else has it, BEN the only other */
    CHECK_STR(lacker(1), "(none)");                                /* Death Tank: someone else has it -- not known who */
    CHECK_STR(lacker(-1), "(none)"); CHECK_STR(lacker(2), "(none)");   /* not one of the helper's rows */
    u.is_host = 0; CHECK_STR(lacker(0), "(none)"); u.is_host = 1;  /* a guest picks no game */
    strcpy(u.room.m[2].name, "KAZ"); u.room.m[2].role = OM_RM_INVITED; u.room.n = 3;
    CHECK_STR(lacker(0), "BEN");                                   /* the invited are not in the room yet */
    u.room.m[2].role = OM_RM_WATCHER;
    CHECK_STR(lacker(0), "(none)");                                /* a third member, watching: which of the two? */
    u.room.n = 2;
    n0 = s_dos;                                                    /* asked (onnet.c missing): nothing sent */
    om_onui_remove_q(&u, lacker(0), g.nid[0]);
    CHECK_INT(u.dl, OM_DL_REMOVE);
    frames(2);
    CHECK_INT(s_dos, n0);
    om_onui_press(&u, OM_PK_A);                                    /* Cancel (where the box opens): nothing sent */
    frames(2);
    CHECK_INT(s_dos, n0); CHECK_INT(s_ben, 1); CHECK_INT(u.dl, OM_DL_NONE);
    u.sc = OM_SC_CHANGE_GAME;
    om_onui_remove_q(&u, lacker(0), g.nid[0]);
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);     /* Remove */
    frames(1);
    CHECK_INT(s_dos, n0 + 3);                                      /* the game first: the helper judges on the room as it
                                                                    * is now. Refused with 23, BEN still the only other:
                                                                    * BEN out, the game again */
    CHECK_INT(s_do[n0][0], SB_RO_GAME); CHECK_INT(s_do[n0][5], 0x02);
    CHECK_INT(s_do[n0 + 1][0], SB_RO_KICK); CHECK_INT(s_do[n0 + 1][1], 7);
    CHECK_INT(s_do[n0 + 2][0], SB_RO_GAME);
    CHECK_INT(s_do[n0 + 2][2], 0xAA); CHECK_INT(s_do[n0 + 2][3], 0xAA); CHECK_INT(s_do[n0 + 2][5], 0x02);
    CHECK_INT(u.dl, OM_DL_NONE);                                   /* taken: nothing to say */
    frames(120);
    CHECK_INT(g.rgame, 0xAAAA0002u); CHECK_INT(u.room.n, 1); CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sess.in_room, 1);
    s_in_room = 0; s_room_gen++;
    frames(60);
}
static void remove_gone_already(void)
{   /* BEN left by himself while the host read the question: the game alone, taken */
    int n0;
    two_room();
    om_onui_remove_q(&u, lacker(0), g.nid[0]);
    s_ben = 0; s_room_gen++;
    frames(120);
    CHECK_INT(u.room.n, 1); CHECK_INT(u.dl, OM_DL_REMOVE);
    n0 = s_dos;
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(s_dos, n0 + 1); CHECK_INT(s_do[n0][0], SB_RO_GAME); CHECK_INT(s_do[n0][5], 0x02);
    frames(120);
    CHECK_INT(g.rgame, 0xAAAA0002u);
    s_in_room = 0; s_room_gen++;
    frames(60);
}
static void remove_replaced(void)
{   /* review D1 (2026-12-24): who has what is read once, when Change game opens, and the room moves on under the
     * list. BEN (lacks Winter Heat) leaves, CAL (has it) comes in: CAL is never asked about, and never removed --
     * not even by a question already on the screen */
    int n0;
    two_room();                                                    /* the helper's flags, read with BEN in the room */
    s_other = "CAL"; s_other_idx = 9; s_lack_game = 0; s_room_gen++;
    frames(120);
    CHECK_INT(u.room.n, 2); CHECK(om_room_find(&u.room, "CAL") >= 0); CHECK(om_room_find(&u.room, "BEN") < 0);
    CHECK_STR(lacker(0), "(none)");                                /* RED before: "CAL" */
    u.sc = OM_SC_CHANGE_GAME;
    om_onui_remove_q(&u, "CAL", g.nid[0]);                         /* the question as the stale flags made it */
    CHECK_INT(u.dl, OM_DL_REMOVE);
    n0 = s_dos;
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);     /* Remove */
    frames(1);
    CHECK_INT(s_dos, n0 + 1);                                      /* RED before: KICK 9, then GAME */
    CHECK_INT(s_do[n0][0], SB_RO_GAME); CHECK_INT(s_do[n0][5], 0x02);
    CHECK_INT(u.dl, OM_DL_NONE);
    frames(120);
    CHECK_INT(g.rgame, 0xAAAA0002u); CHECK_INT(u.room.n, 2); CHECK(om_room_find(&u.room, "CAL") >= 0);
    /* the question names BEN, CAL took his place and lacks the game too: the helper refuses, and nobody is removed
     * (the name asked about is not in the room) */
    s_lack_game = 0xAAAA0004u;
    u.sc = OM_SC_CHANGE_GAME;
    om_onui_remove_q(&u, "BEN", g.nid[1]);
    n0 = s_dos;
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(s_dos, n0 + 1); CHECK_INT(s_do[n0][0], SB_RO_GAME); CHECK_INT(s_do[n0][5], 0x04);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Not everyone here has the game");
    CHECK_INT(s_ben, 1);
    om_onui_press(&u, OM_PK_A);
    s_in_room = 0; s_room_gen++;
    frames(60);
}
static void remove_refused(void)
{   /* the helper does not take BEN out (a game began): said, and the game is not asked for again. The game refused
     * for another reason than who has it: nobody removed. A third member in the room by now: nobody removed. BEN
     * out, and the game refused all the same: the helper's own refusal */
    int n0;
    two_room();
    om_onui_remove_q(&u, lacker(0), g.nid[0]);
    s_refuse = SB_E_PLAYING; s_refuse_op = SB_RO_KICK;
    n0 = s_dos;
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(s_dos, n0 + 2); CHECK_INT(s_do[n0][0], SB_RO_GAME); CHECK_INT(s_do[n0 + 1][0], SB_RO_KICK);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "That room is playing a game");
    CHECK_INT(s_ben, 1); CHECK_INT(g.rgame, 0x12345678u);
    om_onui_press(&u, OM_PK_A);
    s_refuse = 0; s_refuse_op = 0;
    frames(120);
    u.sc = OM_SC_CHANGE_GAME;
    om_onui_remove_q(&u, lacker(0), g.nid[0]);
    s_refuse = SB_E_NOT_HOST; s_refuse_op = SB_RO_GAME;            /* not 23: no reason to remove anyone */
    n0 = s_dos;
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(s_dos, n0 + 1); CHECK_INT(s_do[n0][0], SB_RO_GAME);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Only the host can do that"); CHECK_INT(s_ben, 1);
    om_onui_press(&u, OM_PK_A);
    s_refuse = 0; s_refuse_op = 0;
    frames(120);
    u.sc = OM_SC_CHANGE_GAME;
    om_onui_remove_q(&u, lacker(0), g.nid[0]);
    strcpy(u.room.m[2].name, "KAZ"); u.room.m[2].role = OM_RM_WATCHER; u.room.n = 3;   /* KAZ came in under the question */
    n0 = s_dos;
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(s_dos, n0 + 1); CHECK_INT(s_do[n0][0], SB_RO_GAME);  /* refused (BEN lacks it): which of the two? nobody */
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Not everyone here has the game"); CHECK_INT(s_ben, 1);
    om_onui_press(&u, OM_PK_A);
    frames(120);
    CHECK_INT(u.room.n, 2);
    u.sc = OM_SC_CHANGE_GAME;
    om_onui_remove_q(&u, lacker(0), g.nid[0]);
    s_refuse = SB_E_NOT_IN_GAME; s_refuse_op = SB_RO_GAME;
    n0 = s_dos;
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(s_dos, n0 + 3);
    CHECK_INT(s_do[n0][0], SB_RO_GAME); CHECK_INT(s_do[n0 + 1][0], SB_RO_KICK); CHECK_INT(s_do[n0 + 2][0], SB_RO_GAME);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Not everyone here has the game");
    om_onui_press(&u, OM_PK_A);
    s_refuse = 0; s_refuse_op = 0;
    n0 = s_dos;                                                    /* a request with no game: nothing sent */
    u.act.kind = OM_LA_SETGAME; u.act.a = 1; u.act.b = 0;
    frames(1);
    CHECK_INT(s_dos, n0);
    s_in_room = 0; s_room_gen++;
    frames(60);
}

/* invites said, and the player card's rows doing what they say (audit B6; live test 2026-12-03: an invite from the
 * room "did nothing" -- the helper turns an invite to a player whose menu shows no rooms into a 1:1 ask, arg 1, and
 * lists no invite) */
static void invites_said(void)
{
    reset("WARY");
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    u.sc = OM_SC_PLAYERS; u.is_host = 1;
    u.hl.kind = OM_HL_PEER; u.hl.id = 9; strcpy(u.hl.name, "R11-EMU");
    om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_INVITE); CHECK_INT(s_do[s_dos - 1][1], 9);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Invited R11-EMU");
    om_onui_press(&u, OM_PK_A);
    s_ok_arg = 1; u.sc = OM_SC_PLAYERS;                            /* their menu has no rooms: an ask */
    om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_STR(u.dl_title, "Asked R11-EMU to play: no rooms on their menu");
    om_onui_press(&u, OM_PK_A);
    s_ok_arg = 0; s_refuse = SB_E_NO_PEER; u.sc = OM_SC_PLAYERS;
    om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_STR(u.dl_title, "That player isn't linked");
    om_onui_press(&u, OM_PK_A);
    s_refuse = 0;
    s_in_room = 0; s_room_gen++;
    frames(60);
    om_onui_press(&u, OM_PK_A);
    /* Ask to join (B6): their room by its host, joined */
    u.dl = OM_DL_NONE;
    u.card.kind = OM_HL_PEER; u.card.id = 3; strcpy(u.card.name, "RUDGER"); u.card.flags = OM_HLP_ROOM;
    u.sc = OM_SC_PLAYER; u.sel = 0; u.back = OM_SC_LOBBY; u.sess.in_room = 0;
    s_rooms_gen++; frames(60);
    s_invited = 1; s_rooms_gen++; frames(60);                      /* the fake's ROOMS: RUDGER's room, handle 5 */
    u.dl = OM_DL_NONE; u.sc = OM_SC_PLAYER; u.sel = 0;            /* (its invite announced: set aside) */
    om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_JOIN); CHECK_INT(s_do[s_dos - 1][1], 5);
    CHECK_INT(u.sc, OM_SC_ROOM);
    s_invited = 0;
}

/* hardware 2026-12-03 (two hangs on 6c83f56, the music streaming while a reply was due): no SD command -- the music's
 * refill (audio.c om_audio_hold) or art's (om_art_hold) -- while a helper reply is due; when the helper answers, the
 * hold goes. sbc's waits call tick_quiet, which reads no card (onnet.c) */
static void sd_hold(void)
{
    int k, held = 0;
    reset("WARY");
    go_online();
    frames(60);
    CHECK_INT(om_glue_sd_hold(&g), 0);                             /* quiet between POLLs: the music may read */
    s_silent = 1;                                                  /* a POLL goes unanswered: due from that frame */
    for (k = 0; k < 120 && !g.due; k++) frames(1);
    CHECK_INT(g.due, 1);
    CHECK_INT(om_glue_sd_hold(&g), 1);                             /* RED before: no hold, the music read the card */
    for (k = 0; k < 30 && g.due; k++) held += om_glue_sd_hold(&g), frames(1);
    s_silent = 0;
    for (k = 0; k < 120 && g.due; k++) frames(1);
    CHECK_INT(g.due, 0);
    CHECK_INT(om_glue_sd_hold(&g), 0);                             /* answered: the music refills again */
    CHECK(held > 0);
    om_glue_init(&g);
    CHECK_INT(om_glue_sd_hold(&g), 0);                             /* offline: never held */
}

/* Host online (Launch Options' Aether Online): offline it dials with no "Go online?", then CREATE and GAME; the call's
 * first ROOM read is the new room, never a "Rejoin"; in a room, "Leave your room?" then CREATE (the helper leaves) */
static void host_online(void)
{
    static const om_ongame card[] = { { "Sega Rally Plus", 1, { 2, 2, 1 }, { 0 } } };
    static const uint32_t ids[] = { 0x12345678u };
    int n0, k;
    reset("WARY");
    om_onui_set_card(card, 1);
    om_glue_set_games(&g, ids, 1);
    n0 = s_dos;
    om_onui_host(&u, 0);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_CONNECT); CHECK_INT(u.sess.st, OM_SS_CONNECTING);
    for (k = 0; k < 200 && s_dos < n0 + 2; k++) frames(1);         /* after the call's first room read: none held */
    s_in_room = 1; s_room_gen++;                                   /* the helper has us in the room once it exists */
    frames(20);
    CHECK_INT(s_dos, n0 + 2);
    CHECK_INT(s_do[n0][0], SB_RO_CREATE); CHECK_INT(s_do[n0][1], 0);
    CHECK_INT(s_do[n0 + 1][0], SB_RO_GAME); CHECK_INT(s_do[n0 + 1][2], 0x12); CHECK_INT(s_do[n0 + 1][5], 0x78);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.nogame, 0);
    CHECK_INT(u.dl, OM_DL_NONE);                                   /* RED before: "Rejoin WARY's room?" */
    n0 = s_dos;
    u.sc = OM_SC_LIBRARY;                                          /* back in the library, still in the room */
    om_onui_host(&u, 0);
    CHECK_INT(u.dl, OM_DL_HOST_LEAVE); CHECK_STR(u.dl_title, "Leave your room?");
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);     /* Leave */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.is_host, 1);          /* (the fake's next ROOM says RUDGER hosts) */
    frames(1);
    CHECK_INT(s_dos, n0 + 2);                                      /* no LEAVE: CREATE leaves the old room */
    CHECK_INT(s_do[n0][0], SB_RO_CREATE); CHECK_INT(s_do[n0 + 1][0], SB_RO_GAME);
    s_in_room = 0; s_room_gen++;
    frames(60);
}

/* likeagfeld's #10 review: Host online pressed while reconnecting was kept, and the next "Leave the room?" A (the
 * room's B, a guest's B in a count, Rejoin's Leave it) opened a room instead of leaving. Now the reconnect's first
 * room read decides it: held in a room, "Rejoin?" (Rejoin drops it); in none, the room at once */
static void host_reconnect(void)
{
    static const om_ongame card[] = { { "Sega Rally Plus", 1, { 2, 2, 1 }, { 0 } } };
    static const uint32_t ids[] = { 0x12345678u };
    int n0, k;
    reset("WARY");
    om_onui_set_card(card, 1);
    om_glue_set_games(&g, ids, 1);
    go_online();
    s_in_room = 1; s_room_gen++;                                   /* in RUDGER's room */
    frames(120);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.is_host, 0);
    s_silent = 1;
    for (k = 0; k < 2000 && u.sess.st != OM_SS_RECONNECTING; k++) frames(1);
    CHECK_INT(u.sess.st, OM_SS_RECONNECTING);
    n0 = s_dos;
    u.sc = OM_SC_LIBRARY;
    om_onui_host(&u, 0);                                           /* Launch Options' Aether Online, reconnecting */
    CHECK_INT(u.act.kind, OM_LA_NONE); CHECK_INT(u.dl, OM_DL_NONE);
    s_silent = 0;
    frames(120);
    CHECK_INT(u.sess.st, OM_SS_ONLINE); CHECK_INT(u.dl, OM_DL_REJOIN); CHECK_INT(s_dos, n0);
    om_onui_press(&u, OM_PK_A);                                    /* Rejoin: the press is dropped */
    CHECK_INT(u.host, 0); CHECK_INT(u.sc, OM_SC_ROOM);
    om_onui_press(&u, OM_PK_B); CHECK_INT(u.dl, OM_DL_LEAVE_ROOM);  /* the room's B: Leave */
    om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);
    frames(1);
    CHECK_INT(s_dos, n0 + 1); CHECK_INT(s_do[n0][0], SB_RO_LEAVE);    /* RED before: CREATE, no LEAVE */
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sess.in_room, 0);
    s_in_room = 0; s_room_gen++;
    frames(120);
    s_silent = 1;                                                  /* in no room: carried out once back */
    for (k = 0; k < 2000 && u.sess.st != OM_SS_RECONNECTING; k++) frames(1);
    n0 = s_dos;
    om_onui_host(&u, 0);
    s_silent = 0;
    frames(120);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_ROOM);
    CHECK_INT(s_dos, n0 + 2); CHECK_INT(s_do[n0][0], SB_RO_CREATE); CHECK_INT(s_do[n0 + 1][0], SB_RO_GAME);
    s_in_room = 0; s_room_gen++;
    frames(60);
}

/* likeagfeld's #10 review (their user): a New room pressed before the call's first room read left a room the helper
 * still held silently; it now waits for that read, and "Rejoin?" comes first */
static void new_room_rejoin(void)
{
    int n0, k;
    reset("WARY");
    s_in_room = 1; s_room_gen++;                                   /* the helper still holds us in RUDGER's room */
    n0 = s_dos;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    for (k = 0; k < 40 && u.sc != OM_SC_LOBBY; k++) frames(1);
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sync, 1); CHECK_INT(g.first, 1);   /* the lobby, the read not in yet */
    u.hl.kind = OM_HL_CREATE;
    om_onui_press(&u, OM_PK_A);                                    /* New room at once */
    frames(120);
    CHECK_INT(u.dl, OM_DL_REJOIN); CHECK_INT(s_dos, n0);            /* RED before: CREATE, no "Rejoin?" */
    om_onui_press(&u, OM_PK_RIGHT); om_onui_press(&u, OM_PK_A);     /* Leave it: our new room */
    frames(1);
    CHECK_INT(s_dos, n0 + 1); CHECK_INT(s_do[n0][0], SB_RO_CREATE);
    CHECK_INT(u.sc, OM_SC_ROOM);
    s_in_room = 0; s_room_gen++;
    frames(60);
}

/* a modem slow to answer AT (just hung up or powered): the connect waits on the dial step, then dials once */
static void at_waits(void)
{
    int k;
    reset("WARY");
    s_at_wait = 40;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    for (k = 0; k < 30; k++) frames(1);
    CHECK_INT(g.st, OM_GS_DIAL); CHECK_INT(s_dials, 0); CHECK_INT(u.sess.st, OM_SS_CONNECTING);
    frames(40);
    CHECK_INT(s_dials, 1); CHECK_INT(g.st, OM_GS_ONLINE); CHECK_INT(u.sess.st, OM_SS_ONLINE);
}

/* a switchboard disc launched from the library while online (ONLINE.IDX knows its id): no "Disconnect to play this?",
 * LOADING with its id and the call left up for the helper's --keep-line; a classic disc (no id) still asks */
static void library_launch(void)
{
    uint32_t game = 0;
    reset("WARY");
    go_online();
    CHECK_INT(om_glue_launch_kind(&g, OM_LK_NORMAL, 0), OM_LK_NORMAL);   /* classic: the question */
    CHECK_INT(om_onui_launch(&u, OM_LK_NORMAL), 0); CHECK_INT(u.dl, OM_DL_DISCONNECT_TO_PLAY);
    u.dl = OM_DL_NONE;
    CHECK_INT(om_glue_launch_kind(&g, OM_LK_NORMAL, 0xCAFEF00Du), OM_LK_ROOM);
    CHECK_INT(om_onui_launch(&u, OM_LK_ROOM), 1); CHECK_INT(u.dl, OM_DL_NONE);
    CHECK_INT(om_glue_prelaunch(&g, &game), 1);
    CHECK_INT(game, 0xCAFEF00Du); CHECK_INT(loading_game(), 0xCAFEF00Du); CHECK_INT(s_loading[4], 0);
    CHECK_INT(s_loadings_at_handover, 1); CHECK_INT(s_hangups, 0); CHECK_INT(s_byes, 0);
    reset("WARY");                                                 /* offline: nothing to keep */
    CHECK_INT(om_glue_launch_kind(&g, OM_LK_NORMAL, 0xCAFEF00Du), OM_LK_NORMAL);
    CHECK_INT(g.load.game, 0);
}

static void in_rudgers_room(void);
static void press_leave(void);
/* the same while the helper has us in a room (joined on its web page: the menu's own screens leave it first): off to
 * another game is out of the room, told before LOADING; the room's own game keeps the seat */
static void library_launch_in_a_room(void)
{
    static const struct { uint32_t id; int leaves; } k[] = { { 0xCAFEF00Du, 1 }, { 0xAABBCCDDu, 0 }, { 0, 0 } };
    unsigned i;
    for (i = 0; i < sizeof k / sizeof k[0]; i++) {
        int n;
        reset("WARY");
        go_online();
        s_in_room = 1; s_room_gen++;
        frames(120);
        CHECK_INT(g.rhandle, 5);
        g.rgame = 0xAABBCCDDu;
        n = s_dos;
        CHECK_INT(om_glue_launch_kind(&g, OM_LK_NORMAL, k[i].id), k[i].id ? OM_LK_ROOM : OM_LK_NORMAL);
        CHECK_INT(s_dos - n, k[i].leaves);                         /* a classic disc asks first: its Disconnect leaves */
        if (k[i].leaves) CHECK_INT(s_do[n][0], SB_RO_LEAVE);
        CHECK_INT(s_loadings, 0);
    }
    reset("WARY");                                                 /* the room's start: the helper's LOAD, no leave */
    go_online();
    s_in_room = 1; s_room_gen++;
    s_load = 1;
    frames(120);
    CHECK_INT(om_glue_launch_kind(&g, OM_LK_ROOM, 0xCAFEF00Du), OM_LK_ROOM);
    CHECK_INT(s_dos, 0);
    /* a Leave that got no answer holds no room, and the helper still has us in it: the launch sends the LEAVE too
     * (any game, the left room's own as well). RED before: none for the room's own -- listed in it while playing alone */
    for (i = 0; i < 2; i++) {
        in_rudgers_room();
        g.rgame = 0xAABBCCDDu;
        s_drop_do = 3;
        press_leave();
        CHECK_INT(s_dos, 0); CHECK_INT(s_in_room, 1);
        CHECK_INT(om_glue_launch_kind(&g, OM_LK_NORMAL, k[i].id), OM_LK_ROOM);
        CHECK_INT(s_dos, 1); CHECK_INT(s_do[0][0], SB_RO_LEAVE); CHECK_INT(s_in_room, 0);   /* RED (the second): 0, 1 */
    }
    in_rudgers_room();                                             /* answered: none at the launch */
    press_leave();
    CHECK_INT(s_dos, 1);
    CHECK_INT(om_glue_launch_kind(&g, OM_LK_NORMAL, 0xCAFEF00Du), OM_LK_ROOM);
    CHECK_INT(s_dos, 1);
}

/* the menu's way out while online: a helper with CAP_KEEP_LINE gets BYE 2, no ATH0, the call left up; the next boot
 * finds it (DCD) and re-attaches with no dial. An older helper: nothing sent, as before */
static void keep_on_exit(void)
{
    reset("WARY");
    s_caps |= SB_CAP_KEEP_LINE;
    go_online();
    CHECK_INT(om_glue_exit(&g), 1);
    CHECK_INT(s_byes, 1); CHECK_INT(s_bye_reason, SB_BYE_KEEP); CHECK_INT(s_hangups, 0); CHECK_INT(s_handovers, 1);
    CHECK_INT(g.st, OM_GS_OFF);
    CHECK_INT(om_glue_exit(&g), 0); CHECK_INT(s_byes, 1);          /* once */
    s_held = 1;                                                    /* the next boot: ONLINE.INI ret=1, DCD up */
    s_hello_any = s_a5 = 0;
    om_glue_init(&g);
    om_onui_init(&u, "WARY");
    om_glue_back(&g, &u, g_frames);
    go_online();
    frames((int)(g_fps * OM_GLUE_BACK_HOLD_S) + 120);
    CHECK_INT(g.st, OM_GS_ONLINE); CHECK_INT(s_dials, 1); CHECK_INT(s_hangups, 0);   /* the one dial is the first boot's */
    CHECK(s_a5 >= 8);
    reset("WARY");
    go_online();
    CHECK_INT(om_glue_exit(&g), 0);
    CHECK_INT(s_byes, 0); CHECK_INT(s_handovers, 0); CHECK_INT(g.st, OM_GS_ONLINE);
}

/* the helper's LOAD outside a room: ours (why 1, `sbhelper.py ctl load`) is taken with no count; a room's (why 2,
 * resent until the helper has our LEAVE) is not */
static void pick_lobby_outside_room(void)
{   /* PR #14 review: the helper's own LOAD of SB_PICK_LOBBY (its lobby disc) outside a room is never ours to mount:
     * no load kept, nothing launched; our own pick of a game right after is taken as before */
    reset("WARY");
    go_online();
    s_load = 1; s_load_why = OM_GLUE_LOAD_OWN; s_load_game = SB_PICK_LOBBY;
    frames(120);
    CHECK_INT(g.load.game, 0); CHECK_INT(g.load_out, 0); CHECK_INT(u.sess.in_room, 0);
    s_load = 1; s_load_game = 0x12345678u;
    frames(120);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(g.load_out, 1);
}

static void load_outside_room(void)
{
    uint32_t game = 0;
    reset("WARY");
    go_online();
    s_load = 1; s_load_why = 2;
    frames(120);
    CHECK_INT(g.load.game, 0); CHECK_INT(g.load_out, 0);
    s_load = 1; s_load_why = 1;
    frames(120);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(g.load_out, 1); CHECK_INT(u.count, 0); CHECK_INT(g.cd, 0);
    CHECK_INT(u.sess.in_room, 0);
    CHECK_INT(om_glue_prelaunch(&g, &game), 1);
    CHECK_INT(game, 0x12345678u); CHECK_INT(loading_game(), 0x12345678u); CHECK_INT(s_hangups, 0);
    CHECK_INT(g.load_out, 0);
    /* just out of a room: even an unasked why-1 LOAD is the left room's for OM_GLUE_LEFT_S, then ours again */
    reset("WARY");
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 1);
    u.act.kind = OM_LA_LEAVE;
    s_in_room = 0; s_room_gen++;
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_LEAVE);
    s_load = 1; s_load_why = 1;
    frames(120);
    CHECK_INT(g.load.game, 0); CHECK_INT(u.sess.in_room, 0);
    frames((int)(g_fps * OM_GLUE_LEFT_S));
    s_load = 1;
    frames(120);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(g.load_out, 1);
    /* removed from the room by the helper (no LEAVE of ours): the same */
    reset("WARY");
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    s_in_room = 0; s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 0);
    s_load = 1; s_load_why = 1;
    frames(120);
    CHECK_INT(g.load.game, 0);
}

/* a menu just booted, dialling back in while its room's game loads (Saturn Bomberman, 2026-12-18; the link test,
 * 2026-12-10). A helper that answers every POLL with LOAD never let it read its room, so it never loaded: the menu now
 * reads ROOM for that LOAD itself. One that answers the call's first POLL with STATE has it read at once, also when
 * the ROOM answer is lost */
static void redial_while_the_room_loads(void)
{
    int lost;
    reset("WARY");
    s_in_room = 1; s_room_gen++; s_phase = SB_PH_LOADING; s_ready_tail = 1; s_ms = 0;
    s_load = s_load_sticky = 1; s_load_why = 2;
    go_online();
    frames(3600);
    CHECK_INT(s_room_qs, 1); CHECK_INT(u.sess.in_room, 1); CHECK_INT(g.load.game, 0x12345678u);   /* (before the menu
                                                                    * read ROOM for such a LOAD itself: 0, 0, 0 --
                                                                    * load_without_room) */
    for (lost = 0; lost < 3; lost++) {
        reset("WARY");
        s_in_room = 1; s_room_gen++; s_phase = SB_PH_LOADING; s_ms = 0;   /* (reset() clears these and the sticky LOAD) */
        s_load = s_load_sticky = 1; s_load_why = 2;
        s_state_first = 1; s_room_lost = lost;
        go_online();
        frames(120 + 600 * lost);
        CHECK_INT(u.sess.in_room, 1); CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(g.load_out, 0);
        CHECK_INT(u.count, 0);                                     /* onnet.c's load_check launches it now */
    }
    s_load = s_load_sticky = 0; s_phase = SB_PH_IDLE; s_ready_tail = 0; s_ms = -1;
}

/* DEBUG.INI: HELLO says SB_CAP_DEBUG, a failed step is dialled again forever, and the helper's PAD is held for its
 * fields in SGL's bit order. Without it: caps 0x208435F, and the first failure ends the connect */
static void debug_mode(void)
{
    int k;
    reset("WARY");
    g.debug = 1;
    s_call = 0;                                                    /* the call fails, again and again */
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);
    for (k = 0; k < 600; k++) frames(1);
    CHECK(s_dials > OM_RECONNECT_TRIES); CHECK_INT(u.sess.st, OM_SS_CONNECTING);
    s_call = 1;
    frames(60);
    CHECK_INT(g.st, OM_GS_ONLINE); CHECK_INT(u.sess.st, OM_SS_ONLINE);
    CHECK_INT(s_hello[1] << 24 | s_hello[2] << 16 | s_hello[3] << 8 | s_hello[4], OM_GLUE_CAPS | SB_CAP_DEBUG | SB_CAP_UNATTENDED);
    CHECK_INT(SB_CAP_UNATTENDED, 0x00040000);                      /* the helper's CAP_UNATTENDED: never idled out (R11 #20 item 20) */
    s_pad[0] = 1; s_pad[1] = 0x00; s_pad[2] = 0x0C; s_pad[3] = 10;   /* A+START for 10 fields */
    s_pad_due = 1;                                                 /* a helper without CAP_DEBUG: not taken */
    frames(120);
    CHECK_INT(om_glue_pad(g_frames), 0);
    s_caps |= SB_CAP_DEBUG;
    u.act.kind = OM_LA_DISCONNECT; frames(1);
    om_onui_init(&u, "WARY");
    go_online();
    CHECK_INT(g.st, OM_GS_ONLINE);
    s_pad[0] = 2; s_pad_due = 1;
    for (k = 0; k < 120 && !om_glue_pad(g_frames); k++) frames(1);
    CHECK_INT(om_glue_pad(g_frames), 0x0400 | 0x0800);             /* PER_DGT_TA | PER_DGT_ST */
    frames(5);
    CHECK_INT(om_glue_pad(g_frames), 0x0C00);
    frames(6);
    CHECK_INT(om_glue_pad(g_frames), 0);                           /* its 10 fields are over */
    s_pad[0] = 3; s_pad[1] = 0x88; s_pad[2] = 0x81; s_pad[3] = 20; s_pad_due = 1;   /* R L RIGHT B */
    for (k = 0; k < 120 && !om_glue_pad(g_frames); k++) frames(1);
    CHECK_INT(om_glue_pad(g_frames), 0x0080 | 0x0008 | 0x8000 | 0x0100);   /* TR TL KR TB */
    reset("WARY");                                                 /* no DEBUG.INI */
    go_online();
    CHECK_INT(s_hello[1] << 24 | s_hello[2] << 16 | s_hello[3] << 8 | s_hello[4], OM_GLUE_CAPS);
    reset("WARY"); s_call = 0;
    go_online();
    CHECK_INT(u.sess.st, OM_SS_OFF); CHECK_INT(s_dials, 1);
}

/* #20 session blocker 4 (2026-12-10, proposed fix (a), waiting for R11): the helper restarted while we were in a room
 * (a --sync switch). The call drops (DCD), we redial (DEBUG.INI), and the new helper has no room for us. RED before:
 * the room's handle kept across the lost call made the reconnect's first ROOM read "out of the ghost room", which
 * started OM_GLUE_LEFT_S, so `sbhelper.py ctl load` (a why-1 LOAD the helper sends once) was dropped. The room is the
 * old call's: gone with it, and our own LOAD right after the reconnect is taken */
static void lost_call_in_room_then_load(void)
{
    int k;
    reset("WARY");
    g.debug = 1;
    go_online();
    s_in_room = 1; s_room_gen++;                                   /* in RUDGER's room */
    frames(120);
    CHECK_INT(u.sess.in_room, 1);
    s_dcd = 0; s_silent = 1;                                       /* the helper restarts: the call drops */
    for (k = 0; k < 600 && g.st == OM_GS_ONLINE; k++) frames(1);
    CHECK(g.st != OM_GS_ONLINE);
    s_dcd = 1; s_silent = 0;
    s_in_room = 0; s_room_gen++;                                   /* the new helper: no room */
    for (k = 0; k < 600 && g.st != OM_GS_ONLINE; k++) frames(1);
    CHECK_INT(g.st, OM_GS_ONLINE);
    frames(120);                                                   /* its first ROOM read */
    CHECK_INT(u.sess.in_room, 0);
    CHECK_INT(g.left, 0);                                          /* RED: 1 (the ghost room's leave) */
    s_load = 1; s_load_why = 1;                                    /* ctl load: sent once */
    frames(120);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(g.load_out, 1);  /* RED: 0 (dropped in the LEFT window) */
}

/* 2026-12-10 session (the user saw it again): our helper restarted between runs (a deploy), the call stayed up (DCD
 * high, the helper silent for OM_GLUE_MISSES POLLs), Aether reconnected to the new helper, and that helper had no room
 * for us (the old room went to the next member). RED before: "You're no longer in the room" over the lobby, and the
 * LEFT window dropped the next ctl load. The room went with the old call: a clean start, no dialog, the load taken */
static void helper_restart_call_kept_room_gone(void)
{
    int k;
    reset("WARY");
    g.debug = 1;
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 1);
    u.sc = OM_SC_ROOM; u.sel = 0;                                  /* on its screen */
    s_silent = 1;                                                  /* the helper restarts; the line stays up */
    for (k = 0; k < 2000 && g.st == OM_GS_ONLINE; k++) frames(1);
    CHECK(g.st != OM_GS_ONLINE);
    s_silent = 0;
    s_in_room = 0; s_room_gen++;                                   /* the new helper: our room is not ours */
    for (k = 0; k < 2000 && g.st != OM_GS_ONLINE; k++) frames(1);
    CHECK_INT(g.st, OM_GS_ONLINE);
    frames(120);
    CHECK_INT(u.sess.in_room, 0);
    CHECK(u.dl != OM_DL_CANT_JOIN);                                /* RED: "You're no longer in the room" */
    CHECK_INT(u.sc, OM_SC_LOBBY);                                  /* not left on a room screen with no room */
    CHECK_INT(g.left, 0);
    s_load = 1; s_load_why = 1;
    frames(120);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(g.load_out, 1);
}

/* the fix must not lose a room the helper still holds for us: a lost call, a redial, and the same room comes back in
 * the first ROOM read -- asked "Rejoin?" as any redial in a held room (back_to_room), never "no longer in the room" */
static void lost_call_room_held(void)
{
    int k;
    reset("WARY");
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 1);
    s_dcd = 0; s_silent = 1;
    for (k = 0; k < 600 && g.st == OM_GS_ONLINE; k++) frames(1);
    CHECK(g.st != OM_GS_ONLINE);
    s_dcd = 1; s_silent = 0;
    s_room_gen++;                                                  /* the helper held our seat: same room */
    for (k = 0; k < 2000 && g.st != OM_GS_ONLINE; k++) frames(1);
    CHECK_INT(g.st, OM_GS_ONLINE);
    frames(120);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.dl, OM_DL_REJOIN);
    om_onui_press(&u, OM_PK_A);                                    /* Rejoin */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_NONE);
}

/* --- a Leave that got no answer (#15, 2026-12-22) ------------------------------------------------------------ */
static void in_rudgers_room(void)
{
    reset("WARY");
    s_leave_real = 1;
    go_online();
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 1);
    u.sc = OM_SC_ROOM; u.sel = 0; u.dl = OM_DL_NONE;
}
static void press_leave(void)
{
    om_onui_press(&u, OM_PK_B); om_onui_press(&u, OM_PK_LEFT); om_onui_press(&u, OM_PK_A);   /* B, "Leave" */
    frames(1);
}
static int leaves(void)
{
    int i, n = 0;
    for (i = 0; i < s_dos; i++) n += s_do[i][0] == SB_RO_LEAVE;
    return n;
}

/* The player presses Leave and none of its 3 tries reaches the helper, which still has them in the room. RED before:
 * the room's next change (its gen) was read and shown as ours again, and its start loaded the player who had left;
 * no LEAVE was ever sent again, so they stayed in the room on the helper's side */
static void leave_unanswered(void)
{
    int n, p;
    in_rudgers_room();
    s_drop_do = 1000;                                              /* the line loses every ROOM_DO from here */
    press_leave();
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(s_dos, 0);
    CHECK_INT(s_drop_do, 997);                                     /* its 3 tries, no fourth in the same frame */
    CHECK(g.left != 0);
    s_room_gen++;                                                  /* someone readies: the helper's room, us in it */
    frames(100);
    CHECK(s_drop_do < 997);                                        /* sent again before the next POLL (and lost) */
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.dl, OM_DL_NONE);   /* RED: 1, shown */
    CHECK_INT(g.rhandle, 0);
    s_drop_do = 1000;                                              /* still lost; the room starts */
    s_phase = SB_PH_LOADING; s_room_gen++; s_load = s_load_sticky = 1;
    p = s_cnt[SB_T_POLL];
    frames(600);
    CHECK_INT(g.load.game, 0); CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.count, 0);   /* RED: loaded */
    CHECK_INT(u.dl, OM_DL_NONE);
    n = 1000 - s_drop_do;
    CHECK(n >= 5 && n >= s_cnt[SB_T_POLL] - p - 1 && n <= s_cnt[SB_T_POLL] - p + 1);   /* one LEAVE a POLL */
    s_drop_do = 0;                                                 /* the line carries it: out, on the helper's side */
    frames(100);
    CHECK_INT(leaves(), 1); CHECK_INT(s_in_room, 0);               /* RED: 0 sent, still in */
    s_load = s_load_sticky = 0; s_phase = SB_PH_IDLE;
    frames(1200);
    CHECK_INT(leaves(), 1);                                        /* answered: never sent again */
    CHECK_INT(g.load.game, 0); CHECK_INT(u.sess.in_room, 0);
    /* out of it: a room joined later is ours as ever, and its start loads us */
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 1);
    s_load = 1;
    frames(120);
    CHECK_INT(g.load.game, 0x12345678u);
}

/* the answer that ends it may be the helper's "no room" (it had the first LEAVE, only its OK was lost): no dialog */
static void leave_ok_lost(void)
{
    in_rudgers_room();
    s_silent = 1;                                                  /* the helper hears nothing for the 3 tries */
    press_leave();
    s_silent = 0;
    s_in_room = 0;                                                 /* (as if it had: out of the room there) */
    CHECK(g.left != 0); CHECK_INT(u.sess.in_room, 0);
    frames(200);
    CHECK_INT(leaves(), 1);                                        /* asked once more: NO_ROOM, and that is all */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_LOBBY);
    frames(600);
    CHECK_INT(leaves(), 1);
}

/* the Leave unanswered, then the call itself is given up and dialled again: the helper held the room and its game is
 * loading. Never "Rejoin?", never loaded; the LEAVE goes out on the new call */
static void leave_unanswered_then_redial(void)
{
    int k;
    in_rudgers_room();
    s_silent = 1;
    press_leave();
    CHECK_INT(u.sess.in_room, 0);
    for (k = 0; k < 2000 && g.st == OM_GS_ONLINE; k++) frames(1);   /* the helper stays silent, the line up: the POLLs'
                                                                   * misses still end the call (the LEAVE's tries never
                                                                   * restart a POLL's) */
    CHECK(g.st != OM_GS_ONLINE);
    s_silent = 0;
    s_drop_do = 2;                                                 /* the new call loses it twice more */
    s_phase = SB_PH_LOADING; s_room_gen++;
    for (k = 0; k < 2000 && g.st != OM_GS_ONLINE; k++) frames(1);
    CHECK_INT(g.st, OM_GS_ONLINE);
    frames(30);                                                    /* the call's first POLL and ROOM: we are in it there */
    CHECK_INT(u.sess.in_room, 0); CHECK(u.dl != OM_DL_REJOIN);     /* RED: in the room again */
    s_load = s_load_sticky = 1;                                    /* then its LOAD, on every POLL */
    frames(120);
    CHECK_INT(u.sess.in_room, 0); CHECK(u.dl != OM_DL_REJOIN); CHECK_INT(g.load.game, 0);   /* RED: loaded */
    frames(300);
    CHECK_INT(s_in_room, 0); CHECK_INT(leaves(), 1);               /* RED: still in, none sent */
    CHECK_INT(u.sess.in_room, 0); CHECK(u.dl != OM_DL_REJOIN); CHECK_INT(g.load.game, 0);
    s_load = s_load_sticky = 0; s_phase = SB_PH_IDLE;
}

/* a new room asked for while the LEAVE is still unanswered: the LEAVE goes first, then the room is ours as ever */
static void leave_unanswered_then_join(void)
{
    in_rudgers_room();
    s_drop_do = 3;
    press_leave();
    CHECK_INT(s_dos, 0);
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.sess.in_room = 1;      /* onui's join: in at once */
    frames(1);
    CHECK_INT(s_dos, 2); CHECK_INT(s_do[0][0], SB_RO_LEAVE); CHECK_INT(s_do[1][0], SB_RO_JOIN);
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(g.rhandle, 5); CHECK_INT(leaves(), 1);
    s_load = 1;
    frames(120);
    CHECK_INT(g.load.game, 0x12345678u);
}

/* --- a new room asked for while the Leave is still unanswered, and that lost too (Rudger, #15 2026-12-22) ------- */
static void press_join(uint8_t handle, const char *host)
{
    u.sel = 1; u.hl.kind = OM_HL_ROOM; u.hl.id = handle; u.hl.flags = 0; strcpy(u.hl.name, host); u.sc = OM_SC_LOBBY;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);        /* the room in the list, then Play */
    frames(1);
}
/* the helper's side of a room that is starting: its LOAD on every POLL for as long as it has us in the room */
static void run_room(int n, int starting)
{
    while (n-- > 0) {
        s_load = s_load_sticky = (uint8_t)(starting && s_in_room);
        frames(1);
    }
    s_load = s_load_sticky = 0;
}
/* Leave: no answer. Then another room is asked for: the LEAVE that goes first is lost, and so is the JOIN. The helper
 * still has the player in the old room. redial 0: the line then carries again; 1: the call is given up and dialled
 * again. starting: the old room's game starts. RED before (all four): the old room counted as ours again -- shown
 * (line back), asked "Rejoin?" (redial, idle), loaded (starting; after the redial with no question) -- and on a line
 * that came back no LEAVE was ever sent */
static void left_then_lost_join(int redial, int starting)
{
    int k;
    in_rudgers_room();
    if (redial) s_silent = 1;
    else s_drop_do = 9;                                            /* Leave's 3 tries, the LEAVE before the JOIN's, the JOIN's */
    press_leave();
    CHECK_INT(u.sess.in_room, 0);
    press_join(6, "MAYU");
    /* the screen after the JOIN nobody answered: not the room onui showed at once -- the lobby, and said */
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);    /* RED: 1, OM_SC_ROOM (MAYU's room, not joined) */
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Not possible right now");
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_NONE);
    if (redial) {
        for (k = 0; k < 2000 && g.st == OM_GS_ONLINE; k++) frames(1);
        CHECK(g.st != OM_GS_ONLINE);
        s_silent = 0;
    }
    if (starting) s_phase = SB_PH_LOADING;
    s_room_gen++;                                                  /* (idle: someone readies) */
    for (k = 0; k < 2000 && g.st != OM_GS_ONLINE; k++) frames(1);
    CHECK_INT(g.st, OM_GS_ONLINE);
    run_room(600, starting);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.dl, OM_DL_NONE);   /* RED: shown / asked */
    CHECK_INT(g.load.game, 0); CHECK_INT(u.count, 0);              /* RED (starting): loaded */
    CHECK_INT(g.rhandle, 0);
    CHECK_INT(leaves(), 1); CHECK_INT(s_in_room, 0);               /* RED (line back): none sent, still in it there */
    s_phase = SB_PH_IDLE;
    frames(1200);
    CHECK_INT(leaves(), 1); CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.dl, OM_DL_NONE);
}
static void left_then_lost_join_rows(void)
{
    left_then_lost_join(0, 0);
    left_then_lost_join(0, 1);
    left_then_lost_join(1, 0);
    left_then_lost_join(1, 1);
}

/* ... the same with a New room (CREATE) for the JOIN, and the old room starting */
static void left_then_lost_create(void)
{
    in_rudgers_room();
    s_drop_do = 9;
    press_leave();
    u.hl.kind = OM_HL_CREATE; u.sel = 0; u.sc = OM_SC_LOBBY;
    om_onui_press(&u, OM_PK_A);                                    /* New room */
    frames(1);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.is_host, 0);   /* RED: our "room", hosted */
    CHECK_STR(u.dl_title, "Not possible right now");
    om_onui_press(&u, OM_PK_A);
    s_phase = SB_PH_LOADING; s_room_gen++;
    run_room(600, 1);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(g.load.game, 0); CHECK_INT(leaves(), 1); CHECK_INT(s_in_room, 0);
    s_phase = SB_PH_IDLE;
}

/* the JOIN is answered, the LEAVE before it is not. Refused: the helper still has the player in the old room, so the
 * LEAVE stays owed and the old room is still not ours. Taken: the helper left the old room for it (sbhelper.py
 * join(): its own leave()), so the room it now has us in is ours and no LEAVE follows */
static void left_then_join_answered(void)
{
    in_rudgers_room();
    s_drop_do = 1000; s_drop_op = SB_RO_LEAVE;                     /* every LEAVE lost, the rest carried */
    s_refuse = SB_E_PRIVATE; s_refuse_op = SB_RO_JOIN;
    press_leave();
    press_join(6, "MAYU");
    CHECK_INT(s_dos, 1); CHECK_INT(s_do[0][0], SB_RO_JOIN);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);    /* RED: 1, the room screen */
    CHECK_STR(u.dl_title, "That room is by invite only");
    om_onui_press(&u, OM_PK_A);
    s_phase = SB_PH_LOADING; s_room_gen++;
    run_room(600, 1);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(g.load.game, 0); CHECK_INT(u.dl, OM_DL_NONE);   /* RED: the old room, loaded */
    CHECK_INT(leaves(), 0); CHECK_INT(s_in_room, 1);
    s_drop_do = 0;
    run_room(100, 1);
    CHECK_INT(leaves(), 1); CHECK_INT(s_in_room, 0);               /* RED: never sent */
    s_phase = SB_PH_IDLE;
    /* taken */
    in_rudgers_room();
    s_drop_do = 1000; s_drop_op = SB_RO_LEAVE;
    press_leave();
    press_join(6, "MAYU");
    CHECK_INT(s_dos, 1); CHECK_INT(s_do[0][0], SB_RO_JOIN);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_NONE);
    s_drop_do = 0;
    s_room_gen++;                                                  /* MAYU's room, us in it */
    frames(600);
    CHECK_INT(leaves(), 0);                                        /* no LEAVE after it: it would take us out of MAYU's */
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(g.rhandle, 5);
    s_load = 1;
    frames(120);
    CHECK_INT(g.load.game, 0x12345678u);
}

/* a JOIN from the lobby (no Leave before it) that gets no answer, or is refused at once: onui showed the room at once
 * and nothing took it back. RED before: the room screen of a room the player is not in, for good. One ROOM read tells
 * what the helper made of it: nothing (out), or taken with only its answers lost (the room, as the helper has it) */
static void join_unanswered(void)
{
    int q;
    reset("WARY");
    go_online();
    frames(120);
    q = s_cnt[SB_T_ROOM_Q];
    s_drop_do = 3;
    press_join(5, "RUDGER");
    CHECK_INT(s_dos, 0); CHECK_INT(s_drop_do, 0);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);    /* RED: 1, OM_SC_ROOM */
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Not possible right now");
    frames(300);
    CHECK_INT(s_cnt[SB_T_ROOM_Q] - q, 1); CHECK_INT(u.sess.in_room, 0); CHECK_INT(s_dos, 0);
    om_onui_press(&u, OM_PK_A);
    reset("WARY");                                                 /* refused at once: that room is gone */
    go_online();
    frames(120);
    s_refuse = SB_E_NO_ROOM;
    press_join(5, "RUDGER");
    CHECK_INT(s_dos, 1);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);    /* RED: 1, OM_SC_ROOM */
    CHECK_STR(u.dl_title, "That room is gone");
    s_refuse = 0;
    reset("WARY");                                                 /* taken, its three answers lost */
    go_online();
    frames(120);
    s_mute_do = 3;
    press_join(5, "RUDGER");
    CHECK_INT(s_dos, 3); CHECK_INT(s_mute_do, 0);
    s_in_room = 1; s_room_gen++;                                   /* the host let us in */
    frames(300);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(g.rhandle, 5);         /* as the helper has it */
    CHECK_STR(u.dl_title, "Not possible right now");
    reset("WARY");                                                 /* an invite accepted, no answer: the same */
    go_online();
    frames(120);
    s_drop_do = 3;
    u.act.kind = OM_LA_ANSWER; u.act.b = 1; u.sess.in_room = 1; u.sc = OM_SC_ROOM;   /* onui's accept: in at once */
    frames(1);
    CHECK_INT(s_dos, 0); CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);   /* RED: 1, OM_SC_ROOM */
    CHECK_STR(u.dl_title, "Not possible right now");
    om_onui_press(&u, OM_PK_A);
    s_drop_do = 3;                                                 /* declined, no answer: nothing to take back or say */
    u.act.kind = OM_LA_ANSWER; u.act.b = 0;
    frames(1);
    CHECK_INT(s_dos, 0); CHECK_INT(s_drop_do, 0); CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_LOBBY);
    /* answered: no frame more than before -- the JOIN, and the read its gen asks for */
    reset("WARY");
    go_online();
    frames(120);
    q = s_cnt[SB_T_ROOM_Q];
    press_join(5, "RUDGER");
    s_in_room = 1; s_room_gen++;
    frames(600);
    CHECK_INT(s_cnt[SB_T_ROOM_DO], 1); CHECK_INT(s_cnt[SB_T_ROOM_Q] - q, 1);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_NONE);
}

/* Out of a room (the LEAVE answered) and into it again within the 10 s a left room's LOAD is ignored, the ROOM answer
 * that would show us in it lost, and its game starts. RED before: the LOAD was dropped until the 10 s were up. The
 * helper's answer to the JOIN ends the wait: it has had our LEAVE by then (Rudger, #15 2026-12-22) */
static int rejoin_load_frames(int kind)
{
    int k;
    uint32_t f0;
    in_rudgers_room();
    press_leave();
    CHECK_INT(leaves(), 1); CHECK_INT(s_in_room, 0);
    frames(30);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(g.left, 1);
    if (kind == OM_LA_JOIN) press_join(5, "RUDGER");
    else {
        if (kind == OM_LA_ASKJOIN) { s_invited = 1; s_rooms_gen++; frames(120); om_onui_press(&u, OM_PK_B); frames(1); }   /* the room listed (its invite: declined) */
        u.act.kind = (uint8_t)kind;
        u.act.a = 0; u.act.b = kind == OM_LA_ANSWER ? 1 : 3;
        if (kind == OM_LA_CREATE || kind == OM_LA_ANSWER) u.sess.in_room = 1;   /* onui: in at once */
        frames(1);
    }
    s_in_room = 1; s_room_gen++;                                   /* in it there; the ROOM that says so is lost, */
    s_drop_room = 1;
    s_phase = SB_PH_LOADING; s_load = s_load_sticky = 1;           /* and the room starts */
    f0 = g_frames;
    for (k = 0; k < 3600 && !g.load.game; k++) frames(1);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(u.sess.in_room, 1);
    s_load = s_load_sticky = 0; s_phase = SB_PH_IDLE;
    return (int)(g_frames - f0);
}
static void rejoin_within_window(void)
{
    static const uint8_t kinds[5] = { OM_LA_ASKJOIN, OM_LA_JOIN, OM_LA_CREATE, OM_LA_ANSWER, OM_LA_INVITE };
    int i, k;
    for (i = 0; i < 5; i++) {                                      /* (an INVITE from no room: the helper makes ours) */
        k = rejoin_load_frames(kinds[i]);
        printf("DBG rejoin within 10 s (request %d), the ROOM answer lost: loaded %d frames after the LOAD stood\n", kinds[i], k);
        CHECK(k < 300);                                            /* RED: Ask to join 541, the invite 721 (the 10 s out); now 181 */
    }
    /* a refused JOIN ends nothing: the left room's LOAD is still ignored for its 10 s */
    in_rudgers_room();
    press_leave();
    frames(30);
    s_refuse = SB_E_PRIVATE;
    press_join(5, "RUDGER");
    s_refuse = 0;
    CHECK_INT(g.left, 1);
    s_load = s_load_sticky = 1;
    frames(300);
    CHECK_INT(g.load.game, 0); CHECK_INT(u.sess.in_room, 0);
    s_load = s_load_sticky = 0;
}

/* A real line, its answers 15 frames away and in pieces: the lobby is read all the same, and no frame of the menu waits
 * for them (RED: 18 frames in one). A press in the middle goes out at once and its room shows */
static void poll_never_waits(void)
{
    int k, n, worst = 0, polls;
    reset("WARY");
    go_online();
    frames(200);
    polls = s_polls;
    s_lag = 15;
    memset(&g.state, 0, sizeof g.state);
    for (k = 0; k < 600; k++) if ((n = step_frames()) > worst) worst = n;
    CHECK(worst <= 3);
    CHECK(s_polls - polls >= 4);
    CHECK_INT(g.misses, 0);
    CHECK_INT(u.sess.st, OM_SS_ONLINE);
    CHECK(g.state.n > 0);
    CHECK(g.rtt >= 15 && g.rtt < 40);
    for (k = 0; k < 200 && !g.due; k++) frames(1);
    CHECK_INT(g.due, 1);
    n = s_dos;
    u.act.kind = OM_LA_CREATE; u.act.a = 0; u.act.b = 0xFFFF;
    frames(1);
    CHECK_INT(s_dos, n + 1);
    frames(200);
    CHECK_INT(u.sess.st, OM_SS_ONLINE);
    CHECK_INT(g.misses, 0);
    s_lag = s_lag_from = 0;
}

/* A modem that sends on while the UART's FIFO is full: an answer read once a frame loses all but 16 bytes. The next try
 * waits for it, and so does every later POLL of that call; a new call starts without waiting again */
static void cut_answers(void)
{
    int k, n, worst, polls, cuts;
    reset("WARY");
    go_online();
    CHECK(!sbc_waits());
    frames(200);
    s_lag = 15; s_cut = 1; s_cuts = 0;
    polls = s_polls;
    for (k = 0; k < 300 && s_polls < polls + 2; k++) frames(1);
    CHECK_INT(s_cuts, 1); CHECK(sbc_waits());                      /* Connection test says so */
    CHECK_INT(g.misses, 0); CHECK_INT(g.st, OM_GS_ONLINE);
    CHECK(g.rtt >= 15 && g.rtt < 40);                              /* from the try that was answered */
    cuts = s_cuts; polls = s_polls;
    for (worst = k = 0; k < 600; k++) if ((n = step_frames()) > worst) worst = n;
    CHECK(s_polls - polls >= 4);
    CHECK_INT(s_cuts, cuts);                                       /* no answer cut again */
    CHECK(worst >= 15 && worst < 40);                              /* they wait */
    CHECK_INT(g.misses, 0); CHECK_INT(u.sess.st, OM_SS_ONLINE);
    s_cut = 0; s_lag = s_lag_from = 0;
    s_silent = 1;
    for (k = 0; k < 3000 && g.st == OM_GS_ONLINE; k++) frames(1);
    s_silent = 0;
    for (k = 0; k < 3000 && g.st != OM_GS_ONLINE; k++) frames(1);
    CHECK_INT(g.st, OM_GS_ONLINE);
    frames(200);
    s_lag = 15;
    for (worst = k = 0; k < 600; k++) if ((n = step_frames()) > worst) worst = n;
    CHECK(worst <= 3);
    s_lag = s_lag_from = 0;
}

/* The line dies as Leave is pressed: nothing is answered from then on. From the press to giving the call up (the
 * redial) takes what it took before the LEAVE was sent again -- 549 frames; RED: 666, a LEAVE try (1 s) before each
 * of the POLLs that count the misses. It is sent again only while POLLs are answered; and on the new call at once,
 * before its first POLL (RED: after it -- the old call's misses still stood) */
static void dead_line_redial(void)
{
    int k, p;
    uint32_t f0;
    in_rudgers_room();
    s_silent = 1;
    f0 = g_frames;
    press_leave();
    for (k = 1; k < 3000 && g.st == OM_GS_ONLINE; k++) frames(1);
    printf("DBG Leave on a dead line: the call given up %u frames after the press\n", (unsigned)(g_frames - f0));
    CHECK_INT((int)(g_frames - f0), 549);                                             /* RED: 666 */
    s_silent = 0;
    p = s_cnt[SB_T_POLL];
    for (k = 0; k < 3000 && !leaves(); k++) frames(1);
    CHECK_INT(leaves(), 1); CHECK_INT(s_leave_polls - p, 0);       /* RED: 1 */
    CHECK_INT(s_in_room, 0);
    frames(300);
    CHECK_INT(leaves(), 1); CHECK_INT(u.sess.in_room, 0); CHECK(u.dl != OM_DL_REJOIN);
}

/* what the fixes add to the line: nothing on an ordinary connect, room visit and answered Leave */
static void ordinary_traffic(void)
{
    reset("WARY");
    s_leave_real = 1;
    go_online();
    frames(1200);
    CHECK_INT(s_cnt[SB_T_HELLO], 1); CHECK_INT(s_cnt[SB_T_ROOM_Q], 1); CHECK_INT(s_cnt[SB_T_ROOMS_Q], 1);
    CHECK_INT(s_cnt[SB_T_ROOM_DO], 0); CHECK(s_cnt[SB_T_POLL] >= 13 && s_cnt[SB_T_POLL] <= 15);
    s_in_room = 1; s_room_gen++;                                   /* in a room: its one read */
    frames(600);
    CHECK_INT(s_cnt[SB_T_ROOM_Q], 2); CHECK_INT(s_cnt[SB_T_ROOM_DO], 0);
    u.sc = OM_SC_ROOM; u.sel = 0;
    press_leave();                                                 /* answered: one LEAVE, the read that shows us out */
    frames(1200);
    CHECK_INT(s_cnt[SB_T_ROOM_DO], 1); CHECK_INT(s_cnt[SB_T_ROOM_Q], 3); CHECK_INT(s_cnt[SB_T_ROOMS_Q], 1);
    CHECK(s_cnt[SB_T_POLL] >= 33 && s_cnt[SB_T_POLL] <= 36);
}

/* --- a LOAD for a room we do not hold (#15, 2026-12-22) ------------------------------------------------------ */
/* The call's first ROOM answer is lost (both tries) and the room's load stands before the next POLL: the helper then
 * answers every POLL with LOAD, never a STATE whose room gen would have ROOM read again. RED before: the LOAD was
 * dropped for 3,600 frames (no room held) and the game never loaded. Now the LOAD itself has the ROOM read */
static void load_without_room(void)
{
    int k, q, p;
    reset("WARY");
    s_in_room = 1; s_room_gen++; s_phase = SB_PH_LOADING;
    s_drop_room = 2;
    go_online();
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(s_drop_room, 1);
    s_load = s_load_sticky = 1;
    q = s_cnt[SB_T_ROOM_Q]; p = s_cnt[SB_T_POLL];
    for (k = 0; k < 3600 && !g.load.game; k++) frames(1);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(g.load_out, 0);   /* RED: 0 */
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(g.rhandle, 5);
    CHECK(k < 300);
    CHECK_INT(s_cnt[SB_T_ROOM_Q] - q, 2);                          /* the lost one and the one that came: one a POLL */
    CHECK_INT(s_cnt[SB_T_POLL] - p, 2);
    frames(600);
    CHECK_INT(s_cnt[SB_T_ROOM_Q] - q, 2);                          /* held now: no more reads */
    s_load = s_load_sticky = 0; s_phase = SB_PH_IDLE;
    /* no room there either (a stray room LOAD in the lobby): one ROOM read a POLL, nothing loaded, nothing shown */
    reset("WARY");
    go_online();
    s_load = s_load_sticky = 1;
    q = s_cnt[SB_T_ROOM_Q]; p = s_cnt[SB_T_POLL];
    frames(600);
    CHECK_INT(g.load.game, 0); CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_LOBBY);
    CHECK_INT(s_cnt[SB_T_ROOM_Q] - q, s_cnt[SB_T_POLL] - p);
    s_load = s_load_sticky = 0;
}

/* Both in one session, the helper's side the same each time (us in the room there, LOAD on every POLL): what tells
 * them apart is our own leave. First the leaver, whose LEAVE is lost: never loaded, no ROOM read for the LOAD. Then,
 * out of it and 10 s on, the same player asks to join the room again; the JOIN is taken, its ROOM answer is lost and
 * the room starts: loaded */
static void leaver_and_lost_room(void)
{
    int k, q;
    in_rudgers_room();
    s_invited = 1; s_rooms_gen++;                                  /* (the room in the list, for Ask to join) */
    frames(120);
    om_onui_press(&u, OM_PK_B);                                    /* (its invite: declined) */
    frames(1);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sess.in_room, 1);
    s_drop_do = 1000;
    press_leave();
    s_phase = SB_PH_LOADING; s_room_gen++; s_load = s_load_sticky = 1;
    q = s_cnt[SB_T_ROOM_Q];
    frames(900);
    CHECK_INT(g.load.game, 0); CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.dl, OM_DL_NONE);   /* RED with fix 2 alone: loaded */
    CHECK_INT(s_cnt[SB_T_ROOM_Q], q);
    s_drop_do = 0;
    frames(100);
    CHECK_INT(s_in_room, 0); CHECK_INT(leaves(), 1);               /* out on the helper's side */
    s_load = s_load_sticky = 0; s_phase = SB_PH_IDLE;
    frames((int)(g_fps * (OM_GLUE_LEFT_S + 2u)));
    CHECK_INT(g.load.game, 0); CHECK_INT(u.sess.in_room, 0);
    u.act.kind = OM_LA_ASKJOIN; u.act.b = 3;                       /* RUDGER's room, by its host */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_JOIN); CHECK_INT(leaves(), 1);
    s_in_room = 1; s_room_gen++;                                   /* in it there; the ROOM that says so is lost, */
    s_drop_room = 1;
    s_phase = SB_PH_LOADING; s_load = s_load_sticky = 1;           /* and the room starts */
    for (k = 0; k < 3600 && !g.load.game; k++) frames(1);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(u.sess.in_room, 1);   /* RED before: never */
    CHECK(k < 300);
    s_load = s_load_sticky = 0; s_phase = SB_PH_IDLE;
}

/* --- "Rejoin?" (the user, 2026-12-22; #15) ------------------------------------------------------------------- */
/* a redial finds us in a room the helper held. Its game already starting (the ROOM's phase loading or waiting, or a
 * LOAD standing): no question, the room, then the load. RED before: "Rejoin?" over the lobby while the load began
 * under it. No game starting: asked, as before */
static void redial(int phase, int ms)
{
    reset("WARY");
    s_in_room = 1; s_room_gen++; s_phase = phase;
    s_ready_tail = ms >= 0; s_ms = ms;
    go_online();
    frames(10);
    CHECK_INT(u.sess.in_room, 1);
}
static void rejoin_only_when_idle(void)
{
    static const om_ongame card[] = { { "Sega Rally Plus", 1, { 2, 2, 1 }, { 0 } } };
    static const uint32_t ids[] = { 0x12345678u };
    int k;
    redial(SB_PH_LOADING, 0);                                      /* loading, the helper's count over */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_ROOM);      /* RED: OM_DL_REJOIN, OM_SC_LOBBY */
    CHECK_INT(g.load.game, 0);
    s_load = s_load_sticky = 1;
    frames(100);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_ROOM);
    CHECK_INT(u.count, 0);
    redial(SB_PH_WAITING, 0);                                      /* loaded by some, the host deciding */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_ROOM);
    redial(SB_PH_IDLE, 3000);                                      /* the host's Start counting: its count, the room */
    CHECK_INT(u.dl, OM_DL_COUNT); CHECK_INT(u.sc, OM_SC_ROOM);
    redial(SB_PH_LOADING, -1);                                     /* an older helper (no ms): our own count */
    CHECK_INT(u.dl, OM_DL_COUNT); CHECK_INT(u.sc, OM_SC_ROOM);
    redial(SB_PH_IDLE, 0);                                         /* nothing starting: asked */
    CHECK_INT(u.dl, OM_DL_REJOIN); CHECK_INT(u.sc, OM_SC_LOBBY);
    redial(SB_PH_IDLE, -1);
    CHECK_INT(u.dl, OM_DL_REJOIN); CHECK_INT(u.sc, OM_SC_LOBBY);
    redial(SB_PH_PLAYING, 0);                                      /* already in play: asked */
    CHECK_INT(u.dl, OM_DL_REJOIN); CHECK_INT(u.sc, OM_SC_LOBBY);
    om_onui_press(&u, OM_PK_RIGHT); om_onui_press(&u, OM_PK_A);     /* "Leave it" still leaves */
    frames(1);
    CHECK_INT(s_do[s_dos - 1][0], SB_RO_LEAVE); CHECK_INT(u.sess.in_room, 0);
    /* the first ROOM answer lost and the LOAD standing (load_without_room): the room, the load, no question */
    reset("WARY");
    s_in_room = 1; s_room_gen++; s_phase = SB_PH_LOADING; s_ready_tail = 1; s_ms = 0;
    s_drop_room = 2;
    go_online();
    s_load = s_load_sticky = 1;
    for (k = 0; k < 600 && !g.load.game; k++) frames(1);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_ROOM);   /* RED: REJOIN */
    CHECK_INT(u.sync, 0); CHECK_INT(g.first, 0);
    /* a Leave that did not get through wins: the starting room held for us is not ours -- no room, no load */
    in_rudgers_room();
    s_ready_tail = 1; s_ms = 0;
    s_silent = 1;
    press_leave();
    for (k = 0; k < 2000 && g.st == OM_GS_ONLINE; k++) frames(1);
    s_silent = 0;
    s_drop_do = 1000;
    s_phase = SB_PH_LOADING; s_room_gen++;
    for (k = 0; k < 2000 && g.st != OM_GS_ONLINE; k++) frames(1);
    frames(30);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK(u.dl != OM_DL_REJOIN);
    s_load = s_load_sticky = 1;
    frames(600);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(g.load.game, 0); CHECK_INT(u.count, 0);
    s_load = s_load_sticky = 0; s_phase = SB_PH_IDLE;
    /* ... and is no room at all to onui: a New room held through that redial is made (the LEAVE first), as from the
     * lobby -- not dropped as it is for a room that is starting with us in it */
    in_rudgers_room();
    om_onui_set_card(card, 1);
    om_glue_set_games(&g, ids, 1);
    s_silent = 1;
    press_leave();
    for (k = 0; k < 2000 && u.sess.st != OM_SS_RECONNECTING; k++) frames(1);
    CHECK_INT(u.sess.st, OM_SS_RECONNECTING);
    u.sc = OM_SC_LIBRARY;
    om_onui_host(&u, 0);                                           /* Launch Options' Aether Online, held */
    s_silent = 0;
    s_drop_do = 1;                                                 /* the new call's first LEAVE lost as well */
    s_phase = SB_PH_LOADING; s_room_gen++;
    frames(200);
    CHECK_INT(u.sess.st, OM_SS_ONLINE); CHECK(u.dl != OM_DL_REJOIN);
    CHECK_INT(s_dos, 3); CHECK_INT(s_do[0][0], SB_RO_LEAVE); CHECK_INT(s_do[1][0], SB_RO_CREATE);       /* (and its game) */
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.is_host, 1); CHECK_INT(g.load.game, 0);
    s_phase = SB_PH_IDLE; s_ready_tail = 0; s_ms = -1;
}

/* --- the lobby roster gen (SB_CAP_ROSTER, switchboard 02e3bc9) --------------------------------------------- */
static const uint16_t k_steps[8] = { 50, 120, 250, 500, 1000, 2000, 65534, 50 };

static void rows_set(int n, uint8_t gen)
{
    int i;
    s_nrows = n; s_rgen = gen;
    for (i = 0; i < n; i++) { snprintf(s_rname[i], sizeof s_rname[i], "P%02d", i); s_rping[i] = k_steps[i % 8]; }
}

/* om_glue lists every row with the helper's name and ping */
static int rows_shown(int n)
{
    om_glue_row r;
    int i, ok = om_glue_players(&g) == n + 1;
    for (i = 0; i < n; i++)
        ok = ok && om_glue_peer(&g, u.me, 0, i + 1, &r) && !strcmp(r.name, s_rname[i]) && r.ping == s_rping[i];
    return ok;
}

/* frames until POLL number `from` has come; returns it */
static int next_poll(int from)
{
    int k;
    for (k = 0; k < 300 && s_polls <= from; k++) frames(1);
    return from;
}

static void roster_held(void)
{
    int p;
    reset("WARY"); rows_set(3, 7);                                 /* (a) a roster helper, one page */
    go_online();
    CHECK_INT(s_poll_n[0], 3);
    CHECK_INT(s_poll_b[0][0], 0); CHECK_INT(s_poll_b[0][2], 0);   /* the first POLL holds no gen */
    CHECK_INT(s_last_rows, 3); CHECK(rows_shown(3));               /* stepped pings, read without a count */
    p = next_poll(s_polls);
    CHECK_INT(s_poll_n[p], 3); CHECK_INT(s_poll_b[p][0], 0); CHECK_INT(s_poll_b[p][2], 7);
    CHECK_INT(s_last_rows, 0);                                     /* the gen stood: no rows, start 0 */
    CHECK(rows_shown(3)); CHECK_INT(om_glue_players(&g), 4);
    CHECK(s_poll_at[p] - s_poll_at[p - 1] >= OM_GLUE_POLL);
    snprintf(s_rname[1], sizeof s_rname[1], "MAYU"); s_rping[1] = 2000; s_rgen = 8;   /* a change: read in full */
    p = next_poll(s_polls);
    CHECK_INT(s_poll_b[p][2], 7); CHECK_INT(s_last_rows, 3); CHECK(rows_shown(3));
    p = next_poll(s_polls);
    CHECK_INT(s_poll_b[p][2], 8); CHECK_INT(s_last_rows, 0);
    u.act.kind = OM_LA_DISCONNECT; frames(1);                      /* (c) a new call: its first POLL offers 0 */
    CHECK_INT(g.state.roster_gen, 8);                              /* still held in the state, from the old call */
    om_onui_init(&u, "WARY");
    p = s_polls;
    go_online();
    CHECK(s_polls > p); CHECK_INT(s_poll_n[p], 3); CHECK_INT(s_poll_b[p][2], 0);
    CHECK_INT(s_last_rows, 3); CHECK(rows_shown(3));
}

static void roster_old_helper(void)
{
    int p;
    reset("WARY"); rows_set(4, 7);                                 /* (b) a helper without the cap: the old exchange */
    s_caps = (SB_CAPS & ~SB_CAP_ROSTER) | SB_CAP_MENU | SB_CAP_ROOMS | SB_CAP_ROOM_STATUS;
    go_online();
    CHECK((s_hello[1] << 24 | s_hello[2] << 16 | s_hello[3] << 8 | s_hello[4]) & SB_CAP_ROSTER);   /* we still say it */
    CHECK_INT(s_poll_n[0], 2); CHECK_INT(s_last_rows, 4);
    CHECK(rows_shown(4));                                          /* pings after their count */
    p = next_poll(s_polls);
    CHECK_INT(s_poll_n[p], 2); CHECK_INT(s_last_rows, 4); CHECK(rows_shown(4));
}

static void roster_pages(void)
{
    int p;
    reset("WARY"); rows_set(8, 3); s_rgen_after_p0 = 4;            /* (d) the gen moved between the pass's pages */
    go_online();
    CHECK_INT(s_polls, 2); CHECK_INT(s_poll_b[1][0], 5); CHECK_INT(s_poll_n[1], 3);
    CHECK_INT(s_poll_b[1][2], 0);                                  /* later pages offer no gen */
    p = next_poll(s_polls);
    CHECK_INT(s_poll_b[p][0], 0); CHECK_INT(s_poll_b[p][2], 0);   /* the pass saw 3 then 4: none held */
    frames(2);
    CHECK_INT(s_polls, p + 2); CHECK_INT(s_last_rows, 3); CHECK(rows_shown(8));
    p = next_poll(s_polls);
    CHECK_INT(s_poll_b[p][2], 4); CHECK_INT(s_last_rows, 0);       /* a pass of 4 on both pages: held */
    frames(2);
    CHECK_INT(s_polls, p + 1);                                     /* one POLL for the whole lobby */
    {   /* sbc_poll itself: a held gen is offered on page 0 only */
        sb_start_t st;
        sb_load_t ld;
        uint8_t nx;
        p = s_polls;
        CHECK_INT(sbc_poll_menu(&g.state, &st, &ld, 5, false, &nx), 1);
        CHECK_INT(s_poll_n[p], 3); CHECK_INT(s_poll_b[p][0], 5); CHECK_INT(s_poll_b[p][2], 0);
        CHECK_INT(g.state.roster_gen, 4);
    }
    snprintf(s_rname[6], sizeof s_rname[6], "RT12"); s_rgen = 5;   /* (e) a change; page 1's POLL gets a LOAD */
    s_load_page1 = 1;
    p = next_poll(s_polls);
    CHECK_INT(s_poll_b[p][2], 4); CHECK_INT(s_last_rows, 5);       /* page 0 read, page 1 not */
    frames(2);
    CHECK_INT(s_polls, p + 2); CHECK_INT(g.state.roster_gen, 0);
    p = next_poll(s_polls);
    CHECK_INT(s_poll_b[p][0], 0); CHECK_INT(s_poll_b[p][2], 0);   /* the half pass held nothing: read in full */
    frames(2);
    CHECK_INT(s_polls, p + 2); CHECK_INT(s_last_rows, 3); CHECK(rows_shown(8));
    p = next_poll(s_polls);
    CHECK_INT(s_poll_b[p][2], 5); CHECK_INT(s_last_rows, 0);
}

static void roster_five_rows(void)
{
    reset("WARY"); rows_set(5, 1);                                 /* (f) gen 1, a full page: five pings, 126 bytes */
    go_online();
    CHECK_INT(s_last_rows, 5); CHECK(rows_shown(5));
    CHECK_INT(g.state.peer[4].ping, 1000);
}

/* --- the room list seen from inside our room (Z): the helper's news reaches us there as in the room ------------ */
static void browsing(void)
{
    in_rudgers_room();
    om_onui_press(&u, OM_PK_Z);
    frames(120);
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sess.in_room, 1); CHECK_INT(g.rhandle, 5);
}
static void hl(uint8_t kind, uint8_t id, uint8_t fl, const char *name)
{
    memset(&u.hl, 0, sizeof u.hl);
    u.hl.kind = kind; u.hl.id = id; u.hl.flags = fl; strcpy(u.hl.name, name);
}
static void redialled(void)
{
    int k;
    s_dcd = 0; s_silent = 1;
    for (k = 0; k < 600 && g.st == OM_GS_ONLINE; k++) frames(1);
    CHECK(g.st != OM_GS_ONLINE); CHECK_INT(u.sess.in_room, 1);
    hl(OM_HL_ROOM, 9, 0, "LEO");                                   /* no call: still only looking */
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN);
    om_onui_press(&u, OM_PK_A);
    frames(1);
    s_dcd = 1; s_silent = 0; s_room_gen++;
    for (k = 0; k < 2000 && g.st != OM_GS_ONLINE; k++) frames(1);
    CHECK_INT(g.st, OM_GS_ONLINE);
}

static void browse_sends_nothing(void)
{
    static const uint8_t kinds[] = { OM_HL_ROOM, OM_HL_CREATE };
    int i, host;
    for (host = 0; host < 2; host++) {
        browsing();
        u.is_host = (uint8_t)host;
        for (i = 0; i < 2; i++) {
            hl(kinds[i], 9, 0, "LEO");
            om_onui_press(&u, OM_PK_A); frames(1);
            CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Leave your room first");
            om_onui_press(&u, OM_PK_A); frames(1);
            CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_LOBBY);
        }
        hl(OM_HL_PEER, 9, OM_HLP_ROOM, "LEO");                     /* a player's card: no Ask to join, no New room */
        om_onui_press(&u, OM_PK_A);
        CHECK_INT(u.sc, OM_SC_PLAYER); CHECK_INT(u.sel, host);     /* the host's: on "Invite to my room" */
        u.sel = 0;
        om_onui_press(&u, OM_PK_A); frames(1);
        CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "Leave your room first");
        om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_B);
        CHECK_INT(u.sc, OM_SC_LOBBY);
        frames(120);
        CHECK_INT(s_dos, 0); CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.inv_after, 0);
    }
}

static void browse_then_leave_unanswered(void)
{
    browsing();
    om_onui_press(&u, OM_PK_B);
    CHECK_INT(u.sc, OM_SC_ROOM);
    s_drop_do = 1000;
    press_leave();
    CHECK_INT(g.left, OM_GLUE_LEFT_DUE); CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);
    s_room_gen++;
    frames(100);
    om_onui_press(&u, OM_PK_Z);                                    /* no room of ours to go back to, though the helper */
    CHECK_INT(u.sc, OM_SC_LOBBY);                                  /* still lists the old one as ours */
    hl(OM_HL_ROOM, 5, OM_HLF_MINE, "RUDGER");
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_JOINQ);
    om_onui_press(&u, OM_PK_B);
    s_phase = SB_PH_LOADING; s_room_gen++; s_load = s_load_sticky = 1;
    frames(300);
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.count, 0); CHECK_INT(g.load.game, 0);
    s_drop_do = 0; s_load = s_load_sticky = 0;
    frames(100);
    CHECK_INT(leaves(), 1); CHECK_INT(s_in_room, 0); CHECK_INT(u.dl, OM_DL_NONE);
    s_phase = SB_PH_IDLE;
    press_join(5, "RUDGER");                                       /* in again, and browsing again */
    s_in_room = 1; s_room_gen++;
    frames(120);
    om_onui_press(&u, OM_PK_Z);
    frames(120);
    CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.sess.in_room, 1); CHECK_INT(leaves(), 1);
}

static void browse_then_call_lost(void)
{
    browsing(); redialled();                                       /* the helper held the room, nothing starting */
    frames(120);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.dl, OM_DL_REJOIN); CHECK_INT(s_dos, 0);
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_NONE);
    browsing(); redialled();
    frames(120);
    om_onui_press(&u, OM_PK_RIGHT); om_onui_press(&u, OM_PK_A);    /* Leave it */
    frames(120);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(leaves(), 1); CHECK_INT(s_dos, 1);
    browsing(); s_phase = SB_PH_LOADING; s_ready_tail = 1; s_ms = 0; redialled();   /* its game starting */
    s_load = s_load_sticky = 1;
    frames(300);
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sess.in_room, 1);
    CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(s_dos, 0);
    s_load = s_load_sticky = 0; s_phase = SB_PH_IDLE; s_ready_tail = 0; s_ms = -1;
    browsing(); s_in_room = 0; redialled();                        /* the new call's helper has no room for us */
    frames(120);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY); CHECK_INT(u.dl, OM_DL_NONE);
    hl(OM_HL_ROOM, 9, 0, "LEO");
    om_onui_press(&u, OM_PK_A);
    CHECK_INT(u.dl, OM_DL_JOINQ);
}

/* the screens the room list leads to, each with our room's game starting or our place in it gone */
static void browse_to(int i)
{
    static const uint8_t sc[] = { OM_SC_LOBBY, OM_SC_LOBBY, OM_SC_PLAYERS, OM_SC_PLAYER, OM_SC_SETTINGS, OM_SC_TERMS };
    browsing();
    hl(i == 3 ? OM_HL_PEER : OM_HL_ROOM, 9, 0, "LEO");
    if (i == 1 || i == 3) om_onui_press(&u, OM_PK_A);              /* 1: "Leave your room first" up */
    if (i == 2) om_onui_press(&u, OM_PK_X);
    if (i >= 4) om_onui_press(&u, OM_PK_ST);
    if (i == 5) { u.sel = 5; om_onui_press(&u, OM_PK_A); }
    CHECK_INT(u.sc, sc[i]);
}
#define BROWSE_N 6
static void browse_then_start(void)
{
    int i;
    for (i = 0; i < BROWSE_N; i++) {
        browse_to(i);                                              /* the helper's count */
        s_ready_tail = 1; s_ms = 5000; s_room_gen++;
        frames(120);
        CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_COUNT); CHECK(u.count > 0);
        s_ms = 0; s_room_gen++;                                    /* called off */
        frames(120);
        CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_NONE); CHECK_INT(u.count, 0); CHECK_INT(g.load.game, 0);
        om_onui_press(&u, OM_PK_Z);
        s_ms = 5000; s_room_gen++;                                 /* again, to its LOAD */
        frames(120);
        s_ms = 0; s_phase = SB_PH_LOADING; s_room_gen++; s_load = s_load_sticky = 1;
        frames(120);
        CHECK_INT(g.load.game, 0x12345678u); CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.count, 0);
        s_load = s_load_sticky = 0; s_ready_tail = 0; s_ms = -1; s_phase = SB_PH_IDLE;
        browse_to(i);                                              /* a helper that sends no ms: the LOAD counts */
        s_load = 1;
        frames(120);
        CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.dl, OM_DL_COUNT); CHECK_INT(g.load.game, 0x12345678u);
        CHECK_INT(s_dos, 0);
    }
}

static void browse_then_out_of_the_room(void)
{
    int i;
    for (i = 0; i < BROWSE_N; i++) {
        browse_to(i);
        s_in_room = 0; s_room_gen++;                               /* removed by the host, or the room closed */
        frames(120);
        CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.is_host, 0); CHECK_INT(g.rhandle, 0);
        CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, "You're no longer in the room");
        om_onui_press(&u, OM_PK_A);
        while (u.sc != OM_SC_LOBBY && i >= 4) om_onui_press(&u, OM_PK_B);
        CHECK_INT(u.sc, OM_SC_LOBBY);
        om_onui_press(&u, OM_PK_Z);
        CHECK_INT(u.sc, OM_SC_LOBBY);                              /* Z has no room to go to */
        hl(OM_HL_ROOM, 9, 0, "LEO");
        om_onui_press(&u, OM_PK_A);
        CHECK_INT(u.dl, OM_DL_JOINQ);                              /* and another room may be joined */
        CHECK_INT(s_dos, 0);
    }
}

/* the Classic Online row from the room list: the library, the room still ours, and its start finds us there */
static void browse_then_classic(void)
{
    int k;
    for (k = 0; k < 2; k++) {
        browsing();
        hl(OM_HL_CLASSIC, 0, 0, "");
        om_onui_press(&u, OM_PK_A);
        frames(120);
        CHECK_INT(u.sc, OM_SC_LIBRARY); CHECK_INT(u.classic, 1); CHECK_INT(u.dl, OM_DL_NONE);
        CHECK_INT(u.sess.in_room, 1); CHECK_INT(g.rhandle, 5); CHECK_INT(s_dos, 0);
        if (k) {                                                   /* the Online row, then back to the room */
            u.sel = 0;
            om_onui_press(&u, OM_PK_A);
            CHECK_INT(u.sc, OM_SC_LOBBY);
            om_onui_press(&u, OM_PK_B);
        } else {                                                   /* the room's game starts */
            s_load = 1;
            frames(120);
            CHECK_INT(u.dl, OM_DL_COUNT); CHECK_INT(g.load.game, 0x12345678u);
        }
        CHECK_INT(u.sc, OM_SC_ROOM); CHECK_INT(u.sess.in_room, 1); CHECK_INT(s_dos, 0);
    }
}

/* onnet.c's lobby_of (cut out of it by the Makefile): what the screens' lists get of the helper's STATE and ROOMS */
#define s_g g
#define s_u u
static om_odlobby s_l;
static om_onart s_oa;
static int s_io;
typedef struct { uint32_t baud_rate; } stats_t;
static stats_t saturn_io_get_stats(void) { stats_t s = { 14400 }; return s; }
static const char *title_of(uint32_t id, int ask) { (void)ask; return id == 0x12345678u ? "Sega Rally" : ""; }
/* ... and its missing (Change game's A on a row the list does not take), with the library's side as stand-ins: rows
 * 100 and 101 are the helper's first and second not-everyone game, any other row none of them */
#ifndef OM_TOAST_MSG
#define OM_TOAST_MSG 64u
#endif
static uint16_t s_nlib[2];
static uint32_t s_rt_pick;
static uint8_t s_rt_miss;
static char s_toast[OM_TOAST_MSG];
static int t_match(const uint16_t *list, uint8_t n, uint16_t at) { (void)list; return at >= 100 && at < 100 + n ? at - 100 : -1; }
static void t_status(const char *s) { strncpy(s_toast, s, sizeof s_toast - 1); }
#define om_onpick_match t_match
#define om_folders_status t_status
#include "onnet_lobby.inc"
#undef om_onpick_match
#undef om_folders_status
#undef s_g
#undef s_u
static void lists_from_the_helper(void)
{
    in_rudgers_room();
    g.state.n = 1;
    g.state.peer[0].idx = 7; strcpy(g.state.peer[0].name, "BEN");
    g.state.peer[0].where = SB_W_IN_ROOM; g.state.peer[0].game = 9;
    g.rooms.n = 2;
    memset(g.rooms.room, 0, 2 * sizeof g.rooms.room[0]);
    g.rooms.room[0].handle = 5; g.rooms.room[0].flags = SB_RF_MINE; strcpy(g.rooms.room[0].host_name, "RUDGER");
    g.rooms.room[1].handle = 9; g.rooms.room[1].flags = SB_RF_PLAYING; strcpy(g.rooms.room[1].host_name, "CARA");
    lobby_of();
    CHECK_INT(s_l.nr, 2); CHECK_INT(s_l.np, 2);
    CHECK_INT(s_l.r[0].flags, OM_ODR_MINE); CHECK_INT(s_l.r[1].flags, OM_ODR_PLAYING);   /* ours marked, theirs not */
    CHECK_STR(s_l.p[0].host ? s_l.p[0].host : "", "RUDGER");
    CHECK_STR(s_l.p[1].name, "BEN"); CHECK_INT(s_l.p[1].where, OM_ODP_ROOM);
    CHECK_STR(s_l.p[1].host ? s_l.p[1].host : "", "CARA");
    /* a room's seats (Rudger, 2026-12-23: the helper gives every room 12 places and tells a game's own seats only
     * for our own room): not shown as the game's -- 0, "not known" -- unless the helper's WELCOME says its ROOMS
     * carries the game's (OM_GLUE_CAP_SEATS, a stand-in bit here) */
    g.rooms.room[1].seats = 12; g.rooms.room[1].taken = 3;
    lobby_of();
    CHECK_INT(s_l.r[1].seats, 0); CHECK_INT(s_l.r[1].taken, 0);    /* RED before: 12 and 3, "9 free" of a 4-seat game */
    sbc_helper_caps |= OM_GLUE_CAP_SEATS;
    g.rooms.room[1].seats = 4; g.rooms.room[1].taken = 3;
    lobby_of();
    CHECK_INT(s_l.r[1].seats, 4); CHECK_INT(s_l.r[1].taken, 3);
    sbc_helper_caps &= ~OM_GLUE_CAP_SEATS;
    CHECK(s_l.pick == 0);                                          /* no question open: no title asked for */
    u.dl = OM_DL_REMOVE; u.rm_game = 0x12345678u;                  /* the host's question: its game's title */
    lobby_of();
    CHECK_STR(s_l.pick ? s_l.pick : "(null)", "Sega Rally");
    u.dl = OM_DL_NONE;
}

static void asks_the_host(void)
{
    int n0;
    two_room();
    n0 = s_dos;
    s_toast[0] = 0; s_rt_pick = 0; s_rt_miss = 0;
    CHECK_INT(missing(100), 1);                                    /* Winter Heat: BEN alone lacks it -- asked */
    CHECK_INT(u.dl, OM_DL_REMOVE); CHECK_STR(u.rm, "BEN"); CHECK_INT(u.rm_game, 0xAAAA0002u);
    CHECK_STR(s_toast, ""); CHECK_INT(u.sc, OM_SC_ROOM);
    CHECK_INT(s_rt_pick, 0xAAAA0002u); CHECK_INT(s_rt_miss, 1);    /* its title: read once, on a quiet frame */
    frames(2);
    CHECK_INT(s_dos, n0);                                          /* nothing sent by asking */
    om_onui_press(&u, OM_PK_A);                                    /* Cancel */
    CHECK_INT(u.dl, OM_DL_NONE);
    u.sc = OM_SC_CHANGE_GAME; s_rt_pick = 0; s_rt_miss = 0;
    CHECK_INT(missing(101), 0);                                    /* Death Tank: someone else has it -- the line, as before */
    CHECK_INT(u.dl, OM_DL_NONE); CHECK_STR(s_toast, "Not everyone here has this game");
    CHECK_INT(u.sc, OM_SC_CHANGE_GAME); CHECK_INT(s_rt_miss, 0);
    s_toast[0] = 0;
    CHECK_INT(missing(7), 0); CHECK_STR(s_toast, "Not available online"); CHECK_INT(u.dl, OM_DL_NONE);
    g.nid[0] = 0x12345678u;                                        /* a game whose title is known: no read asked */
    CHECK_INT(missing(100), 1); CHECK_INT(u.dl, OM_DL_REMOVE); CHECK_INT(s_rt_miss, 0); CHECK_INT(s_rt_pick, 0);
    om_onui_press(&u, OM_PK_A);
    u.sc = OM_SC_CHANGE_GAME; u.is_host = 0; s_toast[0] = 0;       /* not the host: the line */
    CHECK_INT(missing(100), 0); CHECK_INT(u.dl, OM_DL_NONE); CHECK_STR(s_toast, "BEN doesn't have this game");
    s_in_room = 0; s_room_gen++;
    frames(60);
}

/* --- a disc's own ids (2026-12-23): the stamp the menu read from the image, after ROOM_DO's first 6 bytes on JOIN,
 * ANSWER (yes) and GAME, and by itself (op 22) when the room's game changes -- only to a helper whose WELCOME has
 * SB_CAP_DISC_REPORT. The card is onnet.c's (here: t_disc, counted). The stamp is test_onstamp.c's (Python's zlib).
 * The sender is the shared client's own sbc_room_do_disc (Rudger's, online/sbc.c), as onnet.c gives it to the glue:
 * every ROOM_DO is checked as the frame the helper gets, 6 bytes or 75 */
static const uint8_t k_stamp[64] = {
    0x41, 0x4F, 0x49, 0x44, 0x00, 0x01, 0x00, 0x3C, 0xA0, 0x07, 0x00, 0x02, 0x1A, 0x2B, 0x3C, 0x4D,
    0x5E, 0x6F, 0x70, 0x81, 0x0B, 0xAD, 0xF0, 0x0D, 0x84, 0x1A, 0x2D, 0x68, 0x9A, 0xD8, 0x6B, 0xD1,
    0x61, 0x14, 0x47, 0x45, 0x3C, 0x22, 0xC6, 0xFC, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x71, 0x49, 0x0C, 0x2C };
static int s_dk_calls, s_dk_asked;
static uint32_t s_dk_id;
static uint8_t s_dk_st;
static uint8_t t_disc(uint32_t id, int asked, uint8_t *stamp)
{
    s_dk_calls++; s_dk_id = id; s_dk_asked = asked;
    if (s_dk_st == OM_DS_READ) memcpy(stamp, k_stamp, 64);
    else memset(stamp, 0xEE, 64);                                  /* what a read that failed left: never sent */
    return s_dk_st;
}
static int ops(uint8_t op)
{
    int i, n = 0;
    for (i = 0; i < s_dos; i++) n += s_do[i][0] == op;
    return n;
}
/* ROOM_DO number i as the helper got it: op, a, b alone (st < 0: 6 bytes), or with the 69 bytes after them (75) --
 * status st, the game asked about, the stamp (zeros unless st is 0) */
#define do_is(i, op, a, b, st, game) do_is_(__LINE__, i, op, a, b, st, game)
static void do_is_(int line, int i, uint8_t op, uint8_t a, uint32_t b, int st, uint32_t game)
{
    uint8_t w[75];
    memset(w, 0, sizeof w);
    w[0] = op; w[1] = a; w[2] = (uint8_t)(b >> 24); w[3] = (uint8_t)(b >> 16); w[4] = (uint8_t)(b >> 8); w[5] = (uint8_t)b;
    w[6] = (uint8_t)st; w[7] = (uint8_t)(game >> 24); w[8] = (uint8_t)(game >> 16); w[9] = (uint8_t)(game >> 8);
    w[10] = (uint8_t)game;
    if (st == 0) memcpy(w + 11, k_stamp, 64);
    CHECK(i >= 0 && i < s_dos);
    if (i < 0 || i >= s_dos) return;
    CHECK_INT(s_do_n[i], st >= 0 ? 75 : 6);
    if (s_do_n[i] != (st >= 0 ? 75 : 6) || memcmp(s_do_b[i], w, (size_t)s_do_n[i])) { CHECK_INT(line, 0); }
    else CHECK(1);
}
static void disc_setup(int cap)
{
    reset("WARY");
    if (cap) s_caps |= SB_CAP_DISC_REPORT;
    om_glue_set_disc(&g, t_disc, cap == 2 ? 0 : sbc_room_do_disc);
    s_dk_calls = 0; s_dk_st = OM_DS_READ; s_dk_id = 0; s_dk_asked = -1;
    s_game_real = 1;
    go_online();
}

/* the same presses to a helper without the capability (cap 0), to one with it (1), and to one with it while the
 * glue was given no call to send a trailer with (2): without, every ROOM_DO is the 6 bytes it always was and the
 * card is never asked; with it, the join, the accepted invite and both game picks carry the stamp */
static void disc_presses(int cap)
{
    static const uint32_t ids[] = { 0x12345678u };
    int on = cap == 1, st = on ? OM_DS_READ : -1, i;
    disc_setup(cap);
    om_glue_set_games(&g, ids, 1);
    CHECK_INT(s_hello[1] << 24 | s_hello[2] << 16 | s_hello[3] << 8 | s_hello[4], OM_GLUE_CAPS);   /* our HELLO: as it was */
    s_invited = 1; s_rooms_gen++;                                  /* RUDGER's room 5 (Sega Rally) invites */
    frames(120);
    om_onui_press(&u, OM_PK_B);                                    /* Decline: no room joined, nothing to report */
    frames(1);
    do_is(s_dos - 1, SB_RO_ANSWER, 5, 0, -1, 0);
    CHECK_INT(s_dk_calls, 0);
    u.act.kind = OM_LA_ANSWER; u.act.b = 1;                        /* Accept: the inviting room's game */
    frames(1);
    do_is(s_dos - 1, SB_RO_ANSWER, 5, 1, st, 0x12345678u);
    CHECK_INT(s_dk_calls, on ? 1 : 0);
    if (on) { CHECK_INT(s_dk_id, 0x12345678u); CHECK_INT(s_dk_asked, 1); }
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 0;             /* the listed room, to play */
    frames(1);
    do_is(s_dos - 1, SB_RO_JOIN, 5, 0, st, 0x12345678u);
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 1;             /* ... and to watch */
    frames(1);
    do_is(s_dos - 1, SB_RO_JOIN, 5, 1, st, 0x12345678u);
    u.act.kind = OM_LA_ASKJOIN; u.act.b = 3;                       /* by its host (the players list) */
    frames(1);
    do_is(s_dos - 1, SB_RO_JOIN, 5, 0, st, 0x12345678u);
    CHECK_INT(s_dk_calls, on ? 1 : 0);                            /* read once: the same game's stamp is kept */
    u.act.kind = OM_LA_JOIN; u.act.a = 3; u.act.b = 0;             /* a room the list does not have: its game is not
                                                                    * known, so the card is not asked. The helper is
                                                                    * told that this menu reports -- status 3, id 0,
                                                                    * zeros (op 22 follows the ROOM); never a plain
                                                                    * six bytes, its sign of a menu that cannot */
    frames(1);
    do_is(s_dos - 1, SB_RO_JOIN, 3, 0, on ? OM_DS_ABSENT : -1, 0);
    CHECK_INT(s_dk_calls, on ? 1 : 0);
    s_ok_arg = 5;                                                  /* CREATE's OK: the new room's handle (sbhelper.py) */
    s_in_room = 1;                                                 /* ... and we are in it from then on */
    u.act.kind = OM_LA_CREATE; u.act.b = 0;                        /* Host online: CREATE as ever, then its GAME */
    frames(1);
    do_is(s_dos - 2, SB_RO_CREATE, 0, 0, -1, 0);
    do_is(s_dos - 1, SB_RO_GAME, 0, 0x12345678u, st, 0x12345678u);
    s_ok_arg = 0;
    frames(120);
    CHECK_INT(g.rhandle, 5); CHECK_INT(g.rgame, 0x12345678u);
    CHECK_INT(ops(SB_RO_DISC), 0);                                 /* the room's game is the one just told */
    u.sc = OM_SC_CHANGE_GAME; u.is_host = 1; u.act.kind = OM_LA_GAMES;
    frames(1);
    u.act.kind = OM_LA_SETGAME; u.act.b = 1;                       /* Change game: Die Hard Arcade */
    frames(1);
    do_is(s_dos - 1, SB_RO_GAME, 0, 0xAAAA0001u, st, 0xAAAA0001u);
    CHECK_INT(s_dk_calls, on ? 2 : 0);
    frames(240);                                                   /* the ROOM shows what we just told: no op 22 */
    CHECK_INT(g.rgame, 0xAAAA0001u);
    CHECK_INT(ops(SB_RO_DISC), 0);
    CHECK_INT(s_dk_calls, on ? 2 : 0);
    if (!on) {
        s_room_game = 0xAAAA0003u; s_room_gen++;                   /* the host changes the game: nothing new is sent */
        frames(240);
        CHECK_INT(ops(SB_RO_DISC), 0);
        for (i = 0; i < s_dos; i++) CHECK_INT(s_do_n[i], 6);
        CHECK_INT(s_dk_calls, 0);
    }
    CHECK(s_dos < 32);
}

/* the host changes the game under us: one read of the new disc, one op 22, by itself -- not again on a later frame,
 * a redraw or another read of the same ROOM */
static void disc_game_changes(void)
{
    int k, n;
    disc_setup(1);
    u.act.kind = OM_LA_JOIN; u.act.a = 3; u.act.b = 0;             /* a room not listed: joined with no stamp read, */
    frames(1);                                                     /* told as "not known yet" (status 3, id 0) */
    do_is(s_dos - 1, SB_RO_JOIN, 3, 0, OM_DS_ABSENT, 0);
    CHECK_INT(s_dk_calls, 0);
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(g.rgame, 0x12345678u);
    CHECK_INT(ops(SB_RO_DISC), 1); CHECK_INT(s_dk_calls, 1); CHECK_INT(s_dk_asked, 0);   /* the room's game, told once */
    do_is(s_dos - 1, SB_RO_DISC, 0, 0x12345678u, OM_DS_READ, 0x12345678u);
    for (k = 0; k < 5; k++) { s_room_gen++; frames(200); }         /* the ROOM read again and again: the same game */
    CHECK_INT(ops(SB_RO_DISC), 1); CHECK_INT(s_dk_calls, 1);
    s_room_game = 0xAAAA0003u; s_room_gen++;                       /* the host picks Bomberman */
    frames(120);
    CHECK_INT(ops(SB_RO_DISC), 2); CHECK_INT(s_dk_calls, 2); CHECK_INT(s_dk_id, 0xAAAA0003u); CHECK_INT(s_dk_asked, 0);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0xAAAA0003u, OM_DS_READ, 0xAAAA0003u);
    frames(1200);
    for (k = 0; k < 5; k++) { s_room_gen++; frames(200); }
    CHECK_INT(ops(SB_RO_DISC), 2); CHECK_INT(s_dk_calls, 2);
    s_dk_st = OM_DS_SILENT; s_room_game = 0x12345678u; s_room_gen++;   /* back to the first: read anew (one is kept); */
    frames(120);                                                   /* the card silent: said once */
    CHECK_INT(ops(SB_RO_DISC), 3);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0x12345678u, OM_DS_SILENT, 0x12345678u);
    n = s_dk_calls;
    for (k = 0; k < 5; k++) { s_room_gen++; frames(200); }         /* still silent: not said again. The reader is */
    CHECK_INT(ops(SB_RO_DISC), 3);                                 /* asked at the quiet POLLs, never as a press (the */
    CHECK(s_dk_calls > n); CHECK_INT(s_dk_asked, 0);               /* card's own commands are its to hold: idx_hold) */
    s_dk_st = OM_DS_LATER;                                         /* the reader cannot ask yet: nothing said */
    frames(400);
    CHECK_INT(ops(SB_RO_DISC), 3);
    s_dk_st = OM_DS_NOSTAMP;                                       /* the card answers (a disc made before the stamp): */
    frames(200);                                                   /* told by a second op 22, once */
    CHECK_INT(ops(SB_RO_DISC), 4);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0x12345678u, OM_DS_NOSTAMP, 0x12345678u);
    n = s_dk_calls;
    for (k = 0; k < 5; k++) { s_room_gen++; frames(200); }         /* an answer is kept: nothing asked or said again */
    CHECK_INT(ops(SB_RO_DISC), 4); CHECK_INT(s_dk_calls, n);
    s_room_game = 0xAAAA0001u; s_room_gen++;
    frames(120);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0xAAAA0001u, OM_DS_NOSTAMP, 0xAAAA0001u);
    s_dk_st = OM_DS_ABSENT; s_room_game = 0xAAAA0005u; s_room_gen++;   /* a game this card does not have */
    frames(120);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0xAAAA0005u, OM_DS_ABSENT, 0xAAAA0005u);
    CHECK_INT(ops(SB_RO_DISC), 6); CHECK_INT(s_dk_calls, n + 2);
    frames(600);                                                   /* "not on this card" is an answer: not asked again */
    CHECK_INT(ops(SB_RO_DISC), 6); CHECK_INT(s_dk_calls, n + 2);
    s_room_game = 0; s_room_gen++;                                 /* no game: nothing to say */
    frames(120);
    CHECK_INT(ops(SB_RO_DISC), 6); CHECK_INT(s_dk_calls, n + 2);
    s_dk_st = OM_DS_READ; s_room_game = 0xAAAA0005u; s_room_gen++; /* and that game again: asked again */
    frames(120);
    CHECK_INT(ops(SB_RO_DISC), 7); CHECK_INT(s_dk_calls, n + 3);
    s_refuse = SB_E_BAD_BODY; s_refuse_op = SB_RO_DISC;            /* op 22 refused or unanswered: not sent again, */
    s_room_game = 0xAAAA0003u; s_room_gen++;                       /* nothing said on screen, the room stays */
    frames(120);
    CHECK_INT(ops(SB_RO_DISC), 8);
    frames(600);
    CHECK_INT(ops(SB_RO_DISC), 8); CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.dl, OM_DL_NONE);
    s_refuse = 0; s_refuse_op = 0;
    CHECK(s_dos < 32);
}

/* what the card said last is asked again at the next press unless it was read (a stamp, or none): a silent card gets
 * one fresh try a press */
static void disc_asked_again(void)
{
    disc_setup(1);
    s_invited = 1; s_rooms_gen++;
    frames(120);
    om_onui_press(&u, OM_PK_B);
    frames(1);
    s_dk_st = OM_DS_SILENT;
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 0;
    frames(1);
    do_is(s_dos - 1, SB_RO_JOIN, 5, 0, OM_DS_SILENT, 0x12345678u);
    CHECK_INT(s_dk_calls, 1);
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 0;             /* pressed again: asked again */
    frames(1);
    CHECK_INT(s_dk_calls, 2);
    s_dk_st = OM_DS_NOSTAMP;                                       /* the card answers: no stamp there */
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 0;
    frames(1);
    do_is(s_dos - 1, SB_RO_JOIN, 5, 0, OM_DS_NOSTAMP, 0x12345678u);
    CHECK_INT(s_dk_calls, 3);
    s_in_room = 1; s_room_gen++;                                   /* (the helper seats us at this JOIN) */
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 0;             /* that is an answer: kept */
    frames(1);
    do_is(s_dos - 1, SB_RO_JOIN, 5, 0, OM_DS_NOSTAMP, 0x12345678u);
    CHECK_INT(s_dk_calls, 3);
    frames(240);                                                   /* joined with the stamp: the ROOM brings no op 22 */
    CHECK_INT(g.rhandle, 5);
    CHECK_INT(ops(SB_RO_DISC), 0); CHECK_INT(s_dk_calls, 3);
}

/* a card that was silent at the join (the helper was told "the card did not answer"): in the room it is asked again
 * by itself at the quiet POLLs, once a POLL at most, and what it then says is told by one op 22. The helper does not
 * ask again (Rudger's answer 7): without this that player has no seat until the game changes or they press */
static void disc_silent_then_answers(void)
{
    int k, n, p;
    disc_setup(1);
    s_invited = 1; s_rooms_gen++;
    frames(120);
    om_onui_press(&u, OM_PK_B);
    frames(1);
    s_dk_st = OM_DS_SILENT;
    s_in_room = 1; s_room_gen++;                                   /* (the helper lets us in at this JOIN, no seat) */
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 0;
    p = s_polls;
    frames(1);                                                     /* (the press's POLL comes in the same frame: its */
    do_is(s_dos - 1, SB_RO_JOIN, 5, 0, OM_DS_SILENT, 0x12345678u); /* ROOM is ours, and the reader's first turn) */
    CHECK(s_dk_calls >= 1 && s_dk_calls <= 2);
    frames(600);
    CHECK_INT(g.rhandle, 5); CHECK_INT(g.rgame, 0x12345678u);
    CHECK_INT(ops(SB_RO_DISC), 0);                                 /* still silent: nothing more said */
    CHECK(s_dk_calls > 1); CHECK_INT(s_dk_asked, 0);               /* asked by itself, */
    CHECK(s_dk_calls - 1 <= s_polls - p);                          /* a POLL's turn each, not a frame's */
    s_dk_st = OM_DS_LATER;                                         /* the reader cannot ask yet: nothing said */
    frames(400);
    CHECK_INT(ops(SB_RO_DISC), 0);
    s_dk_st = OM_DS_READ;                                          /* the card answers: its stamp, by op 22, once */
    frames(200);
    CHECK_INT(ops(SB_RO_DISC), 1);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0x12345678u, OM_DS_READ, 0x12345678u);
    n = s_dk_calls;
    for (k = 0; k < 5; k++) { s_room_gen++; frames(200); }
    CHECK_INT(ops(SB_RO_DISC), 1); CHECK_INT(s_dk_calls, n);
    s_dk_st = OM_DS_SILENT; s_room_game = 0xAAAA0003u; s_room_gen++;   /* silent for the next game, told so; then out of */
    frames(200);                                                   /* the room: the card is asked for no room's game */
    CHECK_INT(ops(SB_RO_DISC), 2);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0xAAAA0003u, OM_DS_SILENT, 0xAAAA0003u);
    s_in_room = 0; s_room_gen++;
    frames(200);
    CHECK_INT(g.rhandle, 0);
    n = s_dk_calls;
    frames(600);
    CHECK_INT(ops(SB_RO_DISC), 2); CHECK_INT(s_dk_calls, n);
}

/* the card is read only when no reply is due (the UART is polled): a press that needs the read waits for the POLL's
 * answer; a helper without the capability gets the press at once, as before */
static void disc_waits_for_quiet(void)
{
    int cap, k;
    for (cap = 0; cap < 2; cap++) {
        disc_setup(cap);
        s_invited = 1; s_rooms_gen++;
        frames(120);
        om_onui_press(&u, OM_PK_B);
        frames(1);
        k = s_dos;
        s_silent = 1;
        while (!g.due && g_frames < 100000u) frames(1);            /* a POLL's try unanswered */
        CHECK_INT(g.due, 1);
        u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 0;
        s_silent = 0;
        if (cap) {
            om_glue_step(&g, &u, g_frames);                        /* the press's own tick (onnet.c link_pressed) */
            CHECK_INT(s_dk_calls, 0); CHECK_INT(s_dos, k); CHECK_INT(u.act.kind, OM_LA_JOIN);
            frames((int)g_fps + 3);                                /* the POLL's next try answered: the read, then the JOIN */
            CHECK_INT(s_dk_calls, 1); CHECK_INT(s_dos, k + 1);
            do_is(s_dos - 1, SB_RO_JOIN, 5, 0, OM_DS_READ, 0x12345678u);
        } else {
            frames(1);
            CHECK_INT(s_dos, k + 1);
            do_is(s_dos - 1, SB_RO_JOIN, 5, 0, -1, 0);
        }
        CHECK_INT(u.act.kind, OM_LA_NONE);
    }
}

/* our own pick is taken and the ROOM that shows it is lost on the line: the room's game as last read is the old
 * one -- nothing is read or told for it; the ROOM read again shows the game already told */
static void disc_room_answer_lost(void)
{
    int k;
    for (k = 1; k <= 3; k++) {
        disc_setup(1);
        s_in_room = 1; s_room_gen++;
        frames(120);
        CHECK_INT(ops(SB_RO_DISC), 1); CHECK_INT(s_dk_calls, 1);
        u.sc = OM_SC_CHANGE_GAME; u.is_host = 1; u.act.kind = OM_LA_GAMES;
        frames(1);
        s_drop_room = k;
        u.act.kind = OM_LA_SETGAME; u.act.b = 1;
        frames(1);
        do_is(s_dos - 1, SB_RO_GAME, 0, 0xAAAA0001u, OM_DS_READ, 0xAAAA0001u);
        frames(600);
        CHECK_INT(s_drop_room, 0); CHECK_INT(g.rgame, 0xAAAA0001u);
        CHECK_INT(ops(SB_RO_DISC), 1); CHECK_INT(s_dk_calls, 2);
    }
}

/* back in the room after a game the card's games are read on the first quiet frame, after the first ROOM: the
 * reader says "not yet" and nothing is told or settled until it can ask -- then once */
static void disc_not_yet(void)
{
    int k;
    disc_setup(1);
    s_dk_st = OM_DS_LATER;
    s_in_room = 1; s_room_gen++;
    frames(400);
    CHECK_INT(ops(SB_RO_DISC), 0); CHECK_INT(g.rhandle, 5);
    CHECK(s_dk_calls >= 2);                                        /* asked again at each POLL: no card command in it */
    s_dk_st = OM_DS_READ;
    frames(120);
    CHECK_INT(ops(SB_RO_DISC), 1);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0x12345678u, OM_DS_READ, 0x12345678u);
    k = s_dk_calls;
    frames(600);
    CHECK_INT(ops(SB_RO_DISC), 1); CHECK_INT(s_dk_calls, k);
    s_dk_st = OM_DS_LATER;                                         /* a press never waits on it: the join goes with */
    s_invited = 1; s_rooms_gen++;                                  /* "not known yet" (status 3, id 0), and op 22 */
                                                                   /* follows the ROOM */
    frames(120);
    om_onui_press(&u, OM_PK_B);
    frames(1);
    g.dk_id = 0;                                                   /* (nothing kept of the game) */
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 0;
    frames(1);
    do_is(s_dos - 1, SB_RO_JOIN, 5, 0, OM_DS_ABSENT, 0);
}

/* a join told as "not known yet" is not the game told: once the ROOM shows the game, and the reader can ask, the disc
 * goes out by op 22 -- for the same room and game too */
static void disc_join_not_yet(void)
{
    disc_setup(1);
    s_invited = 1; s_rooms_gen++;
    frames(120);
    om_onui_press(&u, OM_PK_B);
    frames(1);
    s_dk_st = OM_DS_LATER;
    s_in_room = 1; s_room_gen++;                                   /* (the helper lets us in at this JOIN) */
    u.act.kind = OM_LA_JOIN; u.act.a = 5; u.act.b = 0;
    frames(1);
    do_is(s_dos - 1, SB_RO_JOIN, 5, 0, OM_DS_ABSENT, 0);
    frames(200);
    CHECK_INT(ops(SB_RO_DISC), 0);                                 /* the reader still cannot ask */
    s_dk_st = OM_DS_READ;
    frames(200);
    CHECK_INT(g.rhandle, 5); CHECK_INT(g.rgame, 0x12345678u);
    CHECK_INT(ops(SB_RO_DISC), 1); CHECK_INT(s_dk_asked, 0);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0x12345678u, OM_DS_READ, 0x12345678u);
    frames(600);
    CHECK_INT(ops(SB_RO_DISC), 1);
}

/* Rudger's numbers under Rudger's names only (online/sbc.h): the glue keeps no names of its own beside them, and the
 * trailer onstamp.h builds is as long as his call's */
static void disc_names(void)
{
#if defined(OM_GLUE_CAP_DISC) || defined(OM_GLUE_RO_DISC)
    CHECK(0);
#else
    CHECK(1);
#endif
    CHECK_INT(SB_CAP_DISC_REPORT, 0x00400000); CHECK_INT(SB_RO_DISC, 22); CHECK_INT(SB_E_DISC, 28);
    CHECK_INT(SB_DISC_REPORT, OM_STAMP_TRAILER);
}

/* refusal 28 (SB_E_DISC: the helper gives no seat, or no join, over a disc; its reason is the room's news line) has
 * its own words, by each way a refusal reaches the screen. RED before: "Not possible right now" */
#define K28 "This room needs matching discs"
static void refused_disc(void)
{
    reset("WARY");
    go_online();
    frames(120);
    s_refuse = SB_E_DISC;                                          /* a JOIN, refused at once */
    press_join(5, "RUDGER");
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.sc, OM_SC_LOBBY);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, K28); CHECK_STR(u.dl_line, "");
    om_onui_press(&u, OM_PK_A);
    s_refuse = 0;
    s_note = SB_E_DISC;                                            /* a JOIN, refused by the host (ROOM's note) */
    u.sel = 1; u.hl.kind = OM_HL_ROOM; u.hl.id = 5; strcpy(u.hl.name, "RUDGER"); u.sc = OM_SC_LOBBY;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);        /* Play */
    CHECK_INT(u.sess.in_room, 1);
    s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 0); CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, K28);
    om_onui_press(&u, OM_PK_A);
    s_note = 0;
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(u.sess.in_room, 1);
    u.sc = OM_SC_ROOM;
    s_refuse = SB_E_DISC;                                          /* a seat, refused: the room stays */
    u.act.kind = OM_LA_SEAT; u.act.a = 0; u.act.b = 0;
    frames(1);
    CHECK_INT(u.sess.in_room, 1); CHECK_INT(u.sc, OM_SC_ROOM);
    CHECK_INT(u.dl, OM_DL_CANT_JOIN); CHECK_STR(u.dl_title, K28);
    om_onui_press(&u, OM_PK_A);
    s_refuse = 27;                                                 /* a number with no words of its own: as before */
    u.act.kind = OM_LA_SEAT; u.act.a = 0; u.act.b = 0;
    frames(1);
    CHECK_STR(u.dl_title, "Not possible right now");
    om_onui_press(&u, OM_PK_A);
    s_refuse = 0;
}

/* a new call (the line lost, redialled): the room it still holds for us is told our disc again, from what was read */
static void disc_new_call(void)
{
    int k;
    disc_setup(1);
    s_in_room = 1; s_room_gen++;
    frames(120);
    CHECK_INT(ops(SB_RO_DISC), 1); CHECK_INT(s_dk_calls, 1);
    s_silent = 1;
    for (k = 0; k < 2000 && u.sess.st != OM_SS_RECONNECTING; k++) frames(1);
    CHECK_INT(u.sess.st, OM_SS_RECONNECTING);
    s_silent = 0;
    frames(200);
    CHECK_INT(g.st, OM_GS_ONLINE); CHECK_INT(g.rhandle, 5);
    CHECK_INT(ops(SB_RO_DISC), 2); CHECK_INT(s_dk_calls, 1);
    do_is(s_dos - 1, SB_RO_DISC, 0, 0x12345678u, OM_DS_READ, 0x12345678u);
}

/* a menu that loads no discs itself: HELLO says so, and no list of games goes out (the helper has its own folder) */
static void no_drive_hello(void)
{
    reset("GARY");
    g.nodrive = 1;
    om_glue_set_my_games(&g, 0, NULL);
    go_online();
    CHECK_INT(g.st, OM_GS_ONLINE);
    CHECK_INT(s_hello[1] << 24 | s_hello[2] << 16 | s_hello[3] << 8 | s_hello[4], OM_GLUE_CAPS & ~SB_CAP_LOADS_DISCS);
    frames(1200);
    CHECK_INT(s_cnt[SB_T_MY_GAMES], 0);
}

/* the helper's games as this console's library and ONLINE.IDX, through the menu's own readers */
static const char *s_hx;
static uint32_t s_hxn;
static int hx_rd(uint32_t off, void *dst, uint32_t len)
{
    CHECK(off + len <= s_hxn);
    memcpy(dst, s_hx + off, len);
    return 0;
}
typedef struct { const om_libidx *l; int n, found; } hx_ctx;
static int hx_one(const om_idx_line *q, void *ctx)
{
    static const uint32_t id[2] = { 0x1CD04323u, 0xFFFFFFFEu };
    static const char *const ti[2] = { "COTTON/BOOMERANG", "ABCDEFGHIJKLMNOPQRSTUVWX" };
    hx_ctx *x = (hx_ctx *)ctx;
    om_lib_entry e;
    uint32_t i;
    CHECK(x->n < 2 && q->id == id[x->n]);
    CHECK_STR(q->display, ti[x->n]);
    for (i = 0; i < x->l->count; i++) {                    /* onnet.c lib_dir */
        om_libidx_entry(x->l, i, &e);
        if (strstr(e.path, q->dir)) { x->found++; CHECK_STR(e.title, q->display); }
    }
    x->n++;
    return 0;
}
static void no_drive_games(void)
{
    static const uint8_t k_alias[33] = "COTTON/BOOMERANGT-9906G";
    om_gamesdb db;
    om_lib_entry e;
    static uint8_t buf[8192] __attribute__((aligned(4)));
    char row[64];
    static om_tree t;
    static om_sortctx s;
    static om_browse b;
    static om_plist none;
    sb_games_t gs;
    om_libidx l;
    hx_ctx x;
    int n, i;
    uint32_t cap;
    memset(&gs, 0, sizeof gs);
    gs.n = 3;
    gs.game[0].id = 0x1CD04323u; gs.game[0].flags = SB_GAME_HERE; strcpy(gs.game[0].title, "COTTON/BOOMERANG");
    gs.game[1].id = 0x11111111u; gs.game[1].flags = SB_GAME_THEIRS; strcpy(gs.game[1].title, "NOT HERE");
    gs.game[2].id = 0xFFFFFFFEu; gs.game[2].flags = SB_GAME_HERE | SB_GAME_PLAYABLE;
    strcpy(gs.game[2].title, "ABCDEFGHIJKLMNOPQRSTUVWX");  /* the longest one */
    memset(&db, 0, sizeof db);
    db.alias = k_alias;
    db.nalias = 1;
    CHECK_INT(n = om_ongames(&gs, &db, buf, sizeof buf, &l, &s_hx, &s_hxn), 2);
    om_libidx_entry(&l, 0, &e);
    CHECK_STR(e.key, "T-9906G");                           /* by the title's first 16 characters */
    om_libidx_entry(&l, 1, &e);
    CHECK_STR(e.key, "");                                  /* a title the database does not know */
    CHECK_INT(om_ongames(&gs, 0, buf, sizeof buf, &l, &s_hx, &s_hxn), 2);
    om_libidx_entry(&l, 0, &e);
    CHECK_STR(e.key, "");
    CHECK_INT(om_ongames(&gs, &db, buf, sizeof buf, &l, &s_hx, &s_hxn), 2);
    memset(&x, 0, sizeof x);
    x.l = &l;
    CHECK_INT(om_idx_scan(hx_rd, s_hxn, 0, 0, hx_one, &x), 0);
    CHECK_INT(x.n, 2); CHECK_INT(x.found, 2);
    CHECK_INT(om_tree_build(&t, &l), OM_OK);
    om_plist_init(&none, OM_FAVS_MAX);
    om_sortctx_build(&s, &l, NULL);
    om_browse_init(&b, &t, &l, &s, NULL, &none, &none);
    b.online = 1;
    om_browse_refresh(&b);
    CHECK_INT(om_browse_games(&b), 2);
    CHECK(om_browse_in_aether(&b, 0) && om_browse_in_aether(&b, 1));
    CHECK_INT(om_browse_open_bucket(&b, OM_BK_AETHER), 1);
    CHECK_INT(b.n, 2);
    for (i = 0; i < 2; i++) {                              /* the rows: the titles, sorted (folders.c game_title) */
        uint16_t e = om_browse_selected(&b)->idx;
        snprintf(row, sizeof row, "%.*s", (int)om_sortkey_len(&s, e), s.key[e].title);
        CHECK_STR(row, i ? "COTTON BOOMERANG" : "ABCDEFGHIJKLMNOPQRSTUVWX");
        om_browse_move(&b, 1);
    }
    /* a full list of the longest titles stays inside the size it asks for, and a smaller buffer is refused */
    gs.n = SB_MAX_GAMES;
    for (i = 0; i < SB_MAX_GAMES; i++) { gs.game[i] = gs.game[2]; gs.game[i].id = 0xFFFFFF00u + (uint32_t)i; }
    gs.game[2] = gs.game[0];
    for (cap = 0; cap <= sizeof buf; cap += 4) {
        memset(buf, 0xA5, sizeof buf);
        n = om_ongames(&gs, &db, buf, cap, &l, &s_hx, &s_hxn);
        for (i = (int)cap; i < (int)sizeof buf && buf[i] == 0xA5; i++) ;
        CHECK_INT(i, (int)sizeof buf);
        if (n >= 0) { CHECK_INT(n, SB_MAX_GAMES); CHECK((const uint8_t *)s_hx + s_hxn <= buf + cap); }
    }
    printf("DBG %d games: %u B of 8192\n", SB_MAX_GAMES, (unsigned)((const uint8_t *)s_hx + s_hxn - buf));
    CHECK_INT(n, SB_MAX_GAMES);
}

int main(void)
{
    remove_and_play();
    remove_gone_already();
    remove_replaced();
    remove_refused();
    asks_the_host();
    disc_presses(0);
    disc_presses(1);
    disc_presses(2);
    disc_game_changes();
    disc_asked_again();
    disc_silent_then_answers();
    disc_waits_for_quiet();
    disc_room_answer_lost();
    disc_not_yet();
    disc_new_call();
    disc_join_not_yet();
    disc_names();
    refused_disc();
    browse_then_classic();
    lists_from_the_helper();
    browse_sends_nothing();
    browse_then_leave_unanswered();
    browse_then_call_lost();
    browse_then_start();
    browse_then_out_of_the_room();
    at_waits();
    host_online();
    host_reconnect();
    new_room_rejoin();
    sd_hold();
    invites_said();
    change_game();
    left_and_refused();
    load_ends_count();
    touched_poll();
    helper_countdown();
    countdown();
    back_no_hold();
    ready_op();
    lobby_self_and_ready();
    idle_is_in_the_lobby();
    every_where_has_its_place();
    room_rows_carry_state();
    CHECK_STR(OM_GLUE_CODE, "7926");                               /* the helper's number: room -1, shared with switchboard */
    idx_stream();
    my_games();
    my_games_unread();
    my_games_page_lost();
    quiet();
    translate();
    connect();
    failures();
    rooms();
    link_lost();
    stepping();
    prelaunch();
    reattach();
    reattach_divisor();
    back_to_room();
    room_news();
    library_launch();
    library_launch_in_a_room();
    keep_on_exit();
    load_outside_room();
    redial_while_the_room_loads();
    pick_lobby_outside_room();
    debug_mode();
    lost_call_in_room_then_load();
    helper_restart_call_kept_room_gone();
    lost_call_room_held();
    leave_unanswered();
    leave_ok_lost();
    leave_unanswered_then_redial();
    leave_unanswered_then_join();
    left_then_lost_join_rows();
    left_then_lost_create();
    left_then_join_answered();
    join_unanswered();
    rejoin_within_window();
    poll_never_waits();
    cut_answers();
    dead_line_redial();
    ordinary_traffic();
    load_without_room();
    leaver_and_lost_room();
    rejoin_only_when_idle();
    roster_held();
    roster_old_helper();
    roster_pages();
    roster_five_rows();
    no_drive_hello();
    no_drive_games();
    return th_done("test_onnet");
}
