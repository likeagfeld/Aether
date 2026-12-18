/* menu/src/cheatpak.h -- CHEATS.PAK (contract/SPEC.md §5.15): every game's cheats, the user's on/off
 * choices and user-added cheats in one file, /aether/CHEATS.PAK. The data was converted once from cafe-alpha's
 * Pseudo Saturn Kai v6.545 database (tools/omsat/kaicheats.py; credited in CREDITS.md); this code is the project's
 * own (BSD-3-Clause). The PC side is tools/omsat/cheatpak.py.
 *
 * Layout: the §5.1 header (magic OMSATCHT), at 64 an index of 24-byte rows sorted by key (key[16], u32 record offset,
 * u32 record length), then the records (each 4-aligned, CRC-32 in its first word). Two rows may share a record.
 * The menu reads the header, the index in OM_CP_PIECE pieces (CRC-checked, scanned for the key) and one record, so it
 * needs OM_CP_STAGE bytes of 4-aligned staging whatever the number of games.
 *
 * Version 2 (0.2): no total size cap. After the base's records come the console's appended tail entries, each a game's
 * whole new record: "OMCT", key[16], u32 len, u32 crc32(record), record (len 0: the game has no record any more). The
 * last good entry for a key wins over the base; the scan stops at the first entry that does not check (a torn append),
 * and the next append goes there (cheatfile.c truncates what follows). A version 1 file (0.1) has no tail. A card
 * build or update writes the effective records as a fresh base (tools/omsat/cheatpak.py write_pak).
 *
 * Version 3 (0.2, variant cheats): a family of public cheats that differ only in which character, item or value they set
 * is ONE cheat with a list of variants, any number of them ticked (L/R moves, A ticks, in the editors); a launch arms
 * every ticked variant's codes. Its row has flag OM_CH_VAR and is on while any variant is ticked; its codes in the code
 * table are its first variant's, the template (the commands, an address's high half). When a record has any (record
 * flag OM_CP_G_VAR), a pool follows the code table: u16 its length, then u16 nlabels and the labels (u8 len, ASCII),
 * then per variant cheat in order: u8 nvar (2..255), u8 kind (OM_CK_AMOUNTS or 0), a u8 mask per code (OM_CV_*:
 * which of the address's low half / the whole address / the value vary), the ticks (ceil(nvar / 8) bytes, variant v in
 * byte v / 8, bit v % 8; the spare bits 0), with OM_CK_AMOUNTS each variant's amount (ceil(nvar / 2) bytes of nibbles,
 * variant v in byte v / 2, the low nibble for an even v, the spare nibble 0: 0 the source's own value, 1..4 the
 * values 1, 10, 50, 99, clamped to the code's width -- only on a one-code cheat of command 01 or 03), and per variant its label's index (u8, 0xFF none -- u16, 0xFFFF none, when nlabels > 255) and its
 * varying fields per code (u16 low half or u32 address, u16 value). Versions 1 and 2 read. A version 3 file from before
 * 2026-11-29 has no kind byte in its blocks: refused here (OM_E_FIELD, never misread); the PC readers take it and a card
 * update rewrites it in this layout.
 *
 * om_ch_file is about 27 KB: callers keep it off the stack (the popups' lent canvas, the launcher's heap). */
#ifndef OM_CHEATPAK_H
#define OM_CHEATPAK_H
#include <stdint.h>

#define OM_CH_MAX_CHEATS 255u          /* 0.2: 64 -> 128 -> 255 (the record's u8 count), room for the user's own */
#define OM_CH_MAX_CODES  512u          /* 0.2: 256 -> 512 */
#define OM_CH_MAX_NAME   30u
/* The universal cheat engine's hand-off cap: at most 30 enabled codes per launch, 8 B each (the editor enforces it). */
#define OM_CH_MAX_ACTIVE 30u

