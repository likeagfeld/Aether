/* lint.h - reads the command list screen.c wrote (g_v1) and finds text that runs off the screen, over a border, out of
 * its panel, or into other text. Included by test_lobby.c after screen.c. */

static struct { int16_t group, run; uint8_t border, bar; } g_px[224][320];
static struct { int x0, x1; } g_grp[2048];
static int g_bad;

static void lint_say(const char* scene, const char* what, int run, int x, int y)
{
    if (g_bad++ < 40) printf("FAIL %s: text %d %s at %d,%d\n", scene, run, what, x, y);
}

static uint8_t lint_nibble(uint32_t tex, uint32_t i)
{
    uint16_t w = g_v1.vram[(tex + i / 2u) / 2u];
    uint8_t b = (uint8_t)(((tex + i / 2u) & 1u) ? w & 255u : w >> 8);
    return (uint8_t)((i & 1u) ? b & 15u : b >> 4);
}

/* The problems on this screen, printed. */
static int lint(const char* scene)
{
    int groups = 0, run = 0, grp = 0, said = -1, was = g_bad;
    int px0 = 0, py0 = 0, px1 = 0, py1 = 0, prect = 0, sx = 0, sy = 0, sw = 0;
    uint16_t pcol = 0, plut = 0;
    memset(g_px, 0, sizeof(g_px));
    for (uint32_t slot = FIRST;; slot++) {
        const uint16_t* d = &g_v1.vram[slot * (SATURN_VDP1_HW_CMD_BYTES / 2u)];
        int x0 = (int16_t)d[6], y0 = (int16_t)d[7];
        if (d[0] & SATURN_VDP1_HW_CMD_END) break;
        if ((d[0] & 15u) == SATURN_VDP1_HW_CMD_POLYGON) {
            int x1 = (int16_t)d[10], y1 = (int16_t)d[11], thin;
            thin = x1 - x0 < 2 || (y1 - y0 < 2 && x1 - x0 > 4 && !s_has_card);
            int joins = prect && ((y0 == py0 && y1 == py1 && x0 == px1 + 1) || (d[3] == pcol && y0 == py1 + 1));
            int inset = prect && x0 == px0 + 1 && y0 == py0 + 1 && x1 == px1 - 1 && y1 == py1 - 1;
            if (x0 < 0 || y0 < 0 || x1 > 319 || y1 > 223) { lint_say(scene, "(a box) is off the screen", 0, x0, y0); continue; }
            if (x1 - x0 == 1 && y1 - y0 < 8) {           /* a ping's bar */
                for (int y = y0; y <= y1; y++)
                    for (int x = x0; x <= x1; x++) {
                        if (g_px[y][x].run && said != g_px[y][x].run) lint_say(scene, "is under a ping's bars", said = g_px[y][x].run, x, y);
                        int g = g_px[y][x].group;
                        if (g && g_grp[g].x1 - g_grp[g].x0 < 5 && said != -2) lint_say(scene, "(none): a dot is under a ping's bars", said = -2, x, y);
                        g_px[y][x].bar = 1;
                    }
                continue;
            }
            if (!joins) { groups++; g_grp[groups].x0 = x0; g_grp[groups].x1 = x1; }
            if (x0 < g_grp[groups].x0) g_grp[groups].x0 = x0;
            if (x1 > g_grp[groups].x1) g_grp[groups].x1 = x1;
            for (int y = y0; y <= y1; y++)
                for (int x = x0; x <= x1; x++) {         /* the list room's cursor bar begins on the last line of the row above */
                    if (g_px[y][x].run && y1 - y0 < 30 && said != g_px[y][x].run && !(s_is_room && y == y0))
                        lint_say(scene, "is under a box", said = g_px[y][x].run, x, y);
                    if (g_px[y][x].bar && x1 - x0 < 5 && said != -2) lint_say(scene, "(none): a dot is over a ping's bars", said = -2, x, y);
                    g_px[y][x].run = 0;
                    g_px[y][x].bar = 0;
                    g_px[y][x].group = (int16_t)groups;
                    g_px[y][x].border = (uint8_t)thin;
                }
            for (int y = py0; joins && y0 == py1 + 1 && y <= py1; y++)     /* a circle's rows are no lines */
                for (int x = px0; x <= px1; x++) g_px[y][x].border = 0;
            if (joins && y0 == py1 + 1)
                for (int y = y0; y <= y1; y++)
                    for (int x = x0; x <= x1; x++) g_px[y][x].border = 0;
            for (int x = px0; inset && x <= px1; x++) g_px[py0][x].border = g_px[py1][x].border = 1;
            for (int y = py0; inset && y <= py1; y++) g_px[y][px0].border = g_px[y][px1].border = 1;
            prect = 1; px0 = x0; py0 = y0; px1 = x1; py1 = y1; pcol = d[3];
            continue;
        }
        int w = ((d[5] >> 8) & 63) * 8, h = d[5] & 255;
        uint32_t tex = (uint32_t)d[4] * 8u;
        if (prect || d[3] != plut || x0 < sx || x0 > sx + sw + 12 || y0 > sy + 16 || y0 < sy - 16) { run++; grp = -1; }
        prect = 0; plut = d[3]; sx = x0; sy = y0; sw = w;
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++) {
                int xx = x0 + x, yy = y0 + y;
                const char* what = 0;
                if (lint_nibble(tex, (uint32_t)(y * w + x)) < 5) continue;
                if (xx < 0 || yy < 0 || xx > 319 || yy > 223) what = "is off the screen";
                else {
                    int g = g_px[yy][xx].group;
                    if (grp < 0) grp = g;
                    if (g_px[yy][xx].border) what = "is on a border";
                    else if ((grp ? !g || xx < g_grp[grp].x0 || xx > g_grp[grp].x1 : g) && !s_lname) what = "leaves its panel";
                    for (int k = -1; k < 2; k++)
                        if (xx + k >= 0 && xx + k < 320 && g_px[yy][xx + k].bar) what = "touches a ping's bars";
                    for (int k = -1; k < 2; k++)
                        if (xx + k >= 0 && xx + k < 320 && g_px[yy][xx + k].run && g_px[yy][xx + k].run != run)
                            what = "runs into other text";
                    g_px[yy][xx].run = (int16_t)run;
                }
                if (what && said != run) lint_say(scene, what, said = run, xx, yy);
            }
    }
    if (s_slot >= CMD_MAX) { g_bad++; printf("FAIL %s: the command list is full\n", scene); }
    if (s_luts >= LUT_MAX) { g_bad++; printf("FAIL %s: the lookup tables are full\n", scene); }
    return g_bad - was;
}
