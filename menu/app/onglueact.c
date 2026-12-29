/* menu/app/onglueact.c -- onui's requests sent to the helper: the call, the name, and the room operations (ROOM_DO).
 * BSD-3-Clause. */
#include "onglueparts.h"
#include <string.h>

/* our LEAVE, left unanswered (OM_GLUE_LEFT_DUE): 1 once the helper has answered it -- OK, or an error (its "no room":
 * it had the first one) */
int leave_again(om_glue *g, uint32_t frame)
{
    if (sbc_room_do(SB_RO_LEAVE, 0, 0) < 0 && sbc_error >= SB_E_NO_ANSWER) return 0;
    g->left = 1;
    g->left_at = frame;
    return 1;
}

/* onui's request: the call, the name, or a room operation (ROOM_DO); the next POLL comes at once to show its result */
/* the room's one other member (the invited are not in it yet): its place in room.m; -1 none, or more than one */
static int sole_other(const om_onui *ui)
{
    int i, m = -1;
    for (i = 0; i < ui->room.n; i++) {                      /* as om_glue_missing counts them */
        if (!strcmp(ui->room.m[i].name, ui->me) || ui->room.m[i].role == OM_RM_INVITED) continue;
        if (m >= 0) return -1;                             /* two others: one of them, or both */
        m = i;
    }
    return m;
}