#define OM_CP_ROW      24u
#define OM_CP_REC_HDR  20u
#define OM_CH_MAX_POOL 12288u          /* version 3: a record's variants pool, at most */
#define OM_CP_MAX_REC  16384u           /* version 3 (2: 8,340 B); a record the editors would make longer is refused.
                                         * OM_CP_STAGE fits the menu's per-game stage (folders.c PG_CAP, 16,388 B) */
#define OM_CP_MAX_FILE 0x01000000u   /* 16 MB: a sanity limit only, nothing holds the whole file (0.1: 114,688 B) */
#define OM_CP_VERSION  3u               /* written by tools/omsat/cheatpak.py; 1, 2 and 3 read */
#define OM_CP_TAIL_HDR 28u
#define OM_CP_PIECE    (85u * OM_CP_ROW)                   /* 2,040 B of index per read (libsatiator: <= 2 KB) */
#define OM_CP_STAGE    (OM_CP_MAX_REC + 4u)                /* om_cheats_load's staging (libsatiator reads words) */

/* 0.2: the BIOS SCU interrupt dispatcher's RAM copy, the same on every retail BIOS. A master code in it is armed under
 * JHL too (menu/launcher/chkai.h om_chk_plan_jhl); one in the game's own code needs CWX. */
#define OM_CP_DISP_LO  0x060008F4u
#define OM_CP_DISP_HI  0x0600094Cu
/* 0.2: does a record (rec, as om_cp_count checks it) run under JHL: 1 for every record -- the launcher's JHL arm takes
 * the dispatcher's 0x06000914 and trapa #7 whatever the record's master (menu/launcher/chkai.h OM_CHK_JHL_*); the
 * launch panel's "Needs CWX loader" follows this. */
int om_cp_jhl_ok(const uint8_t *rec);

/* record flags */
#define OM_CP_G_MASTER 0x01u         /* master_addr/master_value hold Kai's master code */
#define OM_CP_G_CWX    0x02u         /* the Kai-method cheats need the CWX loader */
#define OM_CP_G_JHL    0x04u         /* PSKai's autoset forces this game to JHL (so its Kai-method cheats cannot run) */
#define OM_CP_G_VAR    0x08u         /* version 3: the record has variant cheats and their pool */
#define OM_CP_G_LOCJHL 0x10u         /* 0.2: location verified under JHL too (an emulator sweep: the block, written before
                                      * the 1st Read File loads, outlives the boot and play), so JHL places it there */
/* 0.2 (2026-11-30, tools/omsat/igrfit.py + the sweep; CHEATS.PAK carries them, the launcher decides from the IP) */
#define OM_CP_G_JNOCH  0x20u         /* JHL cannot arm this game's cheats: no room in its IP, or it resets the vectors */
#define OM_CP_G_JONE   0x40u         /* under JHL the in-game reset and the cheats do not both fit: the cheats win */
#define OM_CP_G_NOCWX  0x80u         /* measured: the cheats do not arm under CWX either, or the game does not run there */
/* the in-game reset never fits under JHL, the cheats do (Gungriffon 81046, IP 0x7C00): no spare bit is left, so the pair
 * JNOCH|JONE (meaningless alone: cheats that cannot arm leave nothing to share the room with) is its tag */
#define OM_CP_G_JNOIGR (OM_CP_G_JNOCH | OM_CP_G_JONE)
/* Launch Options' notice before the launch: flags (om_cp_rec_flags), jhl = the launch resolves to JHL, cheats_on = the
 * cheats would arm (on, and some ticked). NOTSUP "CHEATS NOT SUPPORTED FOR THIS GAME" (no loader the game can use arms
 * them, measured); NEEDCWX "Cheats need CWX loader"; ONE the standing "In-game reset is off while cheats are on";
 * IGROFF the same with the in-game reset switched off for this launch; NOIGR (OM_CP_G_JNOIGR) the In Game Reset row
 * reads "Off: JHL not supported", cheats on or off, and the cheats say nothing. */
