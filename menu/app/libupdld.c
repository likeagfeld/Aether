/* menu/app/libupdld.c -- the menu's side of LIBUPD.BIN. BSD-3-Clause. */
#include <string.h>
#include "sgl.h"
#include "omlayout.h"
#include "om_fmt.h"
#include "libupd.h"
#include "popup.h"

/* .data (a non-zero initializer: a zero one would go to .bss, outside 0.BIN): sbuild finds the word by its symbol and
 * writes this build's LIBUPD.BIN CRC there; the placeholder itself never matches */
volatile uint32_t om_libupd_crc __attribute__((used)) = OM_LU_CRC_UNSET;

int om_libupd(om_card *c, const om_card_bufs *b, om_status_fn st, void *ctx)
{
    const om_lu_hdr *h = (const om_lu_hdr *)OM_LW_ONLINE;
    int rc;
    if ((rc = om_disc_load((uint8_t *)OM_CT(OM_LW_STAGE), OM_LU_ISO_NAME, OM_LW_ONLINE, OM_LW_ONLINE_MAX)) != 0)
        return rc;
    if (om_libupd_crc == OM_LU_CRC_UNSET || memcmp(h->magic, OM_LU_MAGIC, 8) || h->version != OM_LU_VERSION ||
        h->img_len < sizeof *h || h->bss_start < OM_LW_ONLINE + h->img_len || h->bss_end < h->bss_start ||
        h->bss_end > OM_LW_ONLINE + OM_LW_ONLINE_MAX ||
        om_crc32(0, (const void *)OM_CT(OM_LW_ONLINE), h->img_len) != om_libupd_crc)
        return OM_E_CRC;
    memset((void *)OM_CT(h->bss_start), 0, h->bss_end - h->bss_start);
    slCashPurge();
    return h->run(c, b, st, ctx);
}
