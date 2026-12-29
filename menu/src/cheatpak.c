/* menu/src/cheatpak.c -- CHEATS.PAK (cheatpak.h): its index and the tail the console appends. The checks' order is
 * tools/omsat/cheatpak.py's. BSD-3-Clause. */
#include <string.h>
#include "cheatpak.h"
#include "cheatparts.h"
#include "om_fmt.h"

int om_cp_header(const uint8_t *head, om_cp_hdr *out)
{
    uint32_t table_size, i;
    if (memcmp(head, "OMSATCHT", 8))
        return OM_E_MAGIC;
    if (om_be16(head + 8) < 1 || om_be16(head + 8) > OM_CP_VERSION)
        return OM_E_VERSION;
    if (om_be16(head + 10) != OM_HEADER_SIZE)
        return OM_E_HDRSIZE;
    out->count = om_be32(head + 0x0C);
    table_size = om_be32(head + 0x14);
    out->data_off = om_be32(head + 0x18);
    out->table_crc = om_be32(head + 0x24);
    if (om_be32(head + 0x10) != OM_HEADER_SIZE || out->count > OM_CP_MAX_FILE / OM_CP_ROW ||
        table_size != out->count * OM_CP_ROW
        || out->data_off != OM_HEADER_SIZE + table_size)
        return OM_E_TABLESIZE;
    if (!om_in_range(out->data_off, om_be32(head + 0x1C), OM_CP_MAX_FILE))
        return OM_E_RANGE;
    out->data_end = out->data_off + om_be32(head + 0x1C);
    for (i = 0x28; i < OM_HEADER_SIZE; i++)
        if (head[i])
            return OM_E_RANGE;
    return OM_OK;
}

const uint8_t *om_cp_scan(const uint8_t *rows, uint32_t n, const char *key)
{
    char padded[16];
    size_t len = strlen(key);
    if (len > 16)
        return 0;
    memset(padded, 0, sizeof padded);
    memcpy(padded, key, len);
    for (; n; n--, rows += OM_CP_ROW)
        if (!memcmp(rows, padded, 16))
            return rows;
    return 0;
}

static void pad_key(char padded[16], const char *key)
{
    size_t len = strlen(key);
    memset(padded, 0, 16);
    memcpy(padded, key, len > 16 ? 16 : len);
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

int om_cp_find(om_cp_rd_fn rd, void *ctx, uint32_t size, const char *key, uint8_t *stage, om_cp_hit *hit, int strict)
{
    om_cp_hdr head;
    uint32_t done = 0, crc = 0, rows, at, rec_at = 0, rec_len = 0, tail_crc = 0;
    const uint8_t *row;
    char padded[16];
    int rc, found = 0, in_tail = 0;
    memset(hit, 0, sizeof *hit);
    if (size < OM_HEADER_SIZE)
        return OM_E_RANGE;
    if ((rc = rd(ctx, 0, stage, OM_HEADER_SIZE)) < 0 || (rc = om_cp_header(stage, &head)) < 0)
        return rc;
    hit->version = om_be16(stage + 8);
    if (head.data_end > size)
        return OM_E_RANGE;
    while (done < head.count) {
        rows = head.count - done > OM_CP_PIECE / OM_CP_ROW ? OM_CP_PIECE / OM_CP_ROW : head.count - done;
        if ((rc = rd(ctx, OM_HEADER_SIZE + done * OM_CP_ROW, stage, rows * OM_CP_ROW)) < 0)
            return rc;
        crc = om_crc32(crc, stage, rows * OM_CP_ROW);
        if (!found && (row = om_cp_scan(stage, rows, key)) != 0) {
            if ((rc = om_cp_row(&head, row, &rec_at, &rec_len)) < 0)
                return rc;
            found = 1;
        }
        done += rows;
    }
    if (crc != head.table_crc)
        return OM_E_CRC;
    pad_key(padded, key);
    at = head.data_end;
    if (hit->version >= 2)
        while (at + OM_CP_TAIL_HDR <= size) {         /* the first entry that does not check ends the tail */
            uint32_t entry_len, entry_crc;
            int mine;
            if ((rc = rd(ctx, at, stage, OM_CP_TAIL_HDR)) < 0)
                return rc;
            if (memcmp(stage, "OMCT", 4))
                break;
            entry_len = om_be32(stage + 20);
            entry_crc = om_be32(stage + 24);
            mine = !memcmp(stage + 4, padded, 16);
            if (entry_len > OM_CP_MAX_REC || (entry_len & 3u) || entry_len > size - at - OM_CP_TAIL_HDR)
                break;
            if (strict || mine) {
                if (entry_len && (rc = rd(ctx, at + OM_CP_TAIL_HDR, stage, entry_len)) < 0)
                    return rc;
                if (om_crc32(0, stage, entry_len) != entry_crc)
                    break;
                if (entry_len) {
                    uint32_t on, total;
                    if (cheat_check_record(stage, entry_len, &on, &total) < 0)
                        break;
                }
            }
            if (mine) {
                found = entry_len != 0;
                in_tail = 1;
                rec_at = at + OM_CP_TAIL_HDR;
                rec_len = entry_len;
                tail_crc = entry_crc;
            }
            at += OM_CP_TAIL_HDR + entry_len;
        }
    hit->end = at;
    if (!found)
        return 0;
    if ((rc = rd(ctx, rec_at, stage, rec_len)) < 0)
        return rc;
    if (in_tail && om_crc32(0, stage, rec_len) != tail_crc)
        return OM_E_CRC;
    hit->len = rec_len;
    return 1;
}
