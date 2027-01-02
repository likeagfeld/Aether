/* menu/app/onglue.c -- the link to the helper, a step a frame (onglue.h): the modem, the dial, HELLO, then a POLL every
 * two seconds; and a launch's hand-over. BSD-3-Clause. */
#include "onglueparts.h"
#include <string.h>
#include "linkspeed.h"
#include <saturn_io/net.h>                              /* saturn_io_write_raw */

#define REATTACH_QUIET (g_fps * OM_GLUE_REATTACH_QUIET_MS / 1000u)
enum { POLL_NONE, POLL_STATE, POLL_START, POLL_LOAD };  /* sbc_poll_menu's answers */

void om_glue_init(om_glue *g) { memset(g, 0, sizeof *g); }

void om_glue_set_games(om_glue *g, const uint32_t *ids, uint8_t n)
{
    g->ids = ids;
    g->n_ids = n;
}

void om_glue_set_my_games(om_glue *g, uint8_t n, const char *(*at)(int i, uint32_t *id))
{
    g->my_games_n = n;
    g->my_games_at = at;
}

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

#define BACK_LONG_S 5u
int om_glue_coming_back(const om_glue *g, uint32_t frame, const char **wait)
{
    int looking = g->stage == OM_GS_MODEM && !g->no_reattach;
    *wait = "";
    if (!g->back || (!looking && !(g->kept && (g->stage == OM_GS_HELLO || (g->stage == OM_GS_ONLINE && g->first))))) return 0;
    if (frame - g->connect_from > g_fps * BACK_LONG_S)
        *wait = g->stage == OM_GS_ONLINE ? "Looking for your room\xE2\x80\xA6" : "Waiting for your DreamPi or PC\xE2\x80\xA6";
    return 1;
}

int om_glue_quiet(const om_glue *g) { return g->stage == OM_GS_OFF || (g->stage >= OM_GS_NAME && !g->due); }
int om_glue_sd_hold(const om_glue *g) { return g->stage != OM_GS_OFF && g->due; }

void ui_event(om_onui *ui, uint8_t kind, uint8_t step, const char *who)
{
    om_lev event;
    memset(&event, 0, sizeof event);
    event.kind = kind;
    event.step = step;
    if (who) {
        strncpy(event.who, who, 12);
        strncpy(event.room, who, 12);
    }
    om_onui_event(ui, &event);
}

/* --- a step done, a step failed, the call lost --- */
void hang_up(om_glue *g)
{
    modem_hangup();
    g->stage = OM_GS_OFF;
}

static void step_ok(om_glue *g, om_onui *ui, uint8_t step)
{
    if (!g->reconnecting) ui_event(ui, OM_LE_STEP_OK, step, 0);
}

static void step_failed(om_glue *g, om_onui *ui, uint8_t step)
{   /* the checklist shows it; while reconnecting it is the next try (onui counts them too) */
    hang_up(g);
    if (g->debug) {
        g->stage = OM_GS_MODEM;
        return;
    }
    ui_event(ui, OM_LE_STEP_FAIL, step, 0);
    if (g->reconnecting && ++g->tries < OM_RECONNECT_TRIES) g->stage = OM_GS_MODEM;
}

static void link_lost(om_glue *g, om_onui *ui)
{   /* the room was this call's: kept, the new helper's first ROOM would read as leaving it. An owed LEAVE stays owed */
    hang_up(g);
    g->room_handle = 0;
    g->room_game = 0;
    g->told_room = 0;
    if (g->left != OM_GLUE_LEFT_DUE) g->left = 0;
    ui_event(ui, OM_LE_LINK_LOST, 0, 0);
    g->reconnecting = 1;
    g->tries = g->no_reattach = g->misses = 0;
    g->stage = OM_GS_MODEM;
}

/* --- POLL --- */
static void my_games_send(om_glue *g)
{   /* an empty list too: the helper waits for one. A helper that loads discs has its own folder's games: never "none",
     * nor that the card did not answer */
    int its_own = (sbc_helper_caps & SB_CAP_LAUNCH) != 0, sent = 0;
    if (!g->my_games_at || !(sbc_helper_caps & SB_CAP_MENU) || (its_own && !g->my_games_n)) {
        g->my_games_tries = 0;
        return;
    }
    if (!g->my_games_unread) {
        sent = sbc_my_games(1, g->my_games_n, g->my_games_at);
        if (!sent && sbc_error != SB_E_NONE) {          /* a page lost: all of it again */
            g->my_games_tries--;
            return;
        }
    }
    g->my_games_tries = sent || its_own || sbc_my_games_unread() ? 0 : g->my_games_tries - 1u;
}

