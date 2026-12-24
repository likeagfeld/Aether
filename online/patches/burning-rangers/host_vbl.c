/* host_vbl.c - hook.c's hook_vbl (vbl.inc: its text, from VB_WAIT to its end) against an SMPC of arrays. Stdin, a line a
 * step: "f N" N fields, "set NAME HEX", "parse" (the pad step ran); each field may print "ask", "break", "held H". */
#include <stdio.h>
#include <string.h>

static unsigned char smpc[8], oreg[64], ireg0;
static unsigned char pad_asked;
static unsigned int pad_clock[2], waited;

#define SMPC       smpc
#define SMPC_SR    1
#define SMPC_SF    3
#define SMPC_IREG0 ireg0
#define OREG       oreg
#define PAD_ASK    0
#define PAD_ASKED  pad_asked
#define PAD_CLOCK  pad_clock
#define LS_WAITED  waited
#define CALL(a)    ask

static void ask(void)
{
    printf("ask%s ", pad_asked ? "-ignored" : "");
    pad_asked = 1;
}

static void leave_watch(int held)
{
    printf("held %d ", held);
}

#include "leave.inc"      /* lsnet.h: LS_LEAVE_RAW, LS_LEAVE_4 */
#include "vbl.inc"

int main(void)
{
    char line[80], name[16];
    unsigned int n, v, i;

    while (fgets(line, sizeof line, stdin)) {
        if (sscanf(line, "f %u", &n) == 1) {
            while (n--) {
                ireg0 = 0;
                if (++vb.quiet >= VB_WAIT)       /* hook_vbl_entry */
                    hook_vbl(0);
                if (ireg0)
                    printf("break %02X ", ireg0);
                printf("\n");
            }
        } else if (!strncmp(line, "parse", 5)) {
            vb.quiet = 0;
        } else if (sscanf(line, "set %15s %x", name, &v) == 2) {
            if (!strcmp(name, "sf")) smpc[SMPC_SF] = (unsigned char)v;
            else if (!strcmp(name, "sr")) smpc[SMPC_SR] = (unsigned char)v;
            else if (!strcmp(name, "clock0")) pad_clock[0] = v;
            else if (!strcmp(name, "clock1")) pad_clock[1] = v;
            else if (!strcmp(name, "waited")) waited = v;
            else return 2;
        } else if (!strncmp(line, "oreg", 4)) {
            memset(oreg, 0xFF, sizeof oreg);
            for (i = 0; sscanf(line + 5 + 3 * i, "%2x", &v) == 1; i++)
                oreg[2 * i] = (unsigned char)v;
        } else {
            return 2;
        }
    }
    return 0;
}
