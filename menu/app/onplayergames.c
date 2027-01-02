/* menu/app/onplayergames.c -- the games of the player whose card shows, asked of the helper a page at a time between
 * POLLs, the screen drawing on. BSD-3-Clause. */
#include "onglueparts.h"
#include <string.h>

typedef struct { om_cardgames *games; uint8_t head[3]; int cursor, at; } page;

static void page_row(const sb_game_t *game, void *ctx)
{
    page *p = (page *)ctx;
    if (p->head[0] != p->games->gen) {                  /* another list than the rows kept */
        memset(p->games->row, 0, sizeof p->games->row);
        p->games->gen = p->head[0];
    }
    om_cardgames_keep(p->games, p->cursor, p->at++, game->title,
                      game->flags & SB_GAME_HERE ? OM_CG_SHARED : game->flags & SB_GAME_OTHER_VERSION ? OM_CG_OTHER_DISC : OM_CG_THEIRS);
}

static void page_read(om_glue *g, page *p, int rows)
{
    int busy = (p->head[1] & SB_F_GAMES_BUSY) != 0;
    if (rows < 0 || busy || (!rows && p->head[2])) g->games_at = g_frames + g_fps;      /* again in a second */
    if (rows < 0 || busy) return;
    p->games->total = p->head[2] > OM_CARD_GAMES_MAX ? OM_CARD_GAMES_MAX : p->head[2];
    p->games->state = OM_CG_READ;
}

int player_games_step(om_glue *g, const om_onui *ui)
{
    om_cardgames *games = &g->card_games;
    page p = { games, { 0, 0, 0 }, 0, 0 };
    int rows, asked = g->games_asked;
    if (asked) g->games_asked = g->due = 0;
    if (ui->sc != OM_SC_PLAYER || !(sbc_helper_caps & SB_CAP_PLAYER_GAMES)) {
        games->peer = games->state = games->total = 0;
        return 0;
    }
    if (games->peer != ui->card.id) {
        memset(games, 0, sizeof *games);
        games->peer = ui->card.id;
        games->state = OM_CG_READING;
        g->games_at = g_frames;
        asked = 0;
    }
    if (g->due || (!asked && before(g->games_at))) return 0;
    p.cursor = om_cardgames_cursor(games, ui);
    p.at = asked ? g->games_from : om_cardgames_wanted(games, p.cursor);
    if (p.at < 0) return 0;
    g->games_from = (uint8_t)p.at;
    sbc_step = sbc_nowait = true;
    rows = sbc_games_page(games->peer, p.at, p.head, page_row, &p);
    sbc_step = sbc_nowait = false;
    if (rows < 0 && sbc_error == SB_E_PENDING) return g->games_asked = g->due = 1;
    page_read(g, &p, rows);
    return 0;
}
