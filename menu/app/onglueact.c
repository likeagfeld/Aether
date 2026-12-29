/* menu/app/onglueact.c -- onui's requests sent to the helper: the call, the name, and the room operations (ROOM_DO).
 * BSD-3-Clause. */
#include "onglueparts.h"
#include <string.h>

/* what became of a room asked for, which onui shows at once */
enum { ENTER_REFUSED, ENTER_TAKEN, ENTER_NONE };        /* REFUSED: or not answered; NONE: none was asked for */
static int entered(int rc) { return rc >= 0 ? ENTER_TAKEN : ENTER_REFUSED; }

/* --- the call --- */
static void act_connect(om_glue *g)
{
    if (g->stage != OM_GS_OFF) hang_up(g);
    g->stage = OM_GS_MODEM;
    g->reconnecting = g->tries = g->misses = g->no_reattach = 0;
    if (g->my_games_n) g->my_games_unread = 0;          /* the player's own connect: the games asked for again */
}

static void act_disconnect(om_glue *g, om_onui *ui)
{
    g->back = ui->ret = 0;
    om_on_via = OM_VIA_NETLINK;                         /* X Use the modem was for this time */
    if (g->stage >= OM_GS_HELLO) sbc_bye(0);
    if (g->stage != OM_GS_OFF) hang_up(g);
}

static int act_name(om_glue *g, om_onui *ui)
{   /* 0: taken */
    if (!sbc_set_name(ui->me)) {
        ui_event(ui, OM_LE_NAME_TAKEN, 0, 0);
        return 0;
    }
    if (g->stage == OM_GS_NAME) {
        g->stage = OM_GS_ONLINE;
        ui_event(ui, OM_LE_STEP_OK, OM_STEP_NAME, 0);
    }
    return 1;
}

/* --- into a room, and out of it --- */
static int leave_send(void) { return sbc_room_do(SB_RO_LEAVE, 0, 0) >= 0 || sbc_error < SB_E_NO_ANSWER; }

void leave_again(om_glue *g, uint32_t frame)
{   /* an error is an answer too: "no room", as it had the first one */
    if (!leave_send()) return;
    g->left = 1;
    g->left_at = frame;
}

static void act_leave(om_glue *g, om_onui *ui, uint32_t frame)
{
    g->left = leave_send() ? 1 : OM_GLUE_LEFT_DUE;
    count_stop(g, ui);
    g->left_at = frame;
}

static void act_invite(om_glue *g, om_onui *ui, uint8_t peer)
{   /* from no room the helper makes ours for it */
    int rc = sbc_room_do(SB_RO_INVITE, peer, 0);
    if (rc < 0) return;
    ui_event(ui, OM_LE_INVITED, (uint8_t)(rc == 1), 0);
    if (g->left != OM_GLUE_LEFT_DUE) g->left = 0;
}

static int act_create(om_glue *g, om_onui *ui, const om_lact *act)
{   /* b: New room's game row; none, the host picks it later */
    int handle, invited = ui->inv_after - 1;
    if (g->first) {                                     /* made before the call's first room read: ours, no "Rejoin" */
        g->first = g->back = ui->sync = 0;
        if (g->have_read & OM_GH_ROOMS) invites_announce(g, ui);
    }
    handle = sbc_room_do(SB_RO_CREATE, act->a, 0);
    ui->inv_after = 0;
    if (handle < 0) return ENTER_REFUSED;
    if (g->ids && act->b < g->n_ids)
        room_do_game(g, SB_RO_GAME, 0, g->ids[act->b], (uint8_t)handle, g->ids[act->b]);
    if (invited >= 0) act_invite(g, ui, (uint8_t)invited);
    return ENTER_TAKEN;
}

static int act_ask_to_join(om_glue *g, om_onui *ui, uint8_t peer)
{   /* that player's room, by its host or else its member */
    int i;
    for (i = 0; i < g->rooms.n; i++) {
        const sb_room_entry_t *room = &g->rooms.room[i];
        if (room->host == peer || (room->n_idx && room->idx[0] == peer))
            return entered(room_do_game(g, SB_RO_JOIN, room->handle, 0, room->handle, room->game));
    }
    ui_event(ui, OM_LE_LEFT, SB_E_NO_ROOM, 0);
    return ENTER_NONE;
}

static int act_answer(om_glue *g, uint8_t handle, uint32_t yes)
{   /* a no joins nothing: no disc is told */
    g->have_read &= (uint8_t)~OM_GH_ROOMS;              /* the rooms are read again: another invite may be next */
    if (yes) return entered(room_do_game(g, SB_RO_ANSWER, handle, yes, handle, listed_room_game(g, handle)));
    sbc_room_do(SB_RO_ANSWER, handle, 0);
    return ENTER_NONE;
}

