/* Street Racer Extra (Japan): 2 to 8 players online (NOTES.md). The lockstep transport is patches/common/lsnet.h. */

#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)
#define BIOS_BUP_TBL  (*(unsigned long *)0x06000354)

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))
#define FN(a) ((unsigned long (*)())(a))

#define GAME_MAIN  0x06010464
#define VBLANK_IN  0x06025724
#define VBLANK_OUT 0x06025F90
#define FRAME_CHANGE 0x06026944
#define GET_PADS   0x06029024           /* SBL PER_GetPer, which leaves two pointers: the pads, 17 bytes each (+1 the kind, +2 the buttons) */
#define PAD_DATA   0x060C55F4           /* .l */
#define PAD_INFO   0x060C55F8
#define HELD       0x060C7A08           /* .w a player: B C A St U D L R, above them - - - L Z Y X R */
#define NOT_BEFORE 0x060C590C           /* .w a player: the inverse of HELD a field ago */
#define THERE      0x060C583C           /* .w a player: has a pad */
#define PADS       0x060D4EE8           /* .w: pads found - 1 */
#define COUNT      0x060D64C4           /* .l: fields; waits, blinking and cursors go by it */
#define IN_MENU    0x060F18B8           /* .w: 0 a race: COUNT goes up in the vblank-in, else in the vblank-out */
#define DRAWING    0x060DB030           /* .w: 1 a race's picture is being made: the vblank-in sends none */
#define LATE       0x060C5794           /* .w: fields since a race's picture began; if any, the race takes a second pass */
#define FADES      0x060D47CC           /* .l: FADE_A + FADE_B */
#define FADE_A     0x060EBFAC           /* .l: fields still to fade; LEVEL_A goes up by STEP_A at each */
#define FADE_B     0x060EBFD4
#define LEVEL_A    0x060C8D98
#define LEVEL_B    0x060C8DA0
#define STEP_A     0x060F195C
#define STEP_B     0x060F1984
#define LAST       0x060DFCC4           /* .w: players - 1 */
#define VIEWS      0x060C7788           /* .w: views - 1: 0, 1, 2, 3, 5, 7 */
#define ANGLES     0x060C76DC           /* .w: the row of camera settings, by the number of players */
#define CAMERAS    0x060D49D0           /* .w: how many of that row's four are used, by 0x0021F520 */
#define SHARED     0x060D4EEC           /* .w: one view for all */
#define RUMBLE     0x060C7A04           /* .w: the arena */
#define CAMERA(v)  (0x060F52F0 + 40 * (v))
#define FOLLOWS    0x060C5744           /* .w a view: its car */
#define PLACES     0x060F18C4           /* .w a car: its place at the end, -1 before */
#define RACERS     0x060C7864           /* .w a car: its driver; the vblank-in goes by it when COLOURS says so */
#define COLOURS    0x060C7774           /* .w */
#define ORDER      0x060C7A58           /* .w a place: its car */
#define OUT        0x060D4ACC           /* .w: the arena: the car that is just out, -1 */
#define LAST_CAR   0x060C5824           /* .w */
#define PAUSE      0x060C787C           /* .w */
#define CAR(i)     (0x060D5800 + 0x18C * (i))
#define MOVIE      0x00214168
#define COMPUTER(i) (CAR(i) + 0x110)    /* .b: 1 the computer drives it */
#define FINISHED(i) (CAR(i) + 0x70)     /* .l: passes since it was through, 0 before */
#define PLAYED     0x060C79F0           /* .w a player: the buttons a race's last pass took, in a playback the recorded ones */
#define RUNNING    0x060F18BC           /* .w: the race has started */
#define PAGE       0x060DA518           /* .l: the menu page's script */
#define CLOCK      0x060D4ADC           /* .l: a race's time */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 02 */

