/* menu/app/onidx.c -- the card as Online asks it: ONLINE.IDX, TERMS.TXT, and when a card that did not answer
 * may be asked again. BSD-3-Clause. */
#include "onparts.h"
#include <string.h>
#include "art.h"
#include "onglue.h"
#include "onterms.h"
#include "satiator.h"
#include "sd.h"

uint32_t g_idx_size;
const char *g_idx_text;
uint32_t g_idx_text_len;
uint32_t g_silent_since, g_next_unasked;
uint8_t g_unanswered, g_players_ask;
uint32_t g_once_key;
static uint32_t s_once_end;


#define IDX_PATH "/aether/ONLINE.IDX"

static int s_idx_fd = -1;
static uint32_t s_idx_at;                       /* where s_idx_fd is (om_sd_read_seq) */

static uint32_t s_ask_timeouts;                       /* ... s_diag.tmo at its start */

int card_silent(void) { return g_silent_since == s_diag.ok + 1u; }

/* 1: no read that nobody asked for (the games' list, titles, covers). At most OM_IDX_TRIES unanswered a session, and
 * OM_IDX_GAP_S apart, then twice that: a card can answer reads and still stall on every path */
int card_hold(void)
{
    return g_unanswered >= OM_IDX_TRIES || card_silent()
        || (g_silent_since && (int32_t)(g_frames - g_next_unasked) < 0);
}

void card_asked(uint32_t t)           /* t: s_diag.tmo before the command (the card's unanswered ones so far) */
{
    if (s_diag.tmo == t) return;
    g_silent_since = s_diag.ok + 1u;
    if (!g_players_ask && g_unanswered < OM_IDX_TRIES) g_unanswered++;
    g_next_unasked = g_frames + (g_unanswered ? g_unanswered : 1u) * OM_IDX_GAP_S * g_fps;
}

/* a read the player asked for (a press, a room's start) gets one try whatever the card did before: with the music off
 * nothing else asks it. Unanswered, the rest of that ask is refused; not one of the OM_IDX_TRIES */
void card_ask_begin(void) { g_silent_since = 0; g_players_ask = 1; s_ask_timeouts = s_diag.tmo; }

int card_ask_end(void)                /* 1: the card answered all of it */
{
    g_players_ask = 0;
    if (s_diag.tmo != s_ask_timeouts) return 0;
    g_unanswered = 0;
    return 1;
}

int idx_read(uint32_t off, void *dst, uint32_t len)
{
    uint32_t t = s_diag.tmo;
    int r;
    if (card_silent()) return -1;
    if (g_idx_text) { memcpy(dst, g_idx_text + off, len); return 0; }
    if (s_idx_fd < 0) {
        om_art_invalidate();
        if ((s_idx_fd = om_sd_open(IDX_PATH)) < 0) { card_asked(t); return -1; }
        s_idx_at = 0;
    }
    r = om_sd_read_seq(s_idx_fd, &s_idx_at, off, dst, len) < 0 ? -1 : 0;
    card_asked(t);
    return r;
}

void idx_close(void)
{
    if (s_idx_fd >= 0) s_close(s_idx_fd);
    s_idx_fd = -1;
}

void idx_size_read(void)
{
    uint32_t t = s_diag.tmo;
    g_idx_size = 0;
    if (card_silent()) return;
    if (g_idx_text) { g_idx_size = g_idx_text_len; return; }
    om_art_invalidate();
    if (om_sd_size(IDX_PATH, &g_idx_size) != 0) g_idx_size = 0;
    card_asked(t);
}

int idx_scan(int (*each)(const om_idx_line *l, void *ctx), void *ctx)
{
    int r;
    idx_size_read();
    r = g_idx_size ? om_idx_scan(idx_read, g_idx_size, 0, 0, each, ctx) : 0;
    idx_close();
    return r;
}

int idx_scan_asked(int (*each)(const om_idx_line *l, void *ctx), void *ctx)
{
    int r;
    card_ask_begin();
    r = idx_scan(each, ctx);
    card_ask_end();
    return r;
}

int idx_scan_once(uint32_t key, int (*each)(const om_idx_line *l, void *ctx), void *ctx)
{
    int again = key == g_once_key && (int32_t)(g_frames - s_once_end) < 0;
    g_once_key = key;
    s_once_end = g_frames + OM_IDX_ONCE_S * g_fps;
    return again ? idx_scan(each, ctx) : idx_scan_asked(each, ctx);
}

static int terms_read(uint32_t off, void *dst, uint32_t len) { return om_sd_read_seq(s_idx_fd, &s_idx_at, off, dst,
                                                                      len) < 0 ? -1 : 0; }
void terms_load(uint8_t which)
{
    uint32_t size = 0, t = s_diag.tmo;
    if (card_silent()) return;
    idx_close();
    om_art_invalidate();                                /* ART.PAK closed first (idx_read) */
    if (om_sd_size("/aether/TERMS.TXT", &size) != 0 || (s_idx_fd = om_sd_open("/aether/TERMS.TXT")) < 0) size = 0;
    s_idx_at = 0;
    om_terms_load(terms_read, size, which);
    card_asked(t);
    idx_close();
}
