/* launcher.c - the game IP's read, at 0x00200000 (its first long is the entry): the first file of the game directory
 * the BIOS boot record names (its root record number at 0x06000CCE) to the IP's first-read address (0x060002B0). */
#include <stdint.h>

#include "cdread.h"
#include "cdsay.h"
#include "launch.h"
#include "p2file.h"
#ifdef SB_P2LINK
#include <saturn_base/font_8x8.h>
#endif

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

#ifdef SB_P2LINK
/* The adapter block (p2file.h), which launch.c left at LAUNCHER_FILE when the call is the WiFi adapter's: the first file's patches,
 * then the module or its pieces. 0: a place does not hold what it should, and nothing was written. */
static int install(void)
{
    const uint32_t *f = (const uint32_t *)LAUNCHER_FILE, *p;
    uint32_t pass, i, k, ip, all;
    for (pass = 0; pass < 2; pass++)
        for (i = 0, p = p2file_patches(f, &ip, &all); i < all; i++) {
            uint32_t *at = (uint32_t *)p[0], n = p[1] / 4u;
            for (k = 0; k < n && i >= ip; k++) {
                if (pass) at[k] = p[2 + n + k];
                else if (at[k] != p[2 + k]) return 0;
            }
            p += 2 + 2 * n;
        }
    if (f[0] == P2FILE_SPLIT)
        for (i = 0; i < f[4]; i++)
            for (p = p2file_split(f, i), k = 0; k < p[1] / 4u; k++) ((uint32_t *)p[0])[k] = p[2 + k];
    else
        for (k = 0; k < f[5] / 4u; k++) ((uint32_t *)f[4])[k] = f[P2FILE_HEAD + k];
    return 1;
}

#define VDP2(r) (*(volatile uint16_t *)(0x25F80000u + (r)))
#define VRAM    0x25E00000u
#define SORRY_FIELDS 360u       /* 6 s, 7 on a PAL console */

static void wait_blank(uint16_t want)
{
    uint32_t n;
    for (n = 0; n < 400000u && (VDP2(4) & 8u) != want; n++) ;
}

/* A black screen with these lines, and back to the menu: the console may be anywhere between the room and the game, so VDP2 is set up from
 * nothing (one 16-colour bitmap; no sprite has a priority). */
void __attribute__((used, noreturn)) launcher_sorry(void)
{
    static const char *const line[] = { "This disc is not right for the WiFi", "adapter, so the game did not start.", "",
                                        "Make it again in the", "Aether Card Manager." };
    uint32_t i, k, y;
    VDP2(0) = 0;
    for (i = 0x0E; i < 0x120u; i += 2) VDP2(i) = i >= 0x10u && i < 0x20u ? 0xFFFFu : 0;
    for (i = 0; i <= 0x10000u; i += 4) *(volatile uint32_t *)(VRAM + i) = 0;      /* 512 x 224 dots, and the back colour behind them */
    *(volatile uint32_t *)0x25F00000u = 0x00007FFFu;                                /* colours 0 and 1 */
    for (i = 0; i < sizeof line / sizeof line[0]; i++) {
        const char *s = line[i];
        uint32_t x = 0;
        while (s[x]) x++;
        for (x = (40u - x) / 2u; *s; s++, x++)
            for (y = 0; y < 8u; y++) {
                uint32_t dots = 0, b = saturn_font_8x8[(uint32_t)(*s - ' ') * 8u + y];
                for (k = 0; k < 8u; k++) dots |= (b >> k & 1u) << (4u * k);
                *(volatile uint32_t *)(VRAM + (80u + 14u * i + y) * 256u + 4u * x) = dots;
            }
    }
    VDP2(0x10) = 0x4FFFu;               /* the bitmap's one read of a cycle */
    VDP2(0x20) = 1;                     /* NBG0 */
    VDP2(0x28) = 2;                     /* a bitmap of 512 x 256 */
    VDP2(0x78) = VDP2(0x7C) = 1;        /* its size */
    VDP2(0xAE) = 0x8000u;               /* the back colour's place */
    VDP2(0xF8) = 7;
    VDP2(0) = 0x8000u;
    for (i = 0; i < SORRY_FIELDS; i++) { wait_blank(0); wait_blank(8); }
    EXECDMP();
    for (;;) ;
}

/* The security code's last call, in place of the boot ROM's routine at *(0x5EC). That one takes a new stack and clears 0x06000D00-
 * 0x06001FFF with the old one in it, where the logo's graphics were unpacked: nothing can be put there before, and the way back is
 * kept here. The game's own start comes next. */
void __attribute__((used)) launcher_put(void)
{
    if (!install()) launcher_sorry();
}
void launcher_last(void);
__asm__(
    "    .text\n"
    "    .align 2\n"
    "    .global _launcher_last\n"
    "_launcher_last:\n"
    "    mov.l   1f,r1\n"
    "    sts     pr,r0\n"
    "    mov.l   r0,@r1\n"
    "    mov.w   3f,r1\n"
    "    mov.l   @r1,r1\n"
    "    jsr     @r1\n"
    "    nop\n"
    "    mov.l   2f,r1\n"
    "    jsr     @r1\n"
    "    nop\n"
    "    mov.l   1f,r1\n"
    "    mov.l   @r1,r1\n"
    "    jmp     @r1\n"
    "    nop\n"
    "3:  .word   0x05EC\n"
    "    .align 2\n"
    "1:  .long   _launcher_back\n"
    "2:  .long   _launcher_put\n"
    "_launcher_back:\n"
    "    .long   0\n");
#endif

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
#ifdef SB_P2LINK
    "    .long   _launcher_last\n"
    "    .long   _launcher_sorry\n"
#endif
    "    .text\n");