#define IN_MOVIE   1                    /* a spare bit of the pad on the line: a movie plays on that console */
#define PLAYERS    8
#define LS_SEATS   PLAYERS
#define LS_PADW    2
#define LS_READ2                        /* says LS_CAP_READ2: the vblank-out reads the FIFO (no ls_read2 call) */
#ifdef HARNESS
#define LS_MB      0x26002800
#define LS_PADLOG
const unsigned long MB_HARNESS = 0x06002800;
#endif
#define LS_NO_STUCK
#define LS_DROP_RESETS                  /* a lost call goes back to the room */
#define LS_PLACE
#define LS_MOVIE
#define LS_SENDS_SYNC                   /* a console whose movie is over waits for the others' with LS_PAD_SYNC */
#ifndef HARNESS
#define LS_IGR_DIAG                     /* ls_sysres reports Aether's guard and stub to the helper first (igrdiag.h) */
#endif
#include "lsnet.h"

static struct {
    unsigned short own, pad[PLAYERS];   /* own: wire form; pad: the game's */
    unsigned char rx, seat;             /* rx: the step reads the FIFO itself */
    unsigned char turned;               /* the cars stand in another order (hook_notes) */
    unsigned char view;                 /* a race whose views each console shows one of: its own */
    unsigned short views;               /* VIEWS in it */
    unsigned short idle[PLAYERS];       /* steps without a button in this menu page, race or pause (WHERE) */
    unsigned char driven[PLAYERS];      /* the computer drives that player's car */
    unsigned long where;
    unsigned char movie, skip;          /* one plays; somebody pressed START in it */
    unsigned long stepped;              /* hook_count at the last step */
    unsigned long fields, offered;      /* a movie's: its vblanks; the run whose pad went up, +1 */
} G;
volatile unsigned short hook_button;     /* player 1's buttons as a movie reads them */
volatile unsigned short hook_views;     /* VIEWS as the vblank-in and the line interrupt see it: how the screen is laid out */
volatile unsigned long hook_count;      /* fields as COUNT has them on the retail disc */

static unsigned long ls_hash(void)
{
    unsigned long v = L(CLOCK), p;
    int i;

    for (i = 0; i < PLAYERS; i++) {
        p = CAR(i);
        v = (v << 1 | v >> 31) ^ L(p) ^ L(p + 4);
    }
    return ls_fold(v);
}

static void fade(void)
{
    unsigned long a = L(FADE_A), b = L(FADE_B);

    if (a) {
        L(LEVEL_A) += L(STEP_A);
        L(FADE_A) = --a;
    }
    if (b) {
        L(LEVEL_B) += L(STEP_B);
        L(FADE_B) = --b;
    }
    L(FADES) = a + b;
}

/* The game's vblank-in; a session's fades go by steps but in a movie. */
void vblank_in(void)
{
    unsigned long a, b, n;
    unsigned short colours;

    hook_views = G.view && !W(IN_MENU) ? 0 : W(VIEWS);
    if (!W(IN_MENU))
        hook_count++;
    if (!S.seats || G.movie) {
        FN(VBLANK_IN)();
        return;
    }
    a = L(FADE_A);
    b = L(FADE_B);
    n = L(FADES);
    colours = W(COLOURS);
    if (G.turned)
        W(COLOURS) = 0;
    L(FADE_A) = L(FADE_B) = 0;
    if (!W(IN_MENU))
        L(COUNT)--;                     /* it counts one up */
    FN(VBLANK_IN)();
    L(FADE_A) = a;
    L(FADE_B) = b;
    L(FADES) = n;
    if (G.turned)
        W(COLOURS) = colours;
}

/* This console's first pad, as it goes on the line. */
static unsigned short own_pad(void)
{
    const volatile unsigned char *p = (const volatile unsigned char *)L(PAD_DATA);
    unsigned short v;
    int i;

    for (i = 0; i < 12; i++, p += 17)
        if (p[1] == 0x02 || p[1] == 0x16) {
            v = ~(p[2] << 8 | p[3]) & 0xFFF8;
            if ((v & 0x3000) == 0x3000)     /* U and D together: never a pad the helper reserves */
                v &= ~0x2000;
            return v;
        }
    return 0;
}

/* A player who left has a pad nobody presses. After a while without a button the computer drives that car, until one is
   pressed; in a menu, and in a pause, such a player presses what the first of the others does. A race goes by the pads it played,
   so a playback of it comes out the same. */
