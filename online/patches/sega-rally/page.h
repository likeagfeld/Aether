/* More pages of the two player battle's menu, after SLOWER CAR BOOST: COMPUTER CARS (OFF, ON, ARCADE), and with more than
 * two people the further ones' cars and gears. They are that page once more (its enter 0x06032BE4), with words put together from the menu's
 * own letters. */

#define PAGE       0x060A8800       /* the menu's step */
#define PICKED     0x060A88DE       /* 1 chosen, 2 back */
#define MOVED      0x060A88C0       /* up -1, down 1 */
#define CURSOR     0x060C203C       /* SLOWER CAR BOOST's, in the save */
#define LAPS_CURSOR 0x060C203A
#define DELAYS     0x060AA8E2       /* DELAYED START's: two words */
#define BOOST_IN   0x06032BE4
#define LAPS_IN    0x06032BD0
#define MENU_DONE  0x06032C34
#define SOUNDS     0x060AAA34       /* how many are asked for this step, then their numbers */
#define TITLES     0x002A7E00       /* the menu's words as cells: width, height, then a word each */
#define DELAYED    (TITLES + 0x23C) /* DELAYED START, 19 by 2: its cells between the ends are rewritten for our title */
#define TIMELAG    (TITLES + 0x460) /* TIME LAG, 10 by 2: rewritten for ARCADE */
#define OFF_WORD   (TITLES + 0x39C)
#define ON_WORD    (TITLES + 0x3B4)
#define CAR_WORDS  (TITLES + 0x104) /* CELICA; DELTA and STRATOS follow */
#define TITLE_W    17
#define ARCADE_W   9
#define CHAR(c)    (0x25E10000 + 32 * ((c) & 0x3FF))
#define TITLE_AT   0x25E38418
#define WORDS_AT   0x25E386B8

struct letter { unsigned short map; unsigned char x, n; };

static struct {
    unsigned char page;             /* the one of ours that is up: 1 COMPUTER CARS, 2 the third's car, 3 his gears, 4 and 5 the fourth's */
    unsigned char boost, cursor;    /* SLOWER CAR BOOST's, kept over ours */
    unsigned char ours;             /* the two words' cells hold ours */
    unsigned long was_title[2 * TITLE_W][16], was_word[2 * ARCADE_W][16], now[2 * TITLE_W][16];
} P;

T2 static unsigned long cell(unsigned long map, int first, int width, int i)
{
    return CHAR(W(map + 4 + 2 * (first + (i < width ? i : i - width + W(map)))));
}

T2 static void cells_back(unsigned long map, int first, int width, unsigned long (*was)[16])
{
    int i, k;

    for (i = 0; i < 2 * width; i++)
        for (k = 0; k < 16; k++)
            L(cell(map, first, width, i) + 4 * k) = was[i][k];
}

T2 static void words_back(void)
{
    if (P.ours) {
        cells_back(DELAYED, 1, TITLE_W, P.was_title);
        cells_back(TIMELAG, 0, ARCADE_W, P.was_word);
        P.ours = 0;
    }
}

/* Which word, a letter's first column in it, how many: 136 dots at most for a title, 72 for a word. */
T2_DATA static const struct letter COMPUTER_CARS[] = {
    {0x180, 82, 11}, {0x180, 30, 11}, {0x460, 18, 13}, {0x068, 37, 10}, {0x2D8, 57, 11}, {0x2B4, 53, 9}, {0x180, 55, 10},
    {0x180, 65, 11}, {0x180, 76, 5}, {0x180, 81, 12}, {0x180, 93, 11}, {0x180, 104, 11}, {0x180, 153, 11}, {0, 0, 0},
};
T2_DATA static const struct letter ARCADE[] = {
    {0x304, 8, 13}, {0x28C, 45, 10}, {0x104, 2, 11}, {0x304, 9, 12}, {0x28C, 2, 12}, {0x28C, 14, 10}, {0, 0, 0},
};

