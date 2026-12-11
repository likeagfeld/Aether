/* menu/src/onsmpc.h -- Aether Online's turn at the SMPC. BSD-3-Clause. */
#ifndef OM_ONSMPC_H
#define OM_ONSMPC_H

#define OM_ONSMPC_CANCEL_TRIES 4     /* slIntBackCancel attempts, a V-blank apart (slaveoff.h's) */
#define OM_ONSMPC_SETTLE       2     /* V-blanks between the cancel and the work (slaveoff.h's) */
#define OM_ONSMPC_WINDOWS      3
#define OM_ONSMPC_E_BUSY     -71     /* SGL's INTBACK could not be cancelled: nothing was run */

typedef struct {
    int  (*cancel)(void);            /* slIntBackCancel(): 0 = OK */
    void (*vblank)(void);            /* until the next V-blank (the music refilled meanwhile) */
    void (*status)(void);            /* slGetStatus(): SGL's per-frame INTBACK on again */
    int  (*pending)(void);           /* SMPC SR bit 5: an INTBACK waits for its continue or break */
    void (*brk)(void);               /* IREG0 = 40H: break it */
    int  (*window)(void);
} om_onsmpc_ops;

/* steps 1-4 around work(ctx); returns work's result, or OM_ONSMPC_E_BUSY (work not run) */
int om_onsmpc_run(const om_onsmpc_ops *o, int (*work)(void *ctx), void *ctx);
/* step 3's wait, before each command: 1 = inside the window, 0 = none found in OM_ONSMPC_WINDOWS fields (not issued) */
int om_onsmpc_window(const om_onsmpc_ops *o);
#endif
