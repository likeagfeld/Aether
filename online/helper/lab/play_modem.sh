#!/bin/sh
# The answering modem's setting for normal play (as root), on the lab's wrapper unit (dreampi_lab.sh):
#   sh play_modem.sh SETTING [max_seconds] | off | status | calls         (SETTING: see SETTINGS below)
# A setting is live from the next call for max_seconds (7200), then DreamPi's own service comes back by itself (a call
# up is let finish). off brings it back now. While the wrapper runs, a new setting is only a new control file; starting
# or stopping the wrapper restarts DreamPi and is refused with a call up unless SB_PLAY_FORCE=1. Interrupted, a start
# has either changed nothing or the setting goes live as asked (status says which). Switches are in the journal.
set -eu
LAB="$(cd "$(dirname "$0")" && pwd)"
HERE="$(cd "$LAB/.." && pwd)"
DIR="${SB_LAB_DIR:-/run/sb-lab}"
USER_="${SB_LAB_USER:-pi}"
PY="${SB_PLAY_PYTHON:-/usr/bin/python3}"
UNIT=sb-lab-dreampi.service
SETTINGS="default|ec_off|comp_off|ec_comp_off|v32b|report|v34|v34_ecoff|v34_only"

say() { echo "play_modem: $*"; logger -t sb-play-modem -- "$*" || true; }
fail() { echo "play_modem: $*" >&2; exit 1; }
lab() { sh "$LAB/dreampi_lab.sh" "$@"; }
modem() { "$PY" "$HERE/play_modem.py" "$@"; }
call_up() {                             # only the check's 3 is "no call"; one that failed counts as a call
    [ "${SB_PLAY_FORCE:-0}" != 1 ] || return 1
    rc=0; lab busy || rc=$?
    case $rc in 0) ;; 3) return 1 ;; *) echo "cannot tell: the check failed, exit $rc" ;; esac
}
wrapper_runs() { systemctl is-active --quiet $UNIT; }

[ "${1:-}" != calls ] || { modem calls "$DIR/out.jsonl"; exit; }        # reading needs no root
[ "$(id -u)" = 0 ] || fail "run as root (sudo)"
case "${1:-}" in
status)
    state=down
    if wrapper_runs; then state=up; fi
    SB_LAB_UID="$(id -u "$USER_")" modem show "$DIR/ctl.json" $state
    lab status ;;
off)
    back=""
    if wrapper_runs; then
        if why=$(call_up); then
            fail "a call is up ($why): nothing was changed. Hang up first or SB_PLAY_FORCE=1, then:  sudo sh $0 off"
        fi
        back=1
    fi
    since="$(date +%s)"
    lab stop || fail "off did not finish (what to type is above)"
    say "modem setting off (DreamPi alone)"
    [ -z "$back" ] || modem listening dreampi "$since" || say "WARNING: dreampi not listening yet"
    systemctl is-active --quiet dreampi.service || lab stop ;;
""|-*)
    echo "usage: $0 $SETTINGS [max_seconds] | off | status | calls" >&2; exit 2 ;;
*)
    set_="$1" max="${2:-7200}"
    modem check "$set_" "$max"
    if wrapper_runs; then
        left=$(lab limit "$max")
        modem write "$set_" "$DIR/ctl.json" "$left"
        wrapper_runs || { rm -f "$DIR/ctl.json"; fail "the wrapper has just ended; no setting is live"; }
        say "modem setting $set_ for $left s (from the next call; the wrapper was running)"
        exit 0
    fi
    if why=$(call_up); then fail "a call is up ($why); hang up first or SB_PLAY_FORCE=1"; fi
    # held by whatever this starts, even if this is killed: once `off` has the lock, no start of ours is still to come
    exec 9> "$DIR.lock"
    flock -n 9 || fail "another start or stop is under way; nothing was changed"
    mkdir -p "$DIR"
    next="$DIR/ctl.$$.json"
    modem write "$set_" "$next" "$max"
    since="$(date +%s)"
    SB_LAB_LOCKED=1 SB_LAB_NEXT="$next" sh "$LAB/dreampi_lab.sh" start "$max" || { rm -f "$next"; exit 1; }
    exec 9>&-
    if ! modem listening sb-lab-dreampi "$since"; then
        echo "play_modem: the wrapper did not come up; its last lines:" >&2
        journalctl -u sb-lab-dreampi --since "@$since" -n 20 -o cat --no-pager >&2 || true
        lab stop && echo "play_modem: no setting is live; DreamPi's own service runs" >&2
        exit 1
    fi
    say "modem setting $set_ (wrapper started for $max s, listening)" ;;
esac
