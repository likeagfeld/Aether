/* menu/src/overlay.c -- see overlay.h. BSD-3-Clause. */
#include <string.h>
#include "anim.h"
#include "overlay.h"
#include "remap.h"
#include "safearea.h"

void om_overlay_open(om_overlay *o, uint8_t kind, uint16_t theme, uint16_t ntheme, int16_t genre_rank, uint16_t ngenre)
{
    o->kind = kind;
    o->defs = 0;
    o->row = o->top = o->count = 0;
    o->reset_armed = o->dirty = o->dn = o->dsel = o->bind = 0;
    o->bindt = 0;
    o->page = OM_OVP_MAIN;
    o->theme = theme;
    o->ntheme = ntheme ? ntheme : 1;
    o->genre = genre_rank;
    o->ngenre = ngenre;
}

static int close_ov(om_overlay *o)
{
    int f = OM_OV_CLOSED | (o->dirty ? OM_OV_CHANGED : 0);
    o->kind = OM_OV_NONE;
    return f;
}

static void follow(om_overlay *o)
{
    if (o->row < o->top) o->top = o->row;
    if (o->row >= o->top + OM_OV_VIS) o->top = (uint16_t)(o->row - OM_OV_VIS + 1);
}

/* Up/Down in a list of n rows: a fresh press past either end wraps to the other, a held repeat (OM_K_REP) stops there */
static void move_row(om_overlay *o, uint16_t k, uint16_t n)
{
    if (k & OM_K_UP) o->row = o->row ? (uint16_t)(o->row - 1) : (k & OM_K_REP) ? 0 : (uint16_t)(n - 1);
    else if (o->row + 1 < n) o->row++;
    else if (!(k & OM_K_REP)) o->row = 0;
    follow(o);
}

static int unbind(om_overlay *o)
{
    o->bind = 0;
    return OM_OV_UNBIND;
}

/* Back returns to the main page, Start closes */
static int controls_key(om_overlay *o, uint16_t k, om_settings *s)
{
    if (o->bind) {
        int b = OM_K_BTN_OF(k), m;
        if (k & OM_K_START) return unbind(o);
        if (b < 0) return 0;
        o->bind = 0;
        m = om_remap_assign(&s->pad, om_ovc_act(o->row), (uint8_t)b);
        if (m < 0) return 0;                          /* its own button again: nothing moves */
        o->dirty = 1;
        o->moved = (uint8_t)m;
        return OM_OV_PAD | (m != OM_ACT_INFO ? OM_OV_MOVED : 0);
    }
    if (k & OM_K_START) return close_ov(o);
    if (k & OM_K_B) { o->page = OM_OVP_MAIN; o->row = OM_OVR_CONTROLS; o->top = 0; follow(o); return 0; }
    if (k & (OM_K_UP | OM_K_DOWN)) { move_row(o, k, OM_OVC_COUNT); return 0; }
    if (!(k & (OM_K_A | OM_K_RIGHT))) return 0;
    if (o->row == OM_OVC_RESET) {
        om_remap d;
        om_remap_default(&d);
        if (!memcmp(&d, &s->pad, sizeof d)) return 0;
        s->pad = d;
        o->dirty = 1;
        return OM_OV_PAD;
    }
    o->bind = 1;
    o->bindt = 0;
    return 0;
}

int om_overlay_bind_wait(om_overlay *o, uint16_t vbl, uint16_t limit)
{
    if (!o->bind) return 0;
    o->bindt = (uint16_t)(o->bindt + vbl > limit ? limit : o->bindt + vbl);
    return o->bindt >= limit ? unbind(o) : 0;
}

uint16_t om_overlay_bind_btn(const om_overlay *o, uint16_t pressed, uint16_t repeated, const uint16_t mask[OM_BTN_COUNT])
{
    uint16_t fresh = (uint16_t)(pressed & ~repeated);
    uint8_t b;
    for (b = 0; o->page == OM_OVP_CONTROLS && b < OM_BTN_COUNT; b++)
        if (fresh & mask[b]) return OM_K_BTN(b);
    return 0;
}

int om_overlay_bind_tick(om_overlay *o, int was_waiting, uint32_t vb, uint32_t *vb_last, int is_pal)
{
    int f = 0;
    if (!o->bind) return 0;
    if (was_waiting) f = om_overlay_bind_wait(o, (uint16_t)(vb - *vb_last), is_pal ? 250 : 300);
    *vb_last = vb;
    return f;
}

int om_overlay_changed(const om_overlay *was, const om_overlay *now)
{
    om_overlay w = *was;
    w.bindt = now->bindt;
    return memcmp(&w, now, sizeof w) != 0;
}