T2_DATA static const struct letter PLAYER_N[2][15] = {{
    {0x180, 0, 10}, {0x180, 0, 10}, {0x180, 0, 9}, {0x068, 37, 10}, {0x068, 18, 9}, {0x304, 9, 12}, {0x23C, 53, 9}, {0x180, 55, 10},
    {0x180, 65, 11}, {0x180, 76, 5}, {0x050, 2, 13}, {0x180, 0, 10}, {0x180, 0, 10}, {0x180, 0, 8}, {0, 0, 0},
}, {
    {0x180, 0, 10}, {0x180, 0, 10}, {0x180, 0, 9}, {0x068, 37, 10}, {0x068, 18, 9}, {0x304, 9, 12}, {0x23C, 53, 9}, {0x180, 55, 10},
    {0x180, 65, 11}, {0x180, 76, 5}, {0x08C, 2, 13}, {0x180, 0, 10}, {0x180, 0, 10}, {0x180, 0, 8}, {0, 0, 0},
}};
T2_DATA static const struct letter AT_MT[] = {      /* four cells each */
    {0x304, 8, 13}, {0x2B4, 53, 11}, {0x2B4, 62, 2}, {0x2B4, 62, 2}, {0x2B4, 62, 2}, {0x2B4, 62, 2},
    {0x460, 16, 15}, {0x2B4, 53, 11}, {0, 0, 0},
};

T2 static void word_new(const struct letter *l, unsigned long map, int first, int width, unsigned long (*was)[16])
{
    int i, k, x, y, at = 0;

    for (i = 0; i < 2 * width; i++)
        for (k = 0; k < 16; k++)
            P.now[i][k] = 0;
    for (; l->n; l++)
        for (x = l->x; x < l->x + l->n; x++, at++)
            for (y = 0; y < 16; y++) {
                unsigned long from = TITLES + l->map;

                ((unsigned char *)P.now[(y >> 3) * width + (at >> 3)])[(y & 7) * 8 + (at & 7)] =
                    B(CHAR(W(from + 4 + 2 * ((y >> 3) * W(from) + (x >> 3)))) + (y & 7) * 8 + (x & 7));
            }
    for (i = 0; i < 2 * width; i++)
        for (k = 0; k < 16; k++) {
            was[i][k] = L(cell(map, first, width, i) + 4 * k);
            L(cell(map, first, width, i) + 4 * k) = P.now[i][k];
        }
}

/* The page's words, the one the cursor is on in the menu's colour for it. */
T2 static void draw_word(int row, unsigned long map, int first, int w, int on)
{
    int x, y;

    for (y = 0; y < 2; y++)
        for (x = 0; x < 11; x++)
            W(WORDS_AT + 0x100 * row + 0x80 * y + 2 * x) = x < w ? W(map + 4 + 2 * (W(map) * y + first + x)) | (on ? 0x7000 : 0x3000) : 0;
}
T2 static void draw_words(void)
{
    int i, on = P.page == 1 ? C.want : P.page & 1 ? T.gear[P.page / 2 - 1] : T.type[P.page / 2 - 1];

    for (i = 0; i < 3; i++) {
        if (P.page == 1)
            draw_word(i, i == 0 ? OFF_WORD : i == 1 ? ON_WORD : TIMELAG, 0, i == 2 ? ARCADE_W : 5 - i, i == on);
        else if (!(P.page & 1))
            draw_word(i, i == 0 ? CAR_WORDS : i == 1 ? CAR_WORDS + 0x24 : CAR_WORDS + 0x44, 0, i == 0 ? 8 : i == 1 ? 7 : 10, i == on);
        else
            draw_word(i, TIMELAG, i * 4, i < 2 ? 4 : 0, i == on);
    }
}

/* In place of the page's own drawing (0x060344D2), and of the page before it (0x06034458), which has DELAYED START. */
T2 void hook_title(void)
{
    int x, y;

    words_back();
    car_call(0x060344D2, 0, 0, 0);
    if (!P.page)
        return;
    word_new(P.page == 1 ? COMPUTER_CARS : PLAYER_N[P.page / 2 - 1], DELAYED, 1, TITLE_W, P.was_title);
    word_new(P.page & 1 && P.page > 1 ? AT_MT : ARCADE, TIMELAG, 0, ARCADE_W, P.was_word);
    P.ours = 1;
    for (y = 0; y < 2; y++)
        for (x = -2; x < 24; x++)
            W(TITLE_AT + 128 * y + 2 * x) = x < 0 || x >= 19 ? 0 : W(DELAYED + 4 + 2 * (19 * y + x)) | 0x2000;
    draw_words();
}
/* The page's own cursor (0x06033E94) knows OFF and ON alone. */
T2 void hook_cursor(void)
{
    if (!P.page)
        car_call(0x06033E94, 0, 0, 0);
}
T2 void hook_delayed(void)
{
    words_back();
    car_call(0x06034458, 0, 0, 0);
}

