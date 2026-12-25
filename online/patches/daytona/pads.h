/* A pad on the line (LS_PADW 4) and in the game's record: held (active high), pressed, repeat, held before, X Y R L. */

struct rec {
    unsigned short held, push, rep, prev;
    unsigned char x, y, r, l;
};
#define T_PAD   0x02                    /* the SMPC's peripheral types: a digital pad, */
#define T_WHEEL 0x13                    /* a wheel, */
#define T_3D    0x16                    /* a 3D pad */
#define P_AXES  (1UL << 17)
#define P_WHEEL (1UL << 18)

/* Our pad as it goes up: R L D U St A C B | R X Y Z L, two bits for its type, the wheel's 7 bits, R's 5, L's 5. */
static ls_pad pack(const struct rec *p, unsigned type)
{
    unsigned long v = (unsigned long)(p->held & 0xFFF8) << 16;

    if (type == T_3D || type == T_WHEEL)
        v |= P_AXES | (unsigned long)(p->x >> 1) << 10;
    if (type == T_3D)
        v |= (p->r >> 3) << 5 | p->l >> 3;
    if (type == T_WHEEL)
        v |= P_WHEEL;
    return v;
}

/* The held buttons and axes; answers the type. The edges are the game's own to make. */
static unsigned unpack(struct rec *p, unsigned long v)
{
    if (v == LS_PAD_SYNC || v == LS_PAD_ABSENT)
        v = 0;
    p->held = (unsigned short)(v >> 16 & 0xFFF8);
    p->x = p->y = 0x80;
    p->r = p->l = 0;
    if (!(v & P_AXES))
        return T_PAD;
    p->x = (unsigned char)((v >> 10 & 0x7F) << 1);
    if (v & P_WHEEL)
        return T_WHEEL;
    p->r = (unsigned char)((v >> 5 & 0x1F) * 0x21 >> 2);
    p->l = (unsigned char)((v & 0x1F) * 0x21 >> 2);
    return T_3D;
}
