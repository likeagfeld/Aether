/* menu/app/hang.h -- the hang watchdog. BSD-3-Clause. */
#ifndef OM_HANG_H
#define OM_HANG_H
#include <stdint.h>

#if !defined(OMSAT_FAKECARD) || defined(OM_HANG_FAKE)
#define OM_HANG_ON 1
extern volatile uint32_t om_hang_beat;
extern volatile uint8_t om_hang_tag;
#define OM_HANG(t) (om_hang_tag = (uint8_t)(t))
extern volatile uint8_t om_hang_clr;
void om_hang_reclear(void);
#define OM_HANG_BEAT() (om_hang_beat++, om_hang_clr ? om_hang_reclear() : (void)0)
#define OM_HANG_VBL om_hang_vbl
void om_hang_vbl(void);              /* slIntFunction target (asm: passes the interrupt's stack to the check) */
/* The first om_exc_swap installs them, the second puts the BIOS's back (before the jump to LAUNCHER.BIN: a
 * game finds the table as the BIOS left it). */
void om_exc_swap(void);
#define OM_EXC_INSTALL() om_exc_swap()
#define OM_EXC_RESTORE() om_exc_swap()
#else
#define OM_HANG(t) ((void)0)
#define OM_HANG_BEAT() ((void)0)
#define OM_HANG_VBL om_audio_vblank
#define OM_EXC_INSTALL() ((void)0)
#define OM_EXC_RESTORE() ((void)0)
#endif
/* the phase: 1 the loop's input (and About, Settings, a launch), 2 a popup's key, 3 the music refill, 4 the frame's
 * drawing and slSynch */
enum { OM_HT_LOOP = 1, OM_HT_POPKEY, OM_HT_AUDIO, OM_HT_SYNCH };

#endif