static void nobody(unsigned short *raw)
{
    unsigned long where = L(PAGE) + W(IN_MENU) + (W(PAUSE) ? 0x100 : 0);
    int i, race = !W(IN_MENU) && !W(PAUSE), limit = W(IN_MENU) ? 1800 : 600;
    unsigned short first = 0;

    for (i = S.seats; i--; ) {
        if ((race ? W(PLAYED + 2 * i) : raw[i]) || where != G.where)
            G.idle[i] = 0;
        else if (G.idle[i] < limit)
            G.idle[i]++;
        if (G.idle[i] < limit)
            first = raw[i];
    }
    G.where = where;
    for (i = 0; i < S.seats; i++) {
        if (!race) {
            if (G.idle[i] == limit)
                raw[i] = first;
        } else if (i <= W(LAST) && W(RUNNING) && !W(RUMBLE) && !L(FINISHED(i))) {
            if (G.idle[i] == limit)
                B(COMPUTER(i)) = G.driven[i] = 1;
            else if (G.driven[i])
                B(COMPUTER(i)) = G.driven[i] = 0;
        } else
            G.driven[i] = 0;
    }
}

/* A run's pads for the game; whether every console's movie is over: no pad says IN_MOVIE (a player who left has none). */
static int take(void)
{
    unsigned short b, raw[PLAYERS];
    int i, over = 1;

    if (S.place >= 1 && S.place <= PLAYERS)
        G.seat = S.place - 1;
    for (i = 0; i < PLAYERS; i++) {
        b = i < S.seats ? ls_pad_of(i) : LS_PAD_ABSENT;
        if (b >= LS_PAD_ABSENT)         /* or LS_PAD_SYNC */
            b = 0;
        if (b & IN_MOVIE)
            over = 0;
        b &= ~IN_MOVIE;
        if ((b & LS_ABCS) == LS_ABCS)   /* the leaving player's A+B+C+Start would reset every console's game */
            b &= ~LS_START;
        if (G.movie && b & LS_START)
            G.skip = 8;
        raw[i] = b;
    }
    nobody(raw);
    for (i = 0; i < PLAYERS; i++) {
        W(NOT_BEFORE + 2 * i) = ~G.pad[i];
        W(HELD + 2 * i) = G.pad[i] = raw[i] >> 8 | raw[i] << 8;
        W(THERE + 2 * i) = i < S.seats;
    }
    W(PADS) = S.seats - 1;
    if (!G.movie) {                     /* the rig's hold in the vblank would starve the movie */
        LS_SNAP();
    }
    S.run++;
    return over;
}

/* The game's vblank-out, which reads the pads into its tables; in a session the step does that. While a movie plays there is no
   step: at most one run a field is taken here, and only when its bundle is in, so the movie goes on at its own speed. */
void vblank_out(void)
{
    if (!S.seats) {
        FN(VBLANK_OUT)();
        hook_button = W(HELD);
    } else {
        FN(FRAME_CHANGE)();
        FN(GET_PADS)(PAD_DATA, PAD_INFO);
        G.own = own_pad();
        ls_leave_watch((G.own & LS_LEAVE) == LS_LEAVE);
        G.fields++;
        if (G.movie) {
            ls_poll();
            if (G.offered != S.run + 1) {
                S.local = G.own | IN_MOVIE;
                ls_offer();
                G.offered = S.run + 1;
            }
            if (ls_ask(G.fields))
                take();
            hook_button = G.skip;
        } else if (S.armed && !*(volatile unsigned char *)&G.rx)
            ls_rx();
    }
    if (W(IN_MENU))
        hook_count++;
}
/* Both keep every register as the game's handlers do. */
__asm__(".text\n.global _hook_in\n_hook_in:\n  sts.l pr,@-r15\n  mov.l r0,@-r15\n  mov.l 1f,r0\n  bra 9f\n  mov.l r0,@-r15\n"
        ".global _hook_out\n_hook_out:\n  sts.l pr,@-r15\n  mov.l r0,@-r15\n  mov.l 2f,r0\n  mov.l r0,@-r15\n"
        "9: mov.l r1,@-r15\n  mov.l r2,@-r15\n  mov.l r3,@-r15\n  mov.l r4,@-r15\n  mov.l r5,@-r15\n  mov.l r6,@-r15\n"
        "  mov.l r7,@-r15\n  sts.l mach,@-r15\n  sts.l macl,@-r15\n  mov.l @(36,r15),r0\n  jsr @r0\n  nop\n"
        "  lds.l @r15+,macl\n  lds.l @r15+,mach\n  mov.l @r15+,r7\n  mov.l @r15+,r6\n  mov.l @r15+,r5\n  mov.l @r15+,r4\n"
        "  mov.l @r15+,r3\n  mov.l @r15+,r2\n  mov.l @r15+,r1\n  add #4,r15\n  mov.l @r15+,r0\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n1: .long _vblank_in\n2: .long _vblank_out\n");

