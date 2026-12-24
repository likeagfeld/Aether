/* launcher.c - the game IP's read, at 0x00200000 (its first long is the entry): the first file of the game directory
 * the BIOS boot record names (its root record number at 0x06000CCE) to the IP's first-read address (0x060002B0). */
#include <stdint.h>

#include "cdread.h"
#include "cdsay.h"

#define BOOT_DIR   (*(volatile uint16_t *)0x06000CCEu)
#define FIRST_READ (*(volatile uint32_t *)0x060002B0u)
#define EXECDMP    (*(void (**)(void))0x0600026Cu)
#define SYS_SETSINT (*(void (**)(uint32_t, void (*)(void)))0x06000300u)
#define SEC_STEP   ((void (*)(void))0x060022E4u)
#define SEC_COUNT  (*(volatile int32_t *)0x06002D80u)

/* The security code's logo steps on VBlank-IN, and launch.c cleared the BIOS's handler. */
static void vblank_in(void)
{
    SEC_STEP();
    if (SEC_COUNT < 0) SEC_COUNT = 0;
}

static int load(void)
{
    uint32_t lba, size;
    SYS_SETSINT(0x40, vblank_in);
    if (cd_start() || cd_root(&lba, &size) || cd_record(&lba, &size, 0, BOOT_DIR) || cd_record(&lba, &size, 0, 2))
        return -1;
    return cd_read(lba, (size + 2047u) / 2048u, (uint32_t *)FIRST_READ, size);
}

/* 1: a lockstep launch, so the reads are told to the helper (launch.c sets it; a relayed call would pass the line to
 * the peer). */
extern volatile uint32_t launcher_says;

/* 0 to the security code; a failed read calls *(0x0600026C) (Aether's guard when installed, else the BIOS's). */
int launcher_read(void)
{
    int r = load();
    if (launcher_says) cd_say(CDF_LAUNCHER, cd_said());
    if (r) EXECDMP();
    return 0;
}

__asm__(
    "    .section .text.start,\"ax\",@progbits\n"
    "    .long   _launcher_read\n"
    "    .global _launcher_says\n"
    "_launcher_says:\n"
    "    .long   0\n"
    "    .text\n");
