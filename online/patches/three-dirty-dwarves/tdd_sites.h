/* tdd_sites.h: the user's val12 sites in 0BOOT.DAT and DUKSEGA.BIN, which the hook puts in RAM (hook_boot before
 * 0BOOT runs, tdd_duk_load_c after each DUKSEGA load): neither file is written on the disc, as the old-bytes scanner
 * flags both for the SDK code they share with the old boot files. TS(pool word, retail word, ours). mk3dd.py's SITES
 * lists them with the rest (and the sites left retail); test_tdd3 checks the two agree. */
#ifndef TDD_SITES_H
#define TDD_SITES_H

#define TS(a, o, v) { (a), (o), (t3_u32)(v) }

void tdd_frame(void), tdd_vbl(void), tdd_parse(void), tdd_fsinit(void), tdd_load(void), tdd_logo_load(void);
void tdd_duk_load(void), tdd_post_video(void), tdd_pause_tick(void), tdd_continue(void), tdd_exitreq(void);
void tdd_fchg(void), tdd_fstep(void), tdd_ldexec(void), tdd_duk_vbl(void), tdd_padreset(void);
void tdd_duk_malloc(void), tdd_duk_calloc(void), tdd_cdstat(void), tdd_vbo(void), tdd_duk_vbo(void);

/* @table tdd_boot_sites 0BOOT.DAT */
static const struct t3_site tdd_boot_sites[] = {
    TS(0x0602E8F4, 0x06040AAC, tdd_frame),
    TS(0x0602904C, 0x0602E910, tdd_vbl),
    TS(0x06029050, 0x0602E960, tdd_vbo),
    TS(0x0602EC0C, 0x0602EC14, tdd_parse),
    TS(0x06028E54, 0x06034624, tdd_fsinit),
    TS(0x060289E4, 0x060347FC, tdd_load),
    TS(0x06029F18, 0x060347FC, tdd_load),
    TS(0x06035414, 0x060347FC, tdd_load),
    TS(0x06028E7C, 0x060347FC, tdd_logo_load),
    TS(0x06028B94, 0x060347FC, tdd_duk_load),
    TS(0x06028BB4, 0x060315D4, tdd_post_video),
    TS(0x0602A47C, 0x060351CC, tdd_pause_tick),
    TS(0x06028E9C, 0x0602AD80, tdd_continue),
    TS(0x0602953C, 0x0602A4FC, tdd_exitreq),
    TS(0x06021874, 0x06037AFC, tdd_nwexec_c),
    TS(0x06021848, 0x06034CA0, tdd_strstop_c),
    TS(0x0602E950, 0x06040B38, tdd_fchg),
    TS(0x0602E954, 0x0602F4F8, tdd_fstep),
    TS(0x06029F24, 0x060FFFFC, 0x060FBFFC),             /* heap carve (16 KB): the hook lives above it */
    TS(0x06037818, 0x06037AFC, tdd_ldexec),             /* the sync read loop: masked loads */
    TS(0x0603B520, 0x0603CCE8, tdd_cdstat),             /* GFS's CD status poll: every masked CD wait */
};
/* @end */

/* @table tdd_duk_sites DUKSEGA.BIN */
static const struct t3_site tdd_duk_sites[] = {
    TS(0x060605EC, 0x060604E0, tdd_duk_vbl),
    TS(0x060605F0, 0x06060544, tdd_duk_vbo),
    TS(0x060605F4, 0x0602E9B0, tdd_padreset),
    TS(0x060600C8, 0x06100000, 0x060FC000),             /* heap carve */
    TS(0x06061858, 0x06041F84, tdd_duk_malloc),         /* the allocation guard (the user's fix round 2) */
    TS(0x060618A0, 0x06041F84, tdd_duk_calloc),
};
/* @end */

#endif
