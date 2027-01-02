/* menu/host-tests/test_igrdiag.c -- IGRDIAG.TXT's line (menu/launcher/igrdiag.c): the decision as step 9 makes it, the
 * line's exact text, the file's bound, and the IP's place in descriptors made by the real cdparse. BSD-3-Clause. */
#include <unistd.h>
#include "th.h"
#include "cdparse.h"
#include "igr.h"
#include "igrdiag.h"

static void put32(uint8_t *p, uint32_t v) { p[0] = v >> 24; p[1] = v >> 16; p[2] = v >> 8; p[3] = (uint8_t)v; }

/* a retail-shaped IP: the header, the security cell, its size and 1st read address */
static void mk_ip(uint8_t *ip, uint32_t size, uint32_t first)
{
    memset(ip, 0, 0x8000);
    memcpy(ip, "SEGA SEGASATURN ", 16);
    put32(ip + 0xE0, size);
    put32(ip + 0xF0, first);
    memset(ip + 0x100, 0x11, size - 0x100 - 4);             /* content to the end, a zero tail of one long */
    put32(ip + 0x270, OM_IGR_READ1ST);
}

static om_igrd base(char loader, int want)
{
    om_igrd d;
    memset(&d, 0, sizeof d);
    d.loader = loader;
    d.want = (uint8_t)want;
    d.now = 0x00001234u;
    d.seal = OM_IGR_SEAL;
    d.body = 0x000394A8u;
    d.area = 4;
    d.flags = 0x20;
    d.image = "SBWH4/SBWH4.cue";
    return d;
}

static void decide_cases(void)
{
    static uint8_t ip[0x8000];
    om_igrd d;
    mk_ip(ip, 0x1400, 0x00280000u);                         /* SBWH4's system IP: size 0x1400, 1st read in LWRAM */

    d = base('J', 0);                                       /* a room launch: the hand-off's igr is 0 */
    om_igrd_decide(&d, ip, 0x600);
    CHECK_INT(d.ip_rc, OM_IGR_E_OFF);
    CHECK_INT(d.guard, 0); CHECK_INT(d.stub, 0);
    CHECK_INT(d.execdmp, 0x00001234u);                      /* the BIOS's, left alone */
    CHECK_INT(d.ip_size, 0x1400); CHECK_INT(d.first, 0x00280000u);

    d = base('J', 1);
    om_igrd_decide(&d, ip, 0x600);
    CHECK_INT(d.ip_rc, OM_IGR_OK);
    CHECK_INT(d.guard, 1); CHECK_INT(d.stub, 1);
    CHECK_INT(d.execdmp, OM_IGR_GUARD);
    CHECK_INT(d.window, om_igr_place(ip, 0x600, 0, 0));
    CHECK(d.window >= OM_IGR_IP + 0x1400 && d.window + 0x600 <= OM_IGR_ERASE);

    d = base('C', 0);                                       /* CWX: the guard always, the stub only when armed */
    om_igrd_decide(&d, ip, 0x600);
    CHECK_INT(d.ip_rc, OM_IGR_E_OFF);
    CHECK_INT(d.guard, 1); CHECK_INT(d.stub, 0);
    CHECK_INT(d.execdmp, OM_IGR_GUARD);
    CHECK_INT(d.window, 0);

    d = base('C', 1);
    om_igrd_decide(&d, ip, 0x600);
    CHECK_INT(d.ip_rc, OM_IGR_OK);
    CHECK_INT(d.guard, 1); CHECK_INT(d.stub, 1);

    put32(ip + 0x270, 0x06000280u);                         /* a non-standard security code */
    d = base('J', 1);
    om_igrd_decide(&d, ip, 0x600);
    CHECK_INT(d.ip_rc, OM_IGR_E_SECWORD);
    CHECK_INT(d.guard, 0); CHECK_INT(d.execdmp, 0x00001234u);

    mk_ip(ip, 0x8000, 0x06004000u);                         /* full to 8000H: no JHL window, CWX still arms */
    memset(ip + 0x7000, 0x22, 0x1000);
    d = base('J', 1);
    om_igrd_decide(&d, ip, 0x600);
    CHECK_INT(d.ip_rc, OM_IGR_E_IPSIZE);
    CHECK_INT(d.stub, 0);
    d = base('C', 1);
    om_igrd_decide(&d, ip, 0x600);
    CHECK_INT(d.ip_rc, OM_IGR_OK);

    d = base('J', 1);                                       /* the IP was not read */
    d.rd = -104;
    om_igrd_decide(&d, NULL, 0x600);
    CHECK_INT(d.ip_rc, -1);
    CHECK_INT(d.guard, 0);
}