/* --- the host's --- */
static int sole_other(const om_onui *ui)
{   /* the room's one other member, the invited not counted: its place in room.m; -1: none, or more than one */
    int i, found = -1;
    for (i = 0; i < ui->room.n; i++) {
        if (!strcmp(ui->room.m[i].name, ui->me) || ui->room.m[i].role == OM_RM_INVITED) continue;
        if (found >= 0) return -1;
        found = i;
    }
    return found;
}

static uint8_t member_peer(const om_glue *g, const om_onui *ui, uint32_t member)
{   /* as the last ROOM had it; 0xFF: not known */
    return member < ui->room.n ? g->member_idx[member] : 0xFFu;
}

static void game_set(om_glue *g, uint32_t id) { room_do_game(g, SB_RO_GAME, 0, id, g->room_handle, id); }

static void game_set_removing(om_glue *g, const om_onui *ui, uint32_t id)
{   /* "Remove NAME and play it?", yes. The game first: the helper judges on the room as it is now. Only if not everyone
     * has it and NAME is the one other member: NAME out, then the game again */
    int other;
    if (!id || room_do_game(g, SB_RO_GAME, 0, id, g->room_handle, id) >= 0 || sbc_error != SB_E_NOT_IN_GAME) return;
    other = sole_other(ui);
    if (other < 0 || other >= OM_ROOM_SLOTS || strcmp(ui->room.m[other].name, ui->rm)) return;
    if (g->member_idx[other] == 0xFFu) return;
    sbc_error = 0;                                      /* that refusal is answered: only what follows is said */
    if (sbc_room_do(SB_RO_KICK, g->member_idx[other], 0) >= 0) game_set(g, id);
}

static void games_sort_out(om_glue *g, const sb_games_t *games)
{   /* HERE: we have it; PLAYABLE: everyone has */
    int i;
    g->game_id[g->n_games++] = 0;                       /* the room's own, when it is among them */
    for (i = 0; i < games->n && g->n_games < OM_GLUE_GAMES; i++) {
        const sb_game_t *game = &games->game[i];
        if (!(game->flags & SB_GAME_HERE)) continue;
        if (game->flags & SB_GAME_PLAYABLE) {
            if (game->id == g->room_game) g->game_id[0] = g->room_game;
            else g->game_id[g->n_games++] = game->id;
        } else if (g->n_not_all < OM_GLUE_GAMES) {
            if (game->flags & SB_GAME_THEIRS) g->someone_has |= 1u << g->n_not_all;
            g->not_all_id[g->n_not_all++] = game->id;
        }
    }
}

static void act_games(om_glue *g, om_onui *ui)
{
    sb_games_t games;
    int other;
    g->n_games = g->n_not_all = 0;
    g->someone_has = 0;
    if (sbc_games(&games)) games_sort_out(g, &games);
    other = sole_other(ui);
    g->flags_among[0] = 0;
    if (other >= 0) strcpy(g->flags_among, ui->room.m[other].name);
    g->games_gen++;
    ui_event(ui, OM_LE_GAMES, g->n_games, 0);
}

/* --- a request --- */
static int enters_a_room(const om_lact *act)
{
    return act->kind == OM_LA_CREATE || act->kind == OM_LA_JOIN || act->kind == OM_LA_ASKJOIN ||
           act->kind == OM_LA_INVITE || (act->kind == OM_LA_ANSWER && act->b);
}