void act_send(om_glue *g, om_onui *ui, uint32_t frame)
{
    om_lact req = ui->act;
    const char *b_name = (req.kind == OM_LA_MOVE || req.kind == OM_LA_KICK) && req.b < ui->room.n
        ? ui->room.m[req.b].name : 0;
    int entered = -1; /* a room asked for (onui shows it at once): 1 the helper
                                                            * took it, 0 it did not (refused, or no answer) */
    memset(&ui->act, 0, sizeof ui->act);
    if (req.kind == OM_LA_CONNECT) {
        if (g->stage != OM_GS_OFF) hang_up(g);
        g->stage = OM_GS_MODEM;
        g->reconnecting = g->tries = g->misses = g->no_reattach = 0;
        if (g->my_games_n) g->my_games_unread = 0; /* the player's own connect: the games asked for again */
        return;
    }
    if (req.kind == OM_LA_DISCONNECT) {
        g->back = ui->ret = 0;                              /* B Stay offline: nothing dialled, nothing kept */
        if (g->stage >= OM_GS_HELLO) sbc_bye(0);
        if (g->stage != OM_GS_OFF) hang_up(g);
        return;
    }
    if (g->stage < OM_GS_NAME) return;
    if (g->left == OM_GLUE_LEFT_DUE && (req.kind == OM_LA_CREATE || req.kind == OM_LA_JOIN ||
                                        req.kind == OM_LA_ASKJOIN ||
                                        req.kind == OM_LA_INVITE || (req.kind == OM_LA_ANSWER && req.b)))
        leave_again(g, frame);                             /* a new room: the old one's LEAVE first; unanswered it
                                                            * stays owed, unless the helper takes the new one */
    sbc_error = 0;
    switch (req.kind) {
    case OM_LA_NAME:
        if (!sbc_set_name(ui->me)) { ui_event(ui, OM_LE_NAME_TAKEN, 0, 0); return; }
        if (g->stage == OM_GS_NAME) { g->stage = OM_GS_ONLINE; ui_event(ui, OM_LE_STEP_OK, OM_STEP_NAME, 0); }
        break;
    case OM_LA_CREATE:
        if (g->first) {                                    /* a room made before the call's first room read: ours, not
                                                            * one the helper held (no "Rejoin") */
            g->first = g->back = ui->sync = 0;
            if (g->have_read & OM_GH_ROOMS) invites_announce(g, ui);
        }
        int h = sbc_room_do(SB_RO_CREATE, req.a, 0);         /* OK's arg: the new room's handle */
        if ((entered = h >= 0) != 0) {
            if (g->ids && req.b < g->n_ids)                  /* none: the host picks it */
                room_do_game(g, SB_RO_GAME, 0, g->ids[req.b], (uint8_t)h, g->ids[req.b]);
            if (ui->inv_after) { req.b = (uint8_t)(ui->inv_after - 1u); req.kind = OM_LA_INVITE; } /* then the invite */
        }
        ui->inv_after = 0;
        if (req.kind != OM_LA_INVITE) break;
        /* fall through */
    case OM_LA_INVITE: {                                   /* b: the player's peer idx; what the helper did, said */
        int rc = sbc_room_do(SB_RO_INVITE, (uint8_t)req.b, 0);
        if (rc >= 0) ui_event(ui, OM_LE_INVITED, (uint8_t)(rc == 1), 0);
        if (rc >= 0 && g->left != OM_GLUE_LEFT_DUE) g->left = 0;   /* (from no room: the helper makes ours for it) */
        break;
    }
    case OM_LA_ASKJOIN: {                                  /* the player's room, by its host (else its member) */
        int i;
        for (i = 0; i < g->rooms.n; i++)
            if (g->rooms.room[i].host == (uint8_t)req.b || (g->rooms.room[i].n_idx &&
                                                            g->rooms.room[i].idx[0] == (uint8_t)req.b))
                break;
        if (i < g->rooms.n)
            entered = room_do_game(g, SB_RO_JOIN, g->rooms.room[i].handle, 0, g->rooms.room[i].handle,
                              g->rooms.room[i].game) >= 0;
        else ui_event(ui, OM_LE_LEFT, SB_E_NO_ROOM, 0);
        break;
    }
    case OM_LA_ANSWER: {
        int rc = req.b ? room_do_game(g, SB_RO_ANSWER, g->inv_handle, req.b, g->inv_handle,
                                      listed_room_game(g, g->inv_handle))
                     : sbc_room_do(SB_RO_ANSWER, g->inv_handle, 0);   /* a no joins nothing: the six bytes */
        if (req.b) entered = rc >= 0;                             /* a yes: the inviting room */
        break;
    }
    case OM_LA_LEAVE:                                      /* a start counting: not ours now */
        g->left = sbc_room_do(SB_RO_LEAVE, 0, 0) < 0 && sbc_error >= SB_E_NO_ANSWER ? OM_GLUE_LEFT_DUE : 1;
        count_stop(g, ui);
        g->left_at = frame;
        break;
    case OM_LA_JOIN: entered = room_do_game(g, SB_RO_JOIN, req.a, req.b ? 1u : 0u, req.a,
                                            listed_room_game(g, req.a)) >= 0;
    break;
    case OM_LA_SEAT: sbc_room_do(SB_RO_SEAT, req.a, 0); break;   /* b's low byte: the peer, 0 = this Saturn */
    case OM_LA_MOVE:                                       /* the host's: member b to seat a (none: watching) */
    case OM_LA_KICK: {
        uint8_t peer = b_name ? g->member_idx[req.b] : 0xFFu;      /* the member as the last ROOM had it */
        if (peer == 0xFFu) break;
        if (req.kind == OM_LA_MOVE) sbc_room_do(SB_RO_SEAT, req.a, peer);
        else sbc_room_do(SB_RO_KICK, peer, 0);
        break;
    }
    case OM_LA_START: sbc_room_do(SB_RO_START, 0, 0); break;
    case OM_LA_CANCEL: sbc_room_do(SB_RO_DECIDE, SB_DEC_CANCEL, 0); count_stop(g, ui); break;
    case OM_LA_PRIVATE: sbc_room_do(SB_RO_PRIVATE, req.a, 0); break;
    case OM_LA_DELAY: sbc_room_do(SB_RO_DELAY, req.a, 0); break;
    case OM_LA_PINGS: sbc_room_do(SB_RO_PINGS, req.a, 0); break;
    case OM_LA_GAMES: {                                    /* in a room the helper's GAMES are the room's: HERE ours,
                                                            * PLAYABLE every member's */
        sb_games_t games;
        int i;
        g->n_games = g->n_not_all = 0;
        g->someone_has = 0;
        if (sbc_games(&games)) {
            g->game_id[g->n_games++] = 0;
            for (i = 0; i < games.n && g->n_games < OM_GLUE_GAMES; i++)
                if ((games.game[i].flags & (SB_GAME_HERE | SB_GAME_PLAYABLE)) == (SB_GAME_HERE | SB_GAME_PLAYABLE)) {
                    if (games.game[i].id == g->room_game) g->game_id[0] = g->room_game;
                    else g->game_id[g->n_games++] = games.game[i].id;
                } else if ((games.game[i].flags & SB_GAME_HERE) && g->n_not_all < OM_GLUE_GAMES) {
                    if (games.game[i].flags & SB_GAME_THEIRS) g->someone_has |= 1u << g->n_not_all;
                    g->not_all_id[g->n_not_all++] = games.game[i].id;
                }
        }
        {   /* whom these flags were read with (om_glue_lacker): the one other member, if one */
            int m = sole_other(ui);
            g->flags_among[0] = 0;
            if (m >= 0) strcpy(g->flags_among, ui->room.m[m].name);
        }
        g->games_gen++;
        ui_event(ui, OM_LE_GAMES, g->n_games, 0);
        break;
    }
    case OM_LA_SETGAME:                                    /* the helper moves the seats (set_game) */
        /* the host's yes to "Remove NAME and play it?" (b: the game). The game FIRST: the helper judges on the room
         * as it is now. Only if "not everyone has it" and NAME is the one other member: NAME out, the game again */
        if (req.a) {
            int m;
            if (!req.b) break;
            if (room_do_game(g, SB_RO_GAME, 0, req.b, g->room_handle, req.b) >= 0 || sbc_error != SB_E_NOT_IN_GAME)
                break;
            m = sole_other(ui);
            if (m < 0 || m >= OM_ROOM_SLOTS || strcmp(ui->room.m[m].name, ui->rm) || g->member_idx[m] == 0xFFu) break;
            sbc_error = 0;                                 /* that refusal is answered: only what follows is said */
            if (sbc_room_do(SB_RO_KICK, g->member_idx[m], 0) < 0) break;
            room_do_game(g, SB_RO_GAME, 0, req.b, g->room_handle, req.b);
            break;
        }
        if (req.b && req.b < g->n_games)
            room_do_game(g, SB_RO_GAME, 0, g->game_id[req.b], g->room_handle, g->game_id[req.b]);
        break;
    case OM_LA_WAIT: sbc_room_wait(true); break;
    case OM_LA_UNWAIT: sbc_room_wait(false); break;
    default: return;
    }
    if (entered > 0) g->left = 0; /* the helper took it: our LEAVE is behind it there, so the
                                                            * room it has us in is ours, its LOAD no left room's */
    if (!entered && (!g->room_handle || g->left == OM_GLUE_LEFT_DUE))
        ui_event(ui, OM_LE_LEFT, 0, 0); /* not in the room onui showed: the lobby (a room
                                                            * we do hold: the read below shows it again) */
    /* refused: said, and the room read again (a Start shown at once comes back). A room asked for and no answer: said
     * too, and the read tells what the helper made of it */
    if (sbc_error > 0 && (sbc_error < SB_E_NO_ANSWER || !entered)) {
        ui_event(ui, OM_LE_REFUSED, sbc_error < SB_E_NO_ANSWER ? (uint8_t)sbc_error : 0, 0);
        g->have_read &= (uint8_t)~OM_GH_ROOM;
    }
    g->next_poll = frame;
}

