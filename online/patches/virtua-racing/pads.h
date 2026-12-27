/* A pad on the line (LS_PADW 4) and as the game keeps it: type, data 1 and 2 (active low), the wheel. On the line:
   R L D U St A C B | R X Y Z L | the wheel | 0000, vblanks the last step took (3 bits), 1: a wheel. */

static ls_pad pack(const unsigned char *p)
{
    unsigned long v = (unsigned long)((~p[1] & 0xFF) << 8 | (~p[2] & 0xF8)) << 16;

    return p[0] == 0x13 ? v | (unsigned long)p[3] << 8 | 1 : v;
}

static void unpack(volatile unsigned char *p, unsigned long v)
{
    p[0] = v & 1 ? 0x13 : 0x02;
    p[1] = ~(v >> 24);
    p[2] = ~(v >> 16);
    p[3] = v >> 8;
}
