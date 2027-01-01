#!/bin/sh
# Builds and runs the panel's host tests. PANEL_SRC, SBC_SRC, MAIN_SRC, SMPCPAD_SRC, P2UPD_SRC, UPDBOX_SRC, P2BUS_SRC: the panel.c, sbc.c, main.c, smpcpad.c ... to test
# (prove_fail.py passes mutants).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
TOP=$(cd "$HERE/../.." && pwd)
OUT=${OUT:-$TOP/build/host}
mkdir -p "$OUT"
cc -std=c99 -Wall -Wextra -Werror -I"$TOP" -I"$TOP/panel" -I"$HERE" -o "$OUT/test_panel" \
    "$HERE/test_panel.c" "$HERE/fake_sbc.c" "${PANEL_SRC:-$TOP/panel/panel.c}"
"$OUT/test_panel"
cc -std=c99 -D_POSIX_C_SOURCE=200809L -Wall -Wextra -Werror -I"$TOP" -I"$TOP/../helper/tests/stub" -o "$OUT/test_sbc_room" \
    "$HERE/test_sbc_room.c" "${SBC_SRC:-$TOP/sbc.c}" "$TOP/sbframe.c"
"$OUT/test_sbc_room"
sed -n -e '/^static bool no_guard(void)/p' -e '/^static bool lite(void)/p' -e '/^static const char\* own_game(/p' \
    -e '/^static bool aether_look(void)/p' -e '/^#define ELL /p' -e '/^#define CALLING /p' -e '/^static const char\* words(/p' \
    -e '/^static void say(const char\* caption)$/,/^}$/p' \
    -e '/^static void say_joining(void)$/,/^}$/p' -e '/^static bool helper_hello(void)$/,/^}$/p' \
    -e '/^static int rejoin(void)$/,/^}$/p' \
    -e '/^static bool old_disc(void)$/,/^}$/p' -e '/^static bool helper_boot(void)$/,/^}$/p' "${MAIN_SRC:-$TOP/main.c}" > "$OUT/main_hello.inc"
cc -std=c99 -Wall -Wextra -Werror -Wno-unused-function -I"$OUT" -I"$TOP" -I"$TOP/.." -I"$HERE" -I"$TOP/../helper/tests/stub" \
    -o "$OUT/test_main_hello" "$HERE/test_main_hello.c"
"$OUT/test_main_hello"
# the dial, with an adapter that is back while the NetLink dials: this disc's and the lobby disc's
sed -n -e '/^static uint32_t g_dial_fields;$/p' -e '/^static bool g_dial_vb;$/p' -e '/^#include "p2dial.h"$/p' \
    -e '/^static uint32_t dial_clock(/,/^}$/p' -e '/^static bool helper_boot(void);$/p' -e '/^static bool helper_dial(void)$/,/^}$/p' \
    "${MAIN_SRC:-$TOP/main.c}" > "$OUT/main_knock.inc"
cc -std=c99 -Wall -Wextra -Werror -I"$OUT" -I"$TOP" -o "$OUT/test_main_knock" "$HERE/test_main_knock.c"
"$OUT/test_main_knock"
mkdir -p "$OUT/lobby"
sed -n -e '/^#include "p2dial.h"$/p' -e '/^static uint32_t dial_clock(/,/^}$/p' -e '/^#define held_open() /p' -e '/^static void connect(void)$/,/^}$/p' \
    "${LOBBY_SRC:-$TOP/lobby/main.c}" > "$OUT/lobby/main_knock.inc"
cc -std=c99 -Wall -Wextra -Werror -DLOBBY -I"$OUT/lobby" -I"$TOP" -o "$OUT/test_lobby_knock" "$HERE/test_main_knock.c"
"$OUT/test_lobby_knock"
sed -n -e '/^static uint16_t g_pad_prev /p' -e '/^static bool     g_pad_combo;/p' -e '/^static uint16_t pad_take(/p' -e '/^static void pad_edges(/,/^}$/p' \
    -e '/^static void pad_line(void)/p' -e '/^static int pn_repeat(/,/^}$/p' -e '/^static uint16_t pad_held(void)/p' \
    -e '/^static unsigned pn_presses(void)$/,/^}$/p' -e '/^static int pn_input(unsigned in)$/,/^}$/p' \
    "${MAIN_SRC:-$TOP/main.c}" > "$OUT/main_pads.inc"
cc -std=c99 -Wall -Wextra -Werror -DSB_FRONT_AETHER -I"$OUT" -I"$TOP" -I"$TOP/panel" -I"$HERE" -o "$OUT/test_main_pads" \
    "$HERE/test_main_pads.c" "$HERE/fake_sbc.c" "${PANEL_SRC:-$TOP/panel/panel.c}"
