/* menu/host-tests/fake_onnet.h -- the helper at the other end of the line, for the tests of Aether Online's link
 * (menu/app/onglue*.c): the real client (online/sbc.c) runs over a fake UART. One test includes it. BSD-3-Clause. */
#ifndef FAKE_ONNET_H
#define FAKE_ONNET_H
#include "th.h"
#include <saturn_io/net.h>
#include "anim.h"
#include "nlc.h"
#include "sbframe.h"
#include "onparts.h"
#include "onpick.h"
#include "browse.h"
#include "ongames.h"
#include "onart.h"
#include "ondraw.h"
#include "onstamp.h"
/* a test uses a part of this */
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-variable"
#pragma GCC diagnostic ignored "-Wunused-function"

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

/* the modem (onmodem.h): found or not; the call up after 3 steps, or failing */
static int s_modem = 1, s_call = 1, s_dial_steps, s_hangups, s_dials;
static int s_held;                                             /* a call a disc left up (DCD) when the modem is opened */
static uint32_t s_modem_at;
/* the UART's divisor; a held call's (0: any rate gets through) and what its latch or ONLINE.INI says it is */
static uint8_t s_div = 8, s_lock, s_hint;
static int s_redivs, s_drops, s_reports, s_silents, s_report_tries = -1;
static uint8_t s_redived[4];
static uint32_t s_redived_at;
int modem_open(void)
{
    s_modem_at = g_frames;
    s_div = s_held && s_hint == 4 ? 4 : 8;
    return !s_modem ? -1 : s_held ? 1 : 0;
}
int modem_redivide(uint8_t d) { if (s_redivs < 4) s_redived[s_redivs] = d; s_redivs++; s_div = d; s_redived_at = g_frames; return 0; }
uint8_t modem_div(void) { return s_div; }
void modem_drop(void) { s_drops++; }
void modem_silent(void) { s_silents++; }
void modem_report(uint8_t tries) { s_reports++; s_report_tries = tries; }
static int s_at_wait, s_at_waited;                             /* frames the modem takes to answer AT */
int modem_dial_begin(void)
{
    if (s_at_waited < s_at_wait) { s_at_waited++; return 0; }
    s_at_waited = 0; s_dial_steps = 0; s_dials++;
    return 1;
}
int modem_dial_step(void) { return !s_call ? -1 : ++s_dial_steps >= 3 ? 1 : 0; }
void modem_hangup(void) { s_hangups++; s_held = s_lock = 0; }
static int s_handovers, s_loadings, s_loadings_at_handover;
static uint8_t s_loading[5];                                  /* the last LOADING's body: the game, failed */
int modem_handover(void) { s_handovers++; s_loadings_at_handover = s_loadings; return 1; }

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
static int s_fix = -1;                                           /* ... and Fixed's frames; -1: a helper that takes none */
static int s_default = -1;                                       /* ROOM's default delay mode; -1: an older helper */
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
static int s_invited, s_in_room, s_leo_too;
/* s_two: the room is ours instead -- we host on P1, BEN (peer 7) on P2 while s_ben; a KICK of peer 7 takes him out,
 * and a GAME of s_lack_game is refused with NOT_IN_GAME while he is in (sbhelper.py kick, set_game) */
static int s_two, s_ben;
static const char *s_other = "BEN";                              /* ... or whoever took his place (peer s_other_idx) */
static uint8_t s_other_idx = 7;
static uint32_t s_lack_game;
static int s_state_first, s_first_n, s_room_lost, s_room_qs;   /* a call's first POLL gets STATE; ROOM answers to
                                                                * lose; ROOM?s asked */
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
static uint32_t s_mg_id[128];
static char s_mg_title[128][25];
/* the room's games (sbhelper.py room_rows), paged as games_here.py's page */
typedef struct { uint32_t id; uint8_t fl; const char *t; } fake_gm;
static const fake_gm k_gm[6] = {
    { 0x12345678u, 0x05, "SEGA RALLY" }, { 0xAAAA0001u, 0x05, "DIE HARD ARCADE 2P" },
    { 0xAAAA0002u, 0x01, "WINTER HEAT 4P" }, { 0xAAAA0003u, 0x05, "SATURN BOMBERMAN" },
    { 0xAAAA0004u, 0x03, "DEATH TANK" }, { 0xAAAA0005u, 0x02, "DAYTONA" } };   /* someone else's; not ours */
static const fake_gm *s_gm = k_gm;
static int s_gm_n = 6, s_gm_lose;                              /* s_gm_lose: of its pages past the first, lost on the line */
static uint8_t s_gm_gen = 1, s_gm_moves, s_gm_flags;           /* s_gm_moves: the gen moves on with every page */
/* the lobby's rows (s_nrows > 0), paged 5 at a time as sbhelper.py pages them. A roster client (SB_CAP_ROSTER in its
 * HELLO and our WELCOME) gets the gen after the trailer and a ping per row; its POLL holding s_rgen gets no rows */