const char *om_glue_missing(const om_glue *g, const om_onui *ui, int k, char *out, uint32_t cap)
{
    int i, n = 0;
    out[0] = 0;
    if (k >= 0 && k < g->n_not_all && !((g->someone_has >> k) & 1u))     /* no THEIRS: none of the others has it */
        for (i = 0; i < ui->room.n && n >= 0; i++) {
            const char *name = ui->room.m[i].name;
            if (!strcmp(name, ui->me) || ui->room.m[i].role == OM_RM_INVITED) continue;
            if (strlen(out) + strlen(name) + 25u > cap) n = -1;   /* too many names for the line */
            else { if (n++) strcat(out, ", "); strcat(out, name); }
        }
    if (n > 0) strcat(out, n > 1 ? " don't have this game" : " doesn't have this game");
    else strcpy(out, k < 0 || k >= g->n_not_all ? "Not available online" : "Not everyone here has this game");
    return out;
}

const char *om_glue_lacker(const om_glue *g, const om_onui *ui, int k)
{
    int m;
    if (!ui->is_host || k < 0 || k >= g->n_not_all || ((g->someone_has >> k) & 1u)) return 0;
    m = sole_other(ui);
    if (m < 0 || strcmp(ui->room.m[m].name, g->flags_among)) return 0;   /* not who the flags were read with */
    return ui->room.m[m].name;
}
