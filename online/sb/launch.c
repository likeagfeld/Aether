/* launch.c - the machine state a launched game expects, built from our own image. */

#include <string.h>

#include "launch.h"

static void put32(uint8_t* p, uint32_t v)
{
    p[0] = (uint8_t)(v >> 24); p[1] = (uint8_t)(v >> 16);
    p[2] = (uint8_t)(v >> 8);  p[3] = (uint8_t)v;
}

void launch_record(const launch_t* p, uint8_t rec[REC_SIZE], uint32_t redial_addr, uint32_t init_addr)
{
    size_t ln = strlen(p->local_name), rn = strlen(p->remote_name);
    uint32_t local_off = REC_NAMES, remote_off = REC_NAMES + (uint32_t)ln + 1;

    memset(rec, 0, REC_SIZE);
    put32(rec + REC_SEED, p->seed);
    put32(rec + REC_GAME_ID, p->game_id);
    put32(rec + REC_REDIAL, p->redial_cmd ? redial_addr : 0);
    put32(rec + REC_LOCAL_NAME, LIB_ADDR + local_off);
    put32(rec + REC_REMOTE_NAME, LIB_ADDR + remote_off);
    rec[REC_KIND] = 2;
    rec[REC_MASTER] = p->master ? 1 : 0;
    rec[REC_HANG_UP] = p->keep_call ? 0 : 1;
    rec[REC_REDIALS] = 4;
    put32(rec + REC_INIT, init_addr);
    if (remote_off + rn + 1 <= REC_SIZE) {
        memcpy(rec + local_off, p->local_name, ln);
        memcpy(rec + remote_off, p->remote_name, rn);
    }
}

#ifndef LAUNCH_HOST
#include "cdread.h"
#include "bupraw.h"
#include "igrkeep.h"
#include "patches/common/cdfail.h"

#define U8(a)  (*(volatile uint8_t*)(a))
#define U16(a) (*(volatile uint16_t*)(a))
#define U32(a) (*(volatile uint32_t*)(a))

#define IP_ADDR          0x06002000u
#define IP_HOOK          0x06002270u   /* the IP calls through this word */
#define LAUNCHER_ADDR    IGR_FLD
#define BIOS_IP_COPY     0x06000C00u
#define BIOS_IP_PARAMS   0x060002A0u
#define BIOS_BOOT_DIR    0x06000CCCu
#define CCR              0xFFFFFE92u
#define EXECDMP          (*(void (**)(void))0x0600026Cu)

/* The launch record points the game at these strings in low RAM. */
#define INIT_STR_ADDR    0x002E2E00u
#define REDIAL_STR_ADDR  0x002E2F80u

typedef void (*bios2_fn)(uint32_t, uint32_t);
#define BIOS_SLOT_300(n, f) ((*(bios2_fn*)0x06000300u)((n), (f)))
#define BIOS_SLOT_310(n, f) ((*(bios2_fn*)0x06000310u)((n), (f)))
#define SYS_CHGSCUIM(a, o)  ((*(bios2_fn*)0x06000344u)((a), (o)))

extern const uint8_t launcher_image[], launcher_image_end[];   /* build/launcher.bin (launcher_blob.S) */

static void put_str(uint32_t addr, const char* s)
{
    size_t n = strlen(s);
    if (n > 0x7D) n = 0x7D;
    memcpy((void*)addr, s, n);
    U8(addr + n) = '\r';
    U8(addr + n + 1) = 0;
}

/* The read's lines to the helper (cdfail.h). */
static void say_read(uint32_t file, int failed)
{
    const cd_report_t* r = &cd_report;
    uint32_t what = file << 20 | (failed ? r->step : 0) << 16 | r->op << 8 | r->tries;
    if (failed) cdf_line(0xCD000000u | what, (uint32_t)r->hirq << 16 | r->cr[0], (uint32_t)r->cr[1] << 16 | r->cr[2],
                         (uint32_t)r->cr[3] << 16 | (r->left & 0xFFFFu));
    cdf_line(0xCE000000u | what, (uint32_t)r->early[0] << 16 | r->early[1], (uint32_t)r->play[0] << 16 | r->play[1],
             r->early_n << 16 | (r->busy_n & 0xFFFFu));
}

