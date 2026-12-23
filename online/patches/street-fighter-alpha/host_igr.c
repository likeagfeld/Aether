/* sfa_igr.h on the host (test_sfa_igr.py): a fake stub home, the copy and a second CPU
 * whose job word reads busy for a number of reads, writing over the home at each. One command per line, one answer:
 *   seal        the home holds 0x152 longs summing to the seal; answers "ok"
 *   keep        sfa_igr_keep (hook_boot's); answers "ok"
 *   load        the game writes over the home; answers "ok"
 *   damage I    long I of the copy changes; answers "ok"
 *   busy N      the second CPU's job runs for N more reads of its word (-1: for ever); answers "ok"
 *   leave S     sfa_igr_leave with S spins (ls_sysres's, before the guard); answers 1 (put back) or 0, then the reads
 *   home        1 if the home is the sealed one again, else 0; then the home's sum (hex)
 */
#include <stdio.h>
#include <string.h>

static unsigned int job_rd(const volatile unsigned int *p);
#define SFA_IGR_RD(p) job_rd(p)
#include "sfa_igr.h"

static unsigned int home[SFA_IGR_LONGS], sealed[SFA_IGR_LONGS], copy[SFA_IGR_LONGS], job;
static long busy, reads;

static unsigned int job_rd(const volatile unsigned int *p)
{
    reads++;
    if (p != &job)
        return 1;
    if (!busy)
        return job = 0;
    if (busy > 0)
        busy--;
    home[reads % SFA_IGR_LONGS] = 0x51A7E000u ^ (unsigned int)reads;       /* its unpacker, still at work */
    return job = 0x060116F8u;
}

int main(void)
{
    char cmd[16];
    unsigned int s, i;
    long v;
    int k;

    while (scanf("%15s", cmd) == 1) {
        if (!strcmp(cmd, "seal")) {
            for (i = 0, s = 0; i < SFA_IGR_LONGS - 1; i++)
                s += sealed[i] = 0x4F4D0000u + i * 0x01010101u;
            sealed[SFA_IGR_LONGS - 1] = SFA_IGR_SEAL - s;
            memcpy(home, sealed, sizeof home);
            puts("ok");
        } else if (!strcmp(cmd, "keep")) {
            sfa_igr_keep(home, copy);
            puts("ok");
        } else if (!strcmp(cmd, "load")) {
            for (i = 0; i < SFA_IGR_LONGS; i++)
                home[i] = 0xC0DE0000u ^ i;
            puts("ok");
        } else if (!strcmp(cmd, "damage") && scanf("%u", &i) == 1) {
            copy[i % SFA_IGR_LONGS] ^= 0x10u;
            puts("ok");
        } else if (!strcmp(cmd, "busy") && scanf("%ld", &v) == 1) {
            busy = v;
            puts("ok");
        } else if (!strcmp(cmd, "leave") && scanf("%ld", &v) == 1) {
            reads = 0;
            k = sfa_igr_leave(home, copy, &job, (unsigned long)v);
            printf("%d %ld\n", k, reads);
        } else if (!strcmp(cmd, "home")) {
            for (i = 0, s = 0; i < SFA_IGR_LONGS; i++)
                s += home[i];
            printf("%d %08x\n", !memcmp(home, sealed, sizeof home), s);
        } else {
            puts("?");
            return 1;
        }
        fflush(stdout);
    }
    return 0;
}
