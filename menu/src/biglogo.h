/* menu/src/biglogo.h -- the big Saturn logo. BSD-3-Clause. */
#ifndef OM_BIGLOGO_H_INCLUDED
#define OM_BIGLOGO_H_INCLUDED
#include <stdint.h>
#include "logoblend.h"

#define OM_BIGLOGO_W 152u
#define OM_BIGLOGO_H 101u
#define OM_BIGLOGO_MAGIC "OMSATBLG"
#define OM_BIGLOGO_FOOT  720u      /* the data region: the loading footer's logo, OM_FOOTLOGO_W x H big-endian RGB555 */

int om_biglogo_open(const uint8_t *file, uint32_t len, const uint8_t **tbl, uint32_t *tlen);
/* Refuses a table whose size is not 152 x 101, whose n is 0 or above 255, or whose ops run past it. */
int om_biglogo_blend(const uint8_t *tbl, uint32_t tlen, uint8_t *scratch, uint32_t slen, int sx, int sy,
                     om_backdrop_fn bg, void *ctx, volatile uint16_t *out);
/* The footer logo in the file's data region (not covered by the table CRC), or NULL if it is not OM_BIGLOGO_FOOT B. */
const uint8_t *om_biglogo_foot(const uint8_t *file, uint32_t len);
#endif
