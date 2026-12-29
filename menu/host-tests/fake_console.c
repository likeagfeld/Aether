/* menu/host-tests/fake_console.c -- the console around onmodem.c for a test of the modem: a clock that runs as it is asked, no WiFi
 * adapter, SMPC commands done at once. All weak: a test that wants to see one defines its own. BSD-3-Clause. */
#include <stdbool.h>
#include "onparts.h"

#define FAKE __attribute__((weak))

FAKE uint32_t g_frames, g_fps = 60;
FAKE void tick_quiet(void) { g_frames++; }
FAKE bool before(uint32_t deadline) { return (int32_t)(g_frames - deadline) < 0; }
FAKE uint32_t om_v2_vblanks(void) { return g_frames; }

FAKE int port2_step(int late) { (void)late; return 1; }
FAKE void port2_give(void) { }

FAKE om_onini g_on_ini;
FAKE om_onui g_on_ui;
FAKE uint8_t g_on_ini_ok, g_on_ini_tries;

uint32_t fake_smpc_commands;                            /* that saturn-io sent */
FAKE volatile uint8_t *saturn_smpc_test_sf(void)
{
    static volatile uint8_t sf;
    fake_smpc_commands++;
    sf = 0;
    return &sf;
}
