/* menu/app/onglue.c -- the link to the helper, a step a frame (onglue.h): the modem, the dial, HELLO, then a POLL every
 * two seconds; and a launch's hand-over. BSD-3-Clause. */
#include "onglueparts.h"
#include <string.h>
#include "linkspeed.h"
#include "nlc.h"
#include <saturn_io/net.h>

void om_glue_init(om_glue *g) { memset(g, 0, sizeof *g); }

void om_glue_set_games(om_glue *g, const uint32_t *ids, uint8_t n) { g->ids = ids; g->n_ids = n; }

void om_glue_set_my_games(om_glue *g, uint8_t n, const char *(*at)(int i, uint32_t *id)) { g->my_games_n = n;
                                                                      g->my_games_at = at; }

void om_glue_my_games_read(om_glue *g, uint8_t n)
{
    if (!g->my_games_unread) return;
    g->my_games_n = n;
    g->my_games_unread = 0;
    g->my_games_tries = OM_GLUE_LIST_TRIES;
}

void om_glue_back(om_glue *g, om_onui *ui, uint32_t frame)
{
    g->back = ui->ret = 1;
    g->connect_from = frame + g_fps * OM_GLUE_BACK_HOLD_S;
}

int om_glue_quiet(const om_glue *g) { return g->stage == OM_GS_OFF || (g->stage >= OM_GS_NAME && !g->due); }

int om_glue_sd_hold(const om_glue *g) { return g->stage != OM_GS_OFF && g->due; }

void ui_event(om_onui *ui, uint8_t kind, uint8_t step, const char *who)
{
    om_lev event;
    memset(&event, 0, sizeof event);
    event.kind = kind;
    event.step = step;
    if (who) { strncpy(event.who, who, 12); strncpy(event.room, who, 12); }
    om_onui_event(ui, &event);
}

void hang_up(om_glue *g)
{
    om_nh_hangup();
    g->stage = OM_GS_OFF;
}

/* a connect step failed: the checklist shows it; while reconnecting, the next try (onui counts them too) */
static void step_failed(om_glue *g, om_onui *ui, uint8_t step)
{
    hang_up(g);
    if (g->debug) { g->stage = OM_GS_MODEM; return; }        /* DEBUG.INI: dialled again, never given up */
    ui_event(ui, OM_LE_STEP_FAIL, step, 0);
    if (g->reconnecting && ++g->tries < OM_RECONNECT_TRIES) g->stage = OM_GS_MODEM;
}

static void link_lost(om_glue *g, om_onui *ui)
{
    hang_up(g);
    g->room_handle = 0;                                        /* the room was this call's: kept, the new helper's first
                                                            * ROOM would read as a "ghost room" leave */
    g->room_game = 0;
    g->told_room = 0;                                           /* the next call's helper is told our disc anew */
    if (g->left != OM_GLUE_LEFT_DUE) g->left = 0;          /* a LEAVE still unanswered goes out on the next call */
    ui_event(ui, OM_LE_LINK_LOST, 0, 0);
    g->reconnecting = 1;
    g->tries = g->no_reattach = g->misses = 0; /* (misses: the new call's own -- an owed LEAVE is its first) */
    g->stage = OM_GS_MODEM;
}

static void step_ok(om_glue *g, om_onui *ui, uint8_t step)
{
    if (!g->reconnecting) ui_event(ui, OM_LE_STEP_OK, step, 0);
}

/* MY_GAMES: the card's games, an empty list too (the helper waits for one), or that the card did not answer. Neither
 * goes to a helper with SB_CAP_LAUNCH, which has its own folder's games */
static void my_games_send(om_glue *g)
{
    int its_own = (sbc_helper_caps & SB_CAP_LAUNCH) != 0, sent = 0;
    if (!g->my_games_at || !(sbc_helper_caps & SB_CAP_MENU) || (its_own && !g->my_games_n)) { g->my_games_tries = 0;
                                                                      return; }
    if (!g->my_games_unread) {
        sent = sbc_my_games(1, g->my_games_n, g->my_games_at);
        if (!sent && sbc_error != SB_E_NONE) { g->my_games_tries--; return; }   /* a page lost: all of it again */
    }
    g->my_games_tries = sent || its_own || sbc_my_games_unread() ? 0 : g->my_games_tries - 1u;
}

