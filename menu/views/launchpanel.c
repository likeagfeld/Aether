/* menu/views/launchpanel.c -- the Launch Options panel of a game, and PERGAME.INI under it. BSD-3-Clause. */
#include <string.h>
#include "launchpanel.h"
#include "anim.h"
#include "art.h"
#include "audio.h"
#include "boottime.h"
#include "browse.h"
#include "card.h"
#include "cheatpak.h"
#include "cheats.h"
#include "discset.h"
#include "drive.h"
#include "frame.h"
#include "gamedata.h"
#include "gameid.h"
#include "gamesdb.h"
#include "libidx.h"
#include "loader.h"
#include "loading.h"
#include "menuimg.h"
#include "msgfmt.h"
#include "om_fmt.h"
#include "omlayout.h"
#include "ovdraw.h"
#include "overlay.h"
#include "pergame.h"
#include "popup.h"
#include "prefs.h"
#include "sd.h"
#include "sdwrite.h"
#include "settings.h"
#include "stage.h"
#include "status.h"
#include "sysid.h"
#include "text.h"
#include "tree.h"
#include "uiline.h"
#include "vdp2theme.h"
#include "viewstate.h"
#ifdef OMSAT_FAKECARD
#include "fakesat.h"
#endif

om_pergame g_game_opts;                 /* the panel's game, edited in place by om_overlay_key_game */
char g_opts_gid[OM_GID_MAX];        /* its id (Reset to defaults clears g_game_opts.id) */
static char s_loader_text[40];            /* the Loader row's value */
static om_loader_choice s_auto_loader;      /* what Auto resolves to for it: the launch's own om_loader_pick */
static uint8_t s_auto_loader_known; /* s_auto_loader is known (the panel was opened on the game in the list) */
char g_opts_db_key[17];               /* the game's GAMES.DB key, its CHEATS.PAK row (the editor's) */
static uint8_t s_cheat_flags;            /* its record's OM_CP_G_* (the JHL room: Launch Options' notices) */
uint8_t g_panel_preload;            /* opened on the selected game: LOADBG.BIN is read meanwhile (loading.h) */
uint8_t g_quiet_frames;              /* iterations since the last press while the panel is open */
uint16_t g_panel_idx;               /* the game the panel was opened on (its LW bytes' owner) */

#ifdef OMSAT_FAKECARD
static uint32_t s_open_music_bytes, s_open_underruns;   /* the music's bytes and underruns at the panel's open */
uint32_t g_panel_presses;           /* and the presses the open panel was given (none lost) */
uint32_t panel_read_vbl(void)
{
    static int16_t slow = -1;
    if (slow < 0) slow = (int16_t)om_fakesat_has("aether/FAKESCRIPT.PGLONG");
    return slow ? 8u : PANEL_READ_VBL;
}
#endif

#ifdef OMSAT_FAKECARD
static uint8_t s_open_fd_max;              /* the panel's FDMAX, iterations and V-blanks while it was open */
static uint32_t s_open_frame, s_open_vblank;
#endif

om_ovgame g_panel = { &g_game_opts, s_loader_text, NULL, NULL, 0, 0, 0, 0, 0, 0, 0 };
uint16_t g_disc_opt[OM_DS_OPTS];
uint8_t g_disc_opts;
static uint8_t s_set_total, s_disc_code;   /* s_disc_code: the shown choice as pergame.h's disc value */
static char s_disc_text[24];
uint16_t g_picked_disc = 0xFFFFu; /* the panel's Launch: the disc chosen (launch_selected), else the row's */

static OM_COLD uint8_t disc_code(const om_card *c, uint32_t k)
{   /* option k as pergame.h's disc value: disc number << 4 | its place among that number's images */
    uint32_t d = c->lib.table[32u * g_disc_opt[k] + 0x10], j, a = 0;
    for (j = 0; j < k; j++) a += c->lib.table[32u * g_disc_opt[j] + 0x10] == d;
    return (uint8_t)(d << 4 | (a > 15u ? 15u : a));
}

