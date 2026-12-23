/* Aether's in-game-reset stub across a session, shared by hook.c and host_igr.c. The stub home 0x06002800-0x06002D47
   (menu/launcher/igr.h OM_IGR_STUB..OM_IGR_STUB_END) lies in the game's own buffer from 0x06002000: the BIOS unpacks its
   backup library there at the boot, every file load is copied through it and the second CPU's unpacker works in it all
   through play (NOTES.md, The return). SYS_EXECDMP's guard enters the stub only while its 0x152 longs sum to the seal,
   else it resets the console. hook_boot keeps a copy of the home (sfa_igr_keep). A leave (sfa_igr_leave) waits until
   the second CPU's job is over (nothing starts another: the main CPU is in ls_sysres, its interrupts masked), then puts
   the home back right before the jump to the guard, and only a copy that still sums to the seal (a damaged one, or a
   second CPU that never ends, changes nothing: the guard resets, as without the copy). */

#define SFA_IGR_STUB  0x06002800UL
#define SFA_IGR_LONGS 0x152
#define SFA_IGR_SEAL  0xFFFFFFA5u
#ifndef SFA_IGR_RD
#define SFA_IGR_RD(p) (*(p))
#endif

static inline __attribute__((always_inline)) void sfa_igr_keep(const volatile unsigned int *home, unsigned int *copy)
{
    unsigned int i;

    for (i = 0; i < SFA_IGR_LONGS; i++)
        copy[i] = home[i];
}

/* 1: put back; 0: the copy does not sum to the seal, the home is left as it is */
static inline __attribute__((always_inline)) int sfa_igr_put(volatile unsigned int *home, const unsigned int *copy)
{
    unsigned int i, s = 0;

    for (i = 0; i < SFA_IGR_LONGS; i++)
        s += copy[i];
    if (s != SFA_IGR_SEAL)
        return 0;
    for (i = 0; i < SFA_IGR_LONGS; i++)
        home[i] = copy[i];
    return 1;
}

/* 1: the second CPU's job word reads 0 (its job is over) within spins reads; 0: it never did */
static inline __attribute__((always_inline)) int sfa_igr_idle(const volatile unsigned int *job, unsigned long spins)
{
    while (SFA_IGR_RD(job))
        if (!spins--)
            return 0;
    return 1;
}

/* ls_sysres's LS_GUARD_PREP. 1: the home was put back */
static inline __attribute__((always_inline)) int sfa_igr_leave(volatile unsigned int *home, const unsigned int *copy,
                                                               const volatile unsigned int *job, unsigned long spins)
{
    return sfa_igr_idle(job, spins) && sfa_igr_put(home, copy);
}
