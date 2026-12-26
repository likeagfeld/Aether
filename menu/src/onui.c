/* menu/src/onui.c -- see onui.h. BSD-3-Clause. */
#include "onui.h"
#include "onterms.h"
#include <string.h>

static const om_ongame *s_card;
static uint8_t s_ncard;

void om_onui_set_card(const om_ongame *games, uint8_t n) { s_card = games; s_ncard = n; }
const om_ongame *om_onui_card(uint8_t *n) { *n = s_ncard; return s_card; }

static void copy_name(char *d, const char *s)
{
    uint8_t i = 0;
    while (s[i] && i < OM_NAME_MAX) { d[i] = s[i]; i++; }
    d[i] = 0;
}

void om_onui_init(om_onui *u, const char *name)
{
    memset(u, 0, sizeof *u);
    om_sess_init(&u->sess);
    copy_name(u->me, name);
    u->sc = OM_SC_LIBRARY;
    u->pop_all = 1;
}

static void request(om_onui *u, uint8_t kind, uint8_t a, uint32_t b)
{
    u->act.kind = kind;
    u->act.a = a;
    u->act.b = b;
}

static uint8_t dl_default(uint8_t dl) { return dl == OM_DL_LEAVE_ROOM || dl == OM_DL_HOST_LEAVE || dl == OM_DL_DISCONNECT ||
                                                dl == OM_DL_REMOVE; }   /* on the button that changes nothing */
static int two_buttons(uint8_t dl) { return dl != OM_DL_NAME_TAKEN && dl != OM_DL_CANT_JOIN && dl != OM_DL_HELP &&
                                              dl != OM_DL_ROOM_ACT && dl != OM_DL_CONNTEST && dl != OM_DL_COUNT &&
                                              dl != OM_DL_JOINQ; }

static void dialog(om_onui *u, uint8_t dl, const char *title, const char *line)
{
    u->dl = dl;
    u->dl_sel = dl_default(dl);
    u->dl_title = title;
    u->dl_line = line;
}

static void to_library(om_onui *u)
{
    u->sc = OM_SC_LIBRARY;
    u->sel = 0;
}

static void offline(om_onui *u)
{
    om_sess_disconnect(&u->sess);
    u->is_host = 0;
    u->host = 0;
    to_library(u);
}

static void enter_room(om_onui *u, int host)
{
    u->is_host = (uint8_t)host;
    u->sess.in_room = 1;
    u->sc = OM_SC_ROOM;
    u->sel = 0;
}

static const om_game_rules k_dflt2 = { 2, 2, 1 }, k_nogame = { OM_SEATS_MAX, 2, 1 };   /* the helper's seats */
/* a new room of ours, public, at once: game is a card row, or OM_ONUI_NOGAME (the host picks one in the room) */
static void create_room(om_onui *u, uint8_t game)
{
    u->game = game;
    u->nogame = game >= s_ncard;
    om_room_init(&u->room, u->me, u->nogame ? &k_nogame : &s_card[game].g, 0);
    enter_room(u, 1);
    if (u->inv_after) om_room_invite(&u->room, u->me, u->sent);
    request(u, OM_LA_CREATE, 0, game);
}

static void cat3(char *o, const char *a, const char *b, const char *c)
{   /* into a 48-byte note: a, b, c, cut at its end */
    char *e = o + 47;
    const char *p[3] = { a, b, c };
    int i;
    for (i = 0; i < 3; i++)
        while (*p[i] && o < e) *o++ = *p[i]++;
    *o = 0;
}

static void accept_invite(om_onui *u)
{
    static const om_game_rules dflt = { 2, 2, 1 };   /* replaced by the room's own state (OM_LE_ROOM) */
    om_room_init(&u->room, u->inv, s_ncard ? &s_card[0].g : &dflt, 0);
    om_room_join(&u->room, u->me, 0);
    if (u->badge) u->badge--;
    enter_room(u, 0);
}

static void to(om_onui *u, uint8_t sc, uint8_t sel)
{
    u->sc = sc;
    u->sel = sel;
}

/* A or X on a room (the Rooms list): in at once as a guest or a watcher; the room's own state follows (OM_LE_ROOM) */
static void join(om_onui *u, int watch)
{
    static const om_game_rules dflt = { 2, 2, 1 };
    if (u->hl.flags & OM_HLF_PRIVATE) { dialog(u, OM_DL_CANT_JOIN, "That room is by invite only", ""); return; }
    om_room_init(&u->room, u->hl.name, s_ncard ? &s_card[0].g : &dflt, 0);
    om_room_join(&u->room, u->me, watch);
    enter_room(u, 0);
    request(u, OM_LA_JOIN, u->hl.id, (uint32_t)watch);
}

uint8_t om_onui_card_rows(const om_onui *u, uint8_t out[3])
{   /* F2.b2: in a room, "Ask to join" first; F2.b1: "Invite to my room" while we are in one */
    uint8_t n = 0;
    if (u->card.flags == OM_HLP_ROOM && !u->sess.in_room) out[n++] = OM_PR_ASK;
    out[n++] = OM_PR_NEW;
    if (u->sess.in_room && u->is_host && u->back != OM_SC_ROOM) out[n++] = OM_PR_MINE;
    return n;
}

static void open_card(om_onui *u, uint8_t back)
{
    u->card = u->hl;
    u->back = back;
    to(u, OM_SC_PLAYER, (uint8_t)(u->sess.in_room && (u->is_host || back == OM_SC_ROOM) ? 1 : 0));
}

