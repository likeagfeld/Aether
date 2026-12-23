/* lobby/rows.h - panel.c's part for the lobby disc (SB_LOBBY_DISC): the room's extra buttons, and every page as
 * lobby/page.h's view. Included by panel.c once, after its other views. */

static const char* unpad(const char* s) { while (*s == ' ') s++; return s; }

/* The Games row (how many) and the link test's: home_rows' last two, here under More. */
static void games_links(panel_t* p)
{
    int order[SB_MAX_GAMES], n = games_in_order(p, order);
    if (partner(p) || my_room(p)) {
        n = 0;
        for (int i = 0; i < p->games.n; i++)
            n += (p->games.game[i].flags & SB_GAME_PLAYABLE) && p->games.game[i].id != LINK_TEST;
    }
    count_row(p, R_GAMES, "Games", (unsigned)n);
    if (have_game(p, LINK_TEST)) line(p, R_LINKTEST, 0, "Link test (no players needed)");
}

/* ---- our room ---- */

/* The start, the host's game and the end of a game; -1: a button the room's own code takes. */
static int lobby_input(panel_t* p, unsigned pk)
{
    int host = i_host(p);
    if (leaving(p)) return -1;
    if (starting(p) || (counting(p) && !host)) {
        p->ldl = PANEL_LDL_NONE;
        if ((pk & PANEL_B) && host) { (void)room_do(p, SB_RO_DECIDE, SB_DEC_CANCEL, 0); return PANEL_EV_POLL; }
        if (pk & PANEL_B) { p->ldl = PANEL_LDL_LEAVE; p->ldl_sel = 1; }
        else if ((pk & PANEL_A) && host && p->room.phase == SB_PH_WAITING) prompt(p, PANEL_P_STUCK, 0);
        return PANEL_EV_NONE;
    }
    if (!host || counting(p) || p->ldl || p->lmove) return -1;
    if (pk & PANEL_Y) {
        panel_row_t r;
        memset(&r, 0, sizeof(r));
        r.kind = room_playing(p) ? R_END : R_RGAME;
        return room_select(p, &r);
    }
    if ((pk & PANEL_START) && !p->room.game) { panel_message(p, "Online", "Pick a game first."); return PANEL_EV_NONE; }
    return -1;
}

/* The names of the consoles that have not loaded; how many. */
static int late_names(const panel_t* p, char* out, int size)
{
    pb_t s;
    int n = 0;
    pb(&s, out, size);
    for (int i = 0; i < p->room.n; i++) {
        const sb_member_t* m = &p->room.row[i];
        if (m->seat == SB_SEAT_INVITED || !(m->flags & SB_M_LOADING)) continue;
        if (n++) ps(&s, ", ");
        ps(&s, mname(p, m));
    }
    return n;
}

/* The start as a dialog: start_rows' lines. */
static void start_view(panel_t* p, panel_lroom_t* v)
{
    static char put[48];
    const sb_room_t* r = &p->room;
    int host = i_host(p), waiting = r->phase == SB_PH_WAITING;
    int put_in = p->st.want == r->game && !(p->st.want_flags & 1);
    int n = late_names(p, v->count[1], sizeof(v->count[1]));
    pb_t s;
    v->dl = PANEL_LDL_START;
    pb(&s, v->dl_line, sizeof(v->dl_line));
    if (waiting && host) { pnum(&s, (unsigned)n); ps(&s, n == 1 ? " player did not load" : " players did not load"); }
    else if (waiting) ps(&s, "Waiting for the host");
    else if (p->st.want) want_text(p, &s);
    else { ps(&s, "Starting "); ps(&s, panel_title(p, r->game)); }
    pb(&s, v->count[0], sizeof(v->count[0]));
    if (!n) ps(&s, "Everyone is in");
    else if (!waiting) { ps(&s, "Waiting for "); pnum(&s, (unsigned)n); ps(&s, " to load"); }
    else ps(&s, host ? "Wait, or start without them?" : "Some players did not load");
    if (n && sbc_room_secs != 0xFF) { ps(&s, "  "); pnum(&s, sbc_room_secs); ps(&s, " s"); }
    v->opt[0] = back_text(p);
    if (waiting && put_in) {
        pb(&s, put, sizeof(put));
        want_text(p, &s);
        v->opt[0] = put;
    }
    v->n_hint = hint_bar(v->hint, 0, !host ? "BLeave room\0" : waiting ? "AChoose\0BCancel start\0" : "BCancel start\0",
                         PANEL_HINTS);
}

