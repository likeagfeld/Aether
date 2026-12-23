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
FLAGS="-std=c99 -Wall -Wextra -Werror -Wno-unused-function -DSB_FRONT_AETHER -DSB_LOBBY_DISC -DCOVER_HOST -I$SB -I$SB/panel
       -I$SB/panel/tests -I$SB/aether -I$LIBS/saturn-vdp1/include -I$LIBS/saturn-base/include"
cc $FLAGS -Wno-unused-parameter -o "$OUT/test_lobby" "$SB/lobby/tests/test_lobby.c" "$SB/panel/panel.c" "$SB/panel/tests/fake_sbc.c" \
    "$SB/aether/aether_mark.c" "$SB/aether/aether_icons.c" "$LIBS"/saturn-vdp1/core/*.c \
    "$LIBS/saturn-vdp1/host/saturn_vdp1_host.c" "$LIBS/saturn-base/font.c" "$LIBS/saturn-base/fonts/font_builtin_8x8.c"
if [ -n "${1:-}" ]; then
    mkdir -p "$1"
    BAD=0
    "$OUT/test_lobby" "$1" || BAD=1
    for f in "$1"/*.ppm; do python3 -I "$TOP/aether/tests/ppm2png.py" "$f" "${f%.ppm}.png" && rm "$f"; done
    [ "$BAD" = 0 ]
else
    "$OUT/test_lobby"
fi
sed -n -e '/^#define TITLE /p' -e '/^#define CAPS /p' -e '/^#define ELL /p' -e '/^#define KNOCK_FIELDS /,/^#define LEAVE_FIELDS /p' \
    -e '/^static bool cd_raises(/,/^}$/p' -e '/^static bool satiator_here(void)$/,/^}$/p' -e '/^static void offer_satiator(void)$/,/^}$/p' \
    -e '/^static void down(/,/^}$/p' -e '/^static bool hello(/,/^}$/p' -e '/^static void connect(void)$/,/^}$/p' \
    "$SB/lobby/main.c" > "$OUT/connect.inc"
cc $FLAGS -I"$OUT" -o "$OUT/test_connect" "$SB/lobby/tests/test_connect.c"
"$OUT/test_connect"
