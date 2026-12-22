/* cdread.c - see cdread.h. */
#include "cdread.h"

#include "cdwait.h"

#define SECTOR 2048u

static uint32_t buf[SECTOR / 4];

int cd_start(void)
{
    (void)cmd(0x7500, 0, 0, 0, EFLS);                                   /* abort any file read */
    (void)cmd(0x0600, 0, 0, 0, 0);
    HIRQ_W(~DRDY);
    if (cmd_wait(0x48FC, 0, 0, 0, ESEL) || cmd_wait(0x6000, 0, 0, 0, ESEL)) return -1;  /* all selectors; 2048 B */
    return cmd_wait(0x3000, 0, 0, 0, ESEL) || cmd_wait(0x4601, 0, 0, 0, ESEL) ? -1 : 0;
}

static int read_once(uint32_t lba, uint32_t n, uint32_t *dst, uint32_t bytes)
{
    uint32_t fad = lba + 150u, words = (bytes + 3u) / 4u;
    if (cmd_wait(0x4800, 0, 0, 0, ESEL)) return -1;                          /* empty partition 0 */
    if (cmd((uint16_t)(0x1080 | fad >> 16), (uint16_t)fad, (uint16_t)(0x0080 | n >> 16), (uint16_t)n, 0)) return -1;
    while (n--) {
        if (sectors_in(1)) return -1;
        if (cmd(0x6300, 0, 0, 1, DRDY | EHST) || wait_bits(DRDY, FIELDS_CMD)) return -1;   /* get, delete one */
        for (uint32_t k = 0; k < SECTOR / 4u; k++) {
            uint32_t v = DATA_R();
            if (words) { *dst++ = v; words--; }
        }
        (void)cmd(0x0600, 0, 0, 0, 0);
        HIRQ_W(~DRDY);
        if (wait_bits(EHST, FIELDS_CMD)) return -1;
    }
    return 0;
}

/* A failed read starts over from cd_start: a play the drive dropped is sent again. */
int cd_read(uint32_t lba, uint32_t n, uint32_t *dst, uint32_t bytes)
{
    for (uint32_t t = 0; t < READ_TRIES; t++) {
        if (t) (void)cd_start();
        if (!read_once(lba, n, dst, bytes)) return 0;
    }
    return -1;
}

static uint32_t le32(const uint8_t *p)
{
    return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

int cd_root(uint32_t *lba, uint32_t *size)
{
    const uint8_t *s = (const uint8_t *)buf;
    if (cd_read(16, 1, buf, SECTOR)) return -1;
    *lba = le32(s + 156 + 2);
    *size = le32(s + 156 + 10);
    return 0;
}

int cd_record(uint32_t *lba, uint32_t *size, const char *name, uint32_t index)
{
    const uint8_t *s = (const uint8_t *)buf;
    uint32_t at = 0;
    for (uint32_t k = 0; k < (*size + SECTOR - 1u) / SECTOR; k++) {
        if (cd_read(*lba + k, 1, buf, SECTOR)) return -1;
        for (uint32_t i = 0; i < SECTOR - 33u && s[i]; i += s[i], at++) {
            const uint8_t *r = s + i;
            uint32_t j = 0;
            if (name) {
                while (name[j] && j < r[32] && r[33 + j] == (uint8_t)name[j]) j++;
                if (name[j] || (j != r[32] && r[33 + j] != ';')) continue;
            } else if (at != index) {
                continue;
            }
            *lba = le32(r + 2);
            *size = le32(r + 10);
            return 0;
        }
    }
    return -1;
}
