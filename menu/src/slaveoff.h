/* menu/src/slaveoff.h -- stop the slave SH-2 before the jump to LAUNCHER.BIN. BSD-3-Clause. */
#ifndef OM_SLAVEOFF_H
#define OM_SLAVEOFF_H

#define OM_SLV_OK_SGL      0         /* slSlaveOffWait accepted SSHOFF */
#define OM_SLV_OK_DIRECT   1         /* SGL refused it every time; the direct SSHOFF was accepted */
#define OM_SLV_E_FAILED  -70         /* neither path stopped the slave: the caller reports it and carries on */

#define OM_SLV_CANCEL_TRIES 4        /* slIntBackCancel attempts, one frame apart */
#define OM_SLV_SETTLE       2        /* frames between the cancel and the SSHOFF */
#define OM_SLV_OFF_TRIES    3        /* slSlaveOffWait attempts, one frame apart */

typedef struct {
    int  (*cancel)(void *ctx);       /* slIntBackCancel(): 0 = OK (SL_DEF.H OK), anything else = NG */
    void (*frame)(void *ctx);        /* slSynch(): one frame, interrupts on */
    int  (*offwait)(void *ctx);      /* slSlaveOffWait(): 0 = OK */
    int  (*direct)(void *ctx);       /* direct SSHOFF: 0 = accepted, < 0 = why not (sshoff.h) */
    void *ctx;
} om_slvoff_ops;

typedef struct {
    int result;                      /* OM_SLV_* */
    int cancel_rc, cancel_tries;     /* the last slIntBackCancel rc and how many calls */
    int off_rc, off_tries;           /* the last slSlaveOffWait rc and how many calls */
    int direct_rc;                   /* the direct SSHOFF's rc; 1 = not needed (not called) */
} om_slvoff_res;

int om_slave_off_seq(const om_slvoff_ops *ops, om_slvoff_res *r);   /* returns r->result */
#endif
