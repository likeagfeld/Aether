/* menu/host-tests/savecard.h -- a card with saves and a console memory for the tests that make a command fail, and what
 * both hold as text. BSD-3-Clause. */
#ifndef SAVECARD_H
#define SAVECARD_H
#include <sys/stat.h>
#include "th.h"
#include "bupfile.h"
#include "om_fmt.h"
#include "pgsplan.h"
#include "pgsrun.h"
#include "satiator.h"
#include "savegen.h"
#include "sdwrite.h"

extern int fake_cmd_n, fake_fault_at, fake_fault_more, fake_fault_rc, fake_fault_lib, fake_dir_end, fake_nopath;
extern char fake_fault_kind;
extern int fake_dead, fake_mut_n, fake_mut_cut;
void fake_reboot(void);
void fake_bram_reset(void);
void fake_bram_put(const char *name, const uint8_t *data, uint32_t size, uint32_t date);
void fake_bram_del(const char *name);
void fake_bram_tear(const char *name);
void fake_bram_bad_size(const char *name);
void fake_bram_bad_name(const char *name);
void fake_bram_bad_tail(const char *name);
int fake_bram_count(void);
extern int fake_bram_spoil;
const om_bup_dir *fake_bram_dir(int i);
const uint8_t *fake_bram_data(int i, int *broken);
int fake_bram_find(const char *name);

static char sc_root[] = "/tmp/omsat_sc_XXXXXX";
static uint32_t sc_arena[OM_PGS_ARENA / 4 + 4];
static om_pgs_env sc_env;

static inline uint32_t sc_nonce(void) { static uint32_t n; return 0x5EED0000u + ++n; }
static inline void sc_begin(void)
{
    if (!mkdtemp(sc_root)) exit(2);
    setenv("FAKE_SD_ROOT", sc_root, 1);
    om_pgs_arena_split(&sc_env, (uint8_t *)sc_arena);
    sc_env.nonce = sc_nonce;
    sc_env.rel = 1;
    fake_nopath = 1;
}
static inline void sc_sh(const char *before, const char *after)
{
    char c[900];
    snprintf(c, sizeof c, "%s%s%s", before, sc_root, after);
    if (system(c)) printf("note: %s failed\n", c);
}
static inline void sc_end(void) { sc_sh("rm -rf ", ""); }

static inline void fault(char kind, int at, int more)
{
    fake_fault_kind = kind;
    fake_fault_at = at;
    fake_fault_more = more;
    fake_cmd_n = 0;
}
static inline void no_fault(void) { fault(0, 0, 0); }

static inline void sc_file(const char *rel, const void *data, uint32_t n)
{
    char p[700], *end;
    FILE *f;
    snprintf(p, sizeof p, "/aether/%s", rel);
    end = strrchr(p, '/');
    *end = 0;
    sc_sh("mkdir -p '", strcat(p, "'"));
    snprintf(p, sizeof p, "%s/aether/%s", sc_root, rel);
    if (!(f = fopen(p, "wb"))) exit(2);
    fwrite(data, 1, n, f);
    fclose(f);
}
static inline void wipe(void)
{
    no_fault();
    fake_reboot();
    sc_sh("rm -rf ", "/*");
    sc_file("LAUNCHER.BIN", "x", 1);
    fake_bram_reset();
}

/* the bytes of version `date` of a record */
static inline const uint8_t *sc_bytes(uint32_t size, uint32_t date)
{
    static uint8_t b[40000];
    uint32_t i;
    for (i = 0; i < size; i++) b[i] = (uint8_t)(i * 7u + date);
    return b;
}
static inline void in_memory(const char *name, uint32_t size, uint32_t date) { fake_bram_put(name, sc_bytes(size, date), size, date); }
static inline void on_card(const char *folder, const char *name, uint32_t size, uint32_t date)
{
    static uint8_t file[OM_BUP_HDR + 40000];
    char rel[200];
    om_bup_dir d;
    memset(&d, 0, sizeof d);
    strncpy(d.name, name, 11);
    memcpy(d.comment, "TEST", 5);
    d.language = 1;
    d.date = date;
    d.datasize = size;
    om_bup_encode_hdr(&d, file);
    memcpy(file + OM_BUP_HDR, sc_bytes(size, date), size);
    snprintf(rel, sizeof rel, "SAVES/%s/%s.BUP", folder, name);
    sc_file(rel, file, OM_BUP_HDR + size);
}
static inline uint32_t version(const char *name, uint32_t size, uint32_t date)
{
    char n[12];
    memset(n, 0, sizeof n);
    strncpy(n, name, 11);
    return om_pgs_rec_id(n, date, size, om_crc32(0, sc_bytes(size, date), size));
}
/* the memory is `game`'s; versions: ACTIVE.TXT's lines below the first ("" for a session from before the lists) */
static inline void session_of(const char *game, const char *versions)
{
    char t[400];
    snprintf(t, sizeof t, "%s 0 0000A001\n", game);
    fake_bram_put(OM_PGS_MARKER, (const uint8_t *)t, (uint32_t)strlen(t), 0);
    snprintf(t, sizeof t, "%s 0 0000A001 00000000\n%s", game, versions);
    sc_file("SAVES/ACTIVE.TXT", t, (uint32_t)strlen(t));
}

#define GAME  "MK-81088@U"
#define SET   "MK-81088[U]"
#define OTHER "T-1229G@U"
/* an import waits in the set of the game in the memory, which the player has played on */
static inline void import_waiting_with(const char *versions)
{
    wipe();
    in_memory("PLAYED", 200, 2000);
    session_of(GAME, versions);
    on_card(SET, "PLAYED", 200, 1000);
    on_card(SET, "IMPORTED", 300, 500);
}

/* ... as the launcher leaves it: ACTIVE.TXT lists the version it loaded */
static inline void import_waiting(void)
{
    char loaded[40];
    snprintf(loaded, sizeof loaded, "R %08X\n", version("PLAYED", 200, 1000));
    import_waiting_with(loaded);
}

/* the date a record has in the memory; 0: it is not there, or damaged */
static inline uint32_t memory_date(const char *name)
{
    int broken = 0, i = fake_bram_find(name);
    if (i < 0) return 0;
    fake_bram_data(i, &broken);
    return broken ? 0 : fake_bram_dir(i)->date;
}
/* what a shell command (its %s the card's /aether/SAVES) prints */
static inline const char *card_says(const char *command)
{
    static char out[60000];
    char c[1500], at[200];
    FILE *p;
    size_t n;
    snprintf(at, sizeof at, "%s/aether/SAVES", sc_root);
    snprintf(c, sizeof c, "cd '%s' 2>/dev/null && %s", at, command);
    if (!(p = popen(c, "r"))) exit(2);
    n = fread(out, 1, sizeof out - 1, p);
    pclose(p);
    out[n] = 0;
    return out;
}
#endif
