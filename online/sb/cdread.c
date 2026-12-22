/* cdread.c - see cdread.h. */
#include "cdread.h"

#ifdef CDREAD_HOST
#include "cdread_host.h"
#else
#define HIRQ_R()     (*(volatile uint16_t *)0x25890008u)
#define HIRQ_W(v)    (*(volatile uint16_t *)0x25890008u = (uint16_t)(v))
#define CR_R(n)      (*(volatile uint16_t *)(0x25890018u + 4u * (n)))
#define CR_W(n, v)   (*(volatile uint16_t *)(0x25890018u + 4u * (n)) = (uint16_t)(v))
#define DATA_R()     (*(volatile uint32_t *)0x25818000u)
#define TVSTAT_R()   (*(volatile uint16_t *)0x25F80004u)
#endif

#define CMOK 0x0001
#define DRDY 0x0002
#define ESEL 0x0040
#define EHST 0x0080
#define EFLS 0x0200
#define ST_WAIT 0x80
#define SECTOR 2048u
/* Limits in display fields (VDP2 TVSTAT), so a wait lasts as long on every CPU; a drive in standby (after 180 s
 * paused) spins up before its first sector. A poll cap only ends a wait whose field clock never moves. */
#define FIELDS_CMD    180u
#define FIELDS_SECTOR 600u
#define READ_TRIES    3u
#define POLLS_BIT     0x01000000u
#define POLLS_SECTOR  0x00400000u

static uint32_t buf[SECTOR / 4];
static uint32_t s_fields;
static int s_vb;

static uint32_t fields(void)
{
    int vb = (TVSTAT_R() & 8u) != 0;
    if (vb && !s_vb) s_fields++;
    s_vb = vb;
    return s_fields;
}

typedef struct { uint32_t start, limit, polls, cap; } wait_t;

static void wait_start(wait_t *w, uint32_t limit, uint32_t cap)
{
    w->start = fields();
    w->limit = limit;
    w->polls = 0;
    w->cap = cap;
}

static int waiting(wait_t *w)
{
    return fields() - w->start < w->limit && ++w->polls < w->cap;
}

static int wait_bits(uint16_t bits, uint32_t limit)
{
    wait_t w;
    wait_start(&w, limit, POLLS_BIT);
    do {
        if (HIRQ_R() & bits) return 0;
    } while (waiting(&w));
    return -1;
}

/* Issues a command with `clear` cleared in HIRQ first; 0 once the CD block took it. A busy (WAIT) answer is sent
 * again until FIELDS_CMD. */
static int cmd(uint16_t a, uint16_t b, uint16_t c, uint16_t d, uint16_t clear)
{
    wait_t w;
    wait_start(&w, FIELDS_CMD, POLLS_SECTOR);
    for (;;) {
        if (wait_bits(CMOK, FIELDS_CMD)) return -1;
        HIRQ_W(~(CMOK | clear));
        CR_W(0, a); CR_W(1, b); CR_W(2, c); CR_W(3, d);
        if (wait_bits(CMOK, FIELDS_CMD)) return -1;
        uint16_t s = (uint16_t)(CR_R(0) >> 8);
        if (s == 0xFF) return -1;
        if (!(s & ST_WAIT)) return 0;
        if (!waiting(&w)) return -1;
    }
}

static int cmd_wait(uint16_t a, uint16_t b, uint16_t c, uint16_t d, uint16_t done)
{
    return cmd(a, b, c, d, done) || wait_bits(done, FIELDS_CMD) ? -1 : 0;
}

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
        wait_t w;
        wait_start(&w, FIELDS_SECTOR, POLLS_SECTOR);
        while (cmd(0x5100, 0, 0, 0, 0) || CR_R(3) == 0)                 /* sectors in partition 0 */
            if (!waiting(&w)) return -1;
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
