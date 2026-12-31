/* aether/updbox.h - the box for p2upd.h, of this disc's program and the lobby disc's: the offer, the bar, what went wrong. Until it
 * returns, the program's call waits. pressed: the panel's buttons since the last field. */
#ifndef UPDBOX_H
#define UPDBOX_H

#define UPD_ALONE 6u                            /* fields A stays alone before it counts: A+B+C+Start pressed unevenly is no yes */
#define UPD_READ  10u                           /* fields a new box takes no press: it was for what stood there before */

static void upd_box(const panel_draw_t* d, unsigned (*pressed)(void))
{
    int shown = UPD_NOTHING, bar = -1;
    uint32_t a = 0, from = 0;
    bool yes = false;
    unsigned keys = 0;

    for (upd_begin(); upd_step(keys) != UPD_CALL;) {
        int look = upd_look(), at = look == UPD_GOES ? upd_percent() : -1;
        if (look != UPD_NOTHING && (look != shown || at != bar)) {
            char text[48];
            panel_card_t c = { look == UPD_RESTARTS ? PANEL_CARD_BUSY : PANEL_CARD_MESSAGE, 0, upd_text(text), 0,
                               look != UPD_OFFER ? 0 : g_upd.restart ? "A: Restart now   B: Later" : "A: Update now   B: Later" };
            d->begin(d->user);
            screen_bar(at);
            d->card(d->user, &c);
            d->end(d->user);
            if (look != shown) from = g_frames + UPD_READ;
            shown = look;
            bar = at;
        }
        for (uint32_t f = g_frames; f == g_frames;) tick_quiet();
        unsigned in = shown == UPD_NOTHING ? 0 : pressed();
        if (before(from)) in = 0;
        if (in & PANEL_A) { yes = true; a = g_frames + UPD_ALONE; }
        if (in & ~(unsigned)PANEL_A) yes = false;
        keys = in & PANEL_B ? UPD_NO : yes && !before(a) ? UPD_YES : 0;
    }
}
#endif