T2 static void sound(int n)
{
    if (B(SOUNDS) != 15) {
        B(SOUNDS)++;
        B(SOUNDS + B(SOUNDS)) = n;
    }
}

T2 static int turned(int at, int by, int n)
{
    return at + by < 0 ? n - 1 : at + by >= n ? 0 : at + by;
}

/* In place of SLOWER CAR BOOST's step; ours is the same with their words. A further player's pages are worked by his pad. */
T2 void hook_page(void)
{
    int by, picked, page = P.page;

    if (!page) {
        car_call(0x06032996, 0, 0, 0);
        if (S.seats > PLAYERS && W(PICKED) > 1) {
            W(0x060A88A4) = B(LAPS_CURSOR);
            L(PAGE) = LAPS_IN;
        }
        if (W(PICKED) != 1 || !S.seats)
            return;
        P.page = S.seats > PLAYERS ? 2 : 1;
        P.boost = B(BOOST);
        P.cursor = B(CURSOR);
        B(SOUNDS + B(SOUNDS)) = 73;     /* "on", not the last page's "done" */
        L(PAGE) = BOOST_IN;
        return;
    }
    W(PICKED) = 0;
    if (page == 1) {
        car_call(0x0602DDF6, 0, 0, 0);
        by = SW(MOVED);
        picked = W(PICKED);
        if (by)
            C.want = turned(C.want, by, 3);
    } else {
        int k = page / 2 - 1, pad = W(PAD(k + 2) + 2);

        by = pad & 0x1000 ? -1 : pad & 0x2000 ? 1 : 0;
        picked = pad & 0x0E00 ? 1 : pad & 0x0100 ? 2 : 0;
        if (by && page & 1)
            T.gear[k] ^= 1;
        else if (by)
            T.type[k] = turned(T.type[k], by, 3);
    }
    if (by)
        sound(72);
    draw_words();
    if (!picked)
        return;
    B(BOOST) = P.boost;
    W(PICKED) = 1;                      /* also back leads to a page of ours or SLOWER CAR BOOST, never the one before that */
    L(PAGE) = BOOST_IN;
    sound(picked == 1 ? 73 : 77);
    if (picked == 2)
        P.page = page > 2 ? page - 1 : page == 1 && S.seats > PLAYERS ? 2 * S.seats - 3 : 0;
    else if (page > 1 && page < 2 * S.seats - 3)
        P.page = page + 1;
    else if (page > 1 && S.seats <= WITH_CARS)
        P.page = 1;
    else {
        P.page = 0;
        B(SOUNDS + B(SOUNDS)) = 78;
        L(PAGE) = MENU_DONE;
    }
    if (!P.page)
        B(CURSOR) = P.cursor;
    if (page == 1 && picked == 1 && C.want == 2) {      /* from the first course, all from the line at once */
        W(COURSE) = 0;
        A.leg = 0;
        A.from = COMPUTERS;
        L(DELAYS) = 0;
    }
}

/* The page of laps (0x06032780): TIME LAG stays for two, with more people the cursor goes past it. DELAYED START, the next
   page, knows two; with more it is left out both ways. */
T3 static void laps_only(int from)
{
    if (S.seats <= PLAYERS || B(LAPS_CURSOR) != 2)
        return;
    W(0x060A88A6) = 2;                  /* the line the light leaves, and the one it goes to */
    W(0x060A88A4) = B(LAPS_CURSOR) = from == 0;
    car_call(0x06033E94, 0, 0, 0);
}
T3 void hook_laps(void)
{
    int from = B(LAPS_CURSOR);

    laps_only(1);
    car_call(0x06032780, 0, 0, 0);
    laps_only(from);
    if (S.seats > PLAYERS && W(PICKED) == 1) {
        L(DELAYS) = 0;
        L(PAGE) = BOOST_IN;
    }
}
