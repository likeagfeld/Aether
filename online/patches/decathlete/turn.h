/* Decathlete's LS_TURN (hook.c; NOTES.md, Whose turn), called every run: a bit per player competing now and 0x20 at two
   fields a frame, or 0x10 in the front end's menus. */
T2 static unsigned long __attribute__((noinline)) turn(void)
{
    unsigned long m, k = W(0x0604C500);     /* a field event's state: player 1's try, its result, player 2's, its result */

    if (W(0x0604C9FC) != 1)
        return 0x10;
    if (W(0x0604C9FE) != 9)                 /* not in an event */
        return 0;
    m = B(0x06046D14) >> 7 | (B(0x06046ED0) & 0x80) >> 6;       /* who takes part */
    switch (W(0x0604C4FE)) {
    case 0: case 4: case 5: case 9:         /* 100 m, 400 m, hurdles, 1500 m: together */
        break;
    default:
        m &= k & 1 ? 0 : k & 2 ? 2 : 1;
    }
    return m | (B(FPF) == 2) << 5;
}
