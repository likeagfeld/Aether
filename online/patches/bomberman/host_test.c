/* hook.c on the host, for test_host.py: the game's words are variables here and the UART is two byte queues. A field is
 * the vblank pad read (hook_getper) and, once the tick it counts is due, the input task's step (hook_step), at most one
 * every EVERY fields (a movie's decoder starves that task). stdin, one command per line:
 *   movie 0|1      hook_movie's flag
 *   every N        the input task runs at most every N fields
 *   pad HEX        this console's buttons from now on (the game's high byte)
 *   down HEX       bytes from the helper, read at the next field
 *   late HEX       bytes that come only while the hook waits (at its next carrier read)
 *   due N          the game asks for its scroll to be copied: at the next vblank-in, which also takes the request
 *   past 0|1       1: a wait runs into the next picture; the vblank-in and vblank-out it held come right after it
 *   step           hook_step alone, with whatever bundles are in, and the vblank-in its wait held
 *   scroll         prints "C late on-time due": copies made in a picture, in the vblank, and the request left
 *   value          prints "C request": the request the last copy took
 *   lsr HEX        every UART register reads this from now on
 *   busy 0|1       this console's stream (or CD track) is still playing
 *   ask 0|1|2|3    each step's object task puts no question, the stream's, the track's, the stream's twice; "A run" when
 *                  it is answered ("B run": the second answer in that step differs)
 *   stream [N]     hook_streamwait, N times (the commands after it run in its sleeps); "L run" when it returns, "H run" for a hold
 *   offline        no session
 *   play           hook_movie: the movie fills the player's buffers, and once more in the first field after it; when it
 *                  returns, "M run" and "Z from to" for each stretch of RAM that is 0 (before a movie none is)
 *   f N            N fields, each printing "F field run ticks bytes-sent[ RESET]" */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define LS_HOST
#define __asm__(...) struct host_unused
static unsigned char down[4096], sent[4096], late[64];
static int nlate, dh, dt, nsent, gone = -1, resets, reads;
static unsigned long g_ist;
static int past, copies[2], took;

static unsigned char ls_rd(int r)
{
    if (++reads > 1000000) {
        printf("HUNG\n");
        exit(3);
    }
    if (gone >= 0)
        return (unsigned char)gone;
    if (r == 24 && nlate) {
        g_ist = past ? 2 : 0;
        memcpy(down + dh, late, nlate);
        dh += nlate;
        nlate = 0;
    }
    return r == 20 ? 0x60 | (dh != dt) : r == 24 ? 0x80 : dh != dt ? down[dt++] : 0;
}

static void ls_wr(unsigned char v)
{
    sent[nsent++] = v;
}

static void ls_sysres(void)
{
    resets++;
}

static unsigned long ls_mask_irq(void)
{
    return 0;
}

static void ls_unmask_irq(unsigned long sr)
{
    (void)sr;
}

#include "hook.c"

unsigned long g_ticks, g_last, g_vbin, g_rng[56], g_lits[8];
unsigned short g_logical[12], g_edges, g_clk[2];
unsigned char g_tasks[18 * 88], g_stm;
unsigned short g_due;
volatile unsigned long bomb_seed;
const unsigned long bup_fake[11];
void (*const bomb_lib_unused)(void) = 0;
unsigned long hook_start[1], image_end[1], hook_end[1];
static unsigned char buttons;
static int busy, asking, fields, holds, movie_late;
static unsigned char low[1 << 20], high[1 << 20];
static per_rec raw[12];
static unsigned char rawports[4];

int g_getper(per_rec **r, unsigned char **p)
{
    raw[0].size = 2;
    raw[0].data = (unsigned short)~(buttons << 8);
    *r = raw;
    *p = rawports;
    return 0;
}

void g_step(void) {}
int g_busy(void) { return busy; }
int g_status(unsigned long h) { (void)h; return busy ? 1 : 5; }
void g_server(unsigned long h) { (void)h; busy = ++holds < 5; }      /* a held step's stream ends after a few passes */
void g_finish(void) { printf("H %lu\n", S.run); }
void g_cdstat(unsigned char *stat) { *stat = busy ? 3 : 0; }
void g_none(void) {}
static int pass(void);

volatile unsigned int *g_ram(unsigned long a)
{
    return (volatile unsigned int *)((a >> 20 == 0x060 ? high : a >> 20 == 2 ? low : 0) + (a & 0xFFFFF));
}

/* The player's own arguments: its work area and its buffer. */
static void movie_fills(int v)
{
    memset((void *)g_ram(0x002F0000), v, 0x3190);
    memset((void *)g_ram(0x060C341C), v, 0x2D000);
}

void movie_body(long file, long mask, volatile unsigned short *skip)
{
    (void)file, (void)mask, (void)skip;
    movie_fills(0x55);
    movie_late = 1;
}