/* A session's step: FIELDS is how many of the retail disc's it stands for. */
static void step(int fields)
{
    int i;

    if (!S.armed)
        ls_arm();
    S.local = G.own;
    *(volatile unsigned char *)&G.rx = 1;
    ls_next();
    *(volatile unsigned char *)&G.rx = 0;
    for (i = 0; i < fields; i++)
        fade();
    L(COUNT) += fields;
    take();
}

/* The end of a picture (0x06020F94), of the menus and all else (hook_frame) or of a race (hook_race). */
static void picture(int fields)
{
    unsigned long now = hook_count;
    unsigned short drawing;

    FN(0x0602BB98)(0x060D650C);         /* the drive: its lid, the music */
    FN(0x06021508)();
    FN(0x06012EF0)();
    if (!S.seats) {
        while (hook_count == now)
            ;
        return;
    }
    while (hook_count == now || hook_count - G.stepped < (unsigned long)fields)
        ;
    drawing = W(DRAWING);
    W(DRAWING) = 1;                     /* the vblank sends the picture once: it adds 32 bytes to the list each time */
    step(fields);
    W(DRAWING) = drawing;
    G.stepped = hook_count;
}

void hook_frame(void)
{
    picture(1);
}

void hook_race(void)
{
    picture(2);
}

static void swap(unsigned long a, unsigned long b, int words)
{
    unsigned short v;

    for (; words--; a += 2, b += 2) {
        v = W(a);
        W(a) = W(b);
        W(b) = v;
    }
}

/* What each view has of its own, .w a view: its car, its camera's choice, how high that moves, whether it is free and where
   it looks. */
static const unsigned long of_view[] = {FOLLOWS, 0x060D441C, 0x060EBFE0, 0x060C781C, 0x060D47DC};

/* Our own view in the place of the first and only one, then back. */
static void own_view(int on)
{
    int i, j, v = G.seat <= G.views ? G.seat : 0;
    unsigned long c;
    unsigned char b;

    if (!G.view)
        return;
    W(VIEWS) = on ? 0 : G.views;
    if (!v)
        return;
    swap(CAMERA(0), CAMERA(v), 20);
    for (i = 0; i < 5; i++)
        swap(of_view[i], of_view[i] + 2 * v, 1);
    for (i = 0; i < 8; i++) {
        c = CAR(i);                     /* the car's picture as each view sees it */
        swap(c + 0x7E, c + 0x7E + 2 * v, 1);
        for (j = 0x124; j <= 0x164; j += 8) {
            b = B(c + j);
            B(c + j) = B(c + j + v);
            B(c + j + v) = b;
        }
    }
}

/* A race's drawing (0x06022598): a session always takes the second pass after it, in which no button is new. */
void hook_draw(void)
{
    int i;

    own_view(1);
    if (G.view && W(RUMBLE) && !W(PAUSE))
        FN(0x06024B5C)();               /* who is out sees the arena from above: the game asks for more than one view */
    FN(0x06022598)();
    own_view(0);
    if (!S.seats)
        return;
    W(LATE) = 1;
    for (i = 0; i < PLAYERS; i++)
        W(NOT_BEFORE + 2 * i) = ~G.pad[i];
}

/* A car's number while ours, V, stands first. */
static int turned(int car, int v)
{
    return car == 0 ? v : car == v ? 0 : car;
}

/* The notes on the screen (0x00211924: the countdown, the wrong way, who is out, the place at the end) take car I for view I:
   ours stands first meanwhile, but not in a pause, which names players. */