static void invite(om_onui *u, const om_onhl *p)
{
    om_room_invite(&u->room, u->me, p->name);
    strcpy(u->sent, p->name);
    request(u, OM_LA_INVITE, 0, p->id);
}

static const char *const k_dm[OM_DM_COUNT][2] = { { "Adaptive", "Adaptive delay" }, { "Fixed", "Fixed delay" },
                                                     { "At breaks", "Delay at breaks" },
                                                     { "Per player", "Per player delay" } };
const char *om_onui_dmode_name(uint8_t dmode) { return k_dm[dmode < OM_DM_COUNT ? dmode : 0][0]; }
const char *om_onui_dmode_term(uint8_t dmode) { return k_dm[dmode < OM_DM_COUNT ? dmode : 0][1]; }

void om_onui_invite_toast(const om_onui *u, char *out, unsigned cap)
{
    static const char tail[] = " invites you \xC2\xB7 Aether Online";
    unsigned n = 0, i;
    if (!cap) return;
    for (i = 0; u->inv[i] && i < OM_NAME_MAX && n + 1 < cap; i++) out[n++] = u->inv[i];
    for (i = 0; tail[i] && n + 1 < cap; i++) out[n++] = tail[i];
    out[n] = 0;
}

const char *om_onui_term(const om_onui *u)
{
    int i;
    switch (u->sc) {
    case OM_SC_ROOM:
        if (u->sel == OM_RROW_WAIT) return "Watching";
        if (u->is_host && u->sel == OM_RROW_PRIV) return "Private";
        if (u->is_host && u->sel == OM_RROW_DELAY) return om_onui_dmode_term(u->room.dmode);
        if (u->is_host) return "Host";
        i = om_room_find(&u->room, u->me);
        return i >= 0 && u->room.m[i].role == OM_RM_WATCHER ? "Watching" :
               i >= 0 && u->room.m[i].st == OM_ST_READY ? "Ready" : "Seat";
    case OM_SC_LOBBY:
        return u->hl.kind == OM_HL_PEER ? "Lobby" : u->hl.kind == OM_HL_CLASSIC ? "Classic games" :
               u->hl.kind == OM_HL_ROOM && (u->hl.flags & OM_HLF_PRIVATE) ? "Private" : "Room";
    case OM_SC_PLAYERS: return "Lobby";
    case OM_SC_PLAYER: return "Ping";
    default: return 0;
    }
}

static void connect(om_onui *u)
{
    om_sess_connect(&u->sess);
    request(u, OM_LA_CONNECT, 0, 0);
    u->check_step = OM_STEP_MODEM;
    u->sc = OM_SC_CONNECT;
}

static void host_now(om_onui *u)
{
    u->host = 0;
    create_room(u, u->host_game);
}

static void new_room(om_onui *u)
{
    u->host = 1;
    u->host_game = OM_ONUI_NOGAME;
    if (!u->sync) host_now(u);
}

void om_onui_host(om_onui *u, uint8_t game)
{
    u->host = 1;
    u->host_game = game;
    u->inv_after = 0;
    if (u->sess.st == OM_SS_OFF) connect(u);
    else if (u->sess.st != OM_SS_ONLINE || u->sync) return;   /* once the helper's room is known (om_onui_returned) */
    else if (u->sess.in_room) dialog(u, OM_DL_HOST_LEAVE, u->is_host ? "Leave your room?" : "Leave the room?", "");
    else host_now(u);
}

const char om_onui_keys[] = "1234567890ABCDEFGHIJKLMNOPQRSTUVWXYZ_";
static const uint8_t k_row0[5] = { 0, 10, 20, 30, OM_KEY_LT };   /* each key row's first key */

static void name_open(om_onui *u, const char *name)
{   /* from name, the cursor after it, on A */
    copy_name(u->edit, name);
    u->cur = (uint8_t)strlen(u->edit);
    u->key = 10;
    u->sc = OM_SC_NAME;
    u->sel = 0;
}

static void name_cancel(om_onui *u)
{   /* renaming: back to Online settings; the first time: the call hung up */
    if (u->sess.st == OM_SS_ONLINE) to(u, OM_SC_SETTINGS, 1);
    else { offline(u); request(u, OM_LA_DISCONNECT, 0, 0); }
}

static void key_move(om_onui *u, uint16_t pk)
{   /* the D-pad over the rows (no wrap); < > under 1 2, Delete under 3-6, Done under 7-0 */
    uint8_t r = 0, c, n;
    while (r < 4 && u->key >= k_row0[r + 1]) r++;
    c = (uint8_t)(u->key - k_row0[r]);
    n = (uint8_t)((r < 4 ? k_row0[r + 1] : OM_KEY_N) - k_row0[r]);
    if (r == 4) c = (uint8_t)(c < 2 ? c : c == 2 ? 2 : 6);   /* as a column of the rows above */
    if ((pk & OM_PK_LEFT) && u->key > k_row0[r]) u->key--;
    else if ((pk & OM_PK_RIGHT) && u->key + 1u < k_row0[r] + n) u->key++;
    else if ((pk & OM_PK_UP) && r) {
        r--;
        n = (uint8_t)(k_row0[r + 1] - k_row0[r]);
        u->key = (uint8_t)(k_row0[r] + (c < n ? c : n - 1u));
    } else if ((pk & OM_PK_DOWN) && r < 4)
        u->key = (uint8_t)(r < 3 ? k_row0[r + 1] + (c < (r < 2 ? 10 : 7) ? c : 6) : OM_KEY_LT + (c < 2 ? c : c < 6 ? 2 : 3));
}

