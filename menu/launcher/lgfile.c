/* menu/launcher/lgfile.c -- the file of the launcher's eye film, see lgparts.h. BSD-3-Clause. */
#include "lgparts.h"
#include "satiator.h"

#define CHUNK       2048u
#define FETCH_TABLE (OM_LG_TBL + 12u * H)               /* two entries behind the frame's: on a 32-byte boundary */

static om_lgr s_reader;                                 /* every s_read word-aligned (lgread.h) */
static int s_is_copy;
/* The copy once taken: its size, the part in High Work RAM and the entries that are in OM_LG_FILE. In .lui, so it lasts
 * over om_lg_start: the menu's part is gone once moved. */
static struct { uint32_t size, in_ram, has[16]; uint8_t ok; } s_copy __attribute__((section(".lui.res")));
#define ENTRIES_MAX (16u * 32u)
static struct { uint32_t entry, at, len; } s_fetch;     /* entry + 1, 0: none runs; the bytes it writes */

void file_reset(void)
{
    memset(&s_reader, 0, sizeof s_reader);
    memset(&s_fetch, 0, sizeof s_fetch);
    s_reader.file = FILE8;
    s_reader.fd = -1;
    s_is_copy = 0;
}
int file_is_copy(void) { return s_is_copy; }

static int fits_screen(void) { return g_film.file.w == W && g_film.file.h == H && g_film.file.scale == 1u; }
/* where an entry lies in the file: offset and length */
static const uint8_t *index_of(uint32_t entry) { return g_film.file.index + 12u * entry; }

/* --- from the card ------------------------------------------------------------------------------------------------ */
int file_reading(void) { return s_reader.fd >= 0; }
int file_read_some(void) { return om_lgr_some(&s_reader, CHUNK); }
uint32_t file_frames_ahead(void) { return om_lgr_ahead(&s_reader, &g_film.file, g_film.play.frame, OM_LGR_AHEAD); }

void file_close(void)
{
    if (s_reader.fd >= 0) s_close(s_reader.fd);
    s_reader.fd = -1;
}

static const char *film_name(void)
{   /* word-aligned, as libsatiator reads a name */
    static uint32_t name[8];
    strcpy((char *)name, "/aether/LOADBG.BIN");
    return (const char *)name;
}

/* the head: header, palette and index */
static int read_head(void)
{
    static uint32_t entry[76];
    om_lgr *r = &s_reader;
    uint32_t head;
    int n;
    r->fd = -1;
    if (s_stat(film_name(), (s_stat_t *)entry, (int)sizeof entry - 4) < 0) return -1;
    r->size = ((s_stat_t *)entry)->size;
    if (r->size < 600u || r->size > OM_LG_FILE_MAX) return -1;
    if ((r->fd = s_open(film_name(), FA_READ | FA_OPEN_EXISTING)) < 0) return -1;
    if ((n = s_read(r->fd, FILE8, 2048)) < 64) return -1;
    head = om_lbg_head_bytes(FILE8, (uint32_t)n);
    r->rp = (uint32_t)n;
    while (r->rp < head && r->rp < r->size) if (om_lgr_read(r, head, CHUNK) <= 0) return -1;
    if (om_lbg_open(&g_film.file, FILE8, r->rp, r->size) != OM_OK || !fits_screen()) return -1;
    r->s1 = 0;
    r->e1 = r->rp;
    return 0;
}

int file_open_card(void)
{
    int rc = read_head();
    if (rc) file_close();
    return rc;
}

int file_read_keyframe(void)
{
    uint32_t need = om_lbg_key_need(&g_film.file);
    while (s_reader.rp < need) if (file_read_some() <= 0) return -1;
    return 0;
}

int file_read_after_adopted(void)
{
    uint32_t next = om_lbg_next(&g_film.play, &g_film.file), off, len;
    int rc;
    om_lbg_entry_of(&g_film.file, next, &off, &len);
    rc = om_lgr_from(&s_reader, off);
    om_lbg_entry_of(&g_film.file, 0, &s_reader.w0, &len);        /* the wrap comes from frame 0: never the keyframe */
    return rc;
}

int file_open_test(void)
{
    om_lgr *r = &s_reader;
    if (memcmp(FILE8, "OMSATLBG", 8)) return -1;
    r->size = om_be32(FILE8 + 0x18) + om_be32(FILE8 + 0x1C);
    if (r->size > OM_LG_FILE_MAX || om_lbg_open(&g_film.file, FILE8, r->size, r->size) != OM_OK) return -1;
    if (g_film.file.w != W || g_film.file.h != H) return -1;
    r->e1 = r->rp = r->size;
    return 0;
}

/* --- the menu's copy (loadbg.h om_lbp) ---------------------------------------------------------------------------- */
/* its descriptor, read once and cleared: never a stale one later */
static void take_descriptor(om_lbp *d)
{
    volatile uint16_t *from = (volatile uint16_t *)(OM_SNDRAM + OM_LBP_OFF);    /* sound RAM: 16-bit accesses */
    uint16_t *to = (uint16_t *)d;
    uint32_t i;
    for (i = 0; i < sizeof *d / 2u; i++) to[i] = from[i];
    for (i = 0; i < 4u; i++) from[i] = 0;
}

