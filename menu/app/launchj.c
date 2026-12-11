/* menu/app/launchj.c -- the jump into LAUNCHER.BIN. BSD-3-Clause. */
#include "sgl.h"
#include "hang.h"
#include "launch.h"
#include "omlayout.h"
#include "slaveoff.h"
#include "sshoff.h"

om_slvoff_res om_slvoff_last;

static void mask_all(void)
{
    Uint32 sr;
    __asm__ volatile ("stc sr,%0" : "=r"(sr));
    sr |= 0xF0;
    __asm__ volatile ("ldc %0,sr" : : "r"(sr) : "memory");
}

static int op_cancel(void *ctx) { (void)ctx; return slIntBackCancel() == OK ? 0 : -1; }
static void op_frame(void *ctx) { (void)ctx; slSynch(); }
static int op_offwait(void *ctx) { (void)ctx; return slSlaveOffWait() == OK ? 0 : -1; }
static int op_direct(void *ctx)
{
    (void)ctx;
    mask_all();
    return om_smpc_sshoff();
}

void om_launch_jump(void)
{
    static const om_slvoff_ops ops = { op_cancel, op_frame, op_offwait, op_direct, 0 };
    om_slave_off_seq(&ops, &om_slvoff_last);
    mask_all();
    OM_EXC_RESTORE();                                /* the BIOS's exception vectors, as a game expects them */
    slCashPurge();
    ((void (*)(void))OM_LAUNCHER_LOAD)();
    for (;;)
        ;
}