enum { OM_CPN_NONE, OM_CPN_NOTSUP, OM_CPN_NEEDCWX, OM_CPN_ONE, OM_CPN_IGROFF, OM_CPN_NOIGR };
int om_cp_notice(uint8_t flags, int jhl, int cheats_on);
#define om_cp_rec_flags(rec) ((rec)[10])      /* a record's OM_CP_G_* (as om_cheats_count staged it) */
/* cheat flags */
#define OM_CH_ON       0x01u
#define OM_CH_USER     0x02u         /* added by the user, not from Kai */
#define OM_CH_HEADER   0x04u         /* a label row from Kai's menu: no codes, never on */
#define OM_CH_VAR      0x08u         /* in the file only: a variant cheat's row (om_ch_cheat.nvar says it in RAM) */
#define OM_CH_REQ      0x10u         /* 0.2: required -- armed first whenever any other cheat is, never alone, not the
                                      * user's to switch (its own OM_CH_ON means nothing); not counted by om_cp_count.
                                      * Panzer Dragoon Saga's cartridge-check bypass (tools/data/cheats/required.json) */
/* a variant cheat's per-code mask */
#define OM_CV_A16      0x01u         /* the address's low half varies (its high half is the code table's) */
#define OM_CV_A32      0x02u         /* the whole address varies */
#define OM_CV_VAL      0x04u         /* the value varies */
#define OM_CK_AMOUNTS  0x01u         /* a variant block's kind: each variant has an amount (the checklist's "x 50") */
#define OM_CH_AMOUNTS  5u            /* the amounts' choices: the source's value, 1, 10, 50, 99 */

typedef struct {
    uint32_t addr;
    uint16_t value;
    uint8_t cmd;
} om_ch_code;

typedef struct {
    char name[OM_CH_MAX_NAME + 1];
    uint8_t flags;                 /* OM_CH_* */
    uint16_t first, count;         /* first/count index into om_ch_file.code[] */
    uint8_t nvar;                  /* version 3: variants (0: an ordinary cheat); which are ticked: om_ch_ticked */
    uint16_t voff;                 /* its block in om_ch_file.pool (the nvar byte) */
} om_ch_cheat;

typedef struct {
    uint32_t master_addr, location;
    uint16_t master_value, cache4;  /* cache4: Kai's resident code cache, in 4-code units */
    uint8_t flags;                 /* OM_CP_G_* */
    uint16_t ncheats, ncodes;
    om_ch_cheat cheat[OM_CH_MAX_CHEATS];
    om_ch_code code[OM_CH_MAX_CODES];
    uint16_t npool, nlabels;       /* version 3: the pool as the file has it (its labels, then the variant blocks) */
    uint8_t pool[OM_CH_MAX_POOL];
} om_ch_file;

typedef struct { uint32_t count, data_off, data_end, table_crc; } om_cp_hdr;

/* The first 64 bytes: magic, version, layout (index at 64, OM_CP_ROW a row, data straight after), file <=
 * OM_CP_MAX_FILE. OM_OK or OM_E_MAGIC / OM_E_VERSION / OM_E_HDRSIZE / OM_E_TABLESIZE / OM_E_RANGE. */
int om_cp_header(const uint8_t *b, om_cp_hdr *h);
/* 0.2: one game's effective record in a file of `size` bytes, read through rd (OM_OK or < 0): the header, the index
 * (in OM_CP_PIECE pieces, its CRC checked), then the tail. stage: OM_CP_STAGE bytes, 4-aligned. 1 = found: the record
 * is in stage[0..h->len) (a tail record's CRC checked); 0 = none; < 0 an error. Either way (>= 0) h->end is where the
 * tail ends and h->version the file's version. strict (the editors' append, cheatfile.c): every entry's CRC is checked
 * as SPEC §5.15 says, so h->end is exactly where the next entry goes; not strict (a lookup): only the key's own
 * entries are read whole, the others by their 28-byte header (a torn last entry still ends the walk: its length runs
 * past the file's end, or its CRC fails if it is the key's). The two agree on every file the editors wrote. */
