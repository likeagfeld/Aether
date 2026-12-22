/* cdread.c - see cdread.h. */
#include "cdread.h"

#include "cdwait.h"

#define SECTOR 2048u

static uint32_t buf[SECTOR / 4];

cd_report_t cd_report;

static void note(void)
{
    cd_report.op = s_cd.op;
    for (int i = 0; i < 4; i++) cd_report.cr[i] = s_cd.ans[i];
    for (int i = 0; i < 2; i++) { cd_report.early[i] = s_cd.early[i]; cd_report.play[i] = s_cd.play[i]; }
}

/* The step that failed, with its command's raw answer. */
static int failed(uint32_t step, uint32_t left)
{
    cd_report.step = step;
    cd_report.left = left;
    cd_report.hirq = HIRQ_R();
    note();
    return -1;
}

int cd_start(void)
{
    (void)cmd(0x7500, 0, 0, 0, EFLS);                                   /* abort any file read */
    (void)cmd(0x0600, 0, 0, 0, 0);
    HIRQ_W(~DRDY);
    if (cmd_wait(0x48FC, 0, 0, 0, ESEL)) return failed(CD_STEP_RESET, 0);       /* every selector */
    if (cmd_wait(0x6000, 0, 0, 0, ESEL)) return failed(CD_STEP_LENGTH, 0);      /* 2048 B */
    if (cmd_wait(0x3000, 0, 0, 0, ESEL)) return failed(CD_STEP_DEVICE, 0);
    return cmd_wait(0x4601, 0, 0, 0, ESEL) ? failed(CD_STEP_FILTER, 0) : 0;
}

static int read_once(uint32_t lba, uint32_t n, uint32_t *dst, uint32_t bytes)
{
    uint32_t fad = lba + 150u, words = (bytes + 3u) / 4u;
    if (cmd_wait(0x4800, 0, 0, 0, ESEL)) return failed(CD_STEP_EMPTY, n);       /* partition 0 */
    if (cmd((uint16_t)(0x1080 | fad >> 16), (uint16_t)fad, (uint16_t)(0x0080 | n >> 16), (uint16_t)n, 0))
        return failed(CD_STEP_PLAY, n);
    for (; n; n--) {
        if (sectors_in(1)) return failed(CD_STEP_SECTOR, n);
        if (cmd(0x6300, 0, 0, 1, DRDY | EHST) || wait_bits(DRDY, FIELDS_CMD))   /* get, delete one */
            return failed(CD_STEP_GET, n);
        for (uint32_t k = 0; k < SECTOR / 4u; k++) {
            uint32_t v = DATA_R();
            if (words) { *dst++ = v; words--; }
        }
        (void)cmd(0x0600, 0, 0, 0, 0);
        HIRQ_W(~DRDY);
        if (wait_bits(EHST, FIELDS_CMD)) return failed(CD_STEP_END, n);
    }
    return 0;
}

/* A failed read starts over from cd_start: a play the drive dropped is sent again. */
int cd_read(uint32_t lba, uint32_t n, uint32_t *dst, uint32_t bytes)
{
    int r = -1;
    for (uint32_t t = 0; t < READ_TRIES && r; t++) {
        cd_report.tries = t + 1u;
        if (t) (void)cd_start();
        r = read_once(lba, n, dst, bytes);
    }
    if (!r) note();
    cd_report.early_n = s_cd.early_n;
    cd_report.busy_n = s_cd.busy_n;
    return r;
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
