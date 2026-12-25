/* bomb_sites.h: every word the hook writes into 0KRNL.BIN once it is in RAM (the file on the disc stays retail).
 * BP(addr, width, retail, ours): applied only when each site reads its retail value or ours (width 4: literal-pool
 * words, 2: instructions, 1: a byte). online/tools/oldnet.py reads the @table / @end markers (gate 3's RAM sites). */
#ifndef BOMB_SITES_H
#define BOMB_SITES_H

struct bomb_patch {
    unsigned long addr, retail, ours;
    unsigned char width;
};
#define KP(a, w, o, v) { (a), (o), (unsigned long)(v), (w) }
#define BOMB_N(t) (sizeof(t) / sizeof((t)[0]))

/* 0KRNL.BIN reaches Hudson's library only through these 26 literal words naming its table slots (0x06002F00 + slot).
 * They name our table (bomb_lib) instead: the library is never loaded. LIB(slot): our slot. */
#define LIB(s) ((unsigned long)bomb_lib + (s))

/* Put in RAM by hook_boot before the kernel runs. */
/* @table bomb_boot /BOMSS/0KRNL.BIN 0x06006000 */
static const struct bomb_patch bomb_boot[] = {
    KP(0x06007514, 4, 0x06098EA4, hook_getper),  /* SBL's per-get, called by the vblank-out pad read */
    KP(0x060070D0, 4, 0x06029364, hook_step),    /* the input task's per-frame step */
    KP(0x060B6B5F, 1, 'S', 'O'),                 /* "%s%02d"'s BOMBERSS_ -> BOMBERSO_: the online disc's own saves */
    KP(0x06007510, 4, 0x06002F5C, LIB(0x5C)),    /* the vblank-out pad read's per-field library call */
    KP(0x060290AC, 4, 0x06002F04, LIB(0x04)),    /* the boot's library init (0x06028FCC) */
    KP(0x060290C4, 4, 0x06002F24, LIB(0x24)),    /* the boot's session type: 0, local */
    KP(0x060290D0, 4, 0x06002F70, LIB(0x70)),
    KP(0x060290D4, 4, 0x06002F38, LIB(0x38)),
    KP(0x060290D8, 4, 0x06002F40, LIB(0x40)),
    KP(0x060290E4, 4, 0x06002F1C, LIB(0x1C)),
    KP(0x060290F0, 4, 0x06002F48, LIB(0x48)),
    KP(0x060290F8, 4, 0x06002F74, LIB(0x74)),
    KP(0x060290FC, 4, 0x06002F78, LIB(0x78)),
    KP(0x060291D8, 4, 0x06002F3C, LIB(0x3C)),
    KP(0x060291DC, 4, 0x06002F74, LIB(0x74)),
    KP(0x060291E0, 4, 0x06002F48, LIB(0x48)),
    KP(0x060291E8, 4, 0x06002F78, LIB(0x78)),
    KP(0x0602941C, 4, 0x06002F3C, LIB(0x3C)),
    KP(0x06029420, 4, 0x06002F74, LIB(0x74)),
    KP(0x06029424, 4, 0x06002F48, LIB(0x48)),
    KP(0x06029524, 4, 0x06002F6C, LIB(0x6C)),
    KP(0x06029528, 4, 0x06002F78, LIB(0x78)),
    KP(0x06029534, 4, 0x06002F3C, LIB(0x3C)),
    KP(0x06029538, 4, 0x06002F74, LIB(0x74)),
    KP(0x06029540, 4, 0x06002F48, LIB(0x48)),
    KP(0x06058E5C, 4, 0x06002F48, LIB(0x48)),
    KP(0x06058E60, 4, 0x06002F78, LIB(0x78)),
    KP(0x06058E68, 4, 0x06002F68, LIB(0x68)),
    KP(0x06058E6C, 4, 0x06002F3C, LIB(0x3C)),
};
/* @end */

/* A session's changes, at its start: waits on the clock or the CD drive would split the consoles (NOTES.md). */
/* @table bomb_session /BOMSS/0KRNL.BIN 0x06006000 */
static const struct bomb_patch bomb_session[] = {
    KP(0x0600B494, 2, 0x2FE6, 0xD034),           /* the movie player: mov.l @(MOVIE_LIT),r0; jmp @r0; nop */
    KP(0x0600B496, 2, 0x6053, 0x402B),
    KP(0x0600B498, 2, 0xD333, 0x0009),
    KP(0x0600B568, 4, 0x26006096, hook_movie),   /* its pool word (the skip test's pad pointer) */
    KP(0x06052058, 2, 0xBFB0, 0xE000),           /* the CD-DA start's poll of the drive: mov #0,r0 (not playing) */
    KP(0x06009F02, 2, 0x2FE6, 0xD001),           /* the wait for a stream: mov.l @(4,pc),r0; jmp @r0; nop */
    KP(0x06009F04, 2, 0x4F22, 0x402B),
    KP(0x06009F06, 2, 0xDE10, 0x0009),
    KP(0x06009F08, 4, 0xA0020009, hook_streamwait),
    KP(0x0608C0EC, 4, 0x06009EDA, hook_ask_stream),     /* world 5 stage 9's boss, dying: its stream over? */
    KP(0x06090184, 4, 0x06009EDA, hook_ask_stream),     /* the last boss, between its two forms */
    KP(0x060649B8, 4, 0x06095434, hook_ask_track),      /* the end of the staff roll: its CD track over? */
    KP(0x06052EB6, 2, 0x7EFF, 0x0009),           /* the title's countdown to the attract demo: nop */
    KP(0x060071EC, 4, 0x060293A4, 0x06029380),   /* the vblank pad read's A+B+C+Start reset: an rts */
    KP(0x0600627C, 2, 0x2008, 0x0018),           /* the main loop's A+B+C+Start soft reset: tst r0,r0 -> sett */
    KP(0x060522E4, 4, 0x06053C60, hook_title),   /* the call before the title's logo fly-in */
    KP(0x06052F78, 4, 0x260060B0, hook_title_stub),     /* the title loop's edge pointer */
    KP(0x06052E9C, 4, 0x6441644D, 0x440B0009),   /* ...read with jsr @r4; nop in place of mov.w @r4,r4 */
    KP(0x060390CC, 4, 0x06000358, &hook_bup_init_ptr),  /* the game's BUP_Init vector */
};
/* @end */

#endif