typedef int (*om_cp_rd_fn)(void *ctx, uint32_t off, uint8_t *dst, uint32_t len);
typedef struct { uint32_t len, end; uint16_t version; } om_cp_hit;
int om_cp_find(om_cp_rd_fn rd, void *ctx, uint32_t size, const char *key, uint8_t *stage, om_cp_hit *h, int strict);
/* a tail entry's header for key and a record of len bytes whose CRC-32 is crc */
void om_cp_tail_hdr(uint8_t out[OM_CP_TAIL_HDR], const char *key, uint32_t len, uint32_t crc);
/* The row for key among n rows, or NULL. */
const uint8_t *om_cp_scan(const uint8_t *rows, uint32_t n, const char *key);
/* A row's record, checked against the header: OM_OK, or OM_E_RANGE (unaligned, outside the data, over OM_CP_MAX_REC). */
int om_cp_row(const om_cp_hdr *h, const uint8_t *row, uint32_t *off, uint32_t *len);
/* One record (len bytes) into *f: OM_OK; OM_E_CRC; OM_E_FIELD for a malformed one. *f is zeroed first. */
int om_cp_decode(const uint8_t *rec, uint32_t len, om_ch_file *f);
/* 2026-11-25: a record's cheats counted (the Launch Options row "<n> of <m> on"): *n the cheats (label rows not
 * counted), *on those on. 0.2: the whole record checked, by the same check om_cp_decode makes (so the row never counts
 * a record the launcher refuses): OM_OK, OM_E_CRC or OM_E_FIELD. */
int om_cp_count(const uint8_t *rec, uint32_t len, uint32_t *on, uint32_t *n);
/* version 3: is cheat i's variant v ticked (1 / 0); how many are; tick or untick it (the cheat is on while any is):
 * OM_OK, OM_E_FIELD (not a variant cheat, or no such variant). om_ch_code_of: code j of variant v as a launch arms it
 * (an ordinary cheat's own code when it has no variants) */
int om_ch_ticked(const om_ch_file *f, uint32_t i, uint32_t v);
uint32_t om_ch_nticked(const om_ch_file *f, uint32_t i);
int om_ch_tick(om_ch_file *f, uint32_t i, uint32_t v, int on);
om_ch_code om_ch_code_of(const om_ch_file *f, uint32_t i, uint32_t v, uint32_t j);
/* amounts: does cheat i offer them; variant v's amount (0 the source's own value, 1..4) and the value it writes
 * (clamped to the code's width); the next / previous amount by the value it writes, wrapping (dir > 0 up): OM_OK or
 * OM_E_FIELD. om_ch_code_of writes the chosen value (the address never changes). */
int om_ch_has_amounts(const om_ch_file *f, uint32_t i);
uint32_t om_ch_amount(const om_ch_file *f, uint32_t i, uint32_t v);
uint16_t om_ch_amount_value(const om_ch_file *f, uint32_t i, uint32_t v);
int om_ch_amount_step(om_ch_file *f, uint32_t i, uint32_t v, int dir);
/* cheat i's variant v's label into out (NUL-ended, <= OM_CH_MAX_NAME): 1, or 0 when it has none (the editors show its
 * number) */
int om_ch_label(const om_ch_file *f, uint32_t i, uint32_t v, char out[OM_CH_MAX_NAME + 1]);
/* *f as a record (for the editor): OM_OK, OM_E_FULL past cap, OM_E_FIELD for an invalid one. */
int om_cp_encode(const om_ch_file *f, uint8_t *out, uint32_t cap, uint32_t *n);
/* The 8-byte resident rows (address BE32, value BE16, command, 0) of every enabled cheat's codes -- a variant cheat's
 * ticked variants' -- in order; at most cap. */
uint32_t om_ch_enabled_codes(const om_ch_file *f, uint8_t out8[][8], uint32_t cap);
/* Do cheats run for this launch: the launch panel's Cheats row (per_game, OM_PG_*) wins, else SETTINGS.INI cheats=. */
int om_ch_want(int global_on, uint8_t per_game);
#endif
