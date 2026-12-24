/* menu/host-tests/test_onterms.c -- Aether Online: the help terms. Their lines are no longer in ONLINE.BIN: they come
 * from /aether/TERMS.TXT (menu/src/onterms.txt, written to the card with ONLINE.IDX), four at a time, read only when
 * the terms list or a help bubble asks for them. BSD-3-Clause. */
#include "th.h"
#include "onterms.h"

static char s_file[4096];
static uint32_t s_size;
static int s_reads, s_misaligned;
static int f_rd(uint32_t off, void *dst, uint32_t len)
{   /* the Satiator's reads: om_sd_read_seq's 4-aligned buffer, never past the end */
    if ((uintptr_t)dst & 3u) s_misaligned++;
    if (off + len > s_size || !len) return -1;
    memcpy(dst, s_file + off, len);
    s_reads++;
    return 0;
}

static void load_file(void)
{
    FILE *f = fopen("../src/onterms.txt", "rb");
    s_size = f ? (uint32_t)fread(s_file, 1, sizeof s_file, f) : 0;
    if (f) fclose(f);
}

int main(void)
{
    uint8_t i;
    int bad = 0;
    load_file();
    CHECK_INT(s_size, 1203);                                /* the text that was in the code (Seat now names A) */
    CHECK_INT(om_term_count(), 21);
    CHECK_STR(om_term_at(0)->term, "Lobby");
    CHECK(om_term_at(21) == 0);
    /* nothing read yet: names only, the first line asked for is the window's start */
    CHECK_INT(om_terms_want(), 0);                          /* term 0's, just now */
    om_terms_load(f_rd, s_size, 16);                        /* a window elsewhere: nothing asked */
    CHECK_INT(om_terms_want(), -1);
    CHECK_STR(om_term_line("Fixed delay"), "");
    CHECK_STR(om_term_line("Host"), "");                    /* asked after: the first one asked stays */
    CHECK_INT(om_terms_want(), 11);
    CHECK_INT(om_terms_load(f_rd, s_size, (uint8_t)om_terms_want()), 0);
    CHECK_INT(om_terms_want(), -1);
    CHECK_STR(om_term_line("Fixed delay"), "Measured in the first minute of a game, then kept.");
    CHECK_STR(om_term_line("Delay at breaks"), "Changes only when play pauses, like between rounds.");
    CHECK_STR(om_term_line("Per player delay"), "");        /* the last term: a window of its own */
    CHECK_INT(om_terms_want(), 20);
    CHECK_INT(om_terms_load(f_rd, s_size, (uint8_t)om_terms_want()), 0);
    CHECK_STR(om_term_line("Per player delay"), "Each player's delay follows their own link, not the slowest.");
    CHECK_INT(om_terms_load(f_rd, s_size, 11), 0);          /* (the window the lines below read) */
    CHECK_STR(om_term_line("Relayed"), "");                 /* no relay: never a term */
    CHECK_INT(om_terms_want(), -1);                         /* and not asked for */
    CHECK_STR(om_term_at(0)->line, "");                     /* out of the window: asked for */
    CHECK_INT(om_terms_want(), 0);
    /* the whole list, a window at a time, as the terms screen scrolls */
    for (i = 0; i < om_term_count(); i++) {
        const om_term *t = om_term_at(i);
        if (om_terms_want() >= 0) CHECK_INT(om_terms_load(f_rd, s_size, (uint8_t)om_terms_want()), 0);
        t = om_term_at(i);
        bad += !*t->line || strlen(t->line) > 64 || strstr(t->line, "helper") != 0;
    }
    CHECK_INT(bad, 0);
    CHECK_STR(om_term_line("Watching"), "");
    om_terms_load(f_rd, s_size, (uint8_t)om_terms_want());
    CHECK_STR(om_term_line("Watching"), "In the room, not playing this game. Needs the game.");
    CHECK_STR(om_term_line("Seat"), "");
    om_terms_load(f_rd, s_size, (uint8_t)om_terms_want());
    CHECK_STR(om_term_line("Seat"), "A player slot in this game. A on an open seat takes it.");
    CHECK_INT(s_misaligned, 0);
    /* no file on the card: one line says so */
    CHECK_INT(om_terms_load(f_rd, 0, 0), -1);
    CHECK_STR(om_term_at(0)->line, OM_TERMS_MISSING);
    return th_done("test_onterms");
}
