/* Blast Chamber's pad rules, shared by hook.c and host_test.c (NOTES.md, The pads). */

#define BC_TAP    6                 /* records 0-5: port 1's six-player tap; 6-14 the rest of port 1, 15-20 port 2's */
#define BC_RECS   21                /* the game reads records port * 15 + connector, connectors 0-5 (NOTES.md) */
#define BC_REC    24                /* SGL's PerDigital: id, ext, data (active low), push, pull, 16 more */
#define BC_SYNC   0xFFFF
#define BC_ABSENT 0xFFFE

/* A record of SGL's table as this console's wire pad: a digital device (type 0: the pad, id 0x02) or an analog one (type
   1: the analog stick 0x15, a 3D pad in analog mode 0x16, the wheel 0x13): both formats begin with the standard buttons
   (SMPC manual ST-169-R1, tables 3.10 and 3.11). Active high with bits 0-2 cleared (never the helper's FFFF / FFFE); 0
   for anything else (a mouse, a keyboard, nothing), and for an id whose size nibble is under 2: no two button bytes, and
   a record still all zeros is no pad (as every button held it would be A+B+C+Start, a leave). The game itself takes
   0x02 and 0x15 only (0x06041054's callers); in a session it reads the hook's table, where every seat is a digital pad. */
static unsigned short bc_local(const volatile unsigned char *r)
{
    if ((r[0] & 0xE0) || !(r[0] & 0x0E))
        return 0;
    return (unsigned short)~(r[2] << 8 | r[3]) & 0xFFF8;
}

/* A bundle's pad as the game takes it: the helper's markers are no buttons. None has A+B+C+Start (a player leaving would
   pause the game): ls_send drops that Start. */
static unsigned short bc_game(unsigned short b)
{
    if (b == BC_SYNC || b == BC_ABSENT)
        return 0;
    return b & 0xFFF8;
}

/* Record k of the table the game reads in a session: seat k on connector k of port 1's tap, a digital pad; past the
   room's seats, and on every other connector, nothing (id 0xFF). */
static void __attribute__((noinline)) bc_record(volatile unsigned char *r, int k, int seats, unsigned short pad)
{
    unsigned short d = 0xFFFF;
    unsigned char id = 0xFF;
    int i;

    for (i = 0; i < BC_REC; i++)
        r[i] = 0;
    if (k < seats && k < BC_TAP) {
        id = 0x02;
        d = (unsigned short)~bc_game(pad);
    }
    r[0] = id;
    r[2] = (unsigned char)(d >> 8);
    r[3] = (unsigned char)d;
    r[4] = r[5] = r[6] = r[7] = 0xFF;
}