OM_COLD void panel_disc_text(const om_card *c)
{
    uint8_t v = g_disc_opts ? disc_code(c, g_overlay.dsel) : 0;
    s_disc_code = v;
    g_panel.disc = s_disc_text;
    strcpy(s_disc_text, (v & 15u) ? "< Disc 1 (alt) >" : "< Disc 1 of 9 >");
    s_disc_text[7] = (char)('0' + (v >> 4));
    if (!(v & 15u)) s_disc_text[12] = (char)('0' + s_set_total);
    if (!g_disc_opts) s_disc_text[0] = 0;
}

int stage_busy(void)
{
    return g_overlay.kind == OM_OV_GAME || om_pop_active();   /* a popup runs over OM_LW_STAGE (popup.h) */
}

static OM_COLD void panel_error(const char *what, int rc)
{
    char msg[OM_TOAST_MSG];
    om_msg_rc(msg, sizeof msg, what, om_strerror(rc), rc);
    om_status_show(msg);
    om_sfx(OM_SFX_ERROR);
}

static OM_COLD int read_pergame(uint32_t *len)
{
    int rc = om_sdw_read_file(OM_PATH_PERGAME, (uint8_t *)PERGAME_IN, PERGAME_CAP, len);
    if (rc == OM_SD_NOFILE) { *len = 0; return OM_OK; }
    return rc;
}

OM_COLD void panel_loader_text(void)
{
    if (s_auto_loader_known || g_game_opts.loader != OM_LDR_AUTO)
        om_loader_panel(g_game_opts.loader, &s_auto_loader, s_loader_text, sizeof s_loader_text);
    else
        strcpy(s_loader_text, "Auto");
    /* cheats run under JHL too, but a record whose master is in the game's own code needs CWX -- the Cheats row
     * says so while the loader resolves to JHL */
    {
        uint8_t chosen = g_game_opts.loader != OM_LDR_AUTO ? g_game_opts.loader
                         : s_auto_loader_known ? s_auto_loader.loader : OM_LDR_CWX;
        int jhl = chosen == OM_LDR_JHL;
        int on = (g_game_opts.cheats == OM_PG_ON || (g_game_opts.cheats != OM_PG_OFF && g_prefs.set.cheats))
                 && (!g_panel.ch_ok || g_panel.ch_on);                  /* armed only with a cheat ticked */
        g_panel.ch_notice = (uint8_t)om_cp_notice(s_cheat_flags, jhl, on);
    }
}

/* the panel's In Game Reset switched off because the cheats went on (a key, or the cheat list saved): say so */
OM_COLD void panel_reset_notice(uint8_t before)
{
    if (before != OM_CPN_IGROFF && g_panel.ch_notice == OM_CPN_IGROFF)
        om_status_show(om_ov_igr_note);
}

static OM_COLD void panel_open(const char *gid, const char *seed_title)
{
    uint32_t len = 0;
    int rc = OM_OK;
    om_art_invalidate();                                   /* its fd closed: the stage is ours (the two-files rule) */
    om_pergame_default(&g_game_opts, gid);
    if (gid[0] && (rc = read_pergame(&len)) == OM_OK && (rc = om_pergame_get(PERGAME_IN, len, gid, &g_game_opts)) > 0)
        rc = OM_OK;
    if (rc < 0) {
        om_pergame_default(&g_game_opts, gid);
        panel_error("PER-GAME: PERGAME.INI READ AS EMPTY ", rc);
    }
    if (!g_game_opts.title[0]) { /* written with the first change (the Card Manager shows it) */
        strncpy(g_game_opts.title, seed_title, OM_PG_TITLE_MAX);
        g_game_opts.title[OM_PG_TITLE_MAX] = 0;
    }
    strcpy(g_opts_gid, gid);
    panel_loader_text();
    om_overlay_open_game(&g_overlay, &g_game_opts);
    overlay_slide_in(OM_OV_GAME);
}

