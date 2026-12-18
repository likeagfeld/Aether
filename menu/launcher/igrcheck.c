/* menu/launcher/igrcheck.c -- see igr.h. Pure C (host-tested by menu/host-tests/test_igr.c). BSD-3-Clause. */
#include <string.h>
#include "igr.h"

static uint32_t be32(const uint8_t *p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

/* ip: the IP as it sits at 0x06002000 (0x8000 bytes readable). stage_bytes: what om_igr_w_arm stages (0: CWX, which
 * stages in LWRAM).
 *  - the header must be the standard one (ST-040-R4 §4.2);
 *  - IP + 0x270 must hold 0x06000284: the security code's `mov.l @(0x270),r2; mov.l @r2,r2; jsr @r2` (IP +0x20A,
 *    measured in a retail IP and in the BIOS's own copy, ROM 0x630A) is the cell the hook replaces;
 *  - the stub home (IP + 0x800 .. + 0xD48) must lie inside the IP, which the first read never targets (HWF-20), and the
 *    IP is at most 8000H (ST-040-R4 §4.3);
 *  - JHL (stage_bytes > 0): om_igr_place finds a window. */
int om_igr_ip_check(const uint8_t *ip, uint32_t stage_bytes)
{
    uint32_t size;
    if (!ip || memcmp(ip, "SEGA SEGASATURN ", 16) != 0)
        return OM_IGR_E_HEADER;
    if (be32(ip + (OM_IGR_SEC_CELL - OM_IGR_IP)) != OM_IGR_READ1ST)
        return OM_IGR_E_SECWORD;
    size = be32(ip + 0xE0);
    if (size < OM_IGR_STUB_END - OM_IGR_IP || size > 0x8000u || (stage_bytes && !om_igr_place(ip, stage_bytes, 0, 0)))
        return OM_IGR_E_IPSIZE;
    return OM_IGR_OK;
}

/* does a long of the IP's code and data [0x100, end) point into [lo, OM_IGR_STAGE_END) (either cache alias)? 2-byte
 * steps: a literal pool is 4-aligned, a table may not be. The system ID is not code: its 1st Read Address (0xF0) points
 * past the IP by rule, and the 1st read only overwrites what the eraser left. */
static int points_into(const uint8_t *ip, uint32_t end, uint32_t lo)
{
    uint32_t o, v;
    for (o = 0x100; o < end && o + 4 <= 0x8000u; o += 2) {     /* every long with a content byte */
        v = be32(ip + o) & ~0x20000000u;
        if (v >= lo && v < OM_IGR_STAGE_END)
            return 1;
    }
    return 0;
}

uint32_t om_igr_place(const uint8_t *ip, uint32_t need, uint32_t avoid_lo, uint32_t avoid_hi)
{
    const uint32_t top = OM_IGR_ERASE - OM_IGR_IP;
    uint32_t size, o, run = 0, end;
    if (!ip || !need)
        return 0;
    need = (need + 3u) & ~3u;
    size = be32(ip + 0xE0);
    if (size < OM_IGR_STUB_END - OM_IGR_IP || size > 0x8000u)
        return 0;
    if (size > top) {                              /* the eraser's home is inside the IP: only in a zero tail */
        for (end = size; end > 0 && !ip[end - 1]; end--)
            ;
        if (end > top || points_into(ip, end, OM_IGR_IP + end > OM_IGR_ERASE - OM_IGR_NEAR ? OM_IGR_IP + end
                                                                                       : OM_IGR_ERASE - OM_IGR_NEAR))
            return 0;
    }
    for (o = top; o-- > OM_IGR_AIP;) {
        uint32_t a = OM_IGR_IP + o;
        if ((o < size && ip[o]) || (a >= avoid_lo && a < avoid_hi))
            run = 0;
        else if (++run >= need && !(o & 3u))
            return a;
    }
    return 0;
}

uint32_t om_igr_bios_execdmp_of(uint32_t v)
{
    return v >= 0x00000400u && v < 0x00080000u ? v : 0u;
}

uint32_t om_igr_seal(uint32_t *img, uint32_t longs)
{
    uint32_t s = 0, i;
    if (!img || !longs)
        return 0;
    img[longs - 1] = 0;
    for (i = 0; i + 1 < longs; i++)
        s += img[i];
    img[longs - 1] = OM_IGR_SEAL - s;
    return OM_IGR_SEAL;
}

const char *om_igr_strerror(int why)
{
    switch (why) {
    case OM_IGR_OK: return "ON";
    case OM_IGR_E_OFF: return "OFF (setting)";
    case OM_IGR_E_HEADER: return "OFF (IP header)";
    case OM_IGR_E_SECWORD: return "OFF (security code)";
    case OM_IGR_E_IPSIZE: return "OFF (no room in the IP)";
    case OM_IGR_E_CHEATS: return "OFF (cheats on)";
    default: return "OFF";
    }
}
