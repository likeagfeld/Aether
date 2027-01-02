/* menu/launcher/igrdiag.c -- see igrdiag.h. The pure part is host-tested (menu/host-tests/test_igrdiag.c, OM_IGRD_HOST).
 * BSD-3-Clause. */
#include <string.h>
#include "igr.h"
#include "igrdiag.h"

static uint32_t be32(const uint8_t *p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

static uint32_t le32(const uint8_t *p)
{
    return ((uint32_t)p[3] << 24) | ((uint32_t)p[2] << 16) | ((uint32_t)p[1] << 8) | p[0];
}

void om_igrd_decide(om_igrd *d, const uint8_t *ip, uint32_t need)
{
    int cwx = d->loader == 'C';
    d->window = 0;
    d->ip_size = ip ? be32(ip + 0xE0) : 0u;
    d->first = ip ? be32(ip + 0xF0) : 0u;
    if (!d->want)
        d->ip_rc = OM_IGR_E_OFF;
    else if (!ip)
        d->ip_rc = -1;
    else if ((d->ip_rc = om_igr_ip_check(ip, 0)) == OM_IGR_OK && !cwx && !(d->window = om_igr_place(ip, need, 0, 0)))
        d->ip_rc = OM_IGR_E_IPSIZE;                         /* igr.c om_igr_install_mode */
    d->stub = d->ip_rc == OM_IGR_OK;
    d->guard = (uint8_t)(cwx || d->stub);                   /* CWX installs the guard armed or not (cwxboot.c handoff) */
    d->execdmp = d->guard ? OM_IGR_GUARD : d->now;
}

typedef struct { char *o, *end; } wr;

static void put(wr *w, const char *s)
{
    while (*s && w->o < w->end)
        *w->o++ = *s++;
}

static void hex(wr *w, uint32_t v, int digits)
{
    while (digits-- > 0 && w->o < w->end)
        *w->o++ = "0123456789ABCDEF"[(v >> (4 * digits)) & 15u];
}

static void kv(wr *w, const char *k, uint32_t v, int digits)
{
    put(w, " ");
    put(w, k);
    put(w, "=");
    hex(w, v, digits);
}

static const char *why(const om_igrd *d)
{
    return d->ip_rc < 0 ? "IP NOT READ" : om_igr_strerror(d->ip_rc);
}

uint32_t om_igrd_format(char *out, uint32_t cap, const om_igrd *d)
{
    wr w = { out, out + (cap ? cap - 2u : 0u) };            /* room for '\n' and the NUL */
    const char *img = d->image ? d->image : "";
    if (!cap)
        return 0;
    put(&w, d->loader == 'C' ? "C" : "J");
    kv(&w, "want", d->want, 1);
    kv(&w, "chk", d->cheats, 1);
    kv(&w, "rd", (uint32_t)d->rd, 8);
    kv(&w, "ip", (uint32_t)d->ip_rc, 2);
    kv(&w, "size", d->ip_size, 4);
    kv(&w, "first", d->first, 8);
    kv(&w, "win", d->window, 8);
    kv(&w, "guard", d->guard, 1);
    kv(&w, "stub", d->stub, 1);
    kv(&w, "seal", d->seal, 8);
    kv(&w, "body", d->body, 8);
    kv(&w, "area", d->area, 2);
    kv(&w, "exd", d->execdmp, 8);
    kv(&w, "now", d->now, 8);
    kv(&w, "fl", d->flags, 8);
    put(&w, " why=");
    put(&w, why(d));
    put(&w, " img=");
    for (; *img && w.o < w.end; img++)
        *w.o++ = *img == '\n' || *img == '\r' ? ' ' : *img;
    *w.o++ = '\n';
    *w.o = 0;
    return (uint32_t)(w.o - out);
}

uint32_t om_igrd_short(char *out, uint32_t cap, const om_igrd *d)
{
    wr w = { out, out + (cap ? cap - 1u : 0u) };
    if (!cap)
        return 0;
    put(&w, d->loader == 'C' ? "IGR C " : "IGR J ");
    put(&w, why(d));
    put(&w, d->guard ? " G1" : " G0");
    put(&w, d->stub ? " S1" : " S0");
    *w.o = 0;
    return (uint32_t)(w.o - out);
}

static int seconds_of(const char *t)
{   /* of the day; -1: no time */
    return strlen(t) < 15 ? -1 : ((t[9] - '0') * 10 + t[10] - '0') * 3600 + ((t[11] - '0') * 10 + t[12] - '0') * 60
                                 + (t[13] - '0') * 10 + t[14] - '0';
}

static void dec(wr *w, const char *k, int v)
{
    char d[12];
    int n = 11;
    unsigned u = v < 0 ? 0u - (unsigned)v : (unsigned)v;
    d[n] = 0;
    do { d[--n] = (char)('0' + u % 10u); u /= 10u; } while (u);
    if (v < 0) d[--n] = '-';
    put(w, k);
    put(w, d + n);
}

uint32_t om_igrd_failed(char *out, uint32_t cap, int step, int rc, int warm, const char *from, const char *to)
{
    wr w = { out, out + (cap ? cap - 2u : 0u) };
    int a = seconds_of(from), b = seconds_of(to);
    if (!cap) return 0;
    dec(&w, "F step=", step);
    dec(&w, " rc=", rc);
    dec(&w, " warm=", warm);
    dec(&w, " t=", a < 0 || b < 0 ? -1 : b < a ? b + 86400 - a : b - a);
    put(&w, " at=");
    put(&w, b < 0 ? "-" : to + 9);
    *w.o++ = '\n';
    *w.o = 0;
    return (uint32_t)(w.o - out);
}

uint32_t om_igrd_append(uint8_t *buf, uint32_t len, uint32_t cap, const char *line, uint32_t n)
{
    uint32_t cut = 0;
    if (n > cap)
        n = cap;
    if (len > cap)
        len = cap;
    if (len && buf[len - 1] != '\n' && len < cap)           /* a cut write's last line: ended, so ours starts a line */
        buf[len++] = '\n';
    while (len - cut + n > cap) {                           /* the oldest whole lines go */
        while (cut < len && buf[cut] != '\n')
            cut++;
        if (cut < len)
            cut++;
    }
    memmove(buf, buf + cut, len - cut);
    len -= cut;
    memcpy(buf + len, line, n);
    return len + n;
}

int om_igrd_desc_ip(const uint8_t *desc, uint32_t len, char *name, uint32_t cap, uint32_t *off, uint32_t *secsize)
{
    uint32_t nseg, i;
    if (!desc || len < 2u || !cap)
        return -1;
    nseg = (uint32_t)desc[0] | (uint32_t)desc[1] << 8;
    for (i = 0; i < nseg && 2u + 23u * (i + 1u) <= len; i++) {
        const uint8_t *s = desc + 2u + 23u * i;             /* start, length, file_offset, filename_offset, flags, secsize */
        uint32_t start = le32(s), length = le32(s + 4), fo = le32(s + 8), no = le32(s + 12);
        uint32_t ss = (uint32_t)s[18] | (uint32_t)s[19] << 8, nl;
        if (!no || start > 150u || 150u - start >= length || (ss != 2048u && ss != 2352u) || no >= len)
            continue;
        nl = desc[no];
        if (!nl || nl >= cap || no + 1u + nl > len)
            return -1;
        memcpy(name, desc + no + 1u, nl);
        name[nl] = 0;
        *off = fo + (150u - start) * ss + (ss == 2352u ? 16u : 0u);
        *secsize = ss;
        return 0;
    }
    return -1;
}

#ifndef OM_IGRD_HOST
#include <stdlib.h>
#include "satiator.h"
#include "sdwrite.h"
#include "om_fmt.h"
#include "settings.h"

#define IP_B   0x8000u
#define STUB_B (OM_IGR_STUB_END - OM_IGR_STUB)
#define FILE_B (OM_IGRD_CAP + 8u)
#define SCR_B  2048u

/* the IP's first n sectors (n from its own size field, 1..16) into ip, zero past them; -2 seek, -3 read */
static int read_ip(const char *name, uint32_t off, uint32_t ss, uint8_t *ip, uint32_t *scr)
{
    uint32_t k, n = 1;
    int fd, rc = 0;
    memset(ip, 0, IP_B);
    strncpy((char *)scr, name, SCR_B - 1u);                 /* libsatiator walks names as words */
    ((char *)scr)[SCR_B - 1u] = 0;
    if ((fd = s_open((const char *)scr, FA_READ | FA_OPEN_EXISTING)) < 0)
        return OM_SDW_ERR(fd);
    for (k = 0; k < n && !rc; k++) {
        if ((ss != 2048u || !k) && s_seek(fd, (int)(off + k * ss), C_SEEK_SET) < 0)
            rc = -2;
        else if (s_read(fd, ip + k * 2048u, 2048) != 2048)
            rc = -3;
        else if (!k) {
            uint32_t sz = be32(ip + 0xE0);
            n = sz > IP_B ? 16u : sz ? (sz + 2047u) / 2048u : 1u;
        }
    }
    s_close(fd);
    return rc;
}

static void file_add(uint8_t *fb, uint32_t *sc, const char *line, uint32_t n, void (*gap)(void))
{
    uint32_t len = 0;
    if (om_sdw_read_head(OM_IGRD_PATH, fb, FILE_B, &len) != 0)
        len = 0;                                            /* absent, or unreadable: start again */
    len = om_igrd_append(fb, len, OM_IGRD_CAP, line, n);
    (void)om_sdw_write_file(OM_IGRD_PATH, fb, len, 1, (uint8_t *)sc, gap, 0);
}

void om_igrd_record(const om_handoff *h, const char *desc, int cheats, void (*gap)(void), char *scr, uint32_t scap)
{
    static char line[OM_IGRD_LINE];
    uint8_t *m = (uint8_t *)malloc(IP_B + STUB_B + FILE_B + SCR_B);
    uint8_t *ip = m, *fb = m + IP_B + STUB_B;
    uint32_t *stub = (uint32_t *)(m + IP_B), *sc = (uint32_t *)(fb + FILE_B);
    uint32_t len = 0, off = 0, ss = 0, n;
    char name[256];
    om_igrd d;
    memset(&d, 0, sizeof d);
    d.loader = h->loader == OM_LDR_CWX ? 'C' : 'J';
    d.want = h->igr != 0;
    d.cheats = (uint8_t)(cheats != 0);
    d.flags = h->flags;
    d.image = h->image;
    d.now = *(volatile uint32_t *)OM_IGR_EXECDMP;
    if (!m) {
        d.rd = OM_E_FULL;
        om_igrd_decide(&d, 0, 0);
        om_igrd_short(scr, scap, &d);
        return;
    }
    if ((d.rd = om_sdw_read_file(desc, fb, FILE_B, &len)) == 0
        && (d.rd = om_igrd_desc_ip(fb, len, name, sizeof name, &off, &ss)) == 0)
        d.rd = read_ip(name, off, ss, ip, sc);
    om_igrd_decide(&d, d.rd ? 0 : ip, om_igr_jhl_need(1));
    om_igr_set_area(h->area_code);                         /* step 9 sets the same */
    d.seal = om_igr_stub_preview(stub, d.loader == 'J', d.now, &d.body, &d.area);
    n = om_igrd_format(line, sizeof line, &d);
    om_igrd_short(scr, scap, &d);
    file_add(fb, sc, line, n, gap);
    free(m);
}

void om_igrd_note(const char *line, uint32_t n, void (*gap)(void))
{
    uint8_t *m = (uint8_t *)malloc(FILE_B + SCR_B);
    if (!m) return;
    file_add(m, (uint32_t *)(m + FILE_B), line, n, gap);
    free(m);
}
#endif