static void lobby_room(panel_t* p, panel_lroom_t* v)
{
    panel_hint_t h[PANEL_HINTS];
    uint8_t n = 0;
    if (!p->room.game) v->game = PANEL_NO_GAME;
    if (starting(p) && !leaving(p)) { start_view(p, v); return; }
    if (room_playing(p) && news_up(p) && !p->lmove) set_text(v->news, sizeof(v->news), p->room.news, 0);
    if (!i_host(p) || v->dl || p->lmove) return;
    for (int i = 0; i < v->n_hint; i++) {                /* Y is the host's game here, as on Aether's menu */
        if (v->hint[i].key == PANEL_KEY_Y || v->hint[i].key == PANEL_KEY_C) continue;
        if (v->hint[i].key == PANEL_KEY_X)
            n = hint_bar(h, n, room_playing(p) ? "YEnd the game\0" : p->room.game ? "YChange game\0" : "YPick game\0",
                         PANEL_HINTS);
        if (n < PANEL_HINTS) h[n++] = v->hint[i];
    }
    memcpy(v->hint, h, sizeof(h[0]) * n);
    v->n_hint = n;
}

/* LEFT and RIGHT in the lobby: from New room or a room to the players box beside it, and back. The other buttons go on. */
static unsigned lobby_columns(panel_t* p, unsigned pk)
{
    const panel_row_t* r = &p->row[p->sel];
    int to = -1;
    if (!lite_lobby(p) || p->screen != PANEL_S_LOBBY) return pk;
    if (r->kind == R_CREATE || r->kind == R_ROOM) {
        p->left_kind = r->kind;
        p->left_arg = r->arg;
        if (pk & PANEL_RIGHT) to = find_row(p, R_PLAYERS);
    } else if (r->kind == R_PLAYERS && (pk & PANEL_LEFT)) {
        to = lrow(p, p->left_kind, p->left_arg);
        if (to < 0) to = find_row(p, R_CREATE);
        if (to < 0) to = find_row(p, R_ROOM);
    }
    if (to >= 0) {
        p->sel = to;
        p->want_kind = p->row[to].kind;
        p->want_arg = p->row[to].arg;
        p->dirty = 1;
    }
    return pk & ~(unsigned)(PANEL_LEFT | PANEL_RIGHT);
}

/* ---- the lobby: every room's own game, and the join choice in full ---- */

static void lobby_rooms(panel_t* p, panel_llobby_t* v)
{
    const sb_room_entry_t* e;
    panel_lldisc_t* d = &v->disc;
    pb_t s;
    int k = 0, opt = -1;
    for (int rank = 0; rank < 3; rank++)                 /* llobby_view's order */
        for (int i = 0; i < p->rooms.n && k < PANEL_LL_ROOMS; i++) {
            e = &p->rooms.room[i];
            if (room_rank(e) != rank) continue;
            set_text(d->game[k++], sizeof(d->game[0]), e->game ? panel_title(p, e->game) : PANEL_NO_GAME, 0);
        }
    if (p->screen != PANEL_S_RJOIN) return;
    e = room_entry(p, p->sel_room);
    if (!e) { set_text(v->dl_title, sizeof(v->dl_title), "That room is gone", 0); return; }
    set_text(v->dl_title, sizeof(v->dl_title), e->game ? panel_title(p, e->game) : PANEL_NO_GAME, 0);
    pb(&s, d->host, sizeof(d->host));
    ps(&s, room_host(p, e));
    ps(&s, "'s room \x7F ");
    pnum(&s, e->members ? e->members : e->n_idx);
    ps(&s, " in room");
    pb(&s, d->who, sizeof(d->who));
    for (int i = 0; i < e->n_idx; i++) {
        const sb_peer_t* q = e->idx[i] ? find_peer(p, e->idx[i]) : 0;
        ps(&s, i ? ", " : "In it: ");
        ps(&s, e->idx[i] == 0 ? (p->me[0] ? p->me : "you") : q ? pname(q) : "PLAYER");
    }
    for (int i = 0; i < p->n; i++) {                     /* a line under a choice explains it */
        if (selectable(p, i)) opt++;
        else if (opt >= 0 && opt < 4) set_text(d->sub[opt], sizeof(d->sub[0]), unpad(p->row[i].text), 0);
        else if (opt < 0 && (my_room(p) || ((e->flags & SB_RF_PRIVATE) && !(e->flags & SB_RF_INVITED))))
            set_text(d->note, sizeof(d->note), p->row[i].text, 0);
    }
}

