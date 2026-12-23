#!/bin/sh
# Builds and runs test_draw.c: checks on the pixels the switchboard image's pages put on the screen. SATURN_LIBS: as build.sh.
# SB: another copy of online/sb.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
TOP=$(cd "$HERE/../.." && pwd)
SB=${SB:-$TOP}
LIBS=${SATURN_LIBS:-$(cd "$(dirname "$(git -C "$TOP" rev-parse --path-format=absolute --git-common-dir)")/../../libs" && pwd)}
OUT=${OUT:-$TOP/build/host}
mkdir -p "$OUT"
cc -std=c99 -Wall -Wextra -Werror -Wno-unused-function -Wno-unused-parameter -DSB_FRONT_AETHER \
    -I"$SB/aether" -I"$SB" -I"$SB/panel" -I"$TOP/panel/tests" -I"$LIBS/saturn-vdp1/include" -I"$LIBS/saturn-base/include" \
    -o "$OUT/test_draw" "$HERE/test_draw.c" "$SB/panel/panel.c" "$TOP/panel/tests/fake_sbc.c" \
    "$SB/aether/aether_mark.c" "$SB/aether/aether_icons.c" "$LIBS"/saturn-vdp1/core/*.c "$LIBS/saturn-vdp1/host/saturn_vdp1_host.c" \
    "$LIBS/saturn-base/font.c" "$LIBS/saturn-base/fonts/font_builtin_8x8.c"
"$OUT/test_draw"
