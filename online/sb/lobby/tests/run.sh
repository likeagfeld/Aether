#!/bin/sh
# Builds and runs the lobby disc's host tests; with a folder as $1 also writes every screen there as a PNG.
# SATURN_LIBS: a saturn-libs checkout, as build.sh. SB: another copy of online/sb (prove_fail.py's mutants).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
TOP=$(cd "$HERE/../.." && pwd)
SB=${SB:-$TOP}
LIBS=${SATURN_LIBS:-$(cd "$(dirname "$(git -C "$TOP" rev-parse --path-format=absolute --git-common-dir)")/../../libs" && pwd)}
OUT=${OUT:-$TOP/build/host}
mkdir -p "$OUT"
FLAGS="-std=c99 -Wall -Wextra -Werror -Wno-unused-function -DSB_FRONT_AETHER -DSB_LOBBY_DISC -DSB_TWO_LISTS -DCOVER_HOST -I$SB
       -I$SB/panel -I$SB/panel/tests -I$SB/aether -I$SB/aether/tests -I$LIBS/saturn-vdp1/include -I$LIBS/saturn-base/include"
REST="$SB/panel/panel.c $SB/panel/tests/fake_sbc.c $SB/aether/tests/vdptime.c $SB/aether/aether_mark.c $SB/aether/aether_icons.c
      $LIBS/saturn-vdp1/core/saturn_vdp1_core.c $LIBS/saturn-vdp1/core/saturn_vdp1_text.c
      $LIBS/saturn-vdp1/host/saturn_vdp1_host.c $LIBS/saturn-base/font.c $LIBS/saturn-base/fonts/font_builtin_8x8.c"
cc $FLAGS -Wno-unused-parameter -o "$OUT/test_lobby" "$SB/lobby/tests/test_lobby.c" "$LIBS/saturn-vdp1/core/saturn_vdp1_hw.c" $REST
if [ -n "${1:-}" ]; then
    mkdir -p "$1"
    BAD=0
    "$OUT/test_lobby" "$1" || BAD=1
    for f in "$1"/*.ppm; do python3 -I "$TOP/aether/tests/ppm2png.py" "$f" "${f%.ppm}.png" && rm "$f"; done
    [ "$BAD" = 0 ]
else
    "$OUT/test_lobby"
fi
if [ -z "${NO_SWITCH:-}" ]; then     # the sanitizer only marks every store, as in aether/tests/lists.sh; prove_fail.py goes without
    cc $FLAGS -O1 -Wno-unused-parameter -fsanitize=thread -c -o "$OUT/test_switch.o" "$SB/lobby/tests/test_switch.c"
    cc $FLAGS -O1 -fsanitize=thread -c -o "$OUT/switch_hw.o" "$LIBS/saturn-vdp1/core/saturn_vdp1_hw.c"
    cc $FLAGS -O1 -Wno-unused-parameter -o "$OUT/test_switch" "$OUT/test_switch.o" "$OUT/switch_hw.o" $REST
    "$OUT/test_switch"
fi
sed -n -e '/^#include "p2dial.h"$/p' -e '/^#define TITLE /p' -e '/^#define CAPS /p' -e '/^#define ELL /p' -e '/^#define KNOCK_FIELDS /,/^#define LEAVE_FIELDS /p' \
    -e '/^static bool cd_raises(/,/^}$/p' -e '/^static bool satiator_here(void)$/,/^}$/p' -e '/^static void offer_satiator(void)$/,/^}$/p' \
    -e '/^static void down(/,/^}$/p' -e '/^static bool hello(/,/^}$/p' -e '/^static int rejoin(void)$/,/^}$/p' -e '/^static bool link_open(/,/^}$/p' -e '/^#define held_open() /p' -e '/^static bool dial_open(/p' -e '/^static void connect(void)$/,/^}$/p' \
    -e '/^static void leave_disc(void)$/,/^}$/p' \
    "$SB/lobby/main.c" > "$OUT/connect.inc"
cc $FLAGS -I"$TOP/.." -I"$OUT" -o "$OUT/test_connect" "$SB/lobby/tests/test_connect.c"
"$OUT/test_connect"
cc $FLAGS -Wno-unused-parameter -o "$OUT/test_pads" "$SB/lobby/tests/test_pads.c" "$SB/panel/panel.c" "$SB/panel/tests/fake_sbc.c"
"$OUT/test_pads"