static int settings_key(om_overlay *o, uint16_t k, om_settings *s)
{
    int step = (k & OM_K_RIGHT) ? 1 : (k & OM_K_LEFT) ? -1 : 0;
    if (o->page == OM_OVP_CONTROLS) return controls_key(o, k, s);
    if (k & (OM_K_B | OM_K_START)) return close_ov(o);
    if (k & (OM_K_UP | OM_K_DOWN)) { move_row(o, k, OM_OVR_COUNT); return 0; }
    if (o->row == OM_OVR_SAVEMGR)                     /* the save manager: runs only when chosen */
        return (k & (OM_K_A | OM_K_RIGHT)) ? OM_OV_SAVEMGR : 0;
    if (o->row == OM_OVR_ABOUT)                            /* About: show the page only when chosen, never dirties */
        return (k & (OM_K_A | OM_K_RIGHT)) ? OM_OV_ABOUT : 0;
    if (o->row == OM_OVR_CONTROLS) {                  /* OK or D-pad right opens the page */
        if (k & (OM_K_A | OM_K_RIGHT)) { o->page = OM_OVP_CONTROLS; o->row = 0; o->top = 0; }
        return 0;
    }
    if (o->row == OM_OVR_RESELECT || o->row == OM_OVR_SAVER) {
        if (!step && !(k & OM_K_A)) return 0;
        o->dirty = 1;
        if (o->row == OM_OVR_RESELECT) { s->reselect = (uint8_t)!s->reselect; return 0; }
        s->saver_min = om_setting_next(OM_SET_SAVER, s->saver_min, step);
        return OM_OV_SAVER;
    }
    if (o->row == OM_OVR_IGR) {                       /* Soft reset On/Off, saved on close */
        if (!step && !(k & OM_K_A)) return 0;
        o->dirty = 1;
        s->igr = (uint8_t)!s->igr;
        return 0;
    }
    if (o->row == OM_OVR_SAVES) {
        if (!step && !(k & OM_K_A)) return 0;
        o->dirty = 1;
        s->saves = (uint8_t)!s->saves;
        if (s->saves_first == OM_SVF_NONE) s->saves_first = OM_SVF_SHARE;
        return 0;
    }
    if (o->row == OM_OVR_SAFE || o->row == OM_OVR_LOADER) {
        if (!step && !(k & OM_K_A)) return 0;
        o->dirty = 1;
        if (o->row == OM_OVR_LOADER) {
            s->loader = (uint8_t)((s->loader + OM_LDR_COUNT + (step < 0 ? -1 : 1)) % OM_LDR_COUNT);
            return 0;
        }
        s->overscan = (uint8_t)((s->overscan + OM_OVS_COUNT + (step < 0 ? -1 : 1)) % OM_OVS_COUNT);
        return OM_OV_SAFE;
    }
    if (o->row == OM_OVR_THEME) {
        if (!step) return 0;
        o->theme = (uint16_t)((o->theme + o->ntheme + (unsigned)step) % o->ntheme);
        o->dirty = 1;
        return OM_OV_THEME;
    }
    if (!step && !(k & OM_K_A)) return 0;
    if (o->row == OM_OVR_MUSIC && !(k & OM_K_A) &&
        ((step > 0 && s->music && s->music_vol >= 10) || (step < 0 && !s->music)))
        return 0;                                      /* Music at the top already, or left while off: no change */
    o->dirty = 1;
    if (o->row == OM_OVR_CLOCK) { s->clock24 = (uint8_t)!s->clock24; return 0; }
    if (o->row == OM_OVR_ANIM) {                       /* L/R cycle, A steps forward: full -> reduced -> off */
        s->anim = (uint8_t)((s->anim + OM_ANIM_COUNT + (step < 0 ? -1 : 1)) % OM_ANIM_COUNT);
        return OM_OV_ANIM;
    }
    if (o->row == OM_OVR_MUSIC) {                      /* one row for on/off and the volume 1..10 */
        if (k & OM_K_A) s->music = (uint8_t)!s->music; /* A toggles */
        else if (step > 0) {                           /* right: on, then louder */
            if (!s->music) s->music = 1;
            else s->music_vol++;
        } else if (s->music_vol > 1)                   /* left: quieter, and off below 1 */
            s->music_vol--;
        else
            s->music = 0;
    } else if (o->row == OM_OVR_SFX)
        s->sfx = (uint8_t)!s->sfx;
    return OM_OV_SOUND;
}

static int filter_key(om_overlay *o, uint16_t k, om_settings *s)
{
    int step = (k & OM_K_RIGHT) ? 1 : (k & OM_K_LEFT) ? -1 : 0;
    if (k & (OM_K_Z | OM_K_B)) return close_ov(o);
    if (k & (OM_K_UP | OM_K_DOWN)) { move_row(o, k, OM_FLR_COUNT); return 0; }
    if (!step && !(k & OM_K_A)) return 0;
    if (o->row == OM_FLR_GENRE) {
        if (!o->ngenre) return 0;
        o->genre = (int16_t)(o->genre + (step < 0 ? -1 : 1));      /* -1 (all), then every rank, round and round */
        if (o->genre >= (int)o->ngenre) o->genre = -1;
        if (o->genre < -1) o->genre = (int16_t)(o->ngenre - 1);
    } else
        s->filter_region = (uint8_t)(s->filter_region ^ (1u << (o->row - OM_FLR_REGION)));
    o->dirty = 1;
    return 0;
}

