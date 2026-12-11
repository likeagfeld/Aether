/* menu/src/libfix.h -- LIBRARY.IDX as the Card Manager writes it. BSD-3-Clause. */
#ifndef OM_LIBFIX_H
#define OM_LIBFIX_H
#include <stdint.h>
#include "libidx.h"

/* OM_E_FULL when it does not fit. */
typedef struct { const char *path, *product; uint8_t disc, total; } om_ds_item;
int om_ds_assign(const om_ds_item *it, uint32_t n, uint16_t *flags, uint8_t *scratch, uint32_t cap);
/* the masked path (every disc number '#'); stem: cut just after its first disc token. out: strlen(s) + 1 bytes */
void om_ds_mask(const char *s, char *out, int stem);

typedef struct { const char *path; uint16_t set; uint8_t disc, alt; } om_ds_user;

typedef struct {
    const om_libidx *old;         /* the stale index; NULL: none */
    const uint8_t *keep;          /* old->count entry bytes then old->nfolders folder bytes: 1 = still on the card */
    const om_libidx *nw;          /* a scan of the new names only (its folder 0 is the card root); NULL: none */
    const char *const *nprod;     /* nw's entries' IP.BIN product numbers ("" or NULL: none) */
    const char *const *ntitle;    /* nw's entries' titles (an image scanned again keeps its own; NULL: none) */
    const char *const *kprod;
    const uint8_t *kdisc;         /* with kprod: 2 bytes an old entry, IP.BIN's disc n and m */
    const om_ds_user *user;
    uint32_t nuser;
    int root_box;                 /* the card root has a BOX.TGA: the box flag of its loose images (-1: as they are) */
    uint32_t fp;                  /* the card root's fingerprint */
} om_lf_in;
/* out: the whole LIBRARY.IDX (build date 0). arena: about 24 B an entry and 12 B a folder, + 8 KB. OM_E_FULL: out or
 * arena too small, or past the scan's caps (2,048 entries, 1,024 folders). */
int om_lf_merge(const om_lf_in *in, uint8_t *out, uint32_t cap, uint32_t *len, uint8_t *arena, uint32_t arena_cap);
#endif
