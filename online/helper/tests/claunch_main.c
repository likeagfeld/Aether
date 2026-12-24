/* claunch_main.c - launch.c's session record on the host (test_launch.py): argv seed game master keep local remote
 * dial|- ; prints the record's 128 bytes as hex. No argv: the Reset hook's cell, then the boot ROM's first 0x1120
 * bytes, on stdin; prints the cell launch_reset_hook leaves, with the words around it (0xA5A5A5A5 before). */
#include <stdio.h>
#include <stdlib.h>

#include "launch.h"

static uint32_t word(void)
{
    uint32_t v = 0;
    for (int i = 0; i < 4; i++) v = v << 8 | (uint32_t)(getchar() & 0xFF);
    return v;
}

static int reset_hook(void)
{
    static uint32_t rom[0x1120 / 4];
    uint32_t w[3] = { 0xA5A5A5A5u, word(), 0xA5A5A5A5u };
    for (unsigned i = 0; i < sizeof rom / sizeof rom[0]; i++) rom[i] = word();
    launch_reset_hook(&w[1], rom);
    printf("%08x %08x %08x\n", (unsigned)w[0], (unsigned)w[1], (unsigned)w[2]);
    return 0;
}

int main(int argc, char** argv)
{
    uint8_t rec[REC_SIZE];
    launch_t p = { 0 };
    if (argc == 1) return reset_hook();
    if (argc != 8) return 2;
    p.seed = (uint32_t)strtoul(argv[1], 0, 16);
    p.game_id = (uint32_t)strtoul(argv[2], 0, 16);
    p.master = argv[3][0] == '1';
    p.keep_call = argv[4][0] == '1';
    p.local_name = argv[5];
    p.remote_name = argv[6];
    p.redial_cmd = argv[7][0] == '-' ? 0 : argv[7];
    launch_record(&p, rec, 0x002E2F80u, 0x002E2E00u);
    for (unsigned i = 0; i < REC_SIZE; i++) printf("%02x", rec[i]);
    printf("\n");
    return 0;
}