/* At the panel's open, and again after the Cheats popup saved CHEATS.PAK (popup_closed). */
OM_COLD void panel_cheat_line(void)
{
    uint32_t on = 0, n = 0;
    int rc = g_opts_db_key[0] ? om_cheats_count(g_opts_db_key, (uint8_t *)PERGAME_OUT, PERGAME_CAP, &on, &n)
                              : OM_E_FIELD;
    s_cheat_flags = rc == 1 ? om_cp_rec_flags((const uint8_t *)PERGAME_OUT) : 0u;
    settle_saves_mode(1);
    g_overlay.defs = (uint8_t)((om_saves_want(g_prefs.set.saves, OM_PG_DEFAULT, 0) ? OM_OVD_SAVES : 0u) |
                          (g_prefs.set.cheats ? OM_OVD_CHEATS : 0u));
    g_panel.ch_ok = (uint8_t)(rc >= 0 || rc == OM_SD_NOFILE);
    g_panel.ch_n = (uint8_t)(rc == 1 ? n : 0u);
    g_panel.ch_on = (uint8_t)(rc == 1 ? on : 0u);
    panel_loader_text();                                  /* the Cheats row's notices follow the record */
}

static OM_COLD void panel_discs(const om_card *c, uint16_t row)
{
    uint32_t discs = 0, k, i, sel = 0;
    uint16_t set = om_discset_id(&c->lib, row);
    g_disc_opts = (uint8_t)om_discset_opts(&c->lib, row, g_disc_opt, OM_DS_OPTS, &discs);
    s_set_total = (uint8_t)discs;
    if (g_disc_opts >= 2 && g_game_opts.disc) {
        for (k = 0; k < g_disc_opts && disc_code(c, k) != g_game_opts.disc; k++) ;
        sel = k < g_disc_opts ? k : 0;
    } else if (g_disc_opts >= 2)
        for (i = 0; i < g_prefs.recent.n; i++)
            if (om_discset_id(&c->lib, g_prefs.recent.idx[i]) == set) {
                for (k = 0; k < g_disc_opts && g_disc_opt[k] != g_prefs.recent.idx[i]; k++) ;
                if (k < g_disc_opts) sel = k;
                break;
            }
    if (g_disc_opts < 2) g_disc_opts = 0;
    om_overlay_game_discs(&g_overlay, &g_game_opts, g_disc_opts, (uint8_t)sel);
    panel_disc_text(c);
}

/* the panel's header after "Launch Options": a set's "N discs · " first (the header is about 100 px: a name after it
 * fades out at the edge, the count never does), then the game's name */
static OM_COLD void panel_header(const char *title, uint32_t discs)
{
    char h[OM_PG_TITLE_MAX + 16];
    h[0] = 0;
    if (discs >= 2) {
        strcpy(h, "N discs" OM_SEP_DOT);
        h[0] = (char)('0' + discs);
    }
    strcat(h, title);
    om_ovdraw_game_title(h, marquee_on(1));
}