/* --- the per-game panel ------------------------------------------------------------------------------------------ */
void om_overlay_open_game(om_overlay *o, om_pergame *g)
{
    om_overlay_open(o, OM_OV_GAME, 0, 1, -1, 0);
    o->armed = 0;
    o->count = g->id[0] ? OM_OGR_COUNT - 1 : 1;
}

void om_overlay_game_discs(om_overlay *o, const om_pergame *g, uint8_t n, uint8_t sel)
{
    o->dn = n >= 2 ? n : 0;
    o->dsel = o->dn && sel < n ? sel : 0;
    o->count = g->id[0] ? om_ogr_rows(o) : o->dn ? 2 : 1;
}

void om_overlay_game_held(om_overlay *o, uint16_t held)
{
    if (!(held & OM_K_A)) o->armed = 1;
}

static uint8_t cycle3(uint8_t v, int step) { return (uint8_t)((v % 3u + 3u + (unsigned)step) % 3u); }
/* On <-> Off from the value shown: the game's own choice, else the global default (overlay.h OM_OVD_*) */
static uint8_t flip(uint8_t v, unsigned def_on)
{
    return (uint8_t)(v == OM_PG_ON || (v != OM_PG_OFF && def_on) ? OM_PG_OFF : OM_PG_ON);
}

int om_overlay_key_game(om_overlay *o, uint16_t k, om_pergame *g)
{
    uint16_t r;
    int step = (k & OM_K_RIGHT) ? 1 : (k & OM_K_LEFT) ? -1 : (k & OM_K_A) ? 1 : 0;
    if (o->kind != OM_OV_GAME) return 0;
    if (!o->armed) {                                  /* the opening A (or a read-ahead peek's re-edge of it) */
        k &= (uint16_t)~OM_K_A;
        if (!k) return 0;
        step = (k & OM_K_RIGHT) ? 1 : (k & OM_K_LEFT) ? -1 : 0;
    }
    if (k & (OM_K_B | OM_K_START)) {
        int f = OM_OV_CLOSED | (o->dirty ? OM_OV_PGSAVE : 0);
        o->kind = OM_OV_NONE;
        return f;
    }
    if (k & (OM_K_UP | OM_K_DOWN)) {
        move_row(o, k, o->count);
        o->reset_armed = 0;                                  /* moving away disarms Reset to defaults */
        return 0;
    }
    r = om_ogr(o, o->row);
    if (r == OM_OGR_LAUNCH)                            /* Launch: A starts the game now; Left/Right do nothing */
        return (k & OM_K_A) ? OM_OV_LAUNCH : 0;
    if (r == OM_OGR_CHEATS && (k & OM_K_A))            /* A opens the cheat list; Left/Right cycle */
        return OM_OV_CHEATS;
    if (r == OM_OGR_SAVEMGR)                           /* A opens this game's saves; Left/Right do nothing */
        return (k & OM_K_A) ? OM_OV_SAVEMGR : 0;
    if (!step) return 0;
    switch (r) {
    case OM_OGR_DISC:   o->dsel = (uint8_t)((o->dsel + o->dn + step) % o->dn); break;   /* A steps forward */
    case OM_OGR_LOADER: g->loader = (uint8_t)((g->loader % OM_LDR_COUNT + OM_LDR_COUNT + step) % OM_LDR_COUNT); break;
    case OM_OGR_SAVES:  g->saves = flip(g->saves, o->defs & OM_OVD_SAVES); break;
    case OM_OGR_CHEATS: g->cheats = flip(g->cheats, o->defs & OM_OVD_CHEATS); break;
    case OM_OGR_IGR:    g->igr = cycle3(g->igr, step); break;
    case OM_OGR_PAD:    return 0;                      /* static note: nothing to cycle, never dirties */
    case OM_OGR_SLOT: {                               /* 0, 1 .. 9, Ask, 0 ... */
        int v = g->slot == OM_PG_SLOT_ASK ? 10 : g->slot <= 9 ? g->slot : 0;
        v = (v + 11 + step) % 11;
        g->slot = (uint8_t)(v == 10 ? OM_PG_SLOT_ASK : v);
        break;
    }
    default:                                          /* Reset to defaults: A arms, a second A resets; Left/Right do
                                                       * nothing */
        if (!(k & OM_K_A)) return 0;
        if (!o->reset_armed) { o->reset_armed = 1; return 0; }
        g->id[0] = 0;
        o->dirty = 1;
        o->kind = OM_OV_NONE;
        return OM_OV_CLOSED | OM_OV_PGSAVE;
    }
    o->dirty = 1;
    return 0;
}

int om_overlay_key(om_overlay *o, uint16_t keys, om_settings *s)
{
    if (o->kind == OM_OV_SETTINGS) return settings_key(o, keys, s);
    if (o->kind == OM_OV_FILTER) return filter_key(o, keys, s);
    return 0;
}