static void press_name(om_onui *u, uint16_t pk)
{
    uint8_t n = (uint8_t)strlen(u->edit), k = u->key;
    if (pk & (OM_PK_UP | OM_PK_DOWN | OM_PK_LEFT | OM_PK_RIGHT)) { key_move(u, pk); return; }
    if (pk & OM_PK_X) { name_cancel(u); return; }         /* X, not C: C is often confirm */
    if ((pk & OM_PK_B) && !n) { name_cancel(u); return; }
    if (pk & OM_PK_B) k = OM_KEY_DEL;                      /* the letter before the cursor */
    else if (pk & OM_PK_ST) k = OM_KEY_DONE;
    else if (!(pk & OM_PK_A)) return;
    if (k < OM_KEY_LT) {                                   /* a letter at the cursor */
        if (n >= OM_NAME_MAX) return;
        memmove(u->edit + u->cur + 1, u->edit + u->cur, (size_t)(n - u->cur + 1u));
        u->edit[u->cur++] = om_onui_keys[k];
    } else if (k == OM_KEY_LT) { if (u->cur) u->cur--; }
    else if (k == OM_KEY_GT) { if (u->cur < n) u->cur++; }
    else if (k == OM_KEY_DEL) {
        if (!u->cur) return;
        memmove(u->edit + u->cur - 1, u->edit + u->cur, (size_t)(n - u->cur + 1u));
        u->cur--;
    } else if (om_name_valid(u->edit)) {                   /* Done (dimmed while the name is not valid) */
        strcpy(u->me, u->edit);
        request(u, OM_LA_NAME, 0, 0);
        if (u->sess.st == OM_SS_ONLINE) to(u, OM_SC_SETTINGS, 1);   /* F1.b7: a new name, from Online settings */
    }
}

static void room_act(om_onui *u, uint8_t ra);
static const char k_leave_first[] = "Leave your room first";   /* the lobby seen from inside our room: look only */

static void games_open(om_onui *u)
{
    u->n_games = 0;
    to(u, OM_SC_CHANGE_GAME, 0);
    if (u->room.n > 1) request(u, OM_LA_GAMES, 0, 0);     /* the latest ROOM's, the invited counted */
}

static void leave(om_onui *u, int send)
{
    om_room_leave(&u->room, u->me);
    if (send) request(u, OM_LA_LEAVE, 0, 0);
    u->sess.in_room = 0;
    u->is_host = 0;
    u->sc = OM_SC_LOBBY;
    u->sel = 0;
}

static void press_dialog(om_onui *u, uint16_t pk)
{
    uint8_t dl = u->dl;
    if (dl == OM_DL_COUNT) {                               /* the start: B, the host's cancels it; a guest's leaves the
                                                            * room, as Leave the room's A */
        if ((pk & OM_PK_B) && u->is_host) { om_onui_count(u, 0); request(u, OM_LA_CANCEL, 0, 0); }
        else if (pk & OM_PK_B) { u->dl = OM_DL_LEAVE_ROOM; u->dl_sel = 0; press_dialog(u, OM_PK_A); }
        return;
    }
    if (dl == OM_DL_HELP) {
        if (pk & (OM_PK_R | OM_PK_B)) u->dl = OM_DL_NONE;
        return;
    }
    if (dl == OM_DL_JOINQ) {                               /* A on a room: Play, Watch or Cancel */
        if (pk & (OM_PK_UP | OM_PK_DOWN)) u->dl_sel = om_onui_step(u->dl_sel, 3, pk);
        else if (pk & (OM_PK_A | OM_PK_B)) {
            u->dl = OM_DL_NONE;
            if ((pk & OM_PK_A) && u->dl_sel < 2) join(u, u->dl_sel);
        }
        return;
    }
    if (dl == OM_DL_ROOM_ACT) {                            /* a room place's actions: Up / Down, A takes one */
        if (pk & (OM_PK_UP | OM_PK_DOWN)) u->dl_sel = om_onui_step(u->dl_sel, u->n_acts, pk);
        else if (pk & (OM_PK_A | OM_PK_B)) {
            u->dl = OM_DL_NONE;
            if (pk & OM_PK_A) room_act(u, u->acts[u->dl_sel]);
        }
        return;
    }
    if ((pk & (OM_PK_LEFT | OM_PK_RIGHT)) && two_buttons(dl)) { u->dl_sel = (pk & OM_PK_RIGHT) ? 1 : 0; return; }
    if ((pk & OM_PK_A) && u->dl_sel && two_buttons(dl)) pk = OM_PK_B;   /* A on the second button: as B */
    if (pk & OM_PK_B) {
        if (dl == OM_DL_INVITE) {                         /* Decline */
            if (u->badge) u->badge--;
            request(u, OM_LA_ANSWER, 0, 0);
        }
        u->dl = OM_DL_NONE;
        if (dl == OM_DL_LEAVE_ROOM || dl == OM_DL_HOST_LEAVE) u->host = 0;   /* Stay: no new room either */
        if (dl == OM_DL_REJOIN) {                         /* Leave it: then the room held for it, if any */
            leave(u, !u->host);
            if (u->host) host_now(u);
        }
        return;
    }
    if (!(pk & OM_PK_A)) return;
    u->dl = OM_DL_NONE;
    switch (dl) {
    case OM_DL_GO_ONLINE:
    case OM_DL_RECONNECT_FAILED:                           /* Try again (B: Stay offline, already offline) */
        connect(u);
        break;
    case OM_DL_DISCONNECT:
    case OM_DL_DISCONNECT_TO_PLAY:
        offline(u);
        request(u, OM_LA_DISCONNECT, 0, 0);
        break;
    case OM_DL_INVITE:
        accept_invite(u);
        request(u, OM_LA_ANSWER, 0, 1);
        break;
    case OM_DL_REJOIN:                                     /* Rejoin: the room, and no new one */
        u->host = 0;
        to(u, OM_SC_ROOM, 0);
        break;
    case OM_DL_LEAVE_ROOM:
        leave(u, 1);
        u->host = 0;
        break;
    case OM_DL_REMOVE:                                     /* Remove: rm out of the room, then the game (the link) */
        request(u, OM_LA_SETGAME, 1, u->rm_game);
        break;
    case OM_DL_HOST_LEAVE:                                 /* the helper's CREATE leaves the old room */
        leave(u, 0);
        host_now(u);
        break;
    default:
        break;
    }
}


