#!/bin/sh
# Builds and runs test_lists.c for the two lists (SB_TWO_LISTS), and compares each page's picture and what screen_off() leaves
# a game with the one list's. ONE_LIST=1 runs the test on the one list instead, which must fail. SATURN_LIBS: as build.sh. SB: another
# copy of online/sb (prove_lists.py's mutants).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
TOP=$(cd "$HERE/../.." && pwd)
SB=${SB:-$TOP}
LIBS=${SATURN_LIBS:-$(cd "$(dirname "$(git -C "$TOP" rev-parse --path-format=absolute --git-common-dir)")/../../libs" && pwd)}
OUT=${OUT:-$TOP/build/host}
mkdir -p "$OUT"
build()
{   # the sanitizer only marks every store: vdptime.c has the hooks, so its runtime is not linked
    N=$1; shift
    F="-std=c99 -O1 -Wall -Wextra -Werror -Wno-unused-function -Wno-unused-parameter -DSB_FRONT_AETHER -DSB_P2LINK $* -I$SB -I$SB/panel
       -I$SB/panel/tests -I$SB/aether -I$LIBS/saturn-vdp1/include -I$LIBS/saturn-base/include"
    cc $F -fsanitize=thread -c -o "$OUT/$N.o" "$SB/aether/tests/test_lists.c"
    cc $F -fsanitize=thread -c -o "$OUT/$N-hw.o" "$LIBS/saturn-vdp1/core/saturn_vdp1_hw.c"
    cc $F -o "$OUT/$N" "$OUT/$N.o" "$OUT/$N-hw.o" "$SB/aether/tests/vdptime.c" "$SB/panel/panel.c" "$SB/panel/tests/fake_sbc.c" \
        "$SB/aether/aether_mark.c" "$SB/aether/aether_icons.c" "$LIBS/saturn-vdp1/core/saturn_vdp1_core.c" \
        "$LIBS/saturn-vdp1/core/saturn_vdp1_text.c" "$LIBS/saturn-vdp1/host/saturn_vdp1_host.c" "$LIBS/saturn-base/font.c" \
        "$LIBS/saturn-base/fonts/font_builtin_8x8.c"
}
[ -f "$OUT/one_list.off" ] && [ -n "${KEEP:-}" ] || {      # KEEP=1: the one list's answers from the run before
    build one_list
    if [ -n "${ONE_LIST:-}" ]; then "$OUT/one_list" "$OUT/one_list.off"; exit; fi
    "$OUT/one_list" "$OUT/one_list.off" off >/dev/null
}
build two_lists -DSB_TWO_LISTS
"$OUT/two_lists" "$OUT/two_lists.off"
cmp "$OUT/one_list.off" "$OUT/two_lists.off" || { echo "not as the one list: a page, or what screen_off leaves"; exit 1; }
echo "every page, and what screen_off leaves: as the one list"