static void format_cases(void)
{
    static uint8_t ip[0x8000];
    char l[OM_IGRD_LINE], s[48];
    om_igrd d = base('J', 0);
    mk_ip(ip, 0x1400, 0x00280000u);
    om_igrd_decide(&d, ip, 0x600);
    CHECK_INT(om_igrd_format(l, sizeof l, &d), strlen(l));
    CHECK_STR(l, "J want=0 chk=0 rd=00000000 ip=01 size=1400 first=00280000 win=00000000 guard=0 stub=0 seal=FFFFFFA5 "
                 "body=000394A8 area=04 exd=00001234 now=00001234 fl=00000020 why=OFF (setting) img=SBWH4/SBWH4.cue\n");
    om_igrd_short(s, sizeof s, &d);
    CHECK_STR(s, "IGR J OFF (setting) G0 S0");
    d = base('C', 1);
    d.rd = -104;
    om_igrd_decide(&d, NULL, 0x600);
    om_igrd_short(s, sizeof s, &d);
    CHECK_STR(s, "IGR C IP NOT READ G1 S0");
    om_igrd_format(l, sizeof l, &d);
    CHECK(strstr(l, " rd=FFFFFF98 ip=FF ") != NULL);
    CHECK(strstr(l, " exd=060003C0 ") != NULL);
    d.image = "a\nb";                                       /* one line, whatever the name holds */
    om_igrd_format(l, sizeof l, &d);
    CHECK(strchr(l, '\n') == l + strlen(l) - 1);
    CHECK_INT(om_igrd_format(l, 40, &d), 39);               /* truncated, still one ended line */
    CHECK_INT(l[38], '\n');
    CHECK_INT(om_igrd_short(s, 10, &d), 9);
}

static void append_cases(void)
{
    uint8_t b[64 + 8];
    uint32_t n = 0;
    n = om_igrd_append(b, n, 64, "first line\n", 11);       /* created */
    CHECK_INT(n, 11);
    CHECK(!memcmp(b, "first line\n", 11));
    n = om_igrd_append(b, n, 64, "second line\n", 12);
    CHECK_INT(n, 23);
    n = om_igrd_append(b, n, 64, "third line, a longer one\n", 25);
    CHECK_INT(n, 48);
    n = om_igrd_append(b, n, 64, "fourth line!\n", 13);     /* 61: fits */
    CHECK_INT(n, 61);
    n = om_igrd_append(b, n, 64, "fifth\n", 6);             /* 67 > 64: the oldest whole line goes */
    CHECK_INT(n, 56);
    CHECK(!memcmp(b, "second line\n", 12));
    CHECK(!memcmp(b + n - 6, "fifth\n", 6));
    n = om_igrd_append(b, n, 64, "a line of exactly forty bytes, a test!\n", 40);
    CHECK(n <= 64);
    CHECK(!memcmp(b, "fourth line!\n", 13));                /* whole lines only: never a part of one */
    memcpy(b, "cut wri", 7);                               /* a write cut mid-line */
    n = om_igrd_append(b, 7, 64, "next\n", 5);
    CHECK_INT(n, 13);
    CHECK(!memcmp(b, "cut wri\nnext\n", 13));
    n = om_igrd_append(b, 200, 64, "x\n", 2);               /* a longer file than the bound (read_head's piece) */
    CHECK(n <= 64);
}

static void zeros(const char *name, uint32_t n)
{
    FILE *f = fopen(name, "wb");
    static uint8_t z[2352];
    while (n >= sizeof z) { fwrite(z, 1, sizeof z, f); n -= sizeof z; }
    fwrite(z, 1, n, f);
    fclose(f);
}

