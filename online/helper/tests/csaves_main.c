/* Host driver for saves.c with sbc.c and bupraw.c, for test_saves.py against a real Helper. Usage: csaves IN_FD OUT_FD
 * (the UART). One command per stdin line, one result line on stdout:
 *   img PATH             -> this console's backup RAM: a 32 KB logical image (test_bupraw.py's image)
 *   hello CAPS GAME TITLE -> "ok CAPS" or "fail ERR"
 *   send NAME MAX        -> "OK N": its file as main.c's helper_hello sends it, N bytes
 *   poll                 -> "2 GAME SEED2" for a START, else "R ERR"
 *   take NAME MAX        -> "R OWN PAST HEX": saves_take's answer, bytes it wrote past MAX, and the save
 *   go GAME              -> "OK ERR" */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/select.h>
#include <unistd.h>

#include <saturn_io/net.h>

#include "bupraw.h"
#include "nlc.h"
#include "saves.h"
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

int saturn_io_write_raw(const uint8_t* buf, int len) { return (int)write(out_fd, buf, (size_t)len); }

static uint8_t img[32768];
static uint8_t rd(uint32_t i) { return img[i % sizeof(img)]; }

int main(int argc, char** argv)
{
    static uint8_t save[0x4000];
    static sb_state_t st;
    char line[1024], cmd[32], name[13], text[512];
    if (argc != 3) return 2;
    in_fd = atoi(argv[1]);
    out_fd = atoi(argv[2]);
    setvbuf(stdout, 0, _IOLBF, 0);
    while (fgets(line, sizeof(line), stdin)) {
        unsigned long a = 0, b = 0;
        int max = 0;
        text[0] = '\0';
        if (sscanf(line, "%31s", cmd) != 1) continue;
        if (!strcmp(cmd, "img")) {
            sscanf(line, "%*s %511[^\n]", text);
            FILE* f = fopen(text, "rb");
            size_t n = f ? fread(img, 1, sizeof(img), f) : 0;
            if (f) fclose(f);
            printf("%s\n", n == sizeof(img) ? "ok" : "fail");
        } else if (!strcmp(cmd, "hello")) {
            sscanf(line, "%*s %lx %lx %63[^\n]", &a, &b, text);
            if (sbc_hello_as((uint32_t)a, 4, (uint32_t)b, text, name)) printf("ok %08X\n", (unsigned)sbc_helper_caps);
            else printf("fail %d\n", sbc_error);
        } else if (!strcmp(cmd, "send")) {
            sscanf(line, "%*s %12s %d", text, &max);
            int n = bupraw_share(save, bupraw_find(rd, text, save, max), max, 0, 0);
            int ok = saves_send(save, n);
            printf("%d %d\n", ok, n);
        } else if (!strcmp(cmd, "poll")) {
            sb_start_t start;
            uint8_t next;
            int r = sbc_poll(&st, &start, 0, false, &next);
            if (r == 2) printf("2 %08X %08X\n", (unsigned)start.game, (unsigned)start.seed2);
            else printf("%d %d\n", r, sbc_error);
        } else if (!strcmp(cmd, "take")) {
            bool own = true;
            int past = 0;
            sscanf(line, "%*s %12s %d", text, &max);
            memset(save, 0xEE, sizeof(save));
            int r = saves_take(rd, text, save, max, &own);
            for (int i = max; i < (int)sizeof(save); i++) past += save[i] != 0xEE;
            printf("%d %d %d ", r, own, past);
            for (int i = 0; i < r; i++) printf("%02x", save[i]);
            printf("\n");
        } else if (!strcmp(cmd, "go")) {
            sscanf(line, "%*s %lx", &a);
            int ok = sbc_go(0, (uint32_t)a);
            printf("%d %d\n", ok, sbc_error);
        } else {
            printf("? %s\n", cmd);
        }
    }
    return 0;
}