void hook_notes(void)
{
    int i, v = G.view && !W(PAUSE) && G.seat <= G.views ? G.seat : 0;
    unsigned short car = W(FOLLOWS), out, first = W(ORDER);

    if (v) {
        for (i = 0; W(RUMBLE) && W(OUT) == 0xFFFF && i <= W(LAST_CAR); i++)     /* as it does: the game goes by OUT */
            if (W(CAR(i) + 0xDE))
                W(OUT) = i;
        out = W(OUT);
        *(volatile unsigned char *)&G.turned = 1;
        swap(CAR(0), CAR(v), 0x18C / 2);
        swap(PLACES, PLACES + 2 * v, 1);
        swap(RACERS, RACERS + 2 * v, 1);
        W(FOLLOWS) = turned(car, v);
        W(ORDER) = turned(first, v);
        W(OUT) = turned(out, v);
    }
    FN(0x00211924)();
    if (v) {
        swap(CAR(0), CAR(v), 0x18C / 2);
        swap(PLACES, PLACES + 2 * v, 1);
        swap(RACERS, RACERS + 2 * v, 1);
        W(FOLLOWS) = car;
        W(ORDER) = first;
        W(OUT) = out;
        *(volatile unsigned char *)&G.turned = 0;
    }
}

/* How it puts a sign there (0x0602179C): the number after PLAYER, put from 0x00212344, is our seat's. */
void hook_sign(long tile, long x, long y, long colour)
{
    if (G.view && (unsigned long)__builtin_return_address(0) == 0x00212348)
        tile += G.seat;
    FN(0x0602179C)(tile, x, y, colour);
}

/* The cars that are heard (0x06018A88): those near our own view. */
void hook_near(void)
{
    own_view(1);
    FN(0x06018A88)();
    own_view(0);
}

/* A race's set-up: the cars' speeds (0x002031F8) as many players have them, the course (0x00200000) and the screen
   (0x00202E34) as for one. */
void hook_speeds(long how)
{
    G.views = W(VIEWS);
    G.view = S.seats && G.views && !W(SHARED);
    if (G.view) {
        W(ANGLES) = 0;
        W(CAMERAS) = B(0x0021F520);
    }
    FN(0x002031F8)(how);
}

void hook_course(long which)
{
    unsigned short last = W(LAST);

    if (G.view)
        W(VIEWS) = W(LAST) = 0;
    FN(0x00200000)(which);
    W(LAST) = last;
}

void hook_screen(void)
{
    FN(0x00202E34)();
    if (G.view)
        W(VIEWS) = G.views;
}

/* Waits for the end of a fade, without a step. */
static void faded(void)
{
    unsigned long now;

    while (*(volatile unsigned long *)FADES)
        if (S.seats) {
            now = hook_count;
            while (hook_count == now)
                ;
            fade();
        }
}

/* Fades out (0x06020FDC). */
void hook_fade_out(void)
{
    FN(0x06020FFC)();
    faded();
}

/* A menu that leads to another (0x00207CAC) waits for a fade in a loop of its own, which hook_none ends at once. */
const unsigned long hook_none = 0;

void hook_page(void)
{
    faded();
    FN(0x00203730)();
}

/* A movie's own loop (0x00214168): START of anyone ends it for all, and who is through waits for the others. */
long hook_movie(long a, long b, long c, long d)
{
    long r;
    int over;

    if (S.seats && !S.armed)
        ls_arm();
    hook_button = G.skip = 0;
    G.offered = 0;
    *(volatile unsigned char *)&G.movie = S.seats > 0;
    r = FN(MOVIE)(a, b, c, d);
    *(volatile unsigned char *)&G.movie = 0;
    if (!S.seats)
        return r;
    while (L(FADES))
        fade();
    *(volatile unsigned char *)&G.rx = 1;
    do {
        S.local = LS_PAD_SYNC;
        ls_next();
        over = take();
    } while (!over);
    *(volatile unsigned char *)&G.rx = 0;
    return r;
}

/* The title (0x0020F62C): in a session all is open, as the end of the last cup leaves it (0x00208AB0): the cups, the courses, the
   ninth racer. Not before it: the company logos load the menus' pictures only while nothing is won. */
