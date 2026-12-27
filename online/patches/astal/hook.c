/* Astal (USA) MK-81019 V1.003: the game's own two-player co-op online, one lockstep step per pass of its main loop at its
 * one pad read (NOTES.md). The lockstep transport is patches/common/lsnet.h. */

#define B(a) (*(volatile unsigned char *)(a))
#define W(a) (*(volatile unsigned short *)(a))
#define L(a) (*(volatile unsigned long *)(a))

#define GAME_ENTRY 0x060B0000                       /* A0SYS.BIN, the first read */
#define MAILBOX    ((volatile unsigned long *)0x06003FF8)      /* [0] session seed, [1] START seed 4C53 <seats> 02 */

#define PAD_READ   ((void (*)(void))0x060B804C)     /* the library's pads -> the game's pad words */
#define PAD_BSRF   0x060B09C4                       /* the main loop's call of it: bsrf by PAD_LIT */
#define PAD_LIT    0x060B0A3C
#define PER_GET    ((void (*)(const unsigned char **, const unsigned char **))0x060DFD98)  /* PER_GetPer: data, info */
#define PER_LIT    0x060B8100                       /* its pointer in the pad read, its only caller */
#define PAD_WORDS  0x060CF584                       /* both players' pad words, 24 bytes */
#define GAME_STATE 0x060DBB82                       /* its state and that one's step: 2, 2 once the opening movie is over */
#define SKIPPED    0x060DBB88                       /* a movie program's result: 1 when Start ended it */
#define FADE_POST  ((void (*)(void))0x060B7C2C)     /* starts the second CPU on the screen's fade, at a pass's start */
#define FADE_BSRF  0x060B0040                       /* the main loop's call of it: bsrf by FADE_LIT */
#define FADE_LIT   0x060B00D4
#define FADE_LEN   0x060D1C36                       /* its length, how far it is, and whether it holds at its end: */
#define FADE_AT    0x060D1C38                       /* the second CPU steps them while the stages write and 1-2 reads them */
#define FADE_HOLD  0x060D1C4C
#define UNCACHED   0x20000000
#define FADE_LEN0  0x060B63A8                       /* its pointers to them (0x060B62AC) */
#define FADE_LEN1  0x060B659C
#define FADE_AT0   0x060B63B0
#define FADE_AT1   0x060B6598
#define FADE_HOLD0 0x060B6594
#define JOB_POST   0x060B7EC2                       /* the second CPU's job, posted; the stages wait for it later */
#define JOB_FN     0x060D26B8
#define FTCSR      0xFFFFFE11                       /* bit 7: the second CPU's job is over */
#define CCR        0xFFFFFE92
#define LOAD_POLL  0x060B1478                       /* 1: a stage's files are in, the title picture may end */
#define LOAD_STATE 0x060DBA40                       /* STM_ExecServer's last answer */
#define LOAD_DONE  0x100
#define VOICE_POLL 0x060B8E78                       /* 2 no voice, 1 it has been spoken, 0 not yet */
#define VOICE      0x060DBB40                       /* the voice's task, its state at +17 */
#define PAUSE_POLL 0x060B8A88                       /* 1: the music stands still, the game may pause */
#define MUSIC      0x060DBB3C
#define RING_PART  0x060DBA68                       /* the sound buffer's quarter, and whether it is being filled */
#define RING_BUSY  0x060DBA6C
#define SOUND_CMD  ((void (*)(const unsigned char *))0x060B91C0)
#define PCM_STOP   0x86
#define IDLE_POLL  0x060B43B4                       /* 1: no scenery read under way, a stage may close its file */
#define DISC_MODE  0x060DB9D0                       /* 2, 4: such a read */
#define DISC_TICK  ((void (*)(void))0x060B41BC)     /* the main loop's own call, once a pass */
#define SCENE_LIT0 0x060B2FF8                       /* where the scenery's flag is cleared at a stage's start ... */
#define SCENE_LIT1 0x060B3560                       /* ... and set once its first part is in */
#define SCENE_FLAG 0x060D2ED4                       /* what the stages read */
#define SCENE_IDLE 2
#define RNG        0x060F5B08                       /* AA55AA55 at boot and at every stage's start: left alone */
#define TASKS      0x060C74F4                       /* the task list's head: next at +4, x and y at +36, +40 */
#define PROGRAM    0x06002000                       /* a stage's program: a jump to the address at +8 */
#define PROGRAM_TOP 0x06060000                      /* below what the game reads in once */
#define PROGRAM_IN 0x0600200C                       /* that address, the same in all of them */
#define PROGRAM_END 0x0605D000                      /* past the longest, R51.BIN */
#define VBL_OUT    ((void (*)(void))0x060E59A0)     /* all the game's vblank-out handler does */
#define VBL_BASE   0x060B0AAC                       /* what VBL_LIT counts from, where the game sets that handler */
#define VBL_LIT    0x060B0B68