static int room_act(om_glue *g, om_onui *ui, const om_lact *act, uint32_t frame)
{   /* ENTER_* */
    uint8_t peer;
    switch (act->kind) {
    case OM_LA_CREATE:  return act_create(g, ui, act);
    case OM_LA_ASKJOIN: return act_ask_to_join(g, ui, (uint8_t)act->b);
    case OM_LA_ANSWER:  return act_answer(g, act->a, act->b);
    case OM_LA_JOIN:    return entered(room_do_game(g, SB_RO_JOIN, act->a, act->b ? 1u : 0u, act->a,
                                                    listed_room_game(g, act->a)));
    case OM_LA_INVITE:  act_invite(g, ui, (uint8_t)act->b); break;
    case OM_LA_LEAVE:   act_leave(g, ui, frame); break;
    case OM_LA_SEAT:    sbc_room_do(SB_RO_SEAT, act->a, 0); break;             /* b, the peer: 0 is this Saturn */
    case OM_LA_MOVE:
        if ((peer = member_peer(g, ui, act->b)) != 0xFFu) sbc_room_do(SB_RO_SEAT, act->a, peer);
        break;
    case OM_LA_KICK:
        if ((peer = member_peer(g, ui, act->b)) != 0xFFu) sbc_room_do(SB_RO_KICK, peer, 0);
        break;
    case OM_LA_START:   sbc_room_do(SB_RO_START, 0, 0); break;
    case OM_LA_CANCEL:  sbc_room_do(SB_RO_DECIDE, SB_DEC_CANCEL, 0); count_stop(g, ui); break;
    case OM_LA_PRIVATE: sbc_room_do(SB_RO_PRIVATE, act->a, 0); break;
    case OM_LA_DELAY:   sbc_room_do(SB_RO_DELAY, act->a, 0); break;
    case OM_LA_PINGS:   sbc_room_do(SB_RO_PINGS, act->a, 0); break;
    case OM_LA_GAMES:   act_games(g, ui); break;
    case OM_LA_SETGAME:
        if (act->a) game_set_removing(g, ui, act->b);
        else if (act->b && act->b < g->n_games) game_set(g, g->game_id[act->b]);
        break;
    case OM_LA_WAIT:    sbc_room_wait(true); break;
    case OM_LA_UNWAIT:  sbc_room_wait(false); break;
    default:            break;
    }
    return ENTER_NONE;
}

static void act_result(om_glue *g, om_onui *ui, int result)
{   /* a refusal is said and the room read again; no answer is said only for a room asked for. Once a room is taken our
     * LEAVE is behind it there, so the room the helper has us in is ours */
    int refused = sbc_error > 0 && sbc_error < SB_E_NO_ANSWER;
    if (result == ENTER_TAKEN) g->left = 0;
    if (result == ENTER_REFUSED && (!g->room_handle || g->left == OM_GLUE_LEFT_DUE)) ui_event(ui, OM_LE_LEFT, 0, 0);
    if (!refused && !(sbc_error > 0 && result == ENTER_REFUSED)) return;
    ui_event(ui, OM_LE_REFUSED, refused ? (uint8_t)sbc_error : 0, 0);
    g->have_read &= (uint8_t)~OM_GH_ROOM;
}

void act_send(om_glue *g, om_onui *ui, uint32_t frame)
{
    om_lact act = ui->act;
    int result = ENTER_NONE;
    memset(&ui->act, 0, sizeof ui->act);
    if (act.kind == OM_LA_CONNECT) act_connect(g);
    else if (act.kind == OM_LA_DISCONNECT) act_disconnect(g, ui);
    if (act.kind == OM_LA_CONNECT || act.kind == OM_LA_DISCONNECT || g->stage < OM_GS_NAME) return;
    if (g->left == OM_GLUE_LEFT_DUE && enters_a_room(&act)) leave_again(g, frame);   /* the old one's LEAVE first */
    sbc_error = 0;
    if (act.kind != OM_LA_NAME) result = room_act(g, ui, &act, frame);
    else if (!act_name(g, ui)) return;
    act_result(g, ui, result);
    g->next_poll = frame;                               /* at once: it shows what came of it */
}

/* --- Change game: who lacks a game --- */
const char *om_glue_missing(const om_glue *g, const om_onui *ui, int k, char *out, uint32_t cap)
{
    static const char k_one[] = " doesn't have this game", k_many[] = " don't have this game";
    int i, n = 0, known = k >= 0 && k < g->n_not_all;
    out[0] = 0;
    for (i = 0; known && !((g->someone_has >> k) & 1u) && i < ui->room.n; i++) {
        const char *name = ui->room.m[i].name;
        if (!strcmp(name, ui->me) || ui->room.m[i].role == OM_RM_INVITED) continue;
        if (strlen(out) + strlen(name) + 25u > cap) {   /* too many names for the line */
            n = 0;
            break;
        }
        if (n++) strcat(out, ", ");
        strcat(out, name);
    }
    if (n) strcat(out, n > 1 ? k_many : k_one);
    else strcpy(out, known ? "Not everyone here has this game" : "Not available online");
    return out;
}

const char *om_glue_lacker(const om_glue *g, const om_onui *ui, int k)
{
    int other;
    if (!ui->is_host || k < 0 || k >= g->n_not_all || ((g->someone_has >> k) & 1u)) return 0;
    other = sole_other(ui);
    if (other < 0 || strcmp(ui->room.m[other].name, g->flags_among)) return 0;
    return ui->room.m[other].name;
}