/* a room's places: its game's seats (P1..), then the members not in a seat, in the room's order */
uint8_t om_onui_room_rows(const om_onui *u)
{
    uint8_t i, n = u->room.g.seats > OM_SEATS_MAX ? OM_SEATS_MAX : u->room.g.seats;
    for (i = 0; i < u->room.n; i++) n += u->room.m[i].role != OM_RM_PLAYER;
    return n;
}

int om_onui_room_at(const om_onui *u, uint8_t row, uint8_t *seat)
{
    const om_room *r = &u->room;
    uint8_t i, seats = r->g.seats > OM_SEATS_MAX ? OM_SEATS_MAX : r->g.seats;
    *seat = 0xFFu;
    if (row < seats) {
        *seat = row;
        for (i = 0; i < r->n; i++)
            if (r->m[i].role == OM_RM_PLAYER && ((r->m[i].seats >> row) & 1u)) return i;
        return -1;
    }
    return om_onui_room_nth(r, (uint8_t)(row - seats));
}

/* the places after the seats: the wait line by its order (queue: the helper's sequence), those watching, the invited */
static uint32_t ord(const om_member *x, int i)
{
    return x->role == OM_RM_PLAYER ? 0xFFFFFFFFu : x->role == OM_RM_INVITED ? 0x20000u + (uint32_t)i :
           x->queue ? x->queue : 0x10000u + (uint32_t)i;
}
int om_onui_room_place(const om_room *r, int i)
{
    int j, k = 0;
    uint32_t o;
    if (i < 0 || (o = ord(&r->m[i], i)) == 0xFFFFFFFFu) return -1;
    for (j = 0; j < r->n; j++) k += ord(&r->m[j], j) < o;
    return k;
}
int om_onui_room_nth(const om_room *r, uint8_t k)
{
    int i;
    for (i = 0; i < r->n; i++)
        if (om_onui_room_place(r, i) == k) return i;
    return -1;
}

const char *om_onui_ra_name(uint8_t ra)
{
    static const char *const k[] = { "Take this seat", "Watch", "Join the wait line",
                                     "Watch instead", "Move to a seat", "Move to watching", "Remove from room",
                                     "Player card" };
    return ra < sizeof k / sizeof k[0] ? k[ra] : "";
}

static void room_acts(om_onui *u)
{
    uint8_t seat, n = 0;
    int m = om_onui_room_at(u, u->sel, &seat), me;
    const om_member *x = m >= 0 ? &u->room.m[m] : 0;
    if (u->mv) {                                           /* "Move to a seat": this seat, if it is open */
        uint8_t who = (uint8_t)(u->mv - 1u);
        u->mv = 0;
        if (m < 0 && seat != 0xFFu && om_room_move_seat(&u->room, u->me, u->room.m[who].name, seat + 1u) == OM_RR_OK)
            request(u, OM_LA_MOVE, seat, who);
        return;
    }
    me = x && !strcmp(x->name, u->me);
    if (!x) { if (seat != 0xFFu) u->acts[n++] = OM_RA_TAKE; }
    else if (me && x->role == OM_RM_PLAYER) u->acts[n++] = OM_RA_WATCH;
    else if (me) u->acts[n++] = x->queue ? OM_RA_UNWAIT : OM_RA_WAIT;
    else {
        if (u->is_host && x->role == OM_RM_PLAYER) { u->acts[n++] = OM_RA_MOVE; u->acts[n++] = OM_RA_BENCH; }
        if (u->is_host) u->acts[n++] = OM_RA_KICK;
        u->acts[n++] = OM_RA_CARD;
    }
    if (!n) return;
    u->n_acts = n;
    u->act_m = (int8_t)m;
    u->act_seat = seat;
    if (n == 1) { room_act(u, u->acts[0]); return; }      /* one thing to do (the bar's A says it): done at once */
    dialog(u, OM_DL_ROOM_ACT, x ? x->name : "Open seat", "");
    u->dl_sel = 0;
}

