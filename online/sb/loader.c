/* loader.c - the disc's root file `0`, the IP's first read at 0x00280000: reads the switchboard image (AETHER/SB.BIN)
 * to 0x06006000 and calls 0x06006002 with r4 = its reads' record and the stack at 0x06100000. */
#include <stdint.h>

#include "cdread.h"

#define ASR0  (*(volatile uint32_t *)0x25FE00B0u)
#define IMAGE 0x06006000u
#define EXECDMP (*(void (**)(void))0x0600026Cu)   /* Aether's guard when installed, else the BIOS's */

static int find(uint32_t root, uint32_t root_size, const char *dir, const char *file, uint32_t *lba, uint32_t *size)
{
    *lba = root;
    *size = root_size;
    return cd_record(lba, size, dir, 0) || cd_record(lba, size, file, 0) || !*size;
}

static int load(void)
{
    uint32_t root, root_size, lba, size;
    if (cd_start() || cd_root(&root, &root_size)) return -1;
    if (find(root, root_size, "AETHER", "SB.BIN", &lba, &size)) return -1;
    return cd_read(lba, (size + 2047u) / 2048u, (uint32_t *)IMAGE, size);
}

void loader_main(void)
{
    ASR0 = 0x00000021u;                                                 /* the A-bus as the modem needs it */
    if (!load()) ((void (*)(const cd_said_t *))(IMAGE + 2u))(cd_said());
    EXECDMP();
    for (;;) {}
}

__asm__(
    "    .section .text.start,\"ax\",@progbits\n"
    "    .global start\n"
    "start:\n"
    "    mov.l   1f,r15\n"
    "    mov.l   2f,r0\n"
    "    jmp     @r0\n"
    "    nop\n"
    "    .align 2\n"
    "1:  .long   0x06100000\n"
    "2:  .long   _loader_main\n"
    "    .text\n");
