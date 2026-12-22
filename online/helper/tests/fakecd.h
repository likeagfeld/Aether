/* fakecd.h - ccdread_main.c's and csatboot_main.c's fake CD block (fakecd.c) on a simulated clock. */
#ifndef FAKECD_H
#define FAKECD_H
#include <stdint.h>

/* spin-up ms (the drive in standby), Play commands answered WAIT, Play commands taken and then dropped, sectors
 * (0: none ever come), field clock (0: stopped), ns from CMOK until the answer registers hold the answer (zeros before),
 * a command code (not 0) whose answer is always zeros. */
extern uint32_t spinup_ms, wait_plays, drop_plays, sectors_on, clock_on, late_ns, zero_op;
extern uint64_t now_ns;
extern uint32_t trace;               /* a hash of every command's registers and every HIRQ write, in order */
extern uint32_t put_words, put_sum;
void fake_args(int argc, char** argv);
/* The word fakecd.c serves at sector `fad`, word k. */
uint32_t fake_word(uint32_t fad, uint32_t k);

#endif