static void room_act(om_onui *u, uint8_t ra)
{
    const char *who = u->act_m >= 0 ? u->room.m[u->act_m].name : "";   /* m[] as the popup opened */
    uint8_t m = (uint8_t)u->act_m;
    switch (ra) {
    case OM_RA_TAKE:
        if (om_room_take_seat(&u->room, u->me, u->act_seat + 1u) == OM_RR_OK)   /* the model's seats from 1 */
            request(u, OM_LA_SEAT, u->act_seat, 0);                              /* the helper's from 0 */
        break;
    case OM_RA_WATCH:
        if (om_room_watch(&u->room, u->me) == OM_RR_OK) request(u, OM_LA_SEAT, OM_LA_SEAT_NONE, 0);
        break;
    case OM_RA_WAIT: case OM_RA_UNWAIT: {                  /* into the line or out of it: the cursor follows us */
        int i = om_room_find(&u->room, u->me);
        if ((ra == OM_RA_WAIT ? om_room_wait : om_room_unwait)(&u->room, u->me) != OM_RR_OK) break;
        request(u, ra == OM_RA_WAIT ? OM_LA_WAIT : OM_LA_UNWAIT, 0, 0);
        u->sel = (uint8_t)((u->room.g.seats > OM_SEATS_MAX ? OM_SEATS_MAX : u->room.g.seats) +
                           om_onui_room_place(&u->room, i));
        break;
    }
    case OM_RA_MOVE: u->mv = (uint8_t)(m + 1u); break;
    case OM_RA_BENCH:
        if (om_room_to_watching(&u->room, u->me, who) == OM_RR_OK) request(u, OM_LA_MOVE, OM_LA_SEAT_NONE, m);
        break;
    case OM_RA_KICK: request(u, OM_LA_KICK, 0, m); break;   /* the helper's room update removes them (no local
                                                            * removal first: it would shift m[] under the request) */
    case OM_RA_CARD:
        memset(&u->hl, 0, sizeof u->hl);
        u->hl.kind = OM_HL_PEER;
        u->hl.flags = OM_HLP_ROOM;
        strcpy(u->hl.name, who);
        open_card(u, OM_SC_ROOM);
        break;
    default: break;
    }
}

uint16_t om_onui_ping_step(unsigned i) { static const uint16_t k[OM_PING_STEPS] = { 0, 150, 200, 300 }; return k[i % OM_PING_STEPS]; }

/* the host's settings rows: shown at once; the helper's ROOM then carries them */
static void room_setting(om_onui *u, uint16_t pk)
{
    if (u->sel == OM_RROW_PRIV) {
        u->room.priv ^= 1u;
        request(u, OM_LA_PRIVATE, u->room.priv, 0);
    } else if (u->sel == OM_RROW_PING) {
        unsigned i = 0;
        while (i + 1u < OM_PING_STEPS && om_onui_ping_step(i) != u->room.ping_max) i++;
        u->room.ping_max = om_onui_ping_step((i + ((pk & OM_PK_LEFT) ? OM_PING_STEPS - 1u : 1u)) % OM_PING_STEPS);
        request(u, OM_LA_PINGS, (uint8_t)(u->room.ping_max / 10u), 0);
    } else {
        u->room.dmode = (uint8_t)((u->room.dmode + ((pk & OM_PK_LEFT) ? OM_DM_COUNT - 1u : 1u)) % OM_DM_COUNT);
        request(u, OM_LA_DELAY, u->room.dmode, 0);
    }
}

uint8_t om_onui_room_nav(const om_onui *u, uint16_t pk)
{
    uint8_t st = u->room.g.seats > OM_SEATS_MAX ? OM_SEATS_MAX : u->room.g.seats, cols = st > 5 ? 2 : 1, x = u->sel,
            n = om_onui_room_rows(u), last = st ? (uint8_t)(st - 1) : 0;
    if (x >= OM_RROW_PRIV && !u->is_host) return 0;
    if (x == OM_RROW_PRIV) return (pk & OM_PK_DOWN) ? OM_RROW_DELAY : x;
    if (x == OM_RROW_DELAY) return (pk & OM_PK_UP) ? OM_RROW_PRIV : (pk & OM_PK_DOWN) ? OM_RROW_PING : x;
    if (x == OM_RROW_PING) return (pk & OM_PK_UP) ? OM_RROW_DELAY : (pk & OM_PK_DOWN) ? 0 : x;
    if (x == OM_RROW_WAIT) return (pk & OM_PK_UP) && u->is_host ? OM_RROW_PING : (pk & OM_PK_DOWN) && n > st ? st :
                                  (pk & OM_PK_LEFT) ? last : x;
    if (x < st) {
        if (pk & OM_PK_UP) return x >= cols ? (uint8_t)(x - cols) : u->is_host ? OM_RROW_PING : x;
        if (pk & OM_PK_DOWN) return x + cols < st ? (uint8_t)(x + cols) : OM_RROW_WAIT;
        if ((pk & OM_PK_LEFT) && cols == 2 && (x & 1u)) return (uint8_t)(x - 1);
        if ((pk & OM_PK_RIGHT) && cols == 2 && !(x & 1u) && x + 1u < st) return (uint8_t)(x + 1);
        return (pk & OM_PK_RIGHT) ? OM_RROW_WAIT : x;
    }
    if ((pk & OM_PK_UP) && x == st) return OM_RROW_WAIT;
    if (pk & (OM_PK_UP | OM_PK_LEFT)) return x > st && x < n ? (uint8_t)(x - 1) : last;
    if ((pk & (OM_PK_DOWN | OM_PK_RIGHT)) && x + 1u < n) return (uint8_t)(x + 1);
    return x;
}