static void desc_cases(void)
{
    char root[] = "/tmp/omsat_igrd_XXXXXX", name[64];
    uint32_t n, off = 1, ss = 0;
    uint8_t *d;
    FILE *f;
    CHECK(mkdtemp(root) != NULL);
    CHECK_INT(chdir(root), 0);
    zeros("game.iso", 2048u * 64u);
    CHECK_INT(image2desc("game.iso", "out.desc"), 0);
    d = th_load("out.desc", &n);
    CHECK_INT(om_igrd_desc_ip(d, n, name, sizeof name, &off, &ss), 0);
    CHECK_STR(name, "game.iso"); CHECK_INT(off, 0); CHECK_INT(ss, 2048);
    CHECK_INT(om_igrd_desc_ip(d, n, name, 8, &off, &ss), -1);   /* a name that does not fit */
    CHECK_INT(om_igrd_desc_ip(d, 20, name, sizeof name, &off, &ss), -1);
    free(d);
    zeros("t1.bin", 2352u * 300u);                          /* track 1 with a 2 s pregap in its file */
    zeros("t2.bin", 2352u * 450u);
    f = fopen("g.cue", "w");
    fputs("FILE \"t1.bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 00 00:00:00\r\n    INDEX 01 00:02:00\r\n"
          "FILE \"t2.bin\" BINARY\r\n  TRACK 02 AUDIO\r\n    INDEX 01 00:00:00\r\n", f);
    fclose(f);
    CHECK_INT(image2desc("g.cue", "out2.desc"), 0);
    d = th_load("out2.desc", &n);
    CHECK_INT(om_igrd_desc_ip(d, n, name, sizeof name, &off, &ss), 0);
    CHECK(strstr(name, "t1.bin") != NULL);
    CHECK_INT(ss, 2352);
    CHECK_INT(off, 16u);                                    /* this desc maps FAD 150 to the file's start */
    free(d);
    f = fopen("h.cue", "w");
    fputs("FILE \"t2.bin\" BINARY\r\n  TRACK 01 MODE1/2048\r\n    INDEX 01 00:00:00\r\n", f);
    fclose(f);
    zeros("t2.bin", 2048u * 400u);
    CHECK_INT(image2desc("h.cue", "out3.desc"), 0);
    d = th_load("out3.desc", &n);
    CHECK_INT(om_igrd_desc_ip(d, n, name, sizeof name, &off, &ss), 0);
    CHECK(strstr(name, "t2.bin") != NULL);
    CHECK_INT(ss, 2048); CHECK_INT(off, 0);
    d[2 + 18] = 0x00; d[2 + 19] = 0x04;                     /* secsize 1024: no sector size the IP read knows */
    CHECK_INT(om_igrd_desc_ip(d, n, name, sizeof name, &off, &ss), -1);
    free(d);
}

static void failed_cases(void)
{   /* the line of a return that ends in a console reset */
    char out[64];
    uint32_t n = om_igrd_failed(out, sizeof out, 9, -44, -43, "20270102-005043", "20270102-005117");
    CHECK_STR(out, "F step=9 rc=-44 warm=-43 t=34 at=005117\n"); CHECK_INT(n, strlen(out));
    om_igrd_failed(out, sizeof out, 7, -41, 0, "20270102-235955", "20270103-000011");     /* over midnight */
    CHECK_STR(out, "F step=7 rc=-41 warm=0 t=16 at=000011\n");
    om_igrd_failed(out, sizeof out, 3, -1, 0, "", "");                                    /* no clock set */
    CHECK_STR(out, "F step=3 rc=-1 warm=0 t=-1 at=-\n");
    n = om_igrd_failed(out, 20, 9, -44, -43, "", "");
    CHECK(n < 20 && out[n - 1] == '\n' && !out[n]);
}

int main(void)
{
    failed_cases();
    decide_cases();
    format_cases();
    append_cases();
    desc_cases();
    printf("test_igrdiag: %d passed, %d failed\n", th_pass, th_fail);
    return th_fail || !th_pass;
}