#define LS_SEATS 2
#define LS_PADW  2
#define LS_MOVIE
#define LS_SENDS_SYNC               /* a console whose movie is over waits for the others' with LS_PAD_SYNC */
#define LS_LSR_GONE 120             /* a UART that reads 0xFF this often in a row: the call is lost */
#define LS_LEAVE_QUIET 20           /* fields with no step (a load, a wait) before hook_vbl watches A+B+C+Start */
#define LS_GUARD_PREP() igr_put()   /* the stage programs load over Aether's return code */
static void igr_put(void);
#ifdef HARNESS
#define LS_MB     0x260FE000        /* rig/lsharness.py's mailbox: the stages load over 0x06002800 */
#define LS_PADLOG
#endif
#define LS_NO_STUCK                 /* the freeze report: no vblank call yet (common/lsnet.h) */
#define LS_DROP_RESETS                  /* a lost call goes back to the room */
#include "lsnet.h"
#ifdef HARNESS
#define CALL_LOST() LS_MBP[0x158]   /* its lsnet reads a carrier always */
#else
#define CALL_LOST() (LS_GONE() || !(ls_rd(LS_MSR) & 0x80))
#endif
#include "ast_logic.h"
#include "ast_gate.h"

#define IGR_HOME  0x06002800
#define IGR_LONGS 0x152
#define IGR_SEAL  0xFFFFFFA5UL      /* menu/launcher/igr.h: what the code sums to */

static struct {
    unsigned long scene;            /* the game's writes of its scenery flag land here (SCENE_LIT0, 1) */
    unsigned long now, offered;     /* a movie's fields; the run whose pad went up from it, plus 1 */
    unsigned short mine;            /* this console's pad */
    unsigned char step;             /* the pad read runs for a step, not from a movie's vblank */
    unsigned char movie, skip;      /* a movie runs; somebody's Start ends it */
    unsigned char stopped;          /* this console's music stands still for a pause not yet granted */
    unsigned char low;              /* a movie's fields in a row without a bundle and without a carrier */
    unsigned char per[8], info[4];  /* what the pad read gets in place of the library's */
    struct gate gate;
    unsigned long igr[IGR_LONGS];
} G;

static unsigned long ls_hash(void)
{
    unsigned long h = L(RNG) ^ S.run, t = L(TASKS + 4);
    int n;

    for (n = 0; t && n < 256; n++, t = L(t + 4))
        if (L(t + 88) && L(t + 92))         /* what can be hit; an ornament's place may be a left stack word */
            h = (h << 5 | h >> 27) + L(t + 36) + (L(t + 40) << 1);
    return ls_fold(h);
}

/* This console's own pad, when the library has a new answer: are all four of the leave held? */
static int look(void)
{
    const unsigned char *data = 0, *info = 0;

    PER_GET(&data, &info);
    if (data)
        G.mine = ast_local(data, info);
    return (G.mine & LS_LEAVE) == LS_LEAVE;
}

/* A step's or a movie field's look. The quiet fields go first: hook_vbl must not ask the library in the middle of it. */
static void look_step(void)
{
    *(volatile unsigned char *)&ls_lq = 0;
    ls_leave_step(look());
}

/* In place of the vblank-out handler, which only jumps on: a load or a wait takes no step, so it watches the leave. */
void hook_vbl(void)
{
    VBL_OUT();
    if (S.seats)
        ls_leave_field(ls_lq == LS_LEAVE_QUIET && look());
}