const char *om_onui_wait_label(const om_onui *u)
{
    int i = om_room_find(&u->room, u->me);
    if (i < 0 || u->room.m[i].role == OM_RM_INVITED) return 0;
    return u->room.m[i].role == OM_RM_PLAYER ? "Watch" : u->room.m[i].queue ? "Leave the wait line" : "Join the wait line";
}

static void press_room(om_onui *u, uint16_t pk)
{
    if ((pk & OM_PK_B) && u->mv) { u->mv = 0; return; }   /* the move canceled */
    if (u->is_host && !u->mv && u->sel >= OM_RROW_PRIV && (pk & (OM_PK_A | OM_PK_LEFT | OM_PK_RIGHT))) {
        room_setting(u, pk);
        return;
    }
    if (u->sel == OM_RROW_WAIT && !u->mv && (pk & OM_PK_A)) {   /* the waiting area's button: the cursor stays on it */
        const char *w = om_onui_wait_label(u);
        if (w) room_act(u, *w == 'W' ? OM_RA_WATCH : *w == 'J' ? OM_RA_WAIT : OM_RA_UNWAIT);
        u->sel = OM_RROW_WAIT;
        return;
    }
    if (pk & OM_PK_B) { dialog(u, OM_DL_LEAVE_ROOM, "Leave the room?", ""); return; }
    if (pk & OM_PK_A) { room_acts(u); return; }
    if (pk & OM_PK_Z) { u->mv = 0; to(u, OM_SC_LOBBY, 0); return; }   /* the room list, ours kept: B or Z comes back */
    if (!u->is_host) return;
    if (pk & OM_PK_Y) { u->act_seat = u->sel; games_open(u); }   /* Change game (and Pick game) */
    else if (pk & OM_PK_X) { u->sc = OM_SC_PLAYERS; u->sel = 0; }
    else if ((pk & OM_PK_ST) && u->nogame) dialog(u, OM_DL_CANT_JOIN, "Pick a game first", "");
    else if (pk & OM_PK_ST) { om_room_start(&u->room, u->me); request(u, OM_LA_START, 0, 0); }
}

uint8_t om_onui_step(uint8_t sel, uint8_t n, uint16_t pk)
{
    if (!n) return 0;
    if (pk & OM_PK_UP) return sel ? (uint8_t)(sel - 1u) : (pk & OM_PK_REP) ? 0 : (uint8_t)(n - 1u);
    if (pk & OM_PK_DOWN) return sel + 1u < n ? (uint8_t)(sel + 1u) : (pk & OM_PK_REP) ? sel : 0;
    return sel;
}