/* the part in High Work RAM moved to OM_LG_FILE, and its head checked */
static int take_copy(void)
{
    om_lbp d;
    uint32_t head;
    take_descriptor(&d);
    if (!om_lbp_ok(&d) || d.size > OM_LG_FILE_MAX - 4u || d.file < OM_LUI_END || d.file + d.hw > OM_LG_PIX) return -1;
    memmove(FILE8, (const void *)(uintptr_t)d.file, d.hw);
    head = om_lbg_head_bytes(FILE8, d.hw);
    if (head < 64u || head > d.hw || om_crc32(0, FILE8, head) != d.head_crc) return -1;
    memset(&s_copy, 0, sizeof s_copy);
    s_copy.size = d.size;
    s_copy.in_ram = d.hw;
    s_copy.ok = 1;
    return 0;
}

int file_open_copy(void)
{
    uint32_t e;
    if (!s_copy.ok && take_copy()) return -1;
    if (om_lbg_open(&g_film.file, FILE8, s_copy.size, s_copy.size) != OM_OK || !fits_screen()
        || g_film.file.n >= ENTRIES_MAX) {
        s_copy.ok = 0;
        return -1;
    }
    for (e = 0; e <= g_film.file.n; e++)
        if (om_be32(index_of(e)) + om_be32(index_of(e) + 4) <= s_copy.in_ram) s_copy.has[e >> 5] |= 1u << (e & 31u);
    s_is_copy = 1;
    return 0;
}

int file_has(uint32_t entry)
{
    const uint8_t *x = index_of(entry);
    if (s_is_copy) return (int)((s_copy.has[entry >> 5] >> (entry & 31u)) & 1u);
    return om_lgr_has(&s_reader, (uint32_t)(index_of(g_film.file.n + 1u) - FILE8), om_be32(x), om_be32(x + 4));
}

/* the DMA wrote memory under the cache */
static void purge_lines(const uint8_t *p, uint32_t n)
{
    uint32_t a = (uint32_t)(uintptr_t)p & ~15u, end = (uint32_t)(uintptr_t)p + n;
    for (; a < end; a += 16u) *(volatile uint32_t *)(uintptr_t)((a & 0x1FFFFFFFu) | 0x40000000u) = 0;
}

int fetch_running(void) { return s_fetch.entry || dma_busy(); }

void fetch_poll(void)
{
    uint32_t e = s_fetch.entry - 1u;
    if (!s_fetch.entry || dma_busy()) return;
    purge_lines(FILE8 + s_fetch.at, s_fetch.len);
    s_copy.has[e >> 5] |= 1u << (e & 31u);
    s_fetch.entry = 0;
}

int fetch_start(uint32_t entry)
{
    const uint8_t *x = index_of(entry);
    om_lbp_piece piece[2];
    uint32_t n, k, *t = (uint32_t *)OM_CT(FETCH_TABLE);
    if (fetch_running()) return 0;
    n = om_lbp_pieces(s_copy.in_ram, om_be32(x), om_be32(x + 4), piece);
    if (n < 1u || n > 2u) return -1;
    for (k = 0; k < n; k++, t += 3) {
        t[0] = piece[k].n;
        t[1] = phys(OM_LG_FILE + piece[k].dst);
        t[2] = phys(OM_SNDRAM + piece[k].src);
    }
    t[-1] |= 0x80000000u;                               /* the table's end */
    s_fetch.entry = entry + 1u;
    s_fetch.at = piece[0].dst;
    s_fetch.len = piece[n - 1u].dst + piece[n - 1u].n - piece[0].dst;
    dma_start(FETCH_TABLE, 0x102u);
    return 1;
}

void fetch_next(void)
{
    uint32_t k, f = g_film.play.frame, n = g_film.file.n;
    fetch_poll();
    if (fetch_running()) return;
    for (k = 0; k < n; k++) {
        f = f + 1u >= n ? 0u : f + 1u;
        if (file_has(f + 1u)) continue;
        if (fetch_start(f + 1u) < 0) g_film.ok = 0;
        return;
    }
}

int fetch_now(uint32_t entry)
{
    if (file_has(entry)) return 0;
    dma_wait();
    fetch_poll();
    if (fetch_start(entry) <= 0) return -1;
    dma_wait();
    fetch_poll();
    return file_has(entry) ? 0 : -1;
}

/* --- the menu's last frame ---------------------------------------------------------------------------------------- */
int file_adopt(void)
{
    static const uint32_t base[2] = { BMP_B0, BMP_A1 };
    uint32_t b, y, x, f, crc;
    for (b = 0; b < 2; b++) {
        uint32_t *out = (uint32_t *)OM_CT(OM_LG_PIX);
        for (y = 0; y < H; y++) {
            volatile const uint32_t *row = (volatile const uint32_t *)(VRAM + base[b] + y * ROW);
            for (x = 0; x < W / 4; x++) *out++ = row[x];
        }
        crc = om_crc32(0, (const void *)OM_CT(OM_LG_PIX), W * H);
        for (f = 0; f < g_film.file.n; f++)
            if (om_be32(index_of(f + 1u) + 8u) == crc) {
                g_film.play.pix = PIX8;
                g_film.play.frame = f;
                return 1;
            }
    }
    return 0;
}