static void poll_and_read(om_glue *g, om_onui *ui, uint32_t frame)
{
    sb_start_t start;
    sb_load_t load;
    uint8_t next = 0;
    char line[LINK_RTT_MAX];
    int r, line_len;
    /* one try before a new POLL, never between a POLL's own tries (sbc would forget its seq), and only while POLLs
     * are answered: on a dead line each try would put the redial off by a second */
    if (g->left == OM_GLUE_LEFT_DUE && !g->due && !g->misses && frame != g->left_at)
        leave_again(g, frame);
    sbc_nowait = true;                                     /* the menu draws on until the answer is in */
    r = sbc_poll_menu(&g->state, &start, &load, g->page, g->touched != 0, &next);
    sbc_nowait = false;
    g->due = !r && sbc_error == SB_E_PENDING;
    if (r) g->rtt = (uint8_t)(g_frames - sbc_sent > 255u ? 255u : g_frames - sbc_sent);   /* nlc.h's frame clock */
    if (!r) {
        if (sbc_error == SB_E_PENDING) { g->next_poll = frame; return; }   /* read on next frame */
        if (sbc_error == SB_E_CALL_ENDED || ++g->misses >= OM_GLUE_MISSES) { link_lost(g, ui); return; }
        g->next_poll = frame + (sbc_error == SB_E_NO_ANSWER ? 1u : 30u);   /* again soon; the tries took their time */
        return;
    }
    if ((line_len = link_rtt(&g->line, line, g->rtt, g_fps)) != 0) saturn_io_write_raw((const uint8_t *)line, line_len);
    g->misses = 0;
    g->touched = 0;                                        /* the helper has it */
    g->page = next;
    g->next_poll = frame + (next ? 1u : OM_GLUE_POLL);    /* the rest of the players' pages next frame */
    if (r == 3) {                                          /* LOAD: the room's game, to be mounted */
        if (!ui->sess.in_room) { /* a room's (why 2) is sent until the helper has our LEAVE */
            if (load.game == SB_PICK_LOBBY || (g->left && frame - g->left_at < g_fps * OM_GLUE_LEFT_S)) return;
            if (load.why == OM_GLUE_LOAD_OWN) {
                g->load = load;                            /* ours (`sbhelper.py ctl load`): no room, no count */
                g->load_outside = 1;
                return;
            }
            /* a room's LOAD and no room of ours: the ROOM that told us was lost, and while the load stands no STATE
             * has it read again. Read now, never for a room we left: the helper cannot tell the two apart */
            if (load.why != OM_GLUE_LOAD_ROOM || g->left == OM_GLUE_LEFT_DUE || !room_read(g, ui, frame)) return;
            if (g->first) first_read(g, ui, 1);
            if (!ui->sess.in_room) return;
        }
        g->load = load;
        g->load_outside = 0;
        if (g->ms_known || g->counting) {
            g->counting = 0;
            g->count_end = 0;
            om_onui_count(ui, 0);
        } else
            count_begin(g, ui, frame);
        ui_event(ui, OM_LE_START, 0, load.title);
        return;
    }
    if (r != 1) { ui_event(ui, OM_LE_START, 0, start.name); return; }
    if ((!(g->have_read & OM_GH_ROOMS) || sbc_rooms_gen != g->rooms_gen) && sbc_rooms(&g->rooms)) {
        g->have_read |= OM_GH_ROOMS;
        g->rooms_gen = sbc_rooms_gen;
        if (!g->first) invites_announce(g, ui);
    }
    if (!(g->have_read & OM_GH_ROOM) || sbc_room_gen != g->room_gen) r = room_read(g, ui, frame);
    if (g->first && (g->have_read & OM_GH_ROOM)) first_read(g, ui, r == 2);
}

/* the lobby's reads one try a call (sbc_step): the screen goes on drawing while the helper is silent; a ROOMS or ROOM
 * left unanswered is read again at the next POLL */
