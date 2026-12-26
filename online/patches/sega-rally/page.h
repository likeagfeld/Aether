/* COMPUTER CARS, OFF, ON or ARCADE: one more page of the two player battle's menu, after SLOWER CAR BOOST. It is that page
 * once more (its enter 0x06032BE4), with words put together from the menu's own letters. */

#define PAGE       0x060A8800       /* the menu's step */
#define PICKED     0x060A88DE       /* 1 chosen, 2 back */
#define MOVED      0x060A88C0       /* up -1, down 1 */
#define CURSOR     0x060C203C       /* SLOWER CAR BOOST's, in the save */
#define BOOST      0x060AA826       /* ... and what the race takes */
#define DELAYS     0x060AA8E2       /* DELAYED START's: two words */
#define BOOST_IN   0x06032BE4
#define MENU_DONE  0x06032C34
#define SOUNDS     0x060AAA34       /* how many are asked for this step, then their numbers */
#define TITLES     0x002A7E00       /* the menu's words as cells: width, height, then a word each */
#define DELAYED    (TITLES + 0x23C) /* DELAYED START, 19 by 2: its cells between the ends are rewritten for our title */
#define TIMELAG    (TITLES + 0x460) /* TIME LAG, 10 by 2: rewritten for ARCADE */
#define OFF_WORD   (TITLES + 0x39C)
#define ON_WORD    (TITLES + 0x3B4)
#define TITLE_W    17
#define ARCADE_W   9
#define CHAR(c)    (0x25E10000 + 32 * ((c) & 0x3FF))
#define TITLE_AT   0x25E38418
#define WORDS_AT   0x25E386B8

struct letter { unsigned short map; unsigned char x, n; };

static struct {
    unsigned char page;             /* 1 while ours is up */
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

/* Which word, a letter's first column in it, how many. */
static const struct letter COMPUTER_CARS[] = {
    {0x180, 82, 11}, {0x180, 30, 11}, {0x460, 18, 13}, {0x068, 37, 10}, {0x2D8, 57, 11}, {0x2B4, 53, 9}, {0x180, 55, 10},
    {0x180, 65, 11}, {0x180, 76, 5}, {0x180, 81, 12}, {0x180, 93, 11}, {0x180, 104, 11}, {0x180, 153, 11}, {0, 0, 0},
};
static const struct letter ARCADE[] = {
    {0x304, 8, 13}, {0x28C, 45, 10}, {0x104, 2, 11}, {0x304, 9, 12}, {0x28C, 2, 12}, {0x28C, 14, 10}, {0, 0, 0},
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

/* The three words, the one the cursor is on in the menu's colour for it. */
T2 static void draw_words(int on)
{
    int i, x, y;

    for (i = 0; i < 3; i++) {
        unsigned long map = i == 0 ? OFF_WORD : i == 1 ? ON_WORD : TIMELAG;
        int w = i == 2 ? ARCADE_W : W(map);

        for (y = 0; y < 2; y++)
            for (x = 0; x < w; x++)
                W(WORDS_AT + 0x100 * i + 0x80 * y + 2 * x) = W(map + 4 + 2 * (W(map) * y + x)) | (i == on ? 0x7000 : 0x3000);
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
    word_new(COMPUTER_CARS, DELAYED, 1, TITLE_W, P.was_title);
    word_new(ARCADE, TIMELAG, 0, ARCADE_W, P.was_word);
    P.ours = 1;
    for (y = 0; y < 2; y++)
        for (x = -2; x < 24; x++)
            W(TITLE_AT + 128 * y + 2 * x) = x < 0 || x >= 19 ? 0 : W(DELAYED + 4 + 2 * (19 * y + x)) | 0x2000;
    draw_words(C.want);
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

/* In place of SLOWER CAR BOOST's step; ours is the same with three words. */
T2 void hook_page(void)
{
    if (!P.page) {
        car_call(0x06032996, 0, 0, 0);
        if (W(PICKED) != 1 || S.seats != PLAYERS)
            return;
        P.page = 1;
        P.boost = B(BOOST);
        P.cursor = B(CURSOR);
        B(CURSOR) = C.want == 1;
        B(SOUNDS + B(SOUNDS)) = 73;     /* "on", not the last page's "done" */
        L(PAGE) = BOOST_IN;
        return;
    }
    W(PICKED) = 0;
    car_call(0x0602DDF6, 0, 0, 0);
    if (W(MOVED)) {
        C.want = C.want + SW(MOVED) < 0 ? 2 : C.want + SW(MOVED) > 2 ? 0 : C.want + SW(MOVED);
        sound(72);
    }
    draw_words(C.want);
    if (!W(PICKED))
        return;
    P.page = 0;
    B(CURSOR) = P.cursor;
    B(BOOST) = P.boost;
    if (W(PICKED) == 1) {
        sound(78);
        L(PAGE) = MENU_DONE;
        if (C.want == 2) {              /* from the first course, both from the line at once */
            W(COURSE) = 0;
            A.leg = 0;
            A.from = COMPUTERS;
            L(DELAYS) = 0;
        }
    } else {
        sound(77);
        W(PICKED) = 1;                  /* back is SLOWER CAR BOOST, not the page before it */
        L(PAGE) = BOOST_IN;
    }
}