void hook_title(void)
{
    static const struct { unsigned long at, v; } menu[] = {
        {0x002255B4, 0x0007FF62}, {0x002255C8, 0x0007FF62}, {0x002255DC, 0x0007FF62}, {0x002255E0, 0x002212EC},
        {0x002255EC, 60}, {0x00225600, 80}, {0x00225690, 80}, {0x00225694, 1}, {0x00225698, 1}};
    static const unsigned long won[] = {0x060C8974, 0x060EC028, 0x060DB280, 0x060EBFA0, 0x060D2FC8};
    int i;

    if (S.seats) {
        for (i = 0; i < 5; i++)
            W(won[i]) = 1;
        W(0x060DB05C) = 80;
        B(0x00221AFC + 8) = 'T';
        B(0x00221AFC + 104) = 'Y';
        for (i = 0; i < 9; i++)
            L(menu[i].at) = menu[i].v;
    }
    FN(0x0020F62C)();
}

/* The save: a session's consoles see the host's alone (patches/common/lssave.h), staged at SAVE_STAGE. */
typedef long (*bup4)(long, long, long, long);
static unsigned long save[(8 + 36 + 0x400) / 4];
#define LS_SAVE_AT   save
#define LS_SAVE_MAX  0x0400
#define LS_SAVE_REAL(op, a, b, c, d) ((bup4)((unsigned long *)BIOS_BUP_TBL)[op])(a, b, c, d)
#include "lssave.h"
#define SAVE_STAGE ((struct ls_save *)0x002FC000)

extern const unsigned long bup_fake[11];
/* The BIOS's table (*0x06000354), entries 0-10, each passing its index to ls_bup as a fifth argument. */
__asm__(".text\n"
        "_bup_e0: bra 1f\n mov #0,r0\n_bup_e3: bra 1f\n mov #3,r0\n_bup_e4: bra 1f\n mov #4,r0\n"
        "_bup_e5: bra 1f\n mov #5,r0\n_bup_e6: bra 1f\n mov #6,r0\n_bup_e7: bra 1f\n mov #7,r0\n_bup_e10: mov #10,r0\n"
        "1:\n  sts.l pr,@-r15\n  mov.l r0,@-r15\n  mov.l 2f,r0\n  jsr @r0\n  nop\n"
        "  add #4,r15\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n2: .long _ls_bup\n"
        ".global _bup_fake\n"
        "_bup_fake: .long _bup_e0,_bup_e0,_bup_e0,_bup_e3,_bup_e4,_bup_e5,_bup_e6,_bup_e7,_bup_e0,_bup_e0,_bup_e10\n");

unsigned long hook_bup_tbl;

/* BUP_Init: in a session the game sees the built-in device alone, whatever this console has. */
static void hook_bup_init(long lib, long work, long cfg)
{
    static unsigned short own[6];
    int i;

    BIOS_BUP_INIT(lib, work, LS_SAVE_ON() ? (long)own : cfg);
    hook_bup_tbl = BIOS_BUP_TBL;
    if (LS_SAVE_ON()) {
        hook_bup_tbl = (unsigned long)bup_fake;
        for (i = 0; i < 6; i++)
            ((volatile unsigned short *)cfg)[i] = i < 2;
    }
}
const unsigned long hook_bup_init_ptr = (unsigned long)hook_bup_init;

extern unsigned long bss_start[], bss_end[], text2[], text2_end[], hook_load[];

static void boot(void)
{
#ifdef HARNESS
    int i;

    for (i = 0; i < 0x200; i += 4)
        L(0x06002800 + i) = 0;
#endif
    if (ls_take_seed(MAILBOX[1])) {
        if (SAVE_STAGE->magic == LS_SAVE_MAGIC && SAVE_STAGE->len <= LS_SAVE_MAX)
            ls_save_copy((volatile unsigned char *)LS_SAVE, (const volatile unsigned char *)SAVE_STAGE,
                         8 + (SAVE_STAGE->len ? 36 + SAVE_STAGE->len : 0));
        LS_SAVE->magic = LS_SAVE_MAGIC;
    }
    MAILBOX[0] = MAILBOX[1] = 0;
    FN(GAME_MAIN)();
}
void (*const hook_main)(void) = boot;

/* In place of the game's main program, called by its start code. */
__attribute__((section(".boot"))) void hook_boot(void)
{
    const unsigned long *from = hook_load;
    unsigned long *p;

    for (p = text2; p < text2_end; )
        *p++ = *from++;
    for (p = bss_start; p < bss_end; p++)
        *p = 0;
    (*(void (*const volatile *)(void))&hook_main)();
}
