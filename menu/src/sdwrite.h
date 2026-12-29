/* menu/src/sdwrite.h -- the only SD write path. BSD-3-Clause. */
#ifndef OM_SDWRITE_H
#define OM_SDWRITE_H
#include <stdint.h>

#define OM_SDW_CHUNK      2044u   /* bytes per s_write; one constant (H2 decides whether it becomes 2048) */
#define OM_SDW_PIECE_MAX  512u    /* a source's largest indivisible piece (a FAVS/RECENT line is <= 256 B) */
#define OM_SDW_ERR(fr)    ((fr) < 0 ? (fr) - 100 : (fr))
#define OM_SDW_NOFILE     (-104)  /* OM_SDW_ERR(-FR_NO_FILE); a read also returns it for FR_NO_PATH (a missing folder) */

/* sum_us: added to the produced interface so the stress page can print a mean per chunk */
typedef struct { uint32_t chunks, retries, verify_fail, last_rc, max_us, sum_us; } om_sdw_stats;
typedef void (*om_sdw_gap_fn)(void);          /* called between chunks: the menu waits one V-blank, the launcher too */
typedef int32_t (*om_sdw_src_fn)(void *ctx, uint8_t *dst, uint32_t cap);   /* at most cap bytes; 0: the end; < 0: an error */

int om_sdw_write_file(const char *path, const uint8_t *data, uint32_t len, int verify, uint8_t *scratch2k,
                      om_sdw_gap_fn gap, om_sdw_stats *st);   /* create/truncate, <= 2 KB chunks, s_sync each */
int om_sdw_write_src(const char *path, om_sdw_src_fn src, void *ctx, int verify, uint8_t *scratch2k,
                     om_sdw_gap_fn gap, om_sdw_stats *st);    /* the same, from a source (FAVS/RECENT) */
int om_sdw_replace(const char *path, const uint8_t *data, uint32_t len, uint8_t *scratch2k, om_sdw_gap_fn gap,
                   om_sdw_stats *st);          /* writes "<path>.NEW", verifies, renames over <path> (two-phase) */
/* buf: 4-aligned, cap >= 260 and >= the file's size + 4 (libsatiator reads whole words); OM_SDW_NOFILE when neither
 * path nor "<path>.NEW" exists */
int om_sdw_read_file(const char *path, uint8_t *buf, uint32_t cap, uint32_t *len);
/* om_sdw_read_file's rules, but a longer file gives its first (cap - 4) & ~3 bytes instead of
 * OM_E_FULL (the menu's ACTIVE.TXT read: only its first line) */
int om_sdw_read_head(const char *path, uint8_t *buf, uint32_t cap, uint32_t *len);
/* how a listing ended, by the answer of s_stat(NULL) that was no entry: 0 at the folder's end, else the error */
int om_sdw_list_end(int len);
int om_sdw_write_at(const char *path, uint32_t off, const uint8_t *data, uint32_t len, uint8_t *scratch2k,
                    om_sdw_gap_fn gap, om_sdw_stats *st);
/* optional per-chunk timing (write + sync, retry included) into st->max_us/sum_us; (0, 0) turns it off */
void om_sdw_set_timer(uint16_t (*now)(void), uint32_t (*to_us)(uint16_t ticks));
#endif
