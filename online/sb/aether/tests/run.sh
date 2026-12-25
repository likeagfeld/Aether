#!/bin/sh
# Builds and runs the card's host tests: panel.c built with SB_FRONT_AETHER (its card hooks) on panel/tests' fake
# sbc. PANEL_SRC: another panel.c; VERLINE_SRC: another verline.h. Then, with a saturn-libs checkout (SATURN_LIBS, as build.sh),
# draw.sh, pages.sh, lists.sh, prove_pages.py and prove_lists.py, a few minutes; not for another source, which they do not take.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
TOP=$(cd "$HERE/../.." && pwd)
OUT=${OUT:-$TOP/build/host}
mkdir -p "$OUT"
cc -std=c99 -Wall -Wextra -Werror -DSB_FRONT_AETHER -I"$TOP" -I"$TOP/panel" -I"$TOP/panel/tests" -o "$OUT/test_card" \
    "$HERE/test_card.c" "$TOP/panel/tests/fake_sbc.c" "${PANEL_SRC:-$TOP/panel/panel.c}"
"$OUT/test_card"
cc -std=c99 -Wall -Wextra -Werror -I"$TOP/aether" -o "$OUT/test_cover" "$HERE/test_cover.c" "$TOP/aether/cover.c" -DCOVER_HOST
"$OUT/test_cover"
cc -std=c99 -Wall -Wextra -Werror -I"$TOP" -I"$TOP/panel" -o "$OUT/test_look" "$HERE/test_look.c"
"$OUT/test_look"
VL=$TOP
if [ -n "${VERLINE_SRC:-}" ]; then mkdir -p "$OUT/vl" && cp "$VERLINE_SRC" "$OUT/vl/verline.h" && VL=$OUT/vl; fi
cc -std=c99 -Wall -Wextra -Werror -I"$VL" -I"$TOP/aether" -o "$OUT/test_verline" "$HERE/test_verline.c" "$TOP/aether/aether_mark.c"
"$OUT/test_verline"
[ -z "${PANEL_SRC:-}${VERLINE_SRC:-}" ] || exit 0
if [ -z "${SATURN_LIBS:-}" ] && GIT=$(git -C "$TOP" rev-parse --path-format=absolute --git-common-dir 2>/dev/null); then
    for d in "$(dirname "$GIT")/../saturn-libs" "$(dirname "$GIT")/../../libs"; do
        if [ -d "$d/saturn-vdp1" ]; then SATURN_LIBS=$(cd "$d" && pwd); break; fi
    done
fi
if [ ! -d "${SATURN_LIBS:-}/saturn-vdp1" ] || [ ! -d "${SATURN_LIBS:-}/saturn-base" ]; then
    echo "SKIPPED: draw.sh, pages.sh, lists.sh, prove_pages.py and prove_lists.py, no saturn-libs checkout (set SATURN_LIBS)"
    exit 0
fi
export OUT SATURN_LIBS
sh "$HERE/draw.sh"
sh "$HERE/pages.sh"
sh "$HERE/lists.sh"
python3 -I "$HERE/prove_pages.py"
python3 -I "$HERE/prove_lists.py"
