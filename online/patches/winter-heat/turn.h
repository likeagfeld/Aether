/* Winter Heat's LS_TURN (hook.c; NOTES.md, Whose turn), called every run: a bit per player competing now and 0x20 at
   two fields a frame, or 0x10 in the front end's menus. */
T2 static unsigned long __attribute__((noinline)) turn(void)
{
    static unsigned char held;      /* the bytes as the event before left them, until they change in this one */
    unsigned long m = 0;
    int i;

    if (!W(0x060601B4))
        return 0x10;
    for (i = PLAYERS - 1; i >= 0; i--)
        m = m << 1 | (B(0x060601F9 + i) == 1);
    if (W(0x060601B6) != 0x0A) {    /* not in the event: its results, the next one's card */
        held = (unsigned char)m;
        m = 0;
    } else if (m != held) {
        held = 0;
    } else if (!(m & (m - 1))) {
        m = 0;                      /* two or more are a heat whenever they are set */
    }
    return m | (B(0x060FFC12) == 2) << 5;
}
