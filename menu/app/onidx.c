/* menu/app/onidx.c -- the card as Online asks it: ONLINE.IDX, TERMS.TXT, and when a card that did not answer
 * may be asked again. BSD-3-Clause. */
#include "onparts.h"
#include <string.h>
#include "art.h"
#include "onterms.h"
#include "satiator.h"
#include "sd.h"

#define IDX_PATH   "/aether/ONLINE.IDX"
#define TERMS_PATH "/aether/TERMS.TXT"

/* --- may the card be asked? --- */
uint32_t g_silent_since, g_next_unasked;
uint8_t g_unanswered, g_players_ask;
static uint32_t s_ask_timeouts;                         /* s_diag.tmo as the player's ask began */

int card_silent(void) { return g_silent_since == s_diag.ok + 1u; }

int card_gap(void) { return g_silent_since && (int32_t)(g_frames - g_next_unasked) < 0; }

int card_hold(void) { return g_unanswered >= OM_IDX_TRIES || card_silent() || card_gap(); }

void card_asked(uint32_t t)
{
    if (s_diag.tmo == t) return;
    g_silent_since = s_diag.ok + 1u;
    if (!g_players_ask && g_unanswered < OM_IDX_TRIES) g_unanswered++;
    g_next_unasked = g_frames + (g_unanswered ? g_unanswered : 1u) * OM_IDX_GAP_S * g_fps;
}

void card_ask_begin(void) { g_silent_since = 0; g_players_ask = 1; s_ask_timeouts = s_diag.tmo; }

int card_ask_end(void)
{
    g_players_ask = 0;
    if (s_diag.tmo != s_ask_timeouts) return 0;
    g_unanswered = 0;
    return 1;
}

/* --- ONLINE.IDX: a scan opens it, reads it in order and lets it go --- */
uint32_t g_idx_size;
const char *g_idx_text;
uint32_t g_idx_text_len;
uint32_t g_once_key;
static uint32_t s_once_end;
static int s_fd = -1;                                   /* the one file open, and where it stands */
static uint32_t s_at;

static int read_on(uint32_t off, void *dst, uint32_t len)
{
    return om_sd_read_seq(s_fd, &s_at, off, dst, len) < 0 ? -1 : 0;
}

int idx_read(uint32_t off, void *dst, uint32_t len)
{
    uint32_t t = s_diag.tmo;
    int r;
    if (card_silent()) return -1;
    if (g_idx_text) { memcpy(dst, g_idx_text + off, len); return 0; }
    if (s_fd < 0) {
        om_art_invalidate();                            /* ART.PAK closed first */
        if ((s_fd = om_sd_open(IDX_PATH)) < 0) { card_asked(t); return -1; }
        s_at = 0;
    }
    r = read_on(off, dst, len);
    card_asked(t);
    return r;
}

void idx_close(void)
{
    if (s_fd >= 0) s_close(s_fd);
    s_fd = -1;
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

int idx_scan(idx_each_fn each, void *ctx)
{
    int r;
    idx_size_read();
    r = g_idx_size ? om_idx_scan(idx_read, g_idx_size, 0, 0, each, ctx) : 0;
    idx_close();
    return r;
}

int idx_scan_asked(idx_each_fn each, void *ctx)
{
    int r;
    card_ask_begin();
    r = idx_scan(each, ctx);
    card_ask_end();
    return r;
}

int idx_scan_once(uint32_t key, idx_each_fn each, void *ctx)
{
    int again = key == g_once_key && (int32_t)(g_frames - s_once_end) < 0;
    g_once_key = key;
    s_once_end = g_frames + OM_IDX_ONCE_S * g_fps;
    return again ? idx_scan(each, ctx) : idx_scan_asked(each, ctx);
}

/* --- TERMS.TXT --- */
void terms_load(uint8_t which)
{
    uint32_t size = 0, t = s_diag.tmo;
    if (card_silent()) return;
    idx_close();
    om_art_invalidate();
    if (om_sd_size(TERMS_PATH, &size) != 0 || (s_fd = om_sd_open(TERMS_PATH)) < 0) size = 0;
    s_at = 0;
    om_terms_load(read_on, size, which);
    card_asked(t);
    idx_close();
}