static void poll_unanswered(om_glue *g, om_onui *ui, uint32_t frame)
{
    if (sbc_error == SB_E_PENDING) g->next_poll = frame;           /* read on next frame */
    else if (sbc_error == SB_E_CALL_ENDED || ++g->misses >= OM_GLUE_MISSES) link_lost(g, ui);
    else g->next_poll = frame + (sbc_error == SB_E_NO_ANSWER ? 1u : 30u);   /* no answer: its tries took their time */
}

static void poll_answered(om_glue *g, uint8_t next_page, uint32_t frame)
{
    uint32_t took = g_frames - sbc_sent;
    char line[LINK_RTT_MAX];
    int n;
    g->rtt = (uint8_t)(took > 255u ? 255u : took);
    if ((n = link_rtt(&g->line, line, g->rtt, g_fps)) != 0) saturn_io_write_raw((const uint8_t *)line, n);
    g->misses = 0;
    g->touched = 0;
    g->page = next_page;
    g->next_poll = frame + (next_page ? 1u : OM_GLUE_POLL);
}

static int load_is_ours(om_glue *g, om_onui *ui, uint32_t frame, uint8_t why)
{   /* a room's LOAD and no room of ours: the ROOM that told us was lost, and while the load stands no STATE has it read
     * again. Read now, but never for a room we left: the helper cannot tell the two apart */
    if (why != OM_GLUE_LOAD_ROOM || g->left == OM_GLUE_LEFT_DUE || !room_read(g, ui, frame)) return 0;
    if (g->first) first_read(g, ui, 1);
    return ui->sess.in_room;
}

static void load_begins(om_glue *g, om_onui *ui, const sb_load_t *load, uint32_t frame)
{
    if (!ui->sess.in_room) {                            /* a room's is sent until the helper has our LEAVE */
        if (load->game == SB_PICK_LOBBY || (g->left && frame - g->left_at < g_fps * OM_GLUE_LEFT_S)) return;
        if (load->why == OM_GLUE_LOAD_OWN) {            /* `sbhelper.py ctl load`: no room, no count */
            g->load = *load;
            g->load_outside = 1;
            return;
        }
        if (!load_is_ours(g, ui, frame, load->why)) return;
    }
    g->load = *load;
    g->load_outside = 0;
    if (g->ms_known || g->counting) count_over(g, ui);
    else count_begin(g, ui, frame);
    ui_event(ui, OM_LE_START, 0, load->title);
}

static void lobby_read(om_glue *g, om_onui *ui, uint32_t frame)
{   /* what STATE says is new. A ROOMS or ROOM left unanswered is read again at the next POLL */
    int starting = 0;
    if ((!(g->have_read & OM_GH_ROOMS) || sbc_rooms_gen != g->rooms_gen) && sbc_rooms(&g->rooms)) {
        g->have_read |= OM_GH_ROOMS;
        g->rooms_gen = sbc_rooms_gen;
        if (!g->first) invites_announce(g, ui);
    }
    if (!(g->have_read & OM_GH_ROOM) || sbc_room_gen != g->room_gen)
        starting = room_read(g, ui, frame) == ROOM_STARTING;
    if (g->first && (g->have_read & OM_GH_ROOM)) first_read(g, ui, starting);
}

static void poll_and_read(om_glue *g, om_onui *ui, uint32_t frame)
{
    sb_start_t start;
    sb_load_t load;
    uint8_t next = 0;
    int answer;
    /* one try before a new POLL, never between a POLL's own tries (sbc would forget its seq), and only while POLLs
     * are answered: on a dead line each try would put the redial off by a second */
    if (g->left == OM_GLUE_LEFT_DUE && !g->due && !g->misses && frame != g->left_at) leave_again(g, frame);
    sbc_nowait = true;
    answer = sbc_poll_menu(&g->state, &start, &load, g->page, g->touched != 0, &next);
    sbc_nowait = false;
    g->due = answer == POLL_NONE && sbc_error == SB_E_PENDING;
    if (answer == POLL_NONE) {
        poll_unanswered(g, ui, frame);
        return;
    }
    poll_answered(g, next, frame);
    if (answer == POLL_LOAD) load_begins(g, ui, &load, frame);
    else if (answer == POLL_STATE) lobby_read(g, ui, frame);
    else ui_event(ui, OM_LE_START, 0, start.name);
}

