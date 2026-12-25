/* A pad on the line (LS_PADW 4) and as the game's pad library gives it. */

struct rec {                        /* the pad library's: id 0x0002 digital, 0x1006 a 3D pad; data active low; X Y R L */
    unsigned short id, data;
    unsigned char x, y, r, l;
};

/* Our pad as it goes up: R L D U St A C B | R X Y Z L, then (a 3D pad) 1, the wheel's 7 bits, R's 5, L's 5. */
static ls_pad pack(const struct rec *p)
{
    unsigned long v = 0;

    if (p->id != 0x0002 && p->id != 0x1006)
        return 0;
    v = (unsigned long)(unsigned short)(~p->data & 0xFFF8) << 16;
    if (p->id == 0x1006)
        v |= 1UL << 17 | (unsigned long)(p->x >> 1) << 10 | (p->r >> 3) << 5 | p->l >> 3;
    return v;
}

static void unpack(struct rec *p, unsigned long v)
{
    if (v == LS_PAD_SYNC || v == LS_PAD_ABSENT)
        v = 0;
    p->id = v & 1UL << 17 ? 0x1006 : 0x0002;
    p->data = (unsigned short)~(v >> 16 & 0xFFF8);
    p->x = p->y = 0x80;
    p->r = p->l = 0;
    if (v & 1UL << 17) {
        p->x = (unsigned char)((v >> 10 & 0x7F) << 1);
        p->r = (unsigned char)((v >> 5 & 0x1F) * 0x21 >> 2);
        p->l = (unsigned char)((v & 0x1F) * 0x21 >> 2);
    }
}