static void lobby_poll(om_glue *g, om_onui *ui, uint32_t frame)
{
    sbc_step = true;
    poll_and_read(g, ui, frame);
    sbc_step = false;
    if (g->my_games_tries && g->stage >= OM_GS_NAME && !g->due && !g->misses) my_games_send(g);
    if (g->stage == OM_GS_ONLINE && !g->due && !g->misses) disc_tell(g);
}

static void hello_step(om_glue *g, om_onui *ui)
{
    char name[13];
    bool ok;
    sbc_step = true;                                       /* one try a frame: the connect screen goes on */
    /* a test card: never idled out */
    ok = sbc_hello_as((g->nodrive ? OM_GLUE_CAPS & ~SB_CAP_LOADS_DISCS : OM_GLUE_CAPS) | (g->debug
                                                                      ? SB_CAP_DEBUG | SB_CAP_UNATTENDED : 0u), 4, 0,
                                                                      OM_GLUE_TITLE, name);
    sbc_step = false;
    g->due = !ok && sbc_error == SB_E_PENDING;
    if (g->due) return;                                    /* unanswered: again next frame, its seq kept */
    if (!ok && g->reattach && !g->second_speed && sbc_error != SB_E_CALL_ENDED && om_nh_div() != LINK_14400 &&
        om_nh_redivide(LINK_14400) == 0) {                 /* once more, never at a faster speed */
        g->second_speed = g->reattach = 1;
        g->next_poll = g_frames + g_fps * OM_GLUE_REATTACH_QUIET_MS / 1000u;
        return;
    }
    if (!ok && g->reattach) {
        g->reattach = 0;
        g->no_reattach = 1;
        om_nh_drop();
        om_nh_hangup();
        g->stage = OM_GS_MODEM;
        return;
    }
    if (ok) { g->line.n = 0; g->line.said = 0; }
    if (ok) om_nh_report(g->reattach ? (uint8_t)(1u + g->second_speed) : 0u);
    else om_nh_silent();
    g->reattach = 0;
    if (!ok || !(sbc_helper_caps & SB_CAP_ROOMS)) {
        step_failed(g, ui, OM_STEP_LOBBY);                         /* no answer, or a helper too old for rooms */
        return;
    }
    if (!ui->me[0] && name[0]) strncpy(ui->me, name, OM_NAME_MAX);   /* the name the helper keeps for us */
    g->my_games_tries = g->nodrive ? 0 : OM_GLUE_LIST_TRIES;
    my_games_send(g);
    g->have_read = 0;
    g->first = ui->sync = 1;                                /* onui holds New room / Host online until the first read */
    g->n_inv = 0;
    g->page = 0;
    if (ui->me[0] && !sbc_set_name(ui->me)) {               /* taken: the name step, then its dialog */
        if (g->reconnecting) { step_failed(g, ui, OM_STEP_LOBBY); return; }
        strcpy(name, ui->me);
        ui->me[0] = 0;
        g->stage = OM_GS_NAME;
        ui_event(ui, OM_LE_STEP_OK, OM_STEP_LOBBY, 0);
        strcpy(ui->edit, name);                             /* the keyboard starts from the taken name */
        ui->cur = (uint8_t)strlen(name);
        ui_event(ui, OM_LE_NAME_TAKEN, 0, 0);
        return;
    }
    g->stage = ui->me[0] ? OM_GS_ONLINE : OM_GS_NAME;          /* no name yet: the name step (OM_LA_NAME) */
    if (g->reconnecting) ui_event(ui, OM_LE_RECONNECTED, 0, 0);
    else ui_event(ui, OM_LE_STEP_OK, OM_STEP_LOBBY, 0);
    g->reconnecting = g->tries = 0;
}

