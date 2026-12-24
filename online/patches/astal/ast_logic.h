/* Astal's pads between Sega's peripheral library and the wire, shared by hook.c and host_test.c (NOTES.md, The pads).
 * A pad: R L D U St A C B | R X Y Z L + 3 bits of ast_gate.h, active high. */
#define AST_PAD   0xFFF8u
#define AST_START 0x0800u
#define AST_ABCS  0x0F00u

/* The first port that has a pad the game reads: DATA is 4 bytes a port (kind, size, two active low), INFO 2 (state, how
   many are plugged in). Kinds 00, 10 and 30 are the ones the game takes (0x060B81E0). Up with down is a message of ours. */
static unsigned short ast_local(const volatile unsigned char *data, const volatile unsigned char *info)
{
    unsigned v;
    int i;

    for (i = 0; i < 2; i++, data += 4, info += 2) {
        if (!info[1] || (data[0] && data[0] != 0x10 && data[0] != 0x30))
            continue;
        v = ~((unsigned)data[2] << 8 | data[3]) & AST_PAD;
        if ((v & 0x3000) == 0x3000)
            v &= ~0x3000u;
        return (unsigned short)v;
    }
    return 0;
}

/* A bundle's pad as the library would report it, on a digital pad that is always there; a marker is a pad at rest, and the
   game never sees A+B+C+Start (its own reset, 0x060B0A04, would leave on this console alone). */
static void ast_put(volatile unsigned char *rec, unsigned pad)
{
    pad = pad >= 0xFFFE ? 0 : pad & AST_PAD;
    if ((pad & AST_ABCS) == AST_ABCS)
        pad &= ~AST_START;
    rec[0] = 0;
    rec[1] = 2;
    rec[2] = (unsigned char)(~pad >> 8);
    rec[3] = (unsigned char)~pad;
}
