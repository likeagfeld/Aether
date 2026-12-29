/* menu/src/cheatpak.c -- CHEATS.PAK (cheatpak.h): its index and the tail the console appends. The checks' order is
 * tools/omsat/cheatpak.py's. BSD-3-Clause. */
#include <string.h>
#include "cheatpak.h"
#include "cheatparts.h"
#include "om_fmt.h"

int om_cp_header(const uint8_t *head, om_cp_hdr *out)
{
    uint32_t table_size = om_be32(head + 0x14), data_size = om_be32(head + 0x1C), i;
    if (memcmp(head, "OMSATCHT", 8)) return OM_E_MAGIC;
    if (om_be16(head + 8) < 1 || om_be16(head + 8) > OM_CP_VERSION) return OM_E_VERSION;
    if (om_be16(head + 10) != OM_HEADER_SIZE) return OM_E_HDRSIZE;
    out->count = om_be32(head + 0x0C);
    out->data_off = om_be32(head + 0x18);
    out->table_crc = om_be32(head + 0x24);
    if (om_be32(head + 0x10) != OM_HEADER_SIZE || out->count > OM_CP_MAX_FILE / OM_CP_ROW) return OM_E_TABLESIZE;
    if (table_size != out->count * OM_CP_ROW || out->data_off != OM_HEADER_SIZE + table_size) return OM_E_TABLESIZE;
    if (!om_in_range(out->data_off, data_size, OM_CP_MAX_FILE)) return OM_E_RANGE;
    out->data_end = out->data_off + data_size;
    for (i = 0x28; i < OM_HEADER_SIZE; i++) if (head[i]) return OM_E_RANGE;
    return OM_OK;
}

static void pad_key(char padded[16], const char *key)
{
    size_t len = strlen(key);
    memset(padded, 0, 16);
    memcpy(padded, key, len > 16 ? 16 : len);
}

const uint8_t *om_cp_scan(const uint8_t *rows, uint32_t n, const char *key)
{
    char padded[16];
    if (strlen(key) > 16) return 0;
    pad_key(padded, key);
    for (; n; n--, rows += OM_CP_ROW) if (!memcmp(rows, padded, 16)) return rows;
    return 0;
}

void om_cp_tail_hdr(uint8_t out[OM_CP_TAIL_HDR], const char *key, uint32_t len, uint32_t crc)
{
    memcpy(out, "OMCT", 4);
    pad_key((char *)out + 4, key);
    om_put32(out + 20, len);
    om_put32(out + 24, crc);
}

int om_cp_row(const om_cp_hdr *head, const uint8_t *row, uint32_t *off, uint32_t *len)
{
    *off = om_be32(row + 16);
    *len = om_be32(row + 20);
    if ((*off & 3) || *len > OM_CP_MAX_REC || *off < head->data_off || !om_in_range(*off, *len, head->data_end))
        return OM_E_RANGE;
    return OM_OK;
}

typedef struct {
    om_cp_rd_fn read;
    void *ctx;
    uint8_t *stage;
    uint32_t size;
    char key[16];
} pak_file;

typedef struct { uint32_t at, len, crc; int found, in_tail; } record_place;   /* crc: a tail entry's */

static int read_at(const pak_file *pak, uint32_t at, uint32_t len) { return pak->read(pak->ctx, at, pak->stage, len); }

static int search_index(const pak_file *pak, const om_cp_hdr *head, const char *key, record_place *place)
{   /* read whole, for its CRC */
    uint32_t done, crc = 0, n;
    int rc;
    for (done = 0; done < head->count; done += n) {
        const uint8_t *row;
        n = head->count - done > OM_CP_PIECE / OM_CP_ROW ? OM_CP_PIECE / OM_CP_ROW : head->count - done;
        if ((rc = read_at(pak, OM_HEADER_SIZE + done * OM_CP_ROW, n * OM_CP_ROW)) < 0) return rc;
        crc = om_crc32(crc, pak->stage, n * OM_CP_ROW);
        if (place->found || !(row = om_cp_scan(pak->stage, n, key))) continue;
        if ((rc = om_cp_row(head, row, &place->at, &place->len)) < 0) return rc;
        place->found = 1;
    }
    return crc == head->table_crc ? OM_OK : OM_E_CRC;
}

enum { ENTRY_ENDS_TAIL, ENTRY_GOOD };

/* the tail's entry at at; mine: it is for our key. Its record is read only when it is ours, or for a strict search */
static int read_entry(const pak_file *pak, uint32_t at, int strict, record_place *entry, int *mine)
{
    uint32_t on, total;
    int rc;
    if ((rc = read_at(pak, at, OM_CP_TAIL_HDR)) < 0) return rc;
    if (memcmp(pak->stage, "OMCT", 4)) return ENTRY_ENDS_TAIL;
    *mine = !memcmp(pak->stage + 4, pak->key, 16);
    entry->at = at + OM_CP_TAIL_HDR;
    entry->len = om_be32(pak->stage + 20);
    entry->crc = om_be32(pak->stage + 24);
    entry->found = entry->len != 0;                     /* an empty one takes the game's cheats away */
    entry->in_tail = 1;
    if (entry->len > OM_CP_MAX_REC || (entry->len & 3u) || entry->len > pak->size - entry->at) return ENTRY_ENDS_TAIL;
    if (!strict && !*mine) return ENTRY_GOOD;
    if (entry->len && (rc = read_at(pak, entry->at, entry->len)) < 0) return rc;
    if (om_crc32(0, pak->stage, entry->len) != entry->crc) return ENTRY_ENDS_TAIL;
    return entry->len && cheat_check_record(pak->stage, entry->len, &on, &total) < 0 ? ENTRY_ENDS_TAIL : ENTRY_GOOD;
}

static int search_tail(const pak_file *pak, uint32_t *end, int strict, record_place *place)
{   /* from *end on; the last entry for our key wins, the first that does not check ends the tail */
    uint32_t at = *end;
    while (at + OM_CP_TAIL_HDR <= pak->size) {
        record_place entry;
        int mine, rc = read_entry(pak, at, strict, &entry, &mine);
        if (rc < 0) return rc;
        if (rc == ENTRY_ENDS_TAIL) break;
        if (mine) *place = entry;
        at = entry.at + entry.len;
    }
    *end = at;
    return OM_OK;
}

int om_cp_find(om_cp_rd_fn rd, void *ctx, uint32_t size, const char *key, uint8_t *stage, om_cp_hit *hit, int strict)
{
    pak_file pak = { .read = rd, .ctx = ctx, .stage = stage, .size = size };
    record_place place = { 0 };
    om_cp_hdr head;
    uint32_t end;
    int rc;
    memset(hit, 0, sizeof *hit);
    if (size < OM_HEADER_SIZE) return OM_E_RANGE;
    if ((rc = read_at(&pak, 0, OM_HEADER_SIZE)) < 0 || (rc = om_cp_header(stage, &head)) < 0) return rc;
    hit->version = om_be16(stage + 8);
    if (head.data_end > size) return OM_E_RANGE;
    if ((rc = search_index(&pak, &head, key, &place)) != OM_OK) return rc;
    pad_key(pak.key, key);
    end = head.data_end;
    if (hit->version >= 2 && (rc = search_tail(&pak, &end, strict, &place)) != OM_OK) return rc;
    hit->end = end;
    if (!place.found) return 0;
    if ((rc = read_at(&pak, place.at, place.len)) < 0) return rc;
    if (place.in_tail && om_crc32(0, stage, place.len) != place.crc) return OM_E_CRC;
    hit->len = place.len;
    return 1;
}
