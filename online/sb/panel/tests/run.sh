#!/bin/sh
# Builds and runs the panel's host tests. PANEL_SRC, SBC_SRC: the panel.c and sbc.c to test (prove_fail.py passes
# mutants).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
TOP=$(cd "$HERE/../.." && pwd)
OUT=${OUT:-$TOP/build/host}
mkdir -p "$OUT"
cc -std=c99 -Wall -Wextra -Werror -I"$TOP" -I"$TOP/panel" -I"$HERE" -o "$OUT/test_panel" \
    "$HERE/test_panel.c" "$HERE/fake_sbc.c" "${PANEL_SRC:-$TOP/panel/panel.c}"
"$OUT/test_panel"
cc -std=c99 -Wall -Wextra -Werror -I"$TOP" -I"$TOP/../helper/tests/stub" -o "$OUT/test_sbc_room" \
    "$HERE/test_sbc_room.c" "${SBC_SRC:-$TOP/sbc.c}" "$TOP/sbframe.c"
"$OUT/test_sbc_room"