/* Aether's return code back in its home, if the copy is whole; the guard then sums and enters it. */
static void igr_put(void)
{
    unsigned long sum = 0;
    int i;

    for (i = 0; i < IGR_LONGS; i++)
        sum += G.igr[i];
    if (sum != IGR_SEAL)
        return;
    for (i = 0; i < IGR_LONGS; i++)
        L(IGR_HOME + 4 * i) = G.igr[i];
    B(CCR) |= 0x10;                         /* purge: the stage's lines of that RAM */
}

/* A field of a movie, from its vblank: the run's pad goes up, and the run is taken once its bundle is in, never waited
   for. The movie sees a held Start from the run somebody pressed it, and no other button. */
static void movie_field(void)
{
    ls_pad p;
    int i;

    if (!G.movie) {
        G.movie = 1;
        G.skip = 0;
        G.offered = 0;
    }
    G.now++;
    look_step();
    ls_poll();
    if (G.offered != S.run + 1) {
        G.offered = S.run + 1;
        S.local = G.mine;
        ls_offer();
    }
    if (ls_ask(G.now)) {
        for (i = 0; i < S.seats; i++) {
            p = ls_pad_of(i);
            if (p < LS_PAD_ABSENT && p & LS_START)
                G.skip = 1;
        }
        S.run++;
        G.low = 0;
    } else if (!CALL_LOST()) {
        G.low = 0;
    } else if (++G.low == 2) {              /* as ls_wait: one read alone may be a glitch */
        S.seats = 0;
    }
    ast_put(G.per, G.skip ? LS_START : 0);
    ast_put(G.per + 4, 0);
}

/* In place of the library's answer in the game's pad read: called by the main loop, and by a movie's vblank. */
void hook_per(const unsigned char **data, const unsigned char **info)
{
    if (!S.seats) {
        PER_GET(data, info);
        return;
    }
    if (!G.step)
        movie_field();
    *data = G.per;
    *info = G.info;
}

static void zero(unsigned long *p, unsigned long *end, unsigned long sp)
{
    for (; p < end; p++)
        if ((unsigned long)p + 0x400 < sp || (unsigned long)p > sp + 0x100)
            *p = 0;
}

/* Once the opening movie's program is done: each console's had come to its own picture there, and the title, shorter than
   that, would leave the rest to the first stage. */
static void movie_sweep(void)
{
    unsigned long sp;

    __asm__ volatile("mov r15,%0" : "=r"(sp));
    if (L(GAME_STATE) == 0x00020002)
        zero((unsigned long *)PROGRAM, (unsigned long *)PROGRAM_TOP, sp);
}

/* The first pass after a movie: every console steps on, LS_PAD_SYNC up, until the run whose bundle says every seat's
   movie is over. All leave at that run with the same answer to whether it was skipped. */
static void movie_end(void)
{
    ls_pad p;
    int i, all;

    do {
        look_step();
        S.local = LS_PAD_SYNC;
        ls_next();
        for (all = 1, i = 0; i < S.seats; i++) {
            p = ls_pad_of(i);
            if (p < LS_PAD_ABSENT) {
                all = 0;
                if (p & LS_START)
                    G.skip = 1;
            }
        }
        S.run++;
    } while (!all && S.seats);
    G.movie = 0;
    W(SKIPPED) = G.skip;
    for (i = 0; i < 24; i += 4)
        L(PAD_WORDS + i) = 0;
}

/* The scenery's flag as the stages read it: set at one run on every console. */
static void scene(void)
{
    if (G.scene == SCENE_IDLE)
        return;
    if (S.seats ? gate_ask(&G.gate, Q_SCENE, G.scene == 1) : G.scene == 1) {
        G.scene = SCENE_IDLE;
        L(SCENE_FLAG) = 1;
    } else {
        L(SCENE_FLAG) = 0;
    }
}

/* The computer's bird looks for a way in steps, one a pass, and puts one off when the pass is nearly over by this
   console's own timer: the time it reads there is 0 now, so it never does. */
static void bird_untimed(void)
{
    unsigned long a;

    for (a = PROGRAM; a < PROGRAM_END; a += 2)
        if (W(a) == 0x6110 && W(a + 2) == 0x6330 && W(a + 4) == 0x611C && W(a + 6) == 0x633C) {
            W(a) = 0xE100;                  /* mov.b @r1,r1; mov.b @r3,r3 -> mov #0 */
            W(a + 2) = 0xE300;
            return;
        }
}

