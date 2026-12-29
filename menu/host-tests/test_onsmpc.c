/* menu/host-tests/test_onsmpc.c -- Aether Online's turn at the SMPC (menu/src/onsmpc.c) around the modem's power-up:
 * SGL's INTBACK cancelled first and always asked back, commands only in the issue window. BSD-3-Clause. */
#include <stdbool.h>
#include "th.h"
#include "onsmpc.h"

static uint8_t s_sf;                        /* the SMPC's SF: idle (0) unless a test holds it */
volatile uint8_t *saturn_smpc_test_sf(void) { s_sf = 0; return &s_sf; }   /* each command done at once */
#define SATURN_UART_BUS_HOOKS
#define SATURN_SMPC_ISSUE_HOOK
#include <saturn_io/uart.h>
uint8_t saturn_uart_bus_read(uint32_t addr) { (void)addr; return 0; }
void saturn_uart_bus_write(uint32_t addr, uint8_t val) { (void)addr; (void)val; }

/* the log: C cancel, V V-blank, S status, P pending read, B break, W window, I issue (the command seen at COMREG
 * by the next event), X the work */
static char s_log[64];
static int s_n, s_cancel_ok_at, s_pending, s_windows_bad, s_cancels;
static uint8_t s_issued[8];
static int s_ni;
static void ev(char c) { if (s_n < 63) s_log[s_n++] = c; s_log[s_n] = 0; }
static int f_cancel(void) { ev('C'); return ++s_cancels >= s_cancel_ok_at ? 0 : -1; }
static void f_vblank(void) { ev('V'); }
static void f_status(void) { ev('S'); }
static int f_pending(void) { ev('P'); return s_pending; }
static void f_brk(void) { ev('B'); s_pending = 0; }
static int f_window(void) { ev('W'); if (s_windows_bad) { s_windows_bad--; return -1; } return 0; }
static const om_onsmpc_ops k_ops = { f_cancel, f_vblank, f_status, f_pending, f_brk, f_window };

bool saturn_smpc_issue_hook(void)
{   /* what the last command wrote is logged here, at the next one's turn (COMREG is plain storage on a host) */
    if (saturn_smpc_host_comreg && s_ni < 8) s_issued[s_ni++] = saturn_smpc_host_comreg;
    saturn_smpc_host_comreg = 0;
    return om_onsmpc_window(&k_ops) != 0;
}

static int power_up(void *ctx)
{
    int ok;
    ev('X');
    ok = saturn_netlink_smpc_enable_retail();
    if (saturn_smpc_host_comreg && s_ni < 8) s_issued[s_ni++] = saturn_smpc_host_comreg;
    *(int *)ctx = ok;
    return ok ? 0 : -1;
}

static void reset(int cancel_ok_at, int pending, int windows_bad)
{
    s_n = 0; s_log[0] = 0; s_cancels = 0; s_cancel_ok_at = cancel_ok_at; s_pending = pending;
    s_windows_bad = windows_bad; s_ni = 0; saturn_smpc_host_comreg = 0; s_sf = 0;
}

int main(void)
{
    int ok = 0;
    /* the menu's state: the cancel takes at once; then the settle, the work, both commands in their window */
    reset(1, 0, 0);
    CHECK_INT(om_onsmpc_run(&k_ops, power_up, &ok), 0);
    CHECK_STR(s_log, "CVVPXWWS");
    CHECK_INT(ok, 1);
    CHECK_INT(s_ni, 2); CHECK_INT(s_issued[0], SATURN_SMPC_CMD_NEOFF); CHECK_INT(s_issued[1], SATURN_SMPC_CMD_NEON);
    /* SGL's semaphore held for two frames: retried a V-blank apart; an INTBACK waiting for its break gets it */
    reset(3, 1, 0);
    CHECK_INT(om_onsmpc_run(&k_ops, power_up, &ok), 0);
    CHECK_STR(s_log, "CVCVCVVPBXWWS");
    /* the cancel never takes: nothing runs, nothing is issued, SGL's INTBACK is still asked back */
    reset(99, 0, 0);
    CHECK_INT(om_onsmpc_run(&k_ops, power_up, &ok), OM_ONSMPC_E_BUSY);
    CHECK_STR(s_log, "CVCVCVCS");
    CHECK_INT(s_ni, 0);
    /* a window comes on the third field: issued then */
    reset(1, 0, 2);
    CHECK_INT(om_onsmpc_run(&k_ops, power_up, &ok), 0);
    CHECK_STR(s_log, "CVVPXWWWWS");
    CHECK_INT(s_ni, 2);
    /* no window in OM_ONSMPC_WINDOWS fields: the command is not issued, the power-up reports no SMPC */
    reset(1, 0, OM_ONSMPC_WINDOWS);
    CHECK_INT(om_onsmpc_run(&k_ops, power_up, &ok), -1);
    CHECK_INT(ok, 0);
    CHECK_INT(s_ni, 0); CHECK_INT(saturn_smpc_host_comreg, 0);
    CHECK_STR(s_log, "CVVPXWWWS");
    /* the plain NEOFF path (saturn_smpc_command, the shutdown's) takes the same turn */
    reset(1, 0, 0);
    ev('-');
    CHECK(saturn_netlink_smpc_disable());
    CHECK_STR(s_log, "-W");
    CHECK_INT(saturn_smpc_host_comreg, SATURN_SMPC_CMD_NEOFF);
    return th_done("test_onsmpc");
}
