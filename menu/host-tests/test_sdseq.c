/* menu/host-tests/test_sdseq.c -- om_sd_read_seq (menu/app/sd.c): a file read in order is not sought before each piece
 * (hardware 2026-11-27: a slow card holds a command up to ~2.5 s; a seek is two of them), and a jump still is.
 * BSD-3-Clause. */
#include <stdlib.h>
#include <sys/stat.h>
#include "th.h"
#include "om_fmt.h"
#include "satiator.h"
#include "sd.h"

extern char fake_log[8192];
static uint32_t buf32[8192 / 4];

static int seeks(void)
{
    int n = 0;
    const char *p;
    for (p = fake_log; *p; p++) n += *p == 'K';
    return n;
}

int main(void)
{
    char root[] = "/tmp/omsat_sdseq_XXXXXX", p[600];
    uint8_t file[20000];
    uint32_t i, at;
    FILE *f;
    int fd;
    for (i = 0; i < sizeof file; i++) file[i] = (uint8_t)(i * 13 + (i >> 8));
    CHECK(mkdtemp(root) != NULL);
    setenv("FAKE_SD_ROOT", root, 1);
    snprintf(p, sizeof p, "%s/F.BIN", root);
    f = fopen(p, "wb"); fwrite(file, 1, sizeof file, f); fclose(f);

    CHECK((fd = om_sd_open("/F.BIN")) >= 0);
    at = 0;                                            /* just opened: at 0 */
    fake_log[0] = 0;
    for (i = 0; i < 8u; i++) {                          /* 8 x 2 KB in order: no seek at all */
        CHECK_INT(om_sd_read_seq(fd, &at, i * 2048u, buf32, 2048), 0);
        CHECK(!memcmp(buf32, file + i * 2048u, 2048));
    }
    CHECK_INT(at, 16384);
    CHECK_INT(seeks(), 0);
    CHECK_INT(om_sd_read_seq(fd, &at, 100, buf32, 80), 0);   /* a jump back: one seek */
    CHECK(!memcmp(buf32, file + 100, 80));
    CHECK_INT(seeks(), 1);
    CHECK_INT(om_sd_read_seq(fd, &at, 180, buf32, 4096), 0); /* on from there: none */
    CHECK(!memcmp(buf32, file + 180, 4096));
    CHECK_INT(seeks(), 1);
    CHECK_INT(om_sd_read_seq(fd, &at, 19000, buf32, 2048), OM_E_SHORT);   /* past the end: an error, the place unknown */
    CHECK_INT(at, 0xFFFFFFFFu);
    CHECK_INT(om_sd_read_seq(fd, &at, 0, buf32, 64), 0);   /* so the next read seeks */
    CHECK_INT(seeks(), 3);
    CHECK(!memcmp(buf32, file, 64));
    fake_log[0] = 0;
    CHECK_INT(om_sd_read_at(fd, 64, buf32, 64), 0);        /* om_sd_read_at: always its own seek */
    CHECK_INT(seeks(), 1);
    s_close(fd);
    return th_done("test_sdseq");
}