/* 0 = not a game. */
OM_COLD int panel_open_selected(const om_card *c, const om_card_bufs *bufs)
{
    const om_item *it = om_browse_selected(&g_list);
    const om_sysid *ip;
    om_lib_entry e;
    om_game gm;
    char gid[OM_GID_MAX], title[OM_PG_TITLE_MAX + 1];
    int have;
    if (!it || it->kind != OM_IT_GAME)
        return 0;
    om_art_invalidate();   /* an art job's file closed before read_game_gid may open the image (two-files rule) */
    have = game_lookup(c, it->idx, &e, &gm);
    ip = read_game_gid(c, &e, it->idx, gid);
    if (!ip && DRIVE_CAN(OM_DRV_READS)) om_status_show("DISC HEADER UNREADABLE: LAUNCH ONLY");
    game_title(c, it->idx, &e, have ? &gm : NULL, title, sizeof title);
    s_auto_loader = om_loader_pick(OM_LDR_AUTO, g_prefs.set.loader,
                               om_loader_set_hint(om_loader_db_hint(&c->db, !c->db_rc, e.key,
                                                                    ip ? ip->area_flags : e.area),
                                                  OM_LIB_SET(e.flags) != 0),   /* a set with no hint: JHL */
                               OM_CWX_AVAILABLE);
    s_auto_loader_known = 1;
    memcpy(g_opts_db_key, e.key, sizeof g_opts_db_key - 1);
    g_opts_db_key[sizeof g_opts_db_key - 1] = 0;
    s_cheat_flags = 0;                                  /* panel_cheat_line sets it from this game's record */
    g_panel.aonline = (uint8_t)om_browse_room_only(&g_list, it->idx, ip ? ip->product : NULL);
    g_panel.only = !DRIVE_CAN(OM_DRV_STARTS);
    /* the panel's static Pad row, whatever pad is connected -- unknown (NULL) if this key has no compat row */
    {
        const char *note = NULL;
        uint8_t cf = 0;
        compat_note(c, e.key, ip ? ip->area_flags : e.area, &note, &cf);
        g_panel.pad_note = note;
        g_panel.igr_def = (uint8_t)om_igr_want(g_prefs.set.igr, OM_PG_DEFAULT, cf);
    }
    om_sfx(OM_SFX_SELECT);
#ifdef OMSAT_FAKECARD
    if (om_boot_diag()) {   /* the most SD files open at once so far (the two-files rule) */
        char line[41], h[12];
        strcpy(line, "PANEL FDMAX ");
        strcat(line, om_itoa(h, om_fakesat_fd_max()));
        om_text_put(0, 21, line, 40);
        s_open_fd_max = (uint8_t)om_fakesat_fd_max();
        s_open_frame = g_frame;
        s_open_vblank = om_v2_vblanks();
        s_open_music_bytes = om_audio_stream_bytes();
        g_panel_presses = 0;
        s_open_underruns = om_audio_underruns();
    }
#endif
    panel_open(gid, title);
    panel_discs(c, it->idx);
    panel_header(title, s_set_total);
    panel_cheat_line();
    om_loading_preload_early((uint8_t *)bufs->work, (uint32_t)sizeof *bufs->work);
    g_panel_preload = 1;
    g_panel_idx = it->idx;
    return 1;
}

