/* claunch_main.c - launch.c's session record on the host (test_launch.py): argv seed game master keep local remote
 * dial|- ; prints the record's 128 bytes as hex. */
#include <stdio.h>
#include <stdlib.h>

#include "launch.h"

int main(int argc, char** argv)
{
    uint8_t rec[REC_SIZE];
    launch_t p = { 0 };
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
