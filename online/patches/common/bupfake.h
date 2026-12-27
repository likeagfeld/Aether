/* The backup RAM library a session's game finds, after lssave.h. The game's literals of 0x06000354 name hook_bup_tbl,
   those of 0x06000358 hook_bup_init_ptr. */

#ifndef LS_BUP_SECTION                  /* where the table's code goes */
#define LS_BUP_SECTION ".text"
#endif
#ifndef LS_BUP_TO                       /* what the table's entries call, their number a fifth argument */
#define LS_BUP_TO "_ls_bup"
#endif
#ifdef LS_BUP_VERIFY                    /* Verify is handed on too, not answered with 0 */
#define LS_BUP_E8 "_bup_e8: bra 1f\n mov #8,r0\n"
#define LS_BUP_8  "_bup_e8"
#else
#define LS_BUP_E8
#define LS_BUP_8  "_bup_e0"
#endif
#ifndef LS_BUP_ATTR                     /* hook_bup_init's attributes */
#define LS_BUP_ATTR
#endif

#define BIOS_BUP_INIT (*(void (**)(long, long, long))0x06000358)

extern const unsigned long bup_fake[11];
__asm__(".section " LS_BUP_SECTION ",\"ax\"\n .align 2\n"
        "_bup_e0: bra 1f\n mov #0,r0\n_bup_e3: bra 1f\n mov #3,r0\n_bup_e4: bra 1f\n mov #4,r0\n"
        "_bup_e5: bra 1f\n mov #5,r0\n_bup_e6: bra 1f\n mov #6,r0\n_bup_e7: bra 1f\n mov #7,r0\n"
        LS_BUP_E8 "_bup_e10: mov #10,r0\n"
        "1:\n  sts.l pr,@-r15\n  mov.l r0,@-r15\n  mov.l 2f,r0\n  jsr @r0\n  nop\n"
        "  add #4,r15\n  lds.l @r15+,pr\n  rts\n  nop\n"
        "  .align 2\n2: .long " LS_BUP_TO "\n"
        ".global _bup_fake\n"
        "_bup_fake: .long _bup_e0,_bup_e0,_bup_e0,_bup_e3,_bup_e4,_bup_e5,_bup_e6,_bup_e7," LS_BUP_8 ",_bup_e0,_bup_e10\n"
        ".text\n");

unsigned long hook_bup_tbl;

#ifndef LS_BUP_OWN_INIT                 /* else the hook has its own */
/* The BIOS's own runs in a session too, its device list kept in the hook's G.bupcfg: its table serves the host's writes. */
LS_BUP_ATTR static void hook_bup_init(long lib, long work, long cfg)
{
#ifdef LS_BUP_CFG_ASIDE                 /* the game's device list stays as it was */
    BIOS_BUP_INIT(lib, work, LS_SAVE_ON() ? (long)G.bupcfg : cfg);
    hook_bup_tbl = LS_SAVE_ON() ? (unsigned long)bup_fake : BIOS_BUP_TBL;
#else
    int i;

    BIOS_BUP_INIT(lib, work, LS_SAVE_ON() ? (long)G.bupcfg : cfg);
    hook_bup_tbl = BIOS_BUP_TBL;
    if (LS_SAVE_ON()) {
        hook_bup_tbl = (unsigned long)bup_fake;
        for (i = 0; i < 6; i++)
            ((volatile unsigned short *)cfg)[i] = i < 2;
    }
#endif
}
const unsigned long hook_bup_init_ptr = (unsigned long)hook_bup_init;
#endif
