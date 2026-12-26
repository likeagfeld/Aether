/* A pad on the line (LS_PADW 4), from the 8 bytes SMPC gives for one (two of id, ORed as the game does; data active low; X Y R L)
   and as the game keeps it. */

/* Our pad as it goes up: R L D U St A C B | R X Y Z L, then (a 3D pad) 1, the stick's X in 7 bits, R's 5, L's 5. */
static ls_pad pack(const unsigned char *p)
{
    unsigned long v;
    int id = p[0] | p[1];

    if (id != 0x02 && id != 0x13 && id != 0x16)
        return 0;
    v = (unsigned long)((~p[2] & 0xFF) << 8 | (~p[3] & 0xF8)) << 16;
    if (id == 0x16)
        v |= 1UL << 17 | (unsigned long)(p[4] >> 1) << 10 | (p[6] >> 3) << 5 | p[7] >> 3;
    return v;
}

/* The game's own five words (0x060472BC: held, X, Y, L, R; the kind it gives them) */
static int unpack(volatile unsigned long *q, unsigned long v)
{
    q[0] = v >> 16 & 0xFFF8;
    q[5] = 0;
    if (!(v & 1UL << 17))
        return 0;
    q[1] = (v >> 10 & 0x7F) << 1;
    q[2] = 0x80;
    q[3] = (v & 0x1F) * 0x21 >> 2;
    q[4] = (v >> 5 & 0x1F) * 0x21 >> 2;
    return 6;
}
