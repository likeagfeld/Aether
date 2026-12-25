#!/bin/sh
# Builds and runs test_pages.c, every page of a game disc read by lobby/tests/lint.h; with a folder as $1 also writes each there
# as a PNG. SATURN_LIBS: as build.sh. SB: another copy of online/sb (prove_pages.py's mutants, or an older tree to compare with).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
TOP=$(cd "$HERE/../.." && pwd)
SB=${SB:-$TOP}
LIBS=${SATURN_LIBS:-$(cd "$(dirname "$(git -C "$TOP" rev-parse --path-format=absolute --git-common-dir)")/../../libs" && pwd)}
OUT=${OUT:-$TOP/build/host}
mkdir -p "$OUT"
cc -std=c99 -Wall -Wextra -Werror -Wno-unused-function -Wno-unused-parameter -DSB_FRONT_AETHER -DSB_TWO_LISTS \
    -I"$SB/aether" -I"$SB" -I"$SB/panel" -I"$SB/panel/tests" -I"$TOP/aether/tests" -I"$LIBS/saturn-vdp1/include" -I"$LIBS/saturn-base/include" \
    -o "$OUT/test_pages" "$HERE/test_pages.c" "$SB/panel/panel.c" "$SB/panel/tests/fake_sbc.c" "$TOP/aether/tests/vdptime.c" \
    "$SB/aether/aether_mark.c" "$SB/aether/aether_icons.c" "$LIBS"/saturn-vdp1/core/*.c "$LIBS/saturn-vdp1/host/saturn_vdp1_host.c" \
    "$LIBS/saturn-base/font.c" "$LIBS/saturn-base/fonts/font_builtin_8x8.c"
[ -n "${1:-}" ] || { "$OUT/test_pages"; exit; }
mkdir -p "$1"
BAD=0
"$OUT/test_pages" "$1" || BAD=1
for f in "$1"/*.ppm; do python3 -I "$HERE/ppm2png.py" "$f" "${f%.ppm}.png" && rm "$f"; done
[ "$BAD" = 0 ]
