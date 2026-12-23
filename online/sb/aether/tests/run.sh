#!/bin/sh
# Builds and runs the card's host tests: panel.c built with SB_FRONT_AETHER (its card hooks) on panel/tests' fake
# sbc. PANEL_SRC: another panel.c; VERLINE_SRC: another verline.h.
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