"$OUT/test_main_pads"
cc -std=c99 -Wall -Wextra -Werror -I"$TOP" -DPAD_SRC="\"${SMPCPAD_SRC:-$TOP/smpcpad.c}\"" -o "$OUT/test_taps" "$HERE/test_taps.c"
"$OUT/test_taps"
# the pad line's games by the titles mkonline.py gives their discs
sed -n 's/^        { "\(.*\)", PAD_RULE_.*/\1/p' "$TOP/padline.h" > "$OUT/padline.txt"
while read -r t; do grep -q "\"$t\"" "$TOP/../tools/mkonline.py" || { echo "padline.h: 1 checks, 1 failed: no disc '$t'"; exit 1; }; done < "$OUT/padline.txt"
[ "$(wc -l < "$OUT/padline.txt")" -eq 6 ] || { echo "padline.h: 1 checks, 1 failed: not six games"; exit 1; }
sed -n -e '/^#define COLS /p' -e '/^typedef struct { char b\[COLS\]/p' -e '/^static void ls(line_t/p' \
    -e '/^static void lout(/,/^}$/p' -e '/^static char g_result\[/p' -e '/^static void set_result(/,/^}$/p' \
    -e '/^enum { START_OVER, /p' -e '/^#define SAVE_OFFERS /p' -e '/^static uint32_t g_lost_of;/p' \
    -e '/^static uint8_t  g_lost;/p' -e '/^static uint32_t session_of(/p' -e '/^static bool start_lost(/p' \
    -e '/^static int start_save(/,/^}$/p' -e '/^static int helper_start(/,/^}$/p' -e '/^static bool pn_start(/,/^}$/p' \
    -e '/^static bool start_only_over(/p' "${MAIN_SRC:-$TOP/main.c}" > "$OUT/main_start.inc"
cc -std=c99 -Wall -Wextra -Werror -I"$OUT" -I"$TOP" -I"$TOP/.." -I"$TOP/../helper/tests/stub" \
    -o "$OUT/test_main_start" "$HERE/test_main_start.c"
"$OUT/test_main_start"
# an adapter that says nothing for a while, or is not there as it is chosen: the screen's clock goes on, and it is waited for
sed -n -e 's/SATURN_IO_PROFILE_[A-Z]*/0/' -e '/^#include "p2dial.h"$/p' -e '/^static void link_close(void);$/p' -e '/^static bool link_open_late(void)$/,/^}$/p' \
    -e '/^static bool link_open(void)$/,/^}$/p' -e '/^static bool dial_open(uint8_t div)$/,/^}$/p' \
    -e '/^static bool dial_open_late(/p' "${MAIN_SRC:-$TOP/main.c}" > "$OUT/main_answer.inc"
cc -std=c99 -Wall -Wextra -Werror -Wno-unused-function -I"$OUT" -I"$TOP" -o "$OUT/test_main_answer" "$HERE/test_main_answer.c"
"$OUT/test_main_answer"
# and which of the two carries a call on
cc -std=gnu99 -O1 -Wall -Wextra -Werror -Wno-unused-function -Wno-unused-variable -Wno-int-to-pointer-cast -I"$OUT" -I"$TOP" -I"$TOP/../helper/tests/stub" -DP2BUS_SRC="\"${P2BUS_SRC:-$TOP/p2bus.c}\"" -o "$OUT/test_p2bus" "$HERE/test_p2bus.c"
"$OUT/test_p2bus"
sed -n -e 's/SATURN_IO_PROFILE_[A-Z]*/0/' -e '/^#include "p2dial.h"$/p' -e '/^static bool link_init(/,/^}$/p' -e '/^static bool link_open(/,/^}$/p' \
    -e '/^static bool dial_open(uint8_t div)$/,/^}$/p' -e '/^static bool dial_open(uint8_t div) {/p' "${LOBBY_SRC:-$TOP/lobby/main.c}" > "$OUT/lobby/main_answer.inc"
cc -std=c99 -Wall -Wextra -Werror -Wno-unused-function -DLOBBY -I"$OUT/lobby" -I"$TOP" -o "$OUT/test_lobby_answer" "$HERE/test_main_answer.c"
"$OUT/test_lobby_answer"
cc -std=gnu99 -O1 -Wall -Wextra -Werror -Wno-unused-function -Wno-unused-variable -Wno-int-to-pointer-cast -DLOBBY -I"$OUT/lobby" -I"$TOP" -I"$TOP/../helper/tests/stub" -DP2BUS_SRC="\"${P2BUS_SRC:-$TOP/p2bus.c}\"" -o "$OUT/test_lobby_p2bus" "$HERE/test_p2bus.c"
"$OUT/test_lobby_p2bus"
# the update offer: the adapter with it, and one from before it
mkdir -p "$OUT/upd/aether"
cp "${P2UPD_SRC:-$TOP/p2upd.h}" "$OUT/upd/p2upd.h"
cp "${UPDBOX_SRC:-$TOP/aether/updbox.h}" "$OUT/upd/aether/updbox.h"
for d in "" -DOLD; do
    cc -std=c99 -Wall -Wextra -Werror -Wno-unused-function -Wno-unused-variable $d -DSB_FRONT_AETHER -I"$OUT/upd" -I"$TOP" -I"$TOP/panel" -o "$OUT/test_update" "$HERE/test_update.c"
    "$OUT/test_update"
done
# mkmanifest.py finds the disc's version by this literal in the built image
if grep -q 'ls(&l, "v" LOBBY_VERSION)' "${MAIN_SRC:-$TOP/main.c}"; then echo "main version literal: 1 checks, 0 failed"
else echo "main version literal: 1 checks, 1 failed"; exit 1; fi