/* f to addr; none (size 0) leaves addr untouched. A disc read that fails ends the launch; `file` (CDF_*, 0: say
 * nothing) names it to the helper. */
static void put_file(uint32_t addr, const launch_file_t* f, uint32_t file)
{
    int r;
    if (!f->size) return;
    if (f->mem) { memcpy((void*)addr, f->mem, f->size); return; }
    r = cd_start() || cd_read(f->lba, (f->size + 2047u) / 2048u, (uint32_t*)addr, f->size);
    if (file) say_read(file, r);
    if (r) EXECDMP();
}

static void __attribute__((noreturn)) enter_ip(void)
{
    __asm__ volatile(
        "mov.l  1f, r15\n\t"
        "mov.l  2f, r0\n\t"
        "jsr    @r0\n\t"
        "nop\n"
        "3:\n\t"
        "bra    3b\n\t"
        "nop\n\t"
        ".align 2\n"
        "1: .long 0x06002000\n"
        "2: .long 0x06002100\n"
        ::: "memory");
    __builtin_unreachable();
}

void launch_game(const launch_t* p)
{
    uint8_t rec[REC_SIZE];

    __asm__ volatile("ldc %0,sr" : : "r"(0xF0u) : "memory");

    put_str(INIT_STR_ADDR, p->init_cmd);
    if (p->redial_cmd) put_str(REDIAL_STR_ADDR, p->redial_cmd);

    put_file(LIB_ADDR, &p->lib, p->lockstep ? CDF_LAUNCH_LIB : 0);
    if (p->lib.size && !p->lockstep) {
        launch_record(p, rec, REDIAL_STR_ADDR, INIT_STR_ADDR);
        memcpy((void*)LIB_ADDR, rec, REC_SIZE);
        volatile uint32_t* tbl = (volatile uint32_t*)LIB_TABLE;
        for (uint32_t i = 1; tbl[i] != 0; i++) tbl[i] = tbl[0];
    }

    SYS_CHGSCUIM(0xFFFFFFFFu, 0xFFFFu);
    BIOS_SLOT_300(0x40, 0); BIOS_SLOT_300(0x41, 0);
    BIOS_SLOT_300(0x42, 0); BIOS_SLOT_300(0x4D, 0);
    for (uint32_t n = 4; n <= 31; n++) BIOS_SLOT_310(n, 0);

    put_file(IP_ADDR, &p->ip, p->lockstep ? CDF_LAUNCH_IP : 0);    /* a relayed call would pass the line to the peer */
    if (p->lockstep) {                      /* after the IP: a mailbox may sit in its tail */
        U32(p->mailbox) = p->seed;
        U32(p->mailbox - 4) = p->session_seed;
        /* always: with no block the hook's backup RAM calls would be the console's own */
        if (p->save_addr) (void)bupraw_block((uint8_t*)p->save_addr, p->save, p->save_len, p->save_own);
    }
    memcpy((void*)BIOS_IP_COPY, (const void*)IP_ADDR, 0x100);
    memcpy((void*)BIOS_IP_PARAMS, (const void*)(IP_ADDR + 0xE0), 0x20);
    U8(BIOS_BOOT_DIR) = 1;
    U8(BIOS_BOOT_DIR + 1) = p->track;
    U16(BIOS_BOOT_DIR + 2) = p->dir_fid;
    if (p->launcher.size) {
        put_file(LAUNCHER_ADDR, &p->launcher, 0);
    } else {
        memcpy((void*)LAUNCHER_ADDR, launcher_image, (size_t)(launcher_image_end - launcher_image));
        U32(LAUNCHER_ADDR + 4u) = p->lockstep;                  /* launcher.c: say why a read failed */
    }
    U32(IP_HOOK) = igr_read_vector(LAUNCHER_ADDR);
    if (p->lockstep) igr_diag_launch();     /* the helper is in lockstep mode: a relayed call would pass it to the peer */

    U8(CCR) = (uint8_t)(U8(CCR) | 0x10);   /* purge: the IP region held the front end's own IP */
    enter_ip();
}
#endif
