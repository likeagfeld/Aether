/* menu/src/overlay.h -- the Start (settings) and Z (filter) overlays as a portable state machine; the view maps
 * PER_DGT_* to OM_K_* and draws it (menu/views/ovdraw.c). BSD-3-Clause. */
#ifndef OM_OVERLAY_H
#define OM_OVERLAY_H
#include <stdint.h>
#include "remap.h"
#include "pergame.h"
#include "settings.h"
enum { OM_K_UP = 1, OM_K_DOWN = 2, OM_K_LEFT = 4, OM_K_RIGHT = 8, OM_K_A = 16, OM_K_B = 32, OM_K_Z = 64, OM_K_START = 128,
       OM_K_REP = 256 };
/* the physical button (OM_BTN_*) freshly pressed this frame, for the Controls page's binding; never a held repeat */
#define OM_K_BTN(b)    ((uint16_t)(((b) + 1u) << 9))
#define OM_K_BTN_OF(k) ((int)(((k) >> 9) & 15u) - 1)
enum { OM_OV_NONE, OM_OV_SETTINGS, OM_OV_FILTER, OM_OV_GAME };
enum { OM_OVR_THEME, OM_OVR_CLOCK, OM_OVR_MUSIC, OM_OVR_SFX, OM_OVR_ANIM, OM_OVR_SAFE, OM_OVR_LOADER,
       OM_OVR_IGR, OM_OVR_SAVES, OM_OVR_SAVEMGR, OM_OVR_RESELECT, OM_OVR_SAVER, OM_OVR_CONTROLS,
       OM_OVR_ABOUT, OM_OVR_COUNT };
/* Launch is row 0, so A on a game opens straight onto "start it now"; a second A there returns
 * OM_OV_LAUNCH. */
enum { OM_OGR_LAUNCH, OM_OGR_DISC, OM_OGR_LOADER, OM_OGR_SAVES, OM_OGR_SLOT, OM_OGR_SAVEMGR, OM_OGR_CHEATS, OM_OGR_IGR,
       OM_OGR_PAD, OM_OGR_RESET, OM_OGR_COUNT };
/* the Filter's rows: the genre, then a row a region in GAMES.DB's bit order (J T U E B) */
enum { OM_FLR_GENRE, OM_FLR_REGION, OM_FLR_COUNT = OM_FLR_REGION + 5 };
enum { OM_OVP_MAIN, OM_OVP_CONTROLS };      /* the settings overlay's two pages */
#define OM_OVC_RESET  (OM_ACT_COUNT - 1)    /* the Controls page's last row, "Reset all" */
#define OM_OVC_COUNT  OM_ACT_COUNT
static inline uint8_t om_ovc_act(uint16_t row) { return (uint8_t)(row < OM_ACT_INFO ? row : row + 1u); }
#define OM_OV_VIS     9     /* rows visible at once (OV_BAR, 14 px each): the whole game panel */
#define OM_OV_CLOSED  1
#define OM_OV_CHANGED 2
#define OM_OV_THEME   4     /* theme selection moved: apply it now */
#define OM_OV_SOUND   8     /* music on/off or volume, or the sfx switch moved: apply it now */
#define OM_OV_ANIM    16    /* anim= moved (full / reduced / off): apply it now */
#define OM_OV_PAD     32    /* the button map changed: rebuild hints and badges */
#define OM_OV_SAFE    64    /* overscan changed: apply now */
#define OM_OV_SAVER   128   /* the saver timeout changed */
#define OM_OV_PGSAVE  512   /* the game panel changed: write PERGAME.INI on close */
#define OM_OV_SAVEMGR 4096  /* Manage saves was chosen: the caller hands off to the save manager (game panel: that game) */
#define OM_OV_ABOUT   8192  /* Settings > About was chosen (A or Right): the caller opens its popup (menu/pop/pabout.h) */
#define OM_OV_LAUNCH  16384 /* the per-game panel's Launch row was chosen (A): the caller starts the game now */
#define OM_OV_CHEATS  32768 /* A on the panel's Cheats row: the caller hands off to the cheat editor */
#define OM_OV_MOVED   1024  /* a binding moved another shown action: o->moved names it */
#define OM_OV_UNBIND  2048  /* a Controls row stopped waiting for its button without binding (Start, the timeout) */
/* bind: a Controls row waits for its button (bindt: vblanks waited); moved: the action a binding swapped away;
 * reset_armed: Reset to defaults was pressed once */
typedef struct { uint8_t kind, reset_armed, dirty, page, armed, defs, dn, dsel, bind, moved; uint16_t row, top, count, bindt;
                 int16_t genre; uint16_t ngenre, theme, ntheme; } om_overlay;   /* dn, dsel: the Disc row's choices; genre: its
                                                                                 * rank among the card's, -1: all */
static inline uint16_t om_ogr(const om_overlay *o, uint16_t row) { return (uint16_t)(!o->dn && row >= OM_OGR_DISC ? row + 1 : row); }
/* the game panel's rows: every one with a Disc row, one fewer without */
static inline uint16_t om_ogr_rows(const om_overlay *o) { return (uint16_t)(o->dn ? OM_OGR_COUNT : OM_OGR_COUNT - 1); }
/* OM_PG_DEFAULT stays the stored "no choice" (PERGAME.INI unchanged); only Reset to defaults goes back to
 * it. defs: the globals, set by the caller after om_overlay_open_game. */
#define OM_OVD_SAVES  1u    /* SETTINGS.INI saves=: on */
#define OM_OVD_CHEATS 2u    /* SETTINGS.INI cheats=: on */
void om_overlay_open(om_overlay *o, uint8_t kind, uint16_t theme, uint16_t ntheme, int16_t genre_rank, uint16_t ngenre);
int om_overlay_key(om_overlay *o, uint16_t keys, om_settings *s);
/* each frame a Controls row waits: vbl vblanks have passed; at limit the wait ends (OM_OV_UNBIND) */
int om_overlay_bind_wait(om_overlay *o, uint16_t vbl, uint16_t limit);
uint16_t om_overlay_bind_btn(const om_overlay *o, uint16_t pressed, uint16_t repeated, const uint16_t mask[OM_BTN_COUNT]);
int om_overlay_bind_tick(om_overlay *o, int was_waiting, uint32_t vb, uint32_t *vb_last, int is_pal);
/* the overlay moved (the view's sound): the wait's clock alone is no change, or a wait sounds every frame */
int om_overlay_changed(const om_overlay *was, const om_overlay *now);
/* The game panel edits the om_pergame the caller holds, and only on an explicit Left / Right / A (never on
 * a cursor move). */
void om_overlay_open_game(om_overlay *o, om_pergame *g);
/* after om_overlay_open_game: n (2..) discs to choose from, sel the shown one; n < 2: no Disc row. A game with no id
 * gets Launch and Disc (nothing remembered) */
void om_overlay_game_discs(om_overlay *o, const om_pergame *g, uint8_t n, uint8_t sel);
int om_overlay_key_game(om_overlay *o, uint16_t keys, om_pergame *g);
/* the held keys (OM_K_*) each frame the panel is open: A arms only once released */
void om_overlay_game_held(om_overlay *o, uint16_t held);
#endif
