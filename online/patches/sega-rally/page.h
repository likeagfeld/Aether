/* COMPUTER CARS, OFF or ON: one more page of the two player battle's menu, after SLOWER CAR BOOST. It is that page once
 * more (its enter 0x06032BE4, its step 0x06032996) with a title put together from the menu's own letters. */

#define PAGE       0x060A8800       /* the menu's step */
#define PICKED     0x060A88DE       /* 1 chosen, 2 back */
#define CURSOR     0x060C203C       /* SLOWER CAR BOOST's, in the save */
#define BOOST      0x060AA826       /* ... and what the race takes */
#define BOOST_IN   0x06032BE4
#define SOUNDS     0x060AAA34       /* how many are asked for this step, then their numbers */
#define TITLES     0x002A7E00       /* the titles as cells: width, height, then a word each */
#define DELAYED    (TITLES + 0x23C) /* DELAYED START, 19 by 2: its cells between the ends are rewritten for ours */
#define CELLS      (17 * 2)
#define CHAR(c)    (0x25E10000 + 32 * ((c) & 0x3FF))
#define TITLE_AT   0x25E38418

static struct {
    unsigned char page;             /* 1 while ours is up */
    unsigned char boost, cursor;    /* SLOWER CAR BOOST's, kept over ours */
    unsigned char ours;             /* DELAYED START's cells hold our title */
    unsigned long was[CELLS][16], now[CELLS][16];
} P;

T2 static unsigned long title_cell(int i)
{
    return CHAR(W(DELAYED + 4 + 2 * (i < 17 ? 1 + i : 3 + i)));
}

T2 static void title_back(void)
{
    int i, k;

    for (i = 0; P.ours && i < CELLS; i++)
        for (k = 0; k < 16; k++)
            L(title_cell(i) + 4 * k) = P.was[i][k];
    P.ours = 0;
}

/* COMPUTER CARS, 136 dots: which title, its first column, how many. */
static const struct { unsigned short map; unsigned char x, n; } LETTERS[] = {
    {0x180, 82, 11}, {0x180, 30, 11}, {0x460, 18, 13}, {0x068, 37, 10}, {0x2D8, 57, 11}, {0x2B4, 53, 9}, {0x180, 55, 10},
    {0x180, 65, 11}, {0x180, 76, 5}, {0x180, 81, 12}, {0x180, 93, 11}, {0x180, 104, 11}, {0x180, 153, 11},
};

T2 static void title_ours(void)
{
    int i, k, x, y, at = 0;

    for (i = 0; i < (int)(sizeof LETTERS / sizeof *LETTERS); i++)
        for (x = LETTERS[i].x; x < LETTERS[i].x + LETTERS[i].n; x++, at++)
            for (y = 0; y < 16; y++) {
                unsigned long map = TITLES + LETTERS[i].map;
                unsigned long c = CHAR(W(map + 4 + 2 * ((y >> 3) * W(map) + (x >> 3))));

                ((unsigned char *)P.now[(y >> 3) * 17 + (at >> 3)])[(y & 7) * 8 + (at & 7)] = B(c + (y & 7) * 8 + (x & 7));
            }
    for (i = 0; i < CELLS; i++)
        for (k = 0; k < 16; k++) {
            P.was[i][k] = L(title_cell(i) + 4 * k);
            L(title_cell(i) + 4 * k) = P.now[i][k];
        }
    P.ours = 1;
    for (y = 0; y < 2; y++)
        for (x = -2; x < 24; x++)
            W(TITLE_AT + 128 * y + 2 * x) = x < 0 || x >= 19 ? 0 : W(DELAYED + 4 + 2 * (19 * y + x)) | 0x2000;
}

/* In place of the page's own drawing (0x060344D2), and of the page before it (0x06034458), which has DELAYED START. */
T2 void hook_title(void)
{
    title_back();
    car_call(0x060344D2, 0, 0, 0);
    if (P.page)
        title_ours();
}
T2 void hook_delayed(void)
{
    title_back();
    car_call(0x06034458, 0, 0, 0);
}

/* In place of SLOWER CAR BOOST's step. */
T2 void hook_page(void)
{
    int picked;

    car_call(0x06032996, 0, 0, 0);
    picked = W(PICKED);
    if (!picked || (!P.page && (picked != 1 || !S.seats)))
        return;
    if (!P.page) {
        P.page = 1;
        P.boost = B(BOOST);
        P.cursor = B(CURSOR);
        B(CURSOR) = C.want;
        B(SOUNDS + B(SOUNDS)) = 73;     /* "on", not the last page's "done" */
    } else {
        P.page = 0;
        if (picked == 1)
            C.want = B(CURSOR);
        B(CURSOR) = P.cursor;
        B(BOOST) = P.boost;
        if (picked == 1)
            return;
        W(PICKED) = 1;                  /* back is SLOWER CAR BOOST, not the page before it */
    }
    L(PAGE) = BOOST_IN;
}