OM_COLD void panel_save(void)
{
    uint32_t len = 0, n = 0;
    int rc;
    if (!g_opts_gid[0] || !DRIVE_CAN(OM_DRV_WRITES)) return; /* no game id (a Disc row's change): nothing to keep */
    if (g_disc_opts && g_game_opts.id[0]) g_game_opts.disc = s_disc_code;
    sd_quiet();                                            /* the music's and any art job's files closed */
    om_loading_preload_pause();
    if ((rc = read_pergame(&len)) != OM_OK) { panel_error("PER-GAME: NOT SAVED ", rc); return; }
    if (om_pergame_count(PERGAME_IN, len) < 0) {               /* corrupt: kept as PERGAME.BAK, then a clean file */
        if ((rc = om_sd_write_buf(OM_PATH_PERGAME_BAK, PERGAME_IN, len)) != 0) {
            panel_error("PER-GAME: BACKUP FAILED ", rc);
            return;
        }
#ifdef OMSAT_FAKECARD
        if (om_boot_diag()) {   /* the backup's bytes, for a byte-exact check against the seed */
            char line[41], h[12];
            uint32_t crc = om_crc32(0, PERGAME_IN, len), i;
            static const char hexd[] = "0123456789ABCDEF";
            strcpy(line, "BAK LEN ");
            strcat(line, om_itoa(h, (int)len));
            strcat(line, " CRC ");
            for (i = 0; i < 8; i++) h[i] = hexd[(crc >> (28 - 4 * i)) & 15];
            h[8] = 0;
            strcat(line, h);
            om_text_put(0, 20, line, 40);
        }
#endif
        len = 0;
    }
    rc = g_game_opts.id[0] ? om_pergame_put(PERGAME_IN, len, &g_game_opts, PERGAME_OUT, OM_PERGAME_MAX_BYTES, &n)
                    : om_pergame_del(PERGAME_IN, len, g_opts_gid, PERGAME_OUT, OM_PERGAME_MAX_BYTES, &n);
    if (rc != OM_OK) { panel_error("PER-GAME: NOT SAVED ", rc); return; }
    if ((rc = om_sd_replace(OM_PATH_PERGAME, PERGAME_OUT, n)) != 0) {
        panel_error("PER-GAME: WRITE FAILED ", rc);
        return;
    }
    om_status_show(g_game_opts.id[0] ? "Per-game options saved" : "Options reset to defaults");
#ifdef OMSAT_FAKECARD
    if (om_boot_diag()) {   /* the fake card's file, for a byte-exact check against omsat.pergame */
        char line[41], h[12];
        uint32_t crc = om_crc32(0, PERGAME_OUT, n), i;
        static const char hexd[] = "0123456789ABCDEF";
        strcpy(line, "PG LEN ");
        strcat(line, om_itoa(h, (int)n));
        strcat(line, " CRC ");
        for (i = 0; i < 8; i++) h[i] = hexd[(crc >> (28 - 4 * i)) & 15];
        h[8] = 0;
        strcat(line, h);
        om_text_put(0, 22, line, 40);          /* row 23 is the audio line (audiomusic.c) */
    }
#endif
}

OM_COLD int panel_after_key(uint8_t kind, int f)
{   /* the game panel's close: its read-ahead paused, its changes saved; returns the flags left */
    if ((f & OM_OV_CLOSED) && kind == OM_OV_GAME) {
#ifdef OMSAT_FAKECARD
        if (om_boot_diag() && g_panel_preload) {   /* the panel's frame rate and read-ahead (KB) */
            char line[41], h[12];
            strcpy(line, "PANEL FDMAX ");
            strcat(line, om_itoa(h, s_open_fd_max));
            strcat(line, " I");
            strcat(line, om_itoa(h, (int)(g_frame - s_open_frame)));
            strcat(line, " V");
            strcat(line, om_itoa(h, (int)(om_v2_vblanks() - s_open_vblank)));
            strcat(line, " K");
            strcat(line, om_itoa(h, (int)(om_loading_preload_have() / 1024u)));
            strcat(line, " P");
            strcat(line, om_itoa(h, (int)g_panel_presses));
            om_text_put(0, 21, line, 40);
            {
                uint32_t vb = om_v2_vblanks() - s_open_vblank, b = om_audio_stream_bytes() - s_open_music_bytes;
                uint32_t r = vb ? b / vb * 60u : 0, u = om_audio_underruns() - s_open_underruns;
                uint32_t a5 = om_audio_min_ahead5();
                strcpy(line, "MUSR ");
                strcat(line, om_itoa(h, (int)r));
                strcat(line, " U");
                strcat(line, om_itoa(h, (int)u));
                strcat(line, " A");
                strcat(line, om_itoa(h, (int)a5));
                strcat(line, u ? " FAIL" : vb < 600u ? " SHORT" : r >= 88200u * 95u / 100u && a5 >= 2u ? " PASS"
                       : " FAIL");
                om_text_put(0, 3, line, 40);
            }
        }
#endif
        om_loading_preload_pause();                        /* its file closed; the bytes stay for the launch */
        g_panel_preload = 0;
        if (f & OM_OV_PGSAVE) panel_save();
    }
    return f;
}