/* ---- the other pages ---- */

/* the player a row is about, or 0 */
static const sb_peer_t* row_peer(const panel_t* p, const panel_row_t* r)
{
    if (r->kind == R_PEER || (p->screen == PANEL_S_INVITE && r->arg && (r->kind == R_INVITEE || r->kind == R_INFO)))
        return find_peer(p, (uint8_t)r->arg);
    return 0;
}

static void row_view(panel_t* p, const panel_row_t* r, panel_lprow_t* o)
{
    const sb_peer_t* q = row_peer(p, r);
    pb_t s;
    memset(o, 0, sizeof(*o));
    o->grey = r->grey || r->kind == R_INFO;
    set_text(o->a, sizeof(o->a), unpad(r->text), 0);
    if (q) {
        const char* mark = mark_text(p, q);
        o->grey = r->grey;
        o->mark = LP_PLAYER;
        set_text(o->a, sizeof(o->a), pname(q), 0);
        pb(&s, o->b, sizeof(o->b));
        player_where(p, &s, q);
        if (mark[0]) set_text(o->tag, sizeof(o->tag), mark, 0);
        else if (q->where == SB_W_WITH_ME || q->where == SB_W_WITH_OTHER) {
            o->tone = LP_TAG_PLAYING;
            set_text(o->tag, sizeof(o->tag), "PLAYING", 0);
        } else if (free_player(p, q)) {
            o->tone = LP_TAG_FREE;
            set_text(o->tag, sizeof(o->tag), "FREE", 0);
        }
    } else if (r->kind == R_GAME || r->kind == R_RPICK || (p->screen == PANEL_S_GAMES && r->kind == R_INFO && r->arg)) {
        int on = r->kind == R_GAME && !partner(p) ? players_on(p, r->arg) : 0;
        o->grey = r->grey;
        o->mark = LP_GAME;
        set_text(o->a, sizeof(o->a), panel_title(p, r->arg), 0);
        pb(&s, o->val, sizeof(o->val));
        if (r->arg == (my_room(p) ? p->room.game : p->st.want)) ps(&s, "picked");
        else if (on) { pnum(&s, (unsigned)on); ps(&s, " on it"); }
    } else if (r->kind == R_GAMES) {                     /* count_row: the count is the last word */
        char* c = strrchr(o->a, ' ');
        if (c) {
            set_text(o->val, sizeof(o->val), c + 1, 0);
            while (c > o->a && c[-1] == ' ') c--;
            *c = '\0';
        }
    } else if (r->kind == R_RENAME) {
        set_text(o->val, sizeof(o->val), p->me, 0);
    }
}

/* The rows from `from` on: a window that keeps the cursor's row inside room pixels. */
static void rows_view(panel_t* p, panel_lpage_t* v, int from, int room)
{
    int cur = selectable(p, p->sel) ? p->sel : from, top = from, used;
#define ROW_H(i) (row_peer(p, &p->row[i]) ? LP_TALL : LP_SHORT)
    for (;; top++) {
        used = 0;
        for (int i = top; i <= cur; i++) used += ROW_H(i);
        if (used <= room || top >= cur) break;
    }
    used = 0;
    for (int i = top; i < p->n && v->n < LP_ROWS && (used += ROW_H(i)) <= room; i++) {
        row_view(p, &p->row[i], &v->row[v->n]);
        v->row[v->n++].on = selectable(p, i) && i == p->sel;
    }
#undef ROW_H
    v->top = (uint8_t)(top - from);
    v->total = (uint8_t)(p->n - from);
}

static void dialog_view(panel_t* p, panel_lpage_t* v)
{
    set_text(v->title, sizeof(v->title), p->caption, 0);
    v->warn = p->screen == PANEL_S_ASK && p->prompt == PANEL_P_INVITE && my_room(p);     /* "You'll leave ..." */
    for (int i = 0; i < p->n; i++) {
        if (!selectable(p, i)) {
            if (p->row[i].text[0] && v->n_line < 2)
                set_text(v->line[v->n_line++], sizeof(v->line[0]), unpad(p->row[i].text), 0);
        } else if (v->n_opt < 4) {
            if (i == p->sel) v->sel = v->n_opt;
            v->opt[v->n_opt++] = p->row[i].text;
        }
    }
}

