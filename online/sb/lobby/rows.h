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
    ps(&s, "'s room \x7F Seats ");
    pnum(&s, e->taken);
    pc(&s, '/');
    pnum(&s, e->seats);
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