static void lobby_poll(om_glue *g, om_onui *ui, uint32_t frame)
{   /* one try a call (sbc_step): the screen goes on drawing while the helper is silent */
    sbc_step = true;
    poll_and_read(g, ui, frame);
    sbc_step = false;
    if (g->my_games_tries && g->stage >= OM_GS_NAME && !g->due && !g->misses) my_games_send(g);
    if (g->stage == OM_GS_ONLINE && !g->due && !g->misses) disc_tell(g);
}

/* --- HELLO --- */
static uint32_t hello_caps(const om_glue *g)
{
    uint32_t caps = OM_GLUE_CAPS;
    if (g->nodrive) caps &= ~SB_CAP_LOADS_DISCS;
    if (g->ram4) caps |= SB_CAP_RAM4;
    if (g->debug) caps |= SB_CAP_DEBUG | SB_CAP_UNATTENDED;        /* a test card: never idled out */
    return caps;
}

static int reattach_failed(om_glue *g)
{   /* 1: it was a re-attach's HELLO, and what comes next is set: once more at 14400 (never faster), then a dial */
    if (!g->reattach) return 0;
    if (!g->second_speed && sbc_error != SB_E_CALL_ENDED && modem_div() != LINK_14400 &&
        modem_redivide(LINK_14400) == 0) {
        g->second_speed = 1;
        g->reattach = OM_GR_QUIET;
        g->next_poll = g_frames + REATTACH_QUIET;
        return 1;
    }
    g->reattach = OM_GR_NONE;
    g->no_reattach = 1;
    g->kept = 0;
    modem_drop();
    modem_hangup();
    g->stage = OM_GS_MODEM;
    return 1;
}

static void name_taken(om_glue *g, om_onui *ui)
{   /* the name step, its keyboard starting from the taken name (set after the step's own), then its dialog */
    char taken[OM_NAME_MAX + 1];
    if (g->reconnecting) {
        step_failed(g, ui, OM_STEP_LOBBY);
        return;
    }
    strcpy(taken, ui->me);
    ui->me[0] = 0;
    g->stage = OM_GS_NAME;
    ui_event(ui, OM_LE_STEP_OK, OM_STEP_LOBBY, 0);
    strcpy(ui->edit, taken);
    ui->cur = (uint8_t)strlen(taken);
    ui_event(ui, OM_LE_NAME_TAKEN, 0, 0);
}

static void hello_answered(om_glue *g, om_onui *ui, const char *stored_name)
{
    if (!ui->me[0] && stored_name[0]) strncpy(ui->me, stored_name, OM_NAME_MAX);
    g->my_games_tries = g->nodrive ? 0 : OM_GLUE_LIST_TRIES;
    my_games_send(g);
    g->have_read = 0;
    g->first = ui->sync = 1;
    g->n_inv = 0;
    g->page = 0;
    if (ui->me[0] && !sbc_set_name(ui->me)) {
        name_taken(g, ui);
        return;
    }
    g->stage = ui->me[0] ? OM_GS_ONLINE : OM_GS_NAME;
    if (g->reconnecting) ui_event(ui, OM_LE_RECONNECTED, 0, 0);
    else ui_event(ui, OM_LE_STEP_OK, OM_STEP_LOBBY, 0);
    g->reconnecting = g->tries = 0;
}

static void hello_step(om_glue *g, om_onui *ui)
{
    char name[13];
    bool ok;
    sbc_step = true;                                    /* one try a frame: the connect screen goes on */
    ok = sbc_hello_as(hello_caps(g), 4, 0, OM_GLUE_TITLE, name);
    sbc_step = false;
    g->due = !ok && sbc_error == SB_E_PENDING;
    if (g->due || (!ok && reattach_failed(g))) return;
    if (ok) {
        g->line.n = 0;
        g->line.said = 0;
        modem_report(g->reattach ? (uint8_t)(1u + g->second_speed) : 0u);
    } else
        modem_silent();
    g->reattach = OM_GR_NONE;
    if (ok && (sbc_helper_caps & SB_CAP_ROOMS)) hello_answered(g, ui, name);
    else step_failed(g, ui, OM_STEP_LOBBY);             /* no answer, or a helper too old for rooms */
}