/* A new program's first call. */
static void hook_enter(void)
{
    B(CCR) |= 0x10;
    bird_untimed();
    W(PROGRAM + 6) = 0;                     /* FFFF again once another is read in */
    L(PROGRAM + 8) = PROGRAM_IN;
    B(CCR) |= 0x10;
    ((void (*)(void))PROGRAM_IN)();
}

static void program_watch(void)
{
    const volatile unsigned long *p = (const volatile unsigned long *)(PROGRAM | 0x20000000);

    if (p[0] != 0xD301432B || p[1] != 0x0009FFFF || p[2] != PROGRAM_IN)
        return;
    L(PROGRAM + 8) = (unsigned long)hook_enter;
    B(CCR) |= 0x10;
}

/* In place of the main loop's pad read, once a pass after its frame wait: one lockstep step. */
void hook_pad(void)
{
    const ls_pad *row;

    program_watch();
    if (S.seats && !S.armed)
        ls_arm();
    if (S.seats && G.movie)
        movie_end();
    if (S.seats)
        movie_sweep();
    scene();
    if (S.seats) {
        look_step();
        S.local = G.mine | gate_say(&G.gate);
        ls_next();
    }
    if (S.seats) {
        row = S.q[S.run % LS_QN];
        gate_take(&G.gate, row, S.seats);
        ast_put(G.per, row[0]);
        ast_put(G.per + 4, S.seats > 1 ? row[1] : 0);
        G.step = 1;
    }
    PAD_READ();
    if (S.seats) {
        G.step = 0;
        LS_SNAP();
        S.run++;
    }
}

/* The second CPU's own copy of the fade's words. It is idle here, since the last pass's end: its step becomes the
   program's, unless that wrote one meanwhile, and it starts on what the program has now. */
static struct {
    unsigned short len, at, was;
    unsigned char hold;
} F __attribute__((aligned(16)));

void hook_fade(void)
{
    if (W(FADE_AT | UNCACHED) == F.was)
        W(FADE_AT) = W((unsigned long)&F.at | UNCACHED);
    F.was = F.at = W(FADE_AT | UNCACHED);
    F.len = W(FADE_LEN | UNCACHED);
    F.hold = B(FADE_HOLD | UNCACHED);
    FADE_POST();
}

/* In place of the second CPU's start: its job is over before the first goes on, so neither sees the other half done. */
void hook_job(unsigned long job)
{
    L(JOB_FN) = job;
    (void)B(FTCSR);
    B(FTCSR) = 0;                           /* an end the last stage did not wait for */
    W(0x21000000) = 0xFFFF;
    while (!(B(FTCSR) & 0x80))              /* left set: the stage's own wait takes it */
        ;
    B(CCR) |= 0x10;
}

int hook_load(void)
{
    int in = L(LOAD_STATE) == LOAD_DONE;

    return S.seats ? gate_ask(&G.gate, Q_LOAD, in) : in;
}

int hook_voice(void)
{
    unsigned long v = L(VOICE);
    int over;

    if (!v)
        return 2;
    over = B(v + 17) == 4;
    return S.seats ? gate_ask(&G.gate, Q_VOICE, over) : over;
}

/* The music can stop in one part of its buffer only, so each console's stops when it comes there. */
static int music_stops(void)
{
    unsigned char cmd[16];
    unsigned long v = L(VOICE);
    int state = v ? B(v + 17) : 0;

    if (state == 1)
        return 1;
    if (state != 4 && (L(RING_PART) != 1 || L(RING_BUSY)))
        return 0;
    cmd[0] = PCM_STOP;
    cmd[2] = 0;
    SOUND_CMD(cmd);
    return 1;
}

int hook_pause(void)
{
    if (!L(MUSIC) && !L(VOICE))
        return 1;
    if (!G.stopped)
        G.stopped = (unsigned char)music_stops();
    if (S.seats ? !gate_ask(&G.gate, Q_PAUSE, G.stopped) : !G.stopped)
        return 0;
    G.stopped = 0;
    return 1;
}

static int disc_idle(void)
{
    return L(DISC_MODE) != 2 && L(DISC_MODE) != 4;
}

