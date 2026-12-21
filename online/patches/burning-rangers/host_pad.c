/* br_pad.h on the host: one command per input line, one answer per line (test_br.py). The pads' state persists.
 *   wire G                 the wire's pad for the game word G (hex)
 *   game W                 the game's word for the wire's pad W (hex, 4 bytes)
 *   up W S                 the 4-byte pad that goes up for the button word W and stick S (hex)
 *   stick T X Y            the stick that goes up for a pad of type T (7: analog) at X, Y (hex)
 *   axes W                 a seat's pad for the game from the wire's pad W: "type x y" (type 7 or 3; hex)
 *   step SEAT G            one step of SEAT's game word G (hex): "held edge fire" (hex hex 0/1)
 *   nonce R                the probe value for the console's number R (hex)
 *   probe N S0 S1          the seat a probe run's bundle (4-byte pads) gives for the nonce N (hex), -1 for none
 *   vbits LINES ENDED      the voice bits a console sends (hex)
 *   vdone LINES F0 F1      1 if the voice wait ends with these seats' bits (hex; ff: no pad)
 *   pool P C0 C1           the pool after the game's counts C0, C1: "pool gain0 gain1"
 *   vpos LINES P0 P1       1 if the position poll passes with these seats' bits (hex; ff: no pad)
 *   mword E0 E1            a movie run's word for the game from the seats' edge words (hex)
 *   mover W0 W1            1 if every seat's movie is over with these wire pads (hex, 4 bytes)
 */
#include <stdio.h>
#include <string.h>

#define BR_STEPS_PER_S 20
#include "br_pad.h"

int main(void)
{
    char cmd[32];
    unsigned int a, b, c;
    unsigned long r;
    unsigned short held, edge;
    br_pads p;

    memset(&p, 0, sizeof p);
    while (scanf("%31s", cmd) == 1) {
        if (!strcmp(cmd, "wire") && scanf("%x", &a) == 1) {
            printf("%04x\n", br_wire(a));
        } else if (!strcmp(cmd, "game") && scanf("%x", &a) == 1) {
            printf("%04x\n", br_game(a));
        } else if (!strcmp(cmd, "up") && scanf("%x %x", &a, &b) == 2) {
            printf("%08x\n", br_up(a, b));
        } else if (!strcmp(cmd, "stick") && scanf("%x %x %x", &a, &b, &c) == 3) {
            printf("%04x\n", br_stick(a, b, c));
        } else if (!strcmp(cmd, "axes") && scanf("%x", &a) == 1) {
            unsigned char x, y;
            int an = br_axes(a, &x, &y);
            printf("%d %02x %02x\n", an ? 7 : 3, x, y);
        } else if (!strcmp(cmd, "step") && scanf("%u %x", &a, &b) == 2) {
            c = (unsigned int)br_pad_step(&p, (int)a, b, &held, &edge);
            printf("%04x %04x %u\n", held, edge, c);
        } else if (!strcmp(cmd, "nonce") && scanf("%lx", &r) == 1) {
            printf("%04x\n", br_nonce(r));
        } else if (!strcmp(cmd, "probe") && scanf("%x %x %x", &a, &b, &c) == 3) {
            printf("%d\n", br_probe_seat((unsigned short)a, b, c));
        } else if (!strcmp(cmd, "vbits") && scanf("%u %u", &a, &b) == 2) {
            printf("%04x\n", br_voice_bits(a, (int)b));
        } else if (!strcmp(cmd, "vdone") && scanf("%u %x %x", &a, &b, &c) == 3) {
            printf("%d\n", br_voice_done(a, b, c));
        } else if (!strcmp(cmd, "vpos") && scanf("%u %x %x", &a, &b, &c) == 3) {
            printf("%d\n", br_voice_pos_done(a, b, c));
        } else if (!strcmp(cmd, "mword") && scanf("%x %x", &a, &b) == 2) {
            printf("%04x\n", br_movie_word(a, b));
        } else if (!strcmp(cmd, "mover") && scanf("%x %x", &a, &b) == 2) {
            printf("%d\n", br_movie_over(a, b));
        } else if (!strcmp(cmd, "landed") && scanf("%x", &a) == 1) {
            printf("%d\n", br_p1_landed(a));
        } else if (!strcmp(cmd, "pool") && scanf("%u %u %u", &a, &b, &c) == 3) {
            unsigned int g0, g1, n = br_pool_sync(a, b, c, &g0, &g1);
            printf("%u %u %u\n", n, g0, g1);
        } else {
            puts("?");
            return 1;
        }
        fflush(stdout);
    }
    return 0;
}