/* --- the frame's step --- */
static void modem_step(om_glue *g, om_onui *ui, uint32_t frame)
{
    int r;
    if (ui->ret) {                                      /* B Stay offline shows first */
        if ((int32_t)(frame - g->connect_from) < 0) return;
        ui->ret = 0;
    }
    if ((r = modem_open()) == MODEM_WAIT) return;
    if (r < 0) {
        step_failed(g, ui, OM_STEP_MODEM);
        return;
    }
    step_ok(g, ui, OM_STEP_MODEM);
    g->stage = OM_GS_DIAL;
    if (r != 1 && !g->back && !g->reconnecting && update_begin()) g->stage = OM_GS_UPDATE;     /* a player's own connect */
    if (r != 1 || g->no_reattach) return;
    g->reattach = OM_GR_QUIET;                          /* a call is up: HELLO on it */
    g->kept = 1;
    g->second_speed = 0;
    g->next_poll = frame + REATTACH_QUIET;
    g->stage = OM_GS_HELLO;
}

static void update_stage(om_glue *g, om_onui *ui)
{   /* the adapter's own update: then the call, or the modem looked for again (the adapter restarted, or is gone) */
    int r = update_step(ui);
    if (r != UPDATE_WAIT) g->stage = r == UPDATE_CALL ? OM_GS_DIAL : OM_GS_MODEM;
}

static void dial_step(om_glue *g, om_onui *ui)
{
    int dialling = g->stage == OM_GS_CALLING, r = dialling ? modem_dial_step() : modem_dial_begin();
    if (r < 0) step_failed(g, ui, OM_STEP_PC);
    else if (r && !dialling) g->stage = OM_GS_CALLING;
    else if (r) {
        step_ok(g, ui, OM_STEP_PC);
        g->stage = OM_GS_HELLO;
    }
}

static void helper_step(om_glue *g, om_onui *ui, uint32_t frame)
{
    static const uint8_t k_marker[8] = { 0xA5, 0xA5, 0xA5, 0xA5, 0xA5, 0xA5, 0xA5, 0xA5 };
    if (g->reattach == OM_GR_QUIET) {
        if ((int32_t)(frame - g->next_poll) < 0) return;
        saturn_io_write_raw(k_marker, 8);
        g->reattach = OM_GR_HELLO;
    }
    hello_step(g, ui);
    if (g->reattach != OM_GR_QUIET) g->next_poll = frame + 1u;     /* the lobby at once */
}

void om_glue_step(om_glue *g, om_onui *ui, uint32_t frame)
{
    if (ui->act.kind != OM_LA_NONE && !disc_wait(g, &ui->act)) act_send(g, ui, frame);
    if (ui->news_n && !ui->dl) ui->news_n--;            /* a box over the room's news stops its clock */
    count_show(g, ui, frame);
    switch (g->stage) {
    case OM_GS_MODEM:   modem_step(g, ui, frame); break;
    case OM_GS_UPDATE:  update_stage(g, ui); break;
    case OM_GS_DIAL:
    case OM_GS_CALLING: dial_step(g, ui); break;
    case OM_GS_HELLO:   helper_step(g, ui, frame); break;
    case OM_GS_NAME:
    case OM_GS_ONLINE:
        if (!player_games_step(g, ui) && (int32_t)(frame - g->next_poll) >= 0) lobby_poll(g, ui, frame);
        break;
    default:            break;
    }
}

/* --- a launch, the way out --- */
uint8_t om_glue_launch_kind(om_glue *g, uint8_t kind, uint32_t id)
{   /* off to another game: not listed in the room, nor in one our LEAVE has not reached yet */
    if (kind != OM_LK_NORMAL || !id || g->stage < OM_GS_NAME) return kind;
    if ((g->room_handle && id != g->room_game) || g->left == OM_GLUE_LEFT_DUE) sbc_room_do(SB_RO_LEAVE, 0, 0);
    g->load.game = id;
    return OM_LK_ROOM;
}

int om_glue_prelaunch(om_glue *g, uint32_t *game)
{   /* never the room's own game with no LOAD: nobody would come back from it */
    int up = 0;
    g->load_outside = 0;
    *game = g->load.game;
    if (g->stage >= OM_GS_NAME && *game) sbc_loading(*game, false);
    if (g->stage >= OM_GS_HELLO) up = modem_handover();
    g->stage = OM_GS_OFF;
    return up;
}

int om_glue_exit(om_glue *g)
{
    if (g->stage < OM_GS_NAME || !(sbc_helper_caps & SB_CAP_KEEP_LINE)) return 0;
    sbc_bye(SB_BYE_KEEP);
    g->stage = OM_GS_OFF;
    return modem_handover();
}

uint16_t om_glue_pad(uint32_t frame)
{   /* smpcpad.h's order is SGL's with its bytes swapped */
    uint16_t pad = sbc_remote_pad(frame);
    return (uint16_t)(pad << 8 | pad >> 8);
}