void om_onui_press(om_onui *u, uint16_t pk)
{
    const char *term;
    if (u->dl != OM_DL_NONE) {
        uint8_t was = u->dl;
        press_dialog(u, pk);
        if (was == OM_DL_CANT_JOIN && u->dl == OM_DL_NONE && u->badge && u->sc != OM_SC_LIBRARY)
            dialog(u, OM_DL_INVITE, "Invite", u->inv);     /* an invite that came while the notice was up */
        return;
    }
    if ((pk & OM_PK_R) && (term = om_onui_term(u)) != 0) {   /* R: the highlighted item's term (G.1, G.2) */
        dialog(u, OM_DL_HELP, term, om_term_line(term));
        return;
    }
    if ((pk & OM_PK_A) && (u->sc == OM_SC_LOBBY || u->sc == OM_SC_PLAYERS) && u->hl.kind == OM_HL_PEER &&
        !strcmp(u->hl.name, u->me)) return;                /* our own row (onglue.c om_glue_peer's first): nothing */
    switch (u->sc) {
    case OM_SC_LIBRARY:
        if (u->sel != 0 || !(pk & OM_PK_A)) return;
        if (u->sess.st == OM_SS_OFF) dialog(u, OM_DL_GO_ONLINE, "Go online?", "");
        else if (u->badge) dialog(u, OM_DL_INVITE, "Invite", u->inv);
        else { u->sc = OM_SC_LOBBY; u->sel = 0; }
        return;
    case OM_SC_CONNECT:
        if (pk & OM_PK_B) { offline(u); request(u, OM_LA_DISCONNECT, 0, 0); }
        else if ((pk & OM_PK_A) && u->sess.st == OM_SS_OFF) connect(u);   /* a step failed: Try again */
        return;
    case OM_SC_NAME:
        press_name(u, pk);
        return;
    case OM_SC_LOBBY:
        if (u->sess.in_room && (pk & (OM_PK_B | OM_PK_Z))) to(u, OM_SC_ROOM, 0);   /* browsing from our room */
        else if (u->sess.in_room && (pk & OM_PK_A) && (u->hl.kind == OM_HL_ROOM || u->hl.kind == OM_HL_CREATE)) {
            if (u->hl.kind == OM_HL_ROOM && (u->hl.flags & OM_HLF_MINE)) to(u, OM_SC_ROOM, 0);
            else dialog(u, OM_DL_CANT_JOIN, k_leave_first, "");
        }
        else if (pk & OM_PK_B) to_library(u);
        else if (pk & OM_PK_C) dialog(u, OM_DL_DISCONNECT, "Disconnect?", "");
        else if (pk & OM_PK_X) to(u, OM_SC_PLAYERS, 0);
        else if (pk & OM_PK_ST) to(u, OM_SC_SETTINGS, 0);           /* Online settings (F1.b6) */
        else if (!(pk & OM_PK_A)) return;
        else if (u->hl.kind == OM_HL_PEER) open_card(u, OM_SC_LOBBY);
        else if (u->hl.kind == OM_HL_CLASSIC) { to_library(u); u->classic = 1; }   /* the library's Classic Online
                                                            * folder (onnet.c OM_ON_F_CLASSIC; the Classic list is gone) */
        else if (u->hl.kind == OM_HL_ROOM) dialog(u, OM_DL_JOINQ, "", "");   /* Play, Watch or Cancel */
        else { u->inv_after = 0; new_room(u); }                     /* New room: open now, its game picked inside */
        return;
    case OM_SC_PLAYERS:
        if (pk & OM_PK_B) to(u, u->sess.in_room ? OM_SC_ROOM : OM_SC_LOBBY, 0);
        else if ((pk & OM_PK_A) && u->hl.kind == OM_HL_PEER) {
            if (u->sess.in_room && u->is_host) invite(u, &u->hl);    /* F3.5: Invite (the host's: audit B4) */
            else open_card(u, OM_SC_PLAYERS);
        }
        return;
    case OM_SC_PLAYER: {
        uint8_t r[3], n = om_onui_card_rows(u, r);
        if (pk & OM_PK_B) to(u, u->back, 0);
        else if (!(pk & OM_PK_A) || u->sel >= n) return;
        else if (r[u->sel] == OM_PR_NEW && u->sess.in_room && u->back != OM_SC_ROOM)
            dialog(u, OM_DL_CANT_JOIN, k_leave_first, "");
        else if (r[u->sel] == OM_PR_NEW) {                         /* the room, then the invite (audit B6) */
            u->inv_after = (uint8_t)(u->card.id + 1u);
            strcpy(u->sent, u->card.name);
            new_room(u);
        } else if (r[u->sel] == OM_PR_ASK) {                       /* their room: joined (B6: it opened the list) */
            om_room_init(&u->room, u->card.name, s_ncard ? &s_card[0].g : &k_dflt2, 0);
            om_room_join(&u->room, u->me, 0);
            enter_room(u, 0);
            request(u, OM_LA_ASKJOIN, 0, u->card.id);
        }
        else { invite(u, &u->card); to(u, OM_SC_ROOM, 0); }
        return;
    }
    case OM_SC_SETTINGS:
        if (pk & OM_PK_B) to(u, OM_SC_LOBBY, 0);
        else if (!(pk & OM_PK_A)) return;
        else if (u->sel == 0) u->at_start ^= u->at_start != OM_AT_ALWAYS;
        else if (u->sel == 1 && om_sess_can_rename(&u->sess)) name_open(u, u->me);   /* F1.b7: from the name */
        else if (u->sel == 2) u->pop_all ^= 1;
        else if (u->sel == 3) u->modem = u->modem == 0 ? 8 : u->modem == 8 ? 4 : 0;   /* Auto, 14400, 28800 */
        else if (u->sel == 4) dialog(u, OM_DL_CONNTEST, "Connection test", "");
        else if (u->sel == 5) to(u, OM_SC_TERMS, 0);
        else if (u->sel == 6) dialog(u, OM_DL_DISCONNECT, "Disconnect?", "");
        return;
    case OM_SC_TERMS:
        if (pk & OM_PK_B) to(u, OM_SC_SETTINGS, 5);
        return;
    case OM_SC_ROOM:
        press_room(u, pk);
        return;
    case OM_SC_CHANGE_GAME:                                /* A: the link's row sel (onnet.c), the room's own (0) none */
        if ((pk & OM_PK_A) && u->sel && u->sel < u->n_games) request(u, OM_LA_SETGAME, 0, u->sel);
        if (pk & (OM_PK_A | OM_PK_B)) to(u, OM_SC_ROOM, u->act_seat);
        return;
    default:
        return;
    }
}

static void step_ok(om_onui *u, uint8_t step)
{
    if (u->sess.st != OM_SS_CONNECTING) return;
    if (step == OM_STEP_LOBBY && !u->me[0]) {
        u->check_step = OM_STEP_NAME;
        name_open(u, "");
        return;
    }
    if (step == OM_STEP_LOBBY || step == OM_STEP_NAME) {
        om_sess_connected(&u->sess);
        u->sc = OM_SC_LOBBY;
        u->sel = 0;
        if (u->host && !u->sync) host_now(u);
        return;
    }
    u->check_step = (uint8_t)(step + 1);
}