static void print_zeros(const unsigned char *m, unsigned long base)
{
    int i, from;

    for (i = 0; i < 1 << 20; i++) {
        for (from = i; i < 1 << 20 && !m[i]; i++)
            ;
        if (i > from)
            printf("Z %lu %lu\n", base + from, base + i);
    }
}

void g_sleep(int n)
{
    (void)n;
    if (!pass())
        exit(0);
    if (movie_late)
        movie_fills(0x66);
    movie_late = 0;
}
void hook_title_stub(void) {}
void bomb_lib_local(void) {}

static void vblank_in(int late)
{
    copies[late] += g_due != 0;
    took = g_due ? g_due : took;
    g_due = 0;
}

/* What a wait into the next picture held, taken as the hook lets interrupts in again: the vblank-in, then the pad read. */
static void held_irqs(per_rec **r, unsigned char **p)
{
    if (!g_ist)
        return;
    g_ist = 0;
    vblank_in(1);
    hook_getper(r, p);
}

/* The object task's step: the question, until it is answered. */
static void objects(void)
{
    unsigned char st[12];
    int again = asking & 1 ? hook_ask_stream() : asking == 2 ? (hook_ask_track(st), st[0] == 3) : 1;

    if (asking == 3 && hook_ask_stream() != again)
        printf("B %lu\n", S.run);
    if (!again) {
        asking = 0;
        printf("A %lu\n", S.run);
    }
}

/* The commands up to one field, and that field. 0: no more of them. */
static int pass(void)
{
    static char line[8192], arg[8192];
    static int field, every = 1, since = 100;
    int n, i;
    unsigned int b;
    per_rec *r;
    unsigned char *p;

    while (!fields) {
        if (!fgets(line, sizeof line, stdin))
            return 0;
        arg[0] = 0;
        sscanf(line, "%*s %8191s", arg);
        n = atoi(arg);
        if (!strncmp(line, "movie", 5))
            G.movie = (unsigned char)n;
        else if (!strncmp(line, "every", 5))
            every = n;
        else if (!strncmp(line, "pad", 3))
            buttons = (unsigned char)strtoul(arg, 0, 16);
        else if (!strncmp(line, "due", 3))
            g_due = (unsigned short)n;
        else if (!strncmp(line, "past", 4))
            past = n;
        else if (!strncmp(line, "step", 4)) {
            hook_step();
            if (g_ist)
                vblank_in(1);
            g_ist = 0;
        } else if (!strncmp(line, "scroll", 6))
            printf("C %d %d %d\n", copies[1], copies[0], g_due);
        else if (!strncmp(line, "value", 5))
            printf("C %d\n", took);
        else if (!strncmp(line, "lsr", 3))
            gone = (int)strtoul(arg, 0, 16);
        else if (!strncmp(line, "busy", 4)) {
            busy = n;
            holds = 0;
        } else if (!strncmp(line, "ask", 3))
            asking = n;
        else if (!strncmp(line, "offline", 7))
            S.seats = 0;
        else if (!strncmp(line, "stream", 6)) {
            for (i = 0; i < (n ? n : 1); i++) {
                hook_streamwait();
                printf("L %lu\n", S.run);
            }
        } else if (!strncmp(line, "play", 4)) {
            memset(low, 0x77, sizeof low);
            memset(high, 0x77, sizeof high);
            hook_movie(0, 0);
            printf("M %lu\n", S.run);
            print_zeros(low, 0x200000);
            print_zeros(high, 0x6000000);
        } else if (!strncmp(line, "down", 4))
            for (i = 0; sscanf(arg + i, "%2x", &b) == 1; i += 2)
                down[dh++] = (unsigned char)b;
        else if (!strncmp(line, "late", 4))
            for (i = 0; sscanf(arg + i, "%2x", &b) == 1; i += 2)
                late[nlate++] = (unsigned char)b;
        else
            fields = n;
    }
    fields--;
    nsent = resets = 0;
    hook_getper(&r, &p);
    held_irqs(&r, &p);
    g_ticks++;                              /* as the vblank pad read does after it */
    if (g_ticks != g_last && ++since >= every && S.seats) {
        since = 0;
        g_last = g_ticks;
        hook_step();
    }
    if (asking)
        objects();
    vblank_in(0);
    printf("F %d %lu %lu ", field++, S.run, g_ticks);
    for (i = 0; i < nsent; i++)
        printf("%02X", sent[i]);
    printf(nsent ? "%s\n" : "-%s\n", resets ? " RESET" : "");
    return 1;
}

int main(void)
{
    unsigned long sp = INPUT_SP, two = 2;

    setvbuf(stdout, 0, _IOLBF, 0);
    memcpy(g_tasks, &two, sizeof two);
    memcpy(g_tasks + 20, &sp, sizeof sp);
    started = 1;
    if (!ls_take_seed(0x4C530201))
        return 2;
    ls_arm();
    while (pass())
        ;
    return 0;
}
