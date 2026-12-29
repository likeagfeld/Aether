#include "th.h"
#include "handoff.h"
#include "omlayout.h"
#include "settings.h"
#include <stddef.h>
#include "cases.inc"

int main(void)
{
    om_handoff h, g;
    om_lnch_info li;
    uint8_t hdr[OM_LNCH_HDR];
    char longname[300];
    om_launch_opts o;
    uint32_t i, bad;
    memset(&o, 0, sizeof o);
    o.loader = OM_LDR_CWX; o.igr = 1; o.slot = 3;
    memcpy(o.gid, "T-23001H@U", 11);
    memcpy(o.ckey, "T-23001H", 9);
    /* version 2; 3, with the cheat key. The layout is shared by two binaries built apart
     * (menu, LAUNCHER.BIN): pin it. */
    CHECK_INT(OM_HANDOFF_VERSION, 5);                  /* 4: the cover and theme colors; 5: a multi-disc set's discs */
    CHECK_INT(sizeof(om_handoff), 1996);
    CHECK(sizeof(om_handoff) <= 0x800u);               /* below the L1 harness's words (l1gate.h, l1_lbtest) */
    CHECK_INT(offsetof(om_handoff, area_code), 528);
    CHECK_INT(offsetof(om_handoff, loader), 529);
    CHECK_INT(offsetof(om_handoff, savetool), 535);
    CHECK_INT(offsetof(om_handoff, gid), 536);
    CHECK_INT(sizeof h.gid, OM_GID_MAX);
    CHECK_INT(offsetof(om_handoff, ckey), 556);
    CHECK_INT(sizeof h.ckey, 17);
    CHECK_INT(offsetof(om_handoff, art_w), 573);
    CHECK_INT(offsetof(om_handoff, sty), 576);
    CHECK_INT(offsetof(om_handoff, art), 584);
    CHECK_INT(offsetof(om_handoff, ndisc), 588);
    CHECK_INT(offsetof(om_handoff, cur), 589);
    CHECK_INT(offsetof(om_handoff, discs), 590);
    CHECK_INT(offsetof(om_handoff, crc), 1992);
    CHECK_INT(om_handoff_fill2(&h, "/RPG/Grandia", "disc1.cue", 1, 0, &o), OM_OK);
    CHECK_INT(om_handoff_check(&h), OM_OK);
    CHECK_STR(h.dir, "/RPG/Grandia");
    CHECK_STR(h.image, "disc1.cue");
    CHECK_INT(h.version, 5); CHECK_INT(h.ndisc, 0); CHECK_INT(h.cur, 0);
    CHECK(om_handoff_disc(&h, 1) == NULL); CHECK_INT(h.loader, OM_LDR_CWX); CHECK_INT(h.igr, 1); CHECK_INT(h.slot, 3);
    CHECK_INT(h.saves, 0); CHECK_INT(h.cheats, 0); CHECK_INT(h.netlink, 0); CHECK_INT(h.savetool, 0);
    CHECK_STR(h.gid, "T-23001H@U");
    CHECK_STR(h.ckey, "T-23001H");
    for (i = 0, bad = 0; i < offsetof(om_handoff, crc); i++) {   /* every byte before the CRC is covered */
        g = h;
        ((uint8_t *)&g)[i] ^= 0x40;
        if (om_handoff_check(&g) == OM_OK) bad++;
    }
    CHECK_INT(bad, 0);
    g = h; g.dir[1] ^= 1;
    CHECK_INT(om_handoff_check(&g), OM_E_CRC);
    g = h; g.magic[0] = 'X';
    CHECK_INT(om_handoff_check(&g), OM_E_MAGIC);
    g = h; g.version = 1; g.crc = om_crc32(0, &g, (uint32_t)offsetof(om_handoff, crc));
    CHECK_INT(om_handoff_check(&g), OM_E_VERSION);              /* a stale menu or LAUNCHER.BIN: named, not misread */
    g = h; g.loader = OM_LDR_AUTO; g.crc = om_crc32(0, &g, (uint32_t)offsetof(om_handoff, crc));
    CHECK_INT(om_handoff_check(&g), OM_E_FIELD);                /* resolved, never AUTO */
    g = h; g.loader = OM_LDR_COUNT; g.crc = om_crc32(0, &g, (uint32_t)offsetof(om_handoff, crc));
    CHECK_INT(om_handoff_check(&g), OM_E_FIELD);
    g = h; g.slot = 10; g.crc = om_crc32(0, &g, (uint32_t)offsetof(om_handoff, crc));
    CHECK_INT(om_handoff_check(&g), OM_E_FIELD);
    g = h; memset(g.gid, 'A', sizeof g.gid); g.crc = om_crc32(0, &g, (uint32_t)offsetof(om_handoff, crc));
    CHECK_INT(om_handoff_check(&g), OM_E_FIELD);                /* an unterminated id */
    g = h; memset(g.ckey, 'A', sizeof g.ckey); g.crc = om_crc32(0, &g, (uint32_t)offsetof(om_handoff, crc));
    CHECK_INT(om_handoff_check(&g), OM_E_FIELD);                /* an unterminated cheat key */
    g = h; g.version = 4; g.crc = om_crc32(0, &g, (uint32_t)offsetof(om_handoff, crc));
    CHECK_INT(om_handoff_check(&g), OM_E_VERSION);              /* an older menu or LAUNCHER.BIN, from before the lid
                                                                 * swap */
    /* v5: the set's discs */
    g = h; g.ndisc = 2; g.cur = 2; strcpy(g.discs, "A (Disc 1)/a.cue"); strcpy(g.discs + 17, "A (Disc 2)/a.cue");
    g.crc = om_crc32(0, &g, (uint32_t)offsetof(om_handoff, crc));
    CHECK_INT(om_handoff_check(&g), OM_OK);
    CHECK_STR(om_handoff_disc(&g, 1), "A (Disc 1)/a.cue");
    CHECK_STR(om_handoff_disc(&g, 2), "A (Disc 2)/a.cue");
    CHECK(om_handoff_disc(&g, 3) == NULL && om_handoff_disc(&g, 0) == NULL);
    {
        om_handoff k;
        k = g; k.cur = 3; k.crc = om_crc32(0, &k, (uint32_t)offsetof(om_handoff, crc));
        CHECK_INT(om_handoff_check(&k), OM_E_FIELD);            /* cur past ndisc */
        k = g; k.cur = 0; k.crc = om_crc32(0, &k, (uint32_t)offsetof(om_handoff, crc));
        CHECK_INT(om_handoff_check(&k), OM_E_FIELD);
        k = g; k.ndisc = 1; k.cur = 1; k.crc = om_crc32(0, &k, (uint32_t)offsetof(om_handoff, crc));
        CHECK_INT(om_handoff_check(&k), OM_E_FIELD);            /* one disc is ndisc 0 (out.desc), never 1 */
        k = g; k.ndisc = 10; k.crc = om_crc32(0, &k, (uint32_t)offsetof(om_handoff, crc));
        CHECK_INT(om_handoff_check(&k), OM_E_FIELD);            /* one digit: out1..out9 */
        k = g; k.ndisc = 3; k.crc = om_crc32(0, &k, (uint32_t)offsetof(om_handoff, crc));
        CHECK_INT(om_handoff_check(&k), OM_E_FIELD);            /* a third path that is empty */
        k = g; k.discs[40] = 'x'; k.crc = om_crc32(0, &k, (uint32_t)offsetof(om_handoff, crc));
        CHECK_INT(om_handoff_check(&k), OM_E_FIELD);            /* bytes after the last path */
        k = h; k.cur = 1; k.crc = om_crc32(0, &k, (uint32_t)offsetof(om_handoff, crc));
        CHECK_INT(om_handoff_check(&k), OM_E_FIELD);            /* cur without discs */
        k = g; memset(k.discs, 'a', 300); k.discs[300] = 0; strcpy(k.discs + 301, "b");
        k.crc = om_crc32(0, &k, (uint32_t)offsetof(om_handoff, crc));
        CHECK_INT(om_handoff_check(&k), OM_E_FIELD);            /* a path over 255 B */
        k = g; memset(k.discs, 'a', OM_HO_DISC_POOL); k.crc = om_crc32(0, &k, (uint32_t)offsetof(om_handoff, crc));
        CHECK_INT(om_handoff_check(&k), OM_E_FIELD);            /* no terminator in the pool */
    }
    g = h; g.version = 2; g.crc = om_crc32(0, &g, (uint32_t)offsetof(om_handoff, crc));
    CHECK_INT(om_handoff_check(&g), OM_E_VERSION);              /* a v2 menu with a v3 launcher (and back) */
    /* saves is 0 off, 1 on (Move), 2 on (Share); anything else is refused */
    g = h; g.saves = 2; g.crc = om_crc32(0, &g, (uint32_t)offsetof(om_handoff, crc));
    CHECK_INT(om_handoff_check(&g), OM_OK);
    g = h; g.saves = 3; g.crc = om_crc32(0, &g, (uint32_t)offsetof(om_handoff, crc));
    CHECK_INT(om_handoff_check(&g), OM_E_FIELD);
    /* a release launcher refuses a flag it does not know, above all the L1 harness's BRAM test (OM_HO_TEST_BRAM),
     * which only an OM_L1_HARNESS build knows; these host tests are a release build */
    g = h; g.flags = OM_HO_TEST_BRAM; g.crc = om_crc32(0, &g, (uint32_t)offsetof(om_handoff, crc));
    CHECK_INT(om_handoff_check(&g), OM_E_FIELD);
    g = h; g.flags = OM_HO_TEST_FAIL9; g.crc = om_crc32(0, &g, (uint32_t)offsetof(om_handoff, crc));
    CHECK_INT(om_handoff_check(&g), OM_E_FIELD);               /* l1_orbit's step-9 page: the L1 harness's only */
    g = h; g.flags = 0x80000000u; g.crc = om_crc32(0, &g, (uint32_t)offsetof(om_handoff, crc));
    CHECK_INT(om_handoff_check(&g), OM_E_FIELD);
    g = h; g.flags = OM_HO_TEST_NO_SATIATOR | OM_HO_TEST_ERRSCREEN | OM_HO_SPIKE | OM_HO_NO_IGR | OM_HO_IMPORT | OM_HO_TIDY
            | OM_HO_CHEATS;
    g.crc = om_crc32(0, &g, (uint32_t)offsetof(om_handoff, crc));
    CHECK_INT(om_handoff_check(&g), OM_OK);                     /* every flag a release build knows */
    o.loader = OM_LDR_AUTO;
    CHECK_INT(om_handoff_fill2(&h, "/", "x.iso", 1, 0, &o), OM_E_FIELD);
    o.loader = OM_LDR_JHL; o.slot = 10;
    CHECK_INT(om_handoff_fill2(&h, "/", "x.iso", 1, 0, &o), OM_E_FIELD);
    o.slot = 0; o.saves = 3;
    CHECK_INT(om_handoff_fill2(&h, "/", "x.iso", 1, 0, &o), OM_E_FIELD);   /* saves 0..2 */
    o.saves = 0;
    o.slot = 0; memset(o.gid, 'A', sizeof o.gid);
    CHECK_INT(om_handoff_fill2(&h, "/", "x.iso", 1, 0, &o), OM_E_FIELD);   /* an unterminated id */
    o.gid[0] = 0;                                               /* no IP info (exit A, the fake card): an empty id */
    CHECK_INT(om_handoff_fill2(&h, "/", "x.iso", 1, 0, &o), OM_OK);
    CHECK_INT(om_handoff_check(&h), OM_OK);
    CHECK_STR(h.gid, ""); CHECK_INT(h.loader, OM_LDR_JHL);
    CHECK_INT(om_handoff_fill2(&h, "/", "x.iso", 1, OM_HO_NO_IGR, &o), OM_OK);
    CHECK_INT(h.igr, 0);                                        /* Settings > Soft reset Off wins over opts.igr */
    CHECK_INT(om_handoff_fill2(&h, "/", "x.iso", 1, 0, NULL), OM_E_FIELD);
    memset(longname, 'a', 299);
    longname[299] = 0;
    CHECK_INT(om_handoff_fill2(&h, longname, "x.iso", 1, 0, &o), OM_E_FIELD);
    /* LH_HDR was made by tools/omsat/lnchhdr.py: a cross-implementation check */
    CHECK_INT(om_lnch_parse(LH_HDR, OM_LNCH_HDR + LH_BODY_LEN, &li), OM_OK);
    CHECK_INT(li.body_size, LH_BODY_LEN);
    CHECK_INT(li.body_crc, om_crc32(0, LH_BODY, LH_BODY_LEN));
    CHECK_INT(om_lnch_parse(LH_HDR, OM_LNCH_HDR + LH_BODY_LEN + 1, &li), OM_E_RANGE);
    memcpy(hdr, LH_HDR, sizeof hdr);
    hdr[0x13] ^= 1;
    CHECK_INT(om_lnch_parse(hdr, OM_LNCH_HDR + LH_BODY_LEN, &li), OM_E_CRC);
    memcpy(hdr, LH_HDR, sizeof hdr);
    om_put32(hdr + 0x0C, 0x06004000u);
    om_put32(hdr + 0x18, om_crc32(0, hdr, 0x18));
    CHECK_INT(om_lnch_parse(hdr, OM_LNCH_HDR + LH_BODY_LEN, &li), OM_E_FIELD);
    om_lnch_make(hdr, LH_BODY_LEN, om_crc32(0, LH_BODY, LH_BODY_LEN));
    CHECK(memcmp(hdr, LH_HDR, OM_LNCH_HDR) == 0);
    return th_done("test_handoff");
}