void om_onui_event(om_onui *u, const om_lev *e)
{
    switch (e->kind) {
    case OM_LE_STEP_OK:
        step_ok(u, e->step);
        break;
    case OM_LE_STEP_FAIL:
        if (u->sess.st == OM_SS_CONNECTING) { om_sess_failed(&u->sess); u->check_step = e->step; }
        else if (u->sess.st == OM_SS_RECONNECTING) {
            om_sess_failed(&u->sess);
            if (u->sess.st == OM_SS_OFF) { offline(u); dialog(u, OM_DL_RECONNECT_FAILED, "", ""); }   /* audit B9 */
        }
        break;
    case OM_LE_NAME_TAKEN:
        dialog(u, OM_DL_NAME_TAKEN, "That name is taken", "");
        break;
    case OM_LE_INVITE:
        copy_name(u->inv, e->room);
        u->badge++;
        if (u->sc != OM_SC_LIBRARY && u->dl != OM_DL_CANT_JOIN) dialog(u, OM_DL_INVITE, "Invite", u->inv);
                                                            /* over a notice (the room's news): opened once it is
                                                             * closed (om_onui_press) */
        break;
    case OM_LE_LINK_LOST:
        om_sess_link_lost(&u->sess);
        break;
    case OM_LE_INVITED:
        cat3(u->note, e->step ? "Asked " : "Invited ", u->sent, e->step ? " to play: no rooms on their menu" : "");
        dialog(u, OM_DL_CANT_JOIN, u->note, "");
        break;
    case OM_LE_GAMES:                                      /* the helper's playable list (step: rows; 0 none read:
                                                            * the card's list stays) */
        if (u->sc == OM_SC_CHANGE_GAME && e->step) u->n_games = e->step;
        break;
    case OM_LE_LEFT:                                       /* audit B1: a refused JOIN, removed, the room closed */
        if (!u->sess.in_room) break;
        u->sess.in_room = 0;
        u->is_host = 0;
        if (u->sc == OM_SC_ROOM || u->sc == OM_SC_PLAYERS || u->sc == OM_SC_PLAYER || u->sc == OM_SC_CHANGE_GAME)
            to(u, OM_SC_LOBBY, 0);
        /* fall through */
    case OM_LE_REFUSED: {                                  /* audit B3: the helper's reason, never silence */
        static const char *const k[] = { "That player isn't linked", 0, "That room is full", 0, 0, 0, 0, 0, 0, "Only the host can do that",
                                         "That room is gone", "That room is by invite only",
                                         "That room is playing a game", "Pick a game first",
                                         "Not enough players have the game", "That seat is taken",
                                         "The game is starting", "Not everyone here has the game" };
        uint8_t c = e->step;
        if (c == OM_ONUI_E_OLD_HELPER && e->kind == OM_LE_REFUSED) { dialog(u, OM_DL_CANT_JOIN, OM_ONUI_OLD_HELPER, OM_ONUI_OLD_HELPER_2); break; }
        dialog(u, OM_DL_CANT_JOIN, c >= 6 && c <= 23 && k[c - 6] ? k[c - 6] : c == 28 ? OM_ONUI_DISC :
                                   e->kind == OM_LE_LEFT ? "You're no longer in the room" : "Not possible right now", "");
        break;
    }
    case OM_LE_RECONNECTED:
        om_sess_connected(&u->sess);
        break;
    case OM_LE_START:                                      /* step 1: the room's game is not on this card (onnet.c) */
        if (e->step) dialog(u, OM_DL_CANT_JOIN, "You don't have this room's game", "");
        break;
    default:
        break;
    }
}

void om_onui_no_card(om_onui *u)
{
    if (u->sc != OM_SC_CHANGE_GAME) return;
    to(u, OM_SC_ROOM, u->act_seat);
    dialog(u, OM_DL_CANT_JOIN, OM_ONUI_NO_CARD, "");
}

void om_onui_news(om_onui *u, const char *news, uint16_t frames)
{
    u->news = news;
    u->news_n = news && *news ? frames : 0;
}

void om_onui_returned(om_onui *u, int back, const char *news)
{
    u->sync = 0;
    if (u->dl != OM_DL_NONE || back) u->host = 0;          /* a held New room / Host online: dropped, never fired later */
    if (u->dl != OM_DL_NONE) return;
    if (!back) {
        if (u->sess.in_room) dialog(u, OM_DL_REJOIN, "", "");   /* Leave it: then the held room */
        else {
            if (u->sc == OM_SC_ROOM || u->sc == OM_SC_PLAYERS || u->sc == OM_SC_PLAYER || u->sc == OM_SC_CHANGE_GAME)
                to(u, OM_SC_LOBBY, 0);                     /* a room screen held through a lost call: no room now */
            if (u->host && u->sess.st == OM_SS_ONLINE) host_now(u);
        }
        return;
    }
    if (u->sess.in_room && u->sc == OM_SC_LOBBY) to(u, OM_SC_ROOM, 0);
    if (back == OM_RET_BACK && news && *news) dialog(u, OM_DL_CANT_JOIN, news, "");
}

void om_onui_count(om_onui *u, uint8_t n)
{
    u->count = n;
    if (n && u->dl != OM_DL_COUNT && u->sess.in_room) {   /* over whatever is open, on the room: never a launch unseen */
        if (u->sc != OM_SC_ROOM) to(u, OM_SC_ROOM, 0);
        u->mv = 0;
        dialog(u, OM_DL_COUNT, "", "");
    }
    if (!n && u->dl == OM_DL_COUNT) u->dl = OM_DL_NONE;
}

int om_onui_launch(om_onui *u, uint8_t kind)
{
    if (!om_sess_needs_disconnect(&u->sess, kind)) return 1;
    dialog(u, OM_DL_DISCONNECT_TO_PLAY, "Disconnect to play this?", "");
    return 0;
}

void om_onui_remove_q(om_onui *u, const char *who, uint32_t game)
{
    if (u->sc != OM_SC_CHANGE_GAME || u->dl != OM_DL_NONE || !u->is_host || !u->sess.in_room) return;
    if (!who || !*who || strlen(who) > OM_NAME_MAX || !game) return;
    strcpy(u->rm, who);
    u->rm_game = game;
    to(u, OM_SC_ROOM, u->act_seat);                        /* over the room, as a pick taken leaves the list */
    dialog(u, OM_DL_REMOVE, "", "");                       /* its words: ondraw.c, of rm and the game's title */
}