static int s_nrows, s_roster_client, s_last_rows, s_load_page1;    /* s_load_page1: a POLL past page 0 gets a LOAD */
static uint8_t s_rgen = 1, s_rgen_after_p0;                        /* the gen moves to s_rgen_after_p0 after page 0 */
static uint16_t s_rping[16];
static char s_rname[16][13];
static uint8_t s_rflags[16];                                   /* a row's SB_R_* toward us */
/* a player's games (GAMES? with their number): s_pg_shared of s_pg_n first, then one of which we have another disc; 23 letters each */
static int s_pg_n, s_pg_shared, s_pg_asks;
static uint8_t s_pg_gen = 1, s_pg_flags, s_pg_from[64], s_pg_who;
static void pg_title(char out[25], int gen, int i) { snprintf(out, 25, "GAME %03u OF LIST %03u WWW", (unsigned)i % 1000u, (unsigned)gen % 1000u); }
static uint8_t s_poll_b[512][3];
static int s_poll_n[512];
/* frames lost on the line: the next s_drop_do ROOM_DOs never reach the helper, the next s_drop_room ROOMs never come
 * back. s_leave_real: a LEAVE that arrives takes us out of the room, as sbhelper.py's leave() does */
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
                r[k + 7] = s_rflags[start + i];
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
        if (s_leo_too) {                                   /* LEO's room 6 before it, the invite to s_invited's or not */
            r[0] = s_rooms_gen; r[1] = r[3] = (uint8_t)(1 + s_invited); r[2] = 0; k = 4;
            r[k++] = 6; r[k++] = SB_RF_INVITED; memset(r + k, 0, 4); k += 4;
            r[k++] = 2; r[k++] = 1; r[k++] = 1; r[k++] = 7; r[k++] = 1; r[k++] = 7;
            k += lenstr(r + k, "LEO");
        } else {
            r[0] = s_rooms_gen; r[1] = (uint8_t)s_invited; r[2] = 0; r[3] = (uint8_t)s_invited; k = 4;
        }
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
                if (s_ms >= 0) { r[k++] = (uint8_t)(s_ms >> 8); r[k++] = (uint8_t)s_ms; }   /* start's ms */
                if (s_ms >= 0 && s_default >= 0) { r[k++] = 0; r[k++] = (uint8_t)s_default; if (s_fix >= 0) r[k++] = (uint8_t)s_fix; }   /* ping limit, default mode, Fixed's frames */
            }
        }
        reply(SB_T_ROOM, seq, r, k);
        break;
    case SB_T_GAMES_Q: {
        int i = b[0];
        if (n == 2) {
            char title[25];
            s_pg_who = b[1]; s_pg_from[s_pg_asks++ % 64] = b[0];
            r[0] = s_pg_gen; r[1] = s_pg_flags; r[2] = (uint8_t)s_pg_n; r[3] = b[0]; r[4] = 0; k = 5;
            for (; i < s_pg_n && k + 30 <= SB_MAX_BODY; i++, r[4]++) {
                pg_title(title, s_pg_gen, i);
                r[k++] = 0; r[k++] = 1; r[k++] = 0; r[k++] = (uint8_t)i;
                r[k++] = i < s_pg_shared ? SB_GAME_THEIRS | SB_GAME_HERE | SB_GAME_PLAYABLE :
                         i == s_pg_shared ? SB_GAME_THEIRS | SB_GAME_OTHER_VERSION : SB_GAME_THEIRS;
                k += lenstr(r + k, title);
            }
            reply(SB_T_GAMES, seq, r, k);
            break;
        }
        if (i && s_gm_lose) { s_gm_lose--; break; }
        r[0] = s_gm_gen; r[1] = s_gm_flags; r[2] = (uint8_t)s_gm_n; r[3] = b[0]; k = 5;   /* gen, flags, total, start, rows */
        s_gm_gen = (uint8_t)(s_gm_gen + s_gm_moves);
        for (; i < s_gm_n && k + 6 + (int)strlen(s_gm[i].t) <= SB_MAX_BODY; i++, r[4]++) {
            r[k++] = (uint8_t)(s_gm[i].id >> 24); r[k++] = (uint8_t)(s_gm[i].id >> 16); r[k++] = (uint8_t)(s_gm[i].id >> 8);
            r[k++] = (uint8_t)s_gm[i].id; r[k++] = s_gm[i].fl; k += lenstr(r + k, s_gm[i].t);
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
        for (i = 0; i < b[4] && at + 5 <= n && s_mg_n < 128; i++) {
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

static void (*s_at_line)(const uint8_t *, int);                /* the AT lines before a call (test_onupdate.c) */
#ifndef OM_TEST_UPDATE
int update_begin(void) { return 0; }
int update_step(om_onui *ui) { (void)ui; return UPDATE_CALL; }
#endif
int saturn_io_write_raw(const uint8_t *buf, int len)
{
    int i;
    if (s_at_line && (buf[0] == 'A' || buf[0] == '\r')) { s_at_line(buf, len); return len; }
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
#ifndef OM_TEST_CACHE                          /* test_onfulllist.c has the real oncache.c */
/* the card's games: Winter Heat, Death Tank, Sega Rally, Die Hard Arcade, Bomberman, and one no list names */
uint32_t g_cache_id[OM_GLUE_GAMES] = { 0xAAAA0002u, 0xAAAA0004u, 0x12345678u, 0xAAAA0001u, 0xAAAA0003u, 0xAAAA0009u };
uint16_t g_cache_lib[OM_GLUE_GAMES] = { 100, 101, 102, 103, 104, 105 };
uint8_t g_cache_has[OM_GLUE_GAMES], g_cache_n = 6, g_cache_ok = 1;
#endif

static int s_connects;                         /* frames that began with onui's CONNECT request (a player's press) */
static void frames(int n)
{
    while (n-- > 0) { s_step_at = ++g_frames; s_connects += u.act.kind == OM_LA_CONNECT; om_glue_step(&g, &u, g_frames); }
}

static void reset(const char *name)
{
    s_rx_at = s_rx_n = 0; s_silent = s_taken = 0; s_modem = s_call = 1; s_polls = s_dos = s_byes = 0;
    s_invited = s_in_room = s_leo_too = 0; s_hangups = s_dials = 0; s_load = 0; s_load_why = 2; s_load_game = 0x12345678u; s_bye_reason = 0xFFu; s_pad_due = 0;
    memset(s_loading, 0, sizeof s_loading);
    s_handovers = s_loadings = s_loadings_at_handover = 0;
    s_held = s_hello_any = s_a5 = 0; s_nsent = 0; s_at_wait = s_at_waited = 0;
    s_div = 8; s_lock = s_hint = 0; s_redivs = s_drops = s_reports = s_silents = 0; s_report_tries = -1;
    s_caps = SB_CAPS | SB_CAP_MENU | SB_CAP_ROOMS | SB_CAP_ROOM_STATUS;
    memset(s_rflags, 0, sizeof s_rflags); s_pg_n = s_pg_shared = s_pg_asks = 0; s_pg_gen = 1; s_pg_flags = 0;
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

/* a silent helper holds the menu's frame for one try (g_fps frames) at most, not the request's every try; the next
 * frame resends the same frame with its seq, and the request fails when its tries run out */
static int step_frames(void)
{
    uint32_t f0 = g_frames;
    frames(1);
    return (int)(g_frames - f0);
}

/* before LAUNCHER.BIN's body is read, LOADING names the game starting (the helper's LOAD, or the disc from the
 * library; none: no LOADING, or the helper would hold our seat), and only then the UART is let go, the call up */
static uint32_t loading_game(void)
{
    return (uint32_t)s_loading[0] << 24 | (uint32_t)s_loading[1] << 16 | (uint32_t)s_loading[2] << 8 | s_loading[3];
}


/* --- a Leave that got no answer ---------------------------------------------------------------------------- */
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

/* --- a new room asked for while the Leave is still unanswered, and that lost too ---------------------------- */
static void press_join(uint8_t handle, const char *host)
{
    u.sel = 1; u.hl.kind = OM_HL_ROOM; u.hl.id = handle; u.hl.flags = 0; strcpy(u.hl.name, host); u.sc = OM_SC_LOBBY;
    om_onui_press(&u, OM_PK_A); om_onui_press(&u, OM_PK_A);        /* the room in the list, then Play */
    frames(1);
}

/* a redial finds us in a room the helper held. Its game already starting (the ROOM's phase loading or waiting, or a
 * LOAD standing): no question, the room, then the load. No game starting: "Rejoin?" is asked */
static void redial(int phase, int ms)
{
    reset("WARY");
    s_in_room = 1; s_room_gen++; s_phase = phase;
    s_ready_tail = ms >= 0; s_ms = ms;
    go_online();
    frames(10);
    CHECK_INT(u.sess.in_room, 1);
}
static void hl(uint8_t kind, uint8_t id, uint8_t fl, const char *name)
{
    memset(&u.hl, 0, sizeof u.hl);
    u.hl.kind = kind; u.hl.id = id; u.hl.flags = fl; strcpy(u.hl.name, name);
}

/* what the screens' lists get of the helper's STATE and ROOMS (onlobbyfill.c), and Change game's A on a game not
 * everyone has (onpicker.c), over this test's link, screens and titles */
extern om_glue g_on_link __attribute__((alias("g")));
extern om_onui g_on_ui __attribute__((alias("u")));
om_odlobby g_on_lobby;
om_onart g_covers;
uint8_t g_n_online = 3, g_title_missing;
uint32_t g_title_asked;
uint16_t modem_bps(void) { return 14400; }
const char *title_of(uint32_t id, int ask) { (void)ask; return id == 0x12345678u ? "Sega Rally" : ""; }
static char s_toast[OM_TOAST_MSG];
void om_status_show(const char *s) { strncpy(s_toast, s, sizeof s_toast - 1); }

#pragma GCC diagnostic pop
#endif
