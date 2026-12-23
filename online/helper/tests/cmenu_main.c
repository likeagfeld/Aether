/* Host driver for the menu's client (online/sbc.c; csbc_main.c drives the discs', online/sb/sbc.c), used by
 * test_room_versions.py against a real Helper. Usage: cmenu IN_FD OUT_FD (the UART). One command per stdin line:
 *   hello CAPS GAME TITLE -> "ok NAME CAPS" or "fail ERR" | step Y -> sets sbc_step
 *   do OP A B | disc OP A B HEX -> "R ERR" of sbc_room_do, sbc_room_do_disc (HEX: SB_DISC_REPORT bytes) */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/select.h>
#include <unistd.h>

#include <saturn_io/net.h>

#include "nlc.h"
#include "sbc.h"

uint32_t g_frames, g_fps = 60;
static int in_fd, out_fd;

void tick_quiet(void) { g_frames++; }
bool before(uint32_t deadline) { return (int32_t)(g_frames - deadline) < 0; }
void nlc_drain(void) {}
int saturn_io_modem_dcd(void) { return 1; }

int saturn_io_read_raw(uint8_t* buf, int max)
{
    fd_set r;
    struct timeval tv = { 0, 3000 };
    FD_ZERO(&r);
    FD_SET(in_fd, &r);
    if (select(in_fd + 1, &r, 0, 0, &tv) <= 0) return 0;
    int n = (int)read(in_fd, buf, (size_t)max);
    return n > 0 ? n : 0;
}

int saturn_io_write_raw(const uint8_t* buf, int len)
{
    return (int)write(out_fd, buf, (size_t)len);
}

int main(int argc, char** argv)
{
    char line[1024], cmd[32], name[13], title[64];
    if (argc != 3) return 2;
    in_fd = atoi(argv[1]);
    out_fd = atoi(argv[2]);
    setvbuf(stdout, 0, _IOLBF, 0);
    while (fgets(line, sizeof(line), stdin)) {
        unsigned long a = 0, b = 0, c = 0;
        int at = 0, n = 0;
        if (sscanf(line, "%31s %n", cmd, &at) != 1) continue;
        char* rest = line + at;
        rest[strcspn(rest, "\n")] = '\0';
        sbc_error = 0;
        if (strcmp(cmd, "hello") == 0) {
            title[0] = '\0';
            sscanf(rest, "%lx %lx %63[^\n]", &a, &c, title);
            if (sbc_hello_as((uint32_t)a, 4, (uint32_t)c, title, name))
                printf("ok %s %08X\n", name[0] ? name : "-", (unsigned)sbc_helper_caps);
            else
                printf("fail %d\n", sbc_error);
        } else if (strcmp(cmd, "step") == 0) {
            sscanf(rest, "%lu", &a);
            sbc_step = a != 0;
            printf("%d\n", sbc_step);
        } else if (strcmp(cmd, "do") == 0) {
            sscanf(rest, "%lu %lu %lx", &a, &b, &c);
            int r = sbc_room_do((uint8_t)a, (uint8_t)b, (uint32_t)c);
            printf("%d %d\n", r, sbc_error);
        } else if (strcmp(cmd, "disc") == 0) {
            uint8_t disc[SB_DISC_REPORT];
            unsigned int v;
            sscanf(rest, "%lu %lu %lx %n", &a, &b, &c, &n);
            for (at = 0; at < SB_DISC_REPORT && sscanf(rest + n + 2 * at, "%2x", &v) == 1; at++) disc[at] = (uint8_t)v;
            if (at != SB_DISC_REPORT) { printf("? bytes %d\n", at); continue; }
            int r = sbc_room_do_disc((uint8_t)a, (uint8_t)b, (uint32_t)c, disc);
            printf("%d %d\n", r, sbc_error);
        } else {
            printf("? %s\n", cmd);
        }
    }
    return 0;
}