void om_glue_step(om_glue *g, om_onui *ui, uint32_t frame)
{
    int r;
    if (ui->act.kind != OM_LA_NONE && !disc_wait(g, &ui->act)) act_send(g, ui, frame);
    if (ui->news_n && !ui->dl) ui->news_n--; /* a box is over the room's news: its seconds start after it */
    if (g->count_end) {                                       /* the start's seconds, from its end (frames) */
        int32_t left = (int32_t)(g->count_end - frame);
        if (left <= 0 && g->ms_known) left = 1;            /* due: "1" until the helper's ROOM says the load began */
        if (left <= 0) g->count_end = 0;
        om_onui_count(ui, left <= 0 ? 0 : (uint8_t)((uint32_t)(left + (int32_t)g_fps - 1) / g_fps));
    }
    switch (g->stage) {
    case OM_GS_MODEM:
        if (ui->ret) {                                      /* back from a room's game: B Stay offline, first */
            if ((int32_t)(frame - g->connect_from) < 0) break;
            ui->ret = 0;
        }
        if ((r = om_nh_modem()) < 0) { step_failed(g, ui, OM_STEP_MODEM); break; }
        step_ok(g, ui, OM_STEP_MODEM);
        g->stage = OM_GS_DIAL;
        if (r == 1 && !g->no_reattach) {
            g->reattach = OM_GR_QUIET;
            g->second_speed = 0;
            g->next_poll = frame + g_fps * OM_GLUE_REATTACH_QUIET_MS / 1000u;   /* the quiet, then the marker */
            g->stage = OM_GS_HELLO;
        }
        break;
    case OM_GS_DIAL:
        if ((r = om_nh_dial_begin()) < 0) { step_failed(g, ui, OM_STEP_PC); break; }
        if (r) g->stage = OM_GS_CALLING;
        break;
    case OM_GS_CALLING:
        if ((r = om_nh_dial_step()) < 0) { step_failed(g, ui, OM_STEP_PC); break; }
        if (!r) break;
        step_ok(g, ui, OM_STEP_PC);
        g->stage = OM_GS_HELLO;
        break;
    case OM_GS_HELLO:
        if (g->reattach == OM_GR_QUIET) {
            static const uint8_t k_a5[8] = { 0xA5, 0xA5, 0xA5, 0xA5, 0xA5, 0xA5, 0xA5, 0xA5 };
            if ((int32_t)(frame - g->next_poll) < 0) break;
            saturn_io_write_raw(k_a5, 8);
            g->reattach = OM_GR_HELLO;
        }
        hello_step(g, ui);
        if (g->reattach != OM_GR_QUIET) g->next_poll = frame + 1u;   /* the lobby at once */
        break;
    case OM_GS_NAME:
    case OM_GS_ONLINE:
        if ((int32_t)(frame - g->next_poll) >= 0) lobby_poll(g, ui, frame);
        break;
    default:
        break;
    }
}

uint8_t om_glue_launch_kind(om_glue *g, uint8_t kind, uint32_t id)
{
    if (kind != OM_LK_NORMAL || !id || g->stage < OM_GS_NAME) return kind;
    /* off to another game: not listed in the room, nor in one our LEAVE has not reached yet (the launch ends the
     * link: its last chance) */
    if ((g->room_handle && id != g->room_game) || g->left == OM_GLUE_LEFT_DUE)
        sbc_room_do(SB_RO_LEAVE, 0, 0);
    g->load.game = id;
    return OM_LK_ROOM;
}

int om_glue_exit(om_glue *g)
{
    if (g->stage < OM_GS_NAME || !(sbc_helper_caps & SB_CAP_KEEP_LINE)) return 0;
    sbc_bye(SB_BYE_KEEP);
    g->stage = OM_GS_OFF;
    return om_nh_handover();
}

uint16_t om_glue_pad(uint32_t frame)
{
    uint16_t pad = sbc_remote_pad(frame);
    return (uint16_t)(pad << 8 | pad >> 8);                   /* smpcpad.h's order is SGL's PER_DGT_* bytes swapped */
}

int om_glue_prelaunch(om_glue *g, uint32_t *game)
{
    int up = 0;
    g->load_outside = 0;
    *game = g->load.game;                                  /* never the room's own: nobody would come back from it */
    if (g->stage >= OM_GS_NAME && *game) sbc_loading(*game, false);
    if (g->stage >= OM_GS_HELLO) up = om_nh_handover();
    g->stage = OM_GS_OFF;
    return up;
}