static uint8_t page_hints(const panel_t* p, panel_hint_t* o)
{
    int kind = selectable(p, p->sel) ? p->row[p->sel].kind : R_INFO;
    uint8_t n = 0;
    if (p->screen == PANEL_S_CONFIRM) return hint_bar(o, 0, "AOK\0BCancel\0", 3);
    if (p->screen == PANEL_S_ASK)
        return hint_bar(o, 0, p->prompt == PANEL_P_STUCK ? "AOK\0BWait\0" : p->prompt == PANEL_P_REQUEST ? "AOK\0BIgnore\0" :
                              "AOK\0BDecline\0", 3);
    if (kind != R_INFO)
        n = hint_bar(o, n, kind == R_GAME || kind == R_RPICK ? "APick\0" : kind == R_PEER || kind == R_GAMES ? "AOpen\0" :
                           kind == R_INVITEE && p->screen == PANEL_S_INVITE ? "AInvite\0" : "AOK\0", 3);
    return p->screen == PANEL_S_LOBBY ? n : hint_bar(o, n, "BBack\0", 3);
}

static void lobby_page(panel_t* p, panel_lpage_t* v)
{
    int from = 0;
    pb_t s;
    memset(v, 0, sizeof(*v));
    v->ping = SB_PING_NONE;
    v->online = (uint8_t)peers_here(p);
    v->chip = !p->online || lobby_off(p) ? LP_OFFLINE : my_room(p) ? LP_ROOM : LP_ONLINE;
    v->game = my_room(p) && p->room.game ? panel_title(p, p->room.game) : PANEL_NO_GAME;
    v->crumb = "Online";
    v->n_hint = page_hints(p, v->hint);
    switch (p->screen) {
    case PANEL_S_ASK:
    case PANEL_S_CONFIRM:
        v->kind = LP_DIALOG;
        dialog_view(p, v);
        return;
    case PANEL_S_PLAYERS:
    case PANEL_S_INVITE:
        v->kind = LP_PEOPLE;
        pb(&s, v->sub, sizeof(v->sub));
        ps(&s, p->screen == PANEL_S_INVITE ? "Invite" : "Players \x7F ");
        if (p->screen == PANEL_S_PLAYERS) pnum(&s, v->online);
        rows_view(p, v, 1, LP_BOTTOM - LP_PEOPLE_Y);     /* its heading is the crumb */
        return;
    case PANEL_S_PLAYER: {
        const sb_peer_t* q = find_peer(p, p->peer);
        v->kind = LP_CARD;
        set_text(v->sub, sizeof(v->sub), "Players", 0);
        set_text(v->title, sizeof(v->title), q ? pname(q) : "PLAYER", 0);
        if (q) {
            v->ping = q->ping;
            pb(&s, v->line[0], sizeof(v->line[0]));
            player_where(p, &s, q);
        }
        rows_view(p, v, 0, LP_BOTTOM - LP_CARD_Y);
        return;
    }
    case PANEL_S_LOBBY:
        set_text(v->title, sizeof(v->title), "Online", 0);
        while (from < 2 && from < p->n && p->row[from].kind == R_INFO)
            set_text(v->line[v->n_line++], sizeof(v->line[0]), unpad(p->row[from++].text), 0);
        if (!p->online && p->status) set_text(v->line[0], sizeof(v->line[0]), p->status, 0);   /* longer than a row */
        break;
    case PANEL_S_MORE:
        set_text(v->sub, sizeof(v->sub), "More", 0);
        set_text(v->title, sizeof(v->title), "More", 0);
        break;
    case PANEL_S_MEMBER: {
        const sb_member_t* m = member(p, p->sel_member);
        set_text(v->title, sizeof(v->title), m ? mname(p, m) : "PLAYER", 0);
        break;
    }
    default:                                             /* a heading row is the title */
        if (p->screen == PANEL_S_GAMES || p->screen == PANEL_S_RGAMES) set_text(v->sub, sizeof(v->sub), "Games", 0);
        if (p->n && p->row[0].kind == R_INFO) set_text(v->title, sizeof(v->title), unpad(p->row[from++].text), 0);
        else set_text(v->title, sizeof(v->title), "Online", 0);
        break;
    }
    v->kind = LP_PANEL;
    rows_view(p, v, from, LP_BOTTOM - LP_PANEL_Y(v->n_line));
}
