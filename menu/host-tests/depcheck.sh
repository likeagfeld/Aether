#!/bin/sh
# menu/host-tests/depcheck.sh -- a test binary must go stale when any file it is built from changes
# (an EXTRA_ source, a fake, or a header outside menu/src), so `make run` never runs an old binary.
# Run inside omsat-build from the repo root: sh menu/host-tests/depcheck.sh
set -e
cd "$(dirname "$0")"
GEN=../../build/host-tests
fails=0
check() { # check <test> <file the test is built from>
	make -s "$GEN/$1" >/dev/null
	old=$(stat -c %Y "$2")
	touch -d "@$(( $(stat -c %Y "$GEN/$1") + 60 ))" "$2" # newer than the binary, whatever the clocks
	if make -q "$GEN/$1"; then echo "STALE: $GEN/$1 not rebuilt after $2 changed"; fails=$((fails + 1)); fi
	touch -d "@$old" "$2"
}
check test_igr ../launcher/igrstub.c
check test_igr ../launcher/igr.h
check test_card fake_satiator.c
check test_card ../app/card.c
check test_card ../app/card.h
check test_card ../lib/satiator/satiator.h
check test_popup stub/sgl.h
check test_relaunch ../launcher/relaunch.c
check test_lgread ../launcher/lgread.c
check test_pgsrun_abs test_pgsrun.c
[ "$fails" -eq 0 ] && echo "depcheck: every binary rebuilds on its sources" || { echo "depcheck: $fails stale"; exit 1; }
