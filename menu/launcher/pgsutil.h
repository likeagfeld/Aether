/* menu/launcher/pgsutil.h -- text, names and single card commands of the save swap, the backup and the import.
 * BSD-3-Clause. */
#ifndef OM_PGSUTIL_H
#define OM_PGSUTIL_H
#include <stdint.h>
#include "bram.h"
#include "carddir.h"
#include "satiator.h"

#define PATHMAX  256u
#define ROOT_LEN (sizeof OM_CARD_ROOT - 1u)             /* "/aether/" */

/* each writes at o, ends it with a NUL and returns that place */
char *put_text(char *o, const char *s);
char *put_num(char *o, uint32_t v, int width);          /* zeros in front up to width */
char *put_int(char *o, int v);
void put_cut(char *out, const char *s, uint32_t cap);    /* at most cap bytes, the NUL among them */
void put_path(char *out, const char *dir, const char *file);     /* "<dir>/<file>"; out may be dir */
char *put_hex8(char *o, uint32_t v);                    /* 8 digits, no NUL */
uint32_t first_line(const uint8_t *text, uint32_t len); /* its length with its '\n', or len: there is none */

/* the last s_stat's answer: s_stat_t, its name behind it */
extern uint32_t g_entry[(300 + 4) / 4];
#define ENTRY     ((s_stat_t *)g_entry)
#define ENTRY_CAP ((int)sizeof g_entry - 4)             /* room for the name's NUL */

const char *aligned_name(const char *path);             /* libsatiator reads a name in whole words */
int card_absent(int rc);
int card_rc(int rc);                                    /* a command's error as OM_SDW_ERR; 0 when it is none */
int card_exists(const char *path);                      /* 1, 0, or < 0 */
int card_mkdir(const char *path);                       /* 0 for a folder that is there already */
int card_rename(const char *from, const char *to);
int card_next_entry(void);                              /* into ENTRY: the name's length, or what om_sdw_list_end takes */
int is_dot_entry(void);                                 /* ENTRY is "." or ".." */
#define ENTRY_IS_DIR ((ENTRY->attrib & AM_DIR) != 0)
/* fn for every entry of a folder but "." and "..", its name's length given; none for a folder that is not there. After
 * fn's first error the listing is read to its end and the error returned. */
typedef int (*entry_fn)(void *ctx, uint32_t len);
int card_each(const char *path, entry_fn fn, void *ctx);
int card_read_head(const char *path, void *buf, uint32_t n);   /* buf: 4-aligned; OM_E_SHORT: fewer than n bytes */
/* A record that is listed. "Damaged" and "not found" are asked twice; OM_BRAM_E_UNSTEADY when the answers differ. */
int record_read(const char name[12], uint8_t *buf, uint32_t cap, om_bup_dir *d);
/* a record of the console's memory or the cartridge, its entry in d; 0 or an error */
int record_there(const char name[12], om_bup_dir *d, int *there);
int ends_with(const char *name, const char *ext);       /* ext: 4 characters, lower case */

/* the version id (pgsplan.h om_pgs_rec_id) of a save file's bytes; 0: it is cut off, or its record name is none */
int file_version(const uint8_t *file, uint32_t len, uint32_t *id);
#endif