int hook_idle(void)
{
    if (!S.seats)
        return disc_idle();
    if (!gate_ask(&G.gate, Q_IDLE, disc_idle()))
        return 0;
    while (!disc_idle())                    /* a read begun since this console said it stood still */
        DISC_TICK();
    return 1;
}

/* What a session changes in A0SYS.BIN: every word is checked first. */
static const unsigned long stock[][2] = {
    { FADE_LIT, 0x00007BE8 }, { FADE_LEN0, FADE_LEN }, { FADE_LEN1, FADE_LEN }, { FADE_AT0, FADE_AT }, { FADE_AT1, FADE_AT },
    { FADE_HOLD0, FADE_HOLD }, { VBL_LIT, 0x000061B0 }, { PAD_LIT, 0x00007684 }, { PER_LIT, 0x060DFD98 },
    { SCENE_LIT0, SCENE_FLAG }, { SCENE_LIT1, SCENE_FLAG },
    { JOB_POST - 2, 0x2650D306 }, { JOB_POST + 2, 0x2342D206 }, { JOB_POST + 6, 0xD306000B }, { JOB_POST + 10, 0x2321FFFF },
    { LOAD_POLL, 0x4F22D30D }, { VOICE_POLL, 0xD0186002 }, { PAUSE_POLL, 0x4F227FF0 }, { IDLE_POLL, 0xD007A004 },
};

static void divert(unsigned long at, unsigned long to)
{
    L(at) = 0xD001402B;                     /* mov.l @(4,pc),r0; jmp @r0; nop; nop; .long to */
    L(at + 4) = 0x00090009;
    L(at + 8) = to;
}

static int patch_game(void)
{
    unsigned i;

    for (i = 0; i < sizeof stock / sizeof stock[0]; i++)
        if (L(stock[i][0]) != stock[i][1])
            return 0;
    L(FADE_LIT) = (unsigned long)hook_fade - (FADE_BSRF + 4);
    L(FADE_LEN0) = L(FADE_LEN1) = (unsigned long)&F.len;
    L(FADE_AT0) = L(FADE_AT1) = (unsigned long)&F.at;
    L(FADE_HOLD0) = (unsigned long)&F.hold;
    L(PAD_LIT) = (unsigned long)hook_pad - (PAD_BSRF + 4);
    L(VBL_LIT) = (unsigned long)hook_vbl - VBL_BASE;
    L(PER_LIT) = (unsigned long)hook_per;
    L(SCENE_LIT0) = L(SCENE_LIT1) = (unsigned long)&G.scene;
    W(JOB_POST) = 0x0009;
    divert(JOB_POST + 2, (unsigned long)hook_job);
    divert(LOAD_POLL, (unsigned long)hook_load);
    divert(VOICE_POLL, (unsigned long)hook_voice);
    divert(PAUSE_POLL, (unsigned long)hook_pause);
    divert(IDLE_POLL, (unsigned long)hook_idle);
    return 1;
}

extern unsigned long bss_start[], bss_end[], hook_end[];

/* In place of the IP's jump to A0SYS.BIN: take START's seed; in a session patch the program and keep Aether's return
   code; zero the RAM the switchboard and the boot left; enter the game. */
void __attribute__((noreturn)) hook_boot(void)
{
    unsigned long sp;
    int i;

    __asm__ volatile("mov r15,%0" : "=r"(sp));
    zero(bss_start, bss_end, sp);
    G.scene = SCENE_IDLE;
    G.info[1] = G.info[3] = 1;
    ls_take_seed(MAILBOX[1]);
    MAILBOX[0] = MAILBOX[1] = 0;            /* a warm reset must not find it again */
    if (S.seats && !patch_game())
        S.seats = 0;
    if (S.seats) {
        for (i = 0; i < IGR_LONGS; i++)     /* cache-through: the IP's own lines may be cached there */
            G.igr[i] = L((IGR_HOME | 0x20000000) + 4 * i);
        zero((unsigned long *)0x06002000, (unsigned long *)0x06004000, sp);
    }
    zero((unsigned long *)0x06004000, (unsigned long *)GAME_ENTRY, sp);
    zero(hook_end, bss_start, sp);
    zero(bss_end, (unsigned long *)0x06100000, sp);
    zero((unsigned long *)0x00200000, (unsigned long *)0x00300000, sp);
    LS_JMP(GAME_ENTRY);
}
