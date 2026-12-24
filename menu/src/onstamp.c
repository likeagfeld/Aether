/* menu/src/onstamp.c -- see onstamp.h. BSD-3-Clause. */
#include <string.h>
#include "om_fmt.h"
#include "sd.h"
#include "onstamp.h"

int om_stamp_ok(const uint8_t *s)
{
    return !memcmp(s, "AOID\0\1\0\74", 8) && om_be32(s + 60) == om_crc32(0, s, 60) &&
           om_be32(s + 8) && om_be32(s + 12) && om_be32(s + 16);
}

uint8_t om_stamp_status(int rc, const uint8_t *stamp)
{
    if (rc == OM_OK) return om_stamp_ok(stamp) ? OM_DS_READ : OM_DS_NOSTAMP;
    if (rc == OM_E_SHORT || rc == OM_E_FIELD) return OM_DS_NOSTAMP;     /* an image with no such place */
    if (rc == OM_SD_NOFILE || rc == OM_SD_NOFILE - 1) return OM_DS_ABSENT;   /* no file, no folder (FR_NO_PATH) */
    return OM_DS_SILENT;                                                /* a timeout, a disk error */
}

void om_stamp_trailer(uint8_t out[OM_STAMP_TRAILER], uint8_t status, uint32_t game, const uint8_t *stamp)
{
    out[0] = status;
    om_put32(out + 1, game);
    if (status == OM_DS_READ) memcpy(out + 5, stamp, OM_STAMP_SIZE);
    else memset(out + 5, 0, OM_STAMP_SIZE);
}
