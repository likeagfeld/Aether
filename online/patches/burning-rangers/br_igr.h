/* Aether's in-game-reset stub across a session, shared by hook.c and host_igr.c. The stub home 0x06002800-0x06002D47
   (menu/launcher/igr.h OM_IGR_STUB..OM_IGR_STUB_END) sits in the game's CD read buffer 0x06002000-0x06003FFF, which
   every file load overwrites from the boot on; SYS_EXECDMP's guard enters the stub only while its 0x152 longs sum to
   the seal, else it resets the console. hook_boot keeps the home in parts (br_igr_keep); a leave puts it back right
   before the jump to the guard (br_igr_put), and only a copy that still sums to the seal (a damaged one changes
   nothing: the guard resets, as without the copy). */

#define BR_IGR_STUB  0x06002800UL
#define BR_IGR_LONGS 0x152
#define BR_IGR_SEAL  0xFFFFFFA5u
#define BR_IGR_PARTS 3

typedef struct {
    unsigned int *p;
    unsigned int n;
} br_igr_part;

static inline __attribute__((always_inline)) void br_igr_keep(const volatile unsigned int *home, const br_igr_part *pt)
{
    unsigned int i, k;

    for (k = 0; k < BR_IGR_PARTS; k++)
        for (i = 0; i < pt[k].n; i++)
            pt[k].p[i] = *home++;
}

/* 1: put back; 0: the copy does not sum to the seal, the home is left as it is */
static inline __attribute__((always_inline)) int br_igr_put(volatile unsigned int *home, const br_igr_part *pt)
{
    unsigned int i, k, s = 0;

    for (k = 0; k < BR_IGR_PARTS; k++)
        for (i = 0; i < pt[k].n; i++)
            s += pt[k].p[i];
    if (s != BR_IGR_SEAL)
        return 0;
    for (k = 0; k < BR_IGR_PARTS; k++)
        for (i = 0; i < pt[k].n; i++)
            *home++ = pt[k].p[i];
    return 1;
}
