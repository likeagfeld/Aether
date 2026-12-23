#!/bin/bash
# hwswitch.sh: the DreamPi side of the hardware session. It runs ON a DreamPi, as root, one login per command:
#   sudo bash hwswitch.sh look
#       reads only: the helper's unit and drop-ins, the running helper's file and md5, whether the remote pad
#       (--debug-remote) is on, idle or not, earlier test drop-ins, ours, free disk.
#   sudo bash hwswitch.sh on --helper FILE --md5 HEX --driver DIR --plan FILE [--tables DIR] [--page URL]
#       only when idle: the helper's unit starts FILE (the candidate helper) with the unit's own arguments and the
#       remote pad on, and the driver (DIR/hwdrive.py) starts as its own unit with a time limit. Last line: READY, or
#       NOT READY with everything put back.
#   sudo bash hwswitch.sh off --out DIR [--keep-kit-off] [--even-if-not-idle]
#       only when idle: the driver stops, what "on" changed is put back and nothing else, the helper's journal since
#       "on" and the driver's results are copied to DIR. Last line: DONE or NOT DONE.
#   --dry-run with on or off: the checks run, the commands are printed, nothing changes.
#
# What "on" changes, all of it written down first in one file (STATE below) that "off" reads:
#   - one drop-in of ours in the unit's drop-in folder (zz-hwtest.conf): ExecStart with the candidate helper and the
#     arguments of the unit's own file, and Environment=SBHELPER_DEBUG_REMOTE=1. The unit's file is not edited;
#   - an earlier test helper's drop-in (KITS below) is renamed NAME.hwtest-off beside itself, and renamed back by
#     "off" (not with --keep-kit-off: then the normal helper runs afterwards and the renamed file stays);
#   - a copy of the helper's state file, kept in the drop-in folder until "off" hands it out;
#   - the results folder, and a transient unit for the driver.
# Idle is read from the helper's own status file (sbhelper_status.json beside its state file: idle / in call /
# in game), the file the helper's updater goes by. A helper whose process is gone holds no call.
# Exit codes: 0 done, 1 refused or failed, 2 usage. No bash-only syntax is used, but it was only ever run under bash.
# Every path and tool below can be set from the environment; the defaults are a DreamPi with Aether's helper.
set -u
trap '' PIPE     # a lost login closes our output: a line we cannot print must not end the switch half way

R=${HWSWITCH_ROOT:-}                                    # a prefix for every path (tests)
UNIT=${HWSWITCH_UNIT:-aether-sbhelper}
UNITDIR=${HWSWITCH_UNITDIR:-$R/etc/systemd/system}
DEST=${HWSWITCH_DIR:-$R/home/pi/aether-sbhelper}        # the helper's folder: its state and status files
PROC=${HWSWITCH_PROC:-$R/proc}
KITS=${HWSWITCH_KIT_DROPINS:-zz-kit1222.conf zz-cand1.conf zz-planA.conf}   # earlier test helpers' drop-ins
DRIVER_UNIT=${HWSWITCH_DRIVER_UNIT:-aether-hwdrive}
LIMIT_S=${HWSWITCH_LIMIT_S:-16200}                      # the driver's unit ends by then (its own limit is 4 h)
WAIT_S=${HWSWITCH_WAIT:-45}                             # how long a restarted helper gets to answer
SETTLE_S=${HWSWITCH_SETTLE:-3}                          # the driver must still run this long after its start
MARKER=${HWSWITCH_MARKER:-SBHELPER_DEBUG_REMOTE}        # a helper without this line would ignore our setting
RESULTS=${HWSWITCH_RESULTS:-$DEST/hwtest-results}
LOOK_UNITS=${HWSWITCH_LOOK_UNITS:-$UNIT sbhelper dreampi $DRIVER_UNIT}
SYSTEMCTL=${HWSWITCH_SYSTEMCTL:-systemctl}
JOURNALCTL=${HWSWITCH_JOURNALCTL:-journalctl}
SYSTEMD_RUN=${HWSWITCH_SYSTEMD_RUN:-systemd-run}
RUN_OPTS=${HWSWITCH_RUN_OPTS---collect}
MD5SUM=${HWSWITCH_MD5SUM:-md5sum}
SUDO=${HWSWITCH_SUDO:-sudo}
PY=${HWSWITCH_PYTHON:-/usr/bin/python3}
ID=${HWSWITCH_ID:-id}
DF=${HWSWITCH_DF:-df}

UFILE=$UNITDIR/$UNIT.service
DROPDIR=$UFILE.d
OURS=$DROPDIR/zz-hwtest.conf
STATE=$DROPDIR/zz-hwtest.state
KEPT=$DROPDIR/zz-hwtest.helper-state.json
STATUS=$DEST/sbhelper_status.json
HSTATE=$DEST/sbhelper_state.json
SOCK=$DEST/sbhelper_ctl.sock
BASE=$DEST/sbhelper.py                                  # the normal helper (the unit's updater starts this one)
DRY=0
CHANGED=0

say() { echo "hwswitch: $*"; }
usage() { echo "usage: sudo bash hwswitch.sh look | on --helper FILE --md5 HEX --driver DIR --plan FILE" \
    "[--tables DIR] [--page URL] [--dry-run] | off --out DIR [--keep-kit-off] [--even-if-not-idle] [--dry-run]" >&2
    exit 2; }
has_cr() { ! tr -d '\r' < "$1" | cmp -s - "$1"; }     # not grep: some greps drop a CR before they look
sum() { "$MD5SUM" < "$1" 2>/dev/null | cut -d' ' -f1; }
lower() { echo "$1" | tr 'A-F' 'a-f'; }
do_() { if [ "$DRY" = 1 ]; then say "would: $*"; else "$@"; fi; }       # every command that changes something
active() { "$SYSTEMCTL" is-active --quiet "$1"; }
field() { sed -n "s/.*\"$1\": *\"\{0,1\}\([^\",}]*\).*/\1/p" "$STATUS" 2>/dev/null | head -n 1; }
unit_user() { u=$(sed -n 's/^User=//p' "$UFILE" 2>/dev/null | tail -n 1); echo "${u:-pi}"; }
base_exec() {       # the ExecStart the unit has without ours and without a test helper's: its file, then its own
    e=""            # drop-ins in name order, as systemd reads them
    for f in "$UFILE" "$DROPDIR"/*.conf; do
        [ -f "$f" ] || continue
        n=${f##*/}
        case " $KITS zz-hwtest.conf " in *" $n "*) continue ;; esac
        while IFS= read -r line || [ -n "$line" ]; do
            case "$line" in ExecStart=) e="" ;; ExecStart=*) e=${line#ExecStart=} ;; esac
        done < "$f"
    done
    echo "$e"
}
unit_args() {       # the helper's arguments in that ExecStart: after "aether_service.py run --", or after the
    if [ -n "${HWSWITCH_ARGS:-}" ]; then echo "$HWSWITCH_ARGS"; return; fi     # helper's own file; the two files
    base_exec | sed -n -e 's/^.*aether_service\.py run -- \(.*\)$/\1/p' -e 's/^.*sbhelper[^ /]*\.py \(.*\)$/\1/p' |
        head -n 1 | sed -e 's/ *--player-file  *[^ ]*//' -e 's/ *--state-file  *[^ ]*//'     # we name ourselves
}
sd_ver() { "$SYSTEMCTL" --version 2>/dev/null | sed -n '1s/^systemd \([0-9][0-9]*\).*/\1/p'; }
as_user() { "$SUDO" -u "$USER_" -- "$@"; }

running_file() {    # the helper file of the process that wrote the status file; nothing if that process is gone
    pid=$(field pid)
    [ -n "$pid" ] && [ -r "$PROC/$pid/cmdline" ] || return 0
    tr '\0' '\n' < "$PROC/$pid/cmdline" | grep 'sbhelper[^/]*\.py$' | head -n 1
}
running_md5() { f=$(running_file); [ -n "$f" ] && [ -f "$f" ] && sum "$f"; }

idle_why() {        # prints why it is idle and returns 0, or why not and returns 1
    pid=$(field pid); st=$(field state)
    if [ ! -f "$STATUS" ]; then
        if active "$UNIT"; then echo "the helper runs but has no status file ($STATUS): cannot tell"; return 1; fi
        echo "idle (no helper runs: $UNIT is not active and there is no status file)"; return 0
    fi
    if [ -z "$pid" ] || [ ! -d "$PROC/$pid" ]; then
        echo "idle (the helper that wrote the status file is gone: no call can be up)"; return 0
    fi
    if [ "$st" = idle ]; then echo "idle (status file: idle, helper pid $pid)"; return 0; fi
    echo "NOT idle (status file: ${st:-unreadable})"; return 1
}

kit_dropins() {     # the earlier test helpers' drop-ins that are present, by name
    for k in $KITS; do [ ! -e "$DROPDIR/$k" ] || printf '%s ' "$k"; done
}
foreign_exec() {    # a drop-in that sets ExecStart, is neither ours nor a known test helper's, and would be read
    for f in "$DROPDIR"/*.conf; do          # after ours (so ours would not be in force)
        [ -f "$f" ] || continue
        n=${f##*/}
        case " $KITS zz-hwtest.conf " in *" $n "*) continue ;; esac
        if grep -q '^ExecStart=' "$f" && [ "$(printf '%s\n' "$n" zz-hwtest.conf | LC_ALL=C sort | tail -n 1)" = "$n" ]
        then echo "$n"; fi
    done
}
st_get() { sed -n "s/^$1=//p" "$STATE" 2>/dev/null | head -n 1; }

wait_helper() {     # wait_helper MD5 [FILE]: the unit is active and the running helper has that md5 (and is FILE)
    n=0
    while :; do
        if active "$UNIT"; then
            f=$(running_file)
            if [ -n "$f" ] && [ "$(sum "$f")" = "$1" ] && { [ -z "${2:-}" ] || [ "$f" = "$2" ]; }; then return 0; fi
        fi
        n=$((n + 1)); [ "$n" -le "$WAIT_S" ] || return 1
        sleep 1
    done
}

look() {
    say "look (reads only)"
    for u in $LOOK_UNITS; do echo "  unit $u: $("$SYSTEMCTL" is-active "$u" 2>/dev/null || true)"; done
    echo "  ExecStart in force: $("$SYSTEMCTL" show -p ExecStart --value "$UNIT" 2>/dev/null | cut -c1-400)"
    echo "  the unit's own file: $(sed -n 's/^ExecStart=//p' "$UFILE" 2>/dev/null | cut -c1-300)"
    echo "  user: $(unit_user); systemd $(sd_ver)"
    echo "  drop-ins in $DROPDIR:"
    found=0
    for f in "$DROPDIR"/*; do
        [ -e "$f" ] || continue
        found=1; echo "    ${f##*/}"
        case "$f" in *.conf) sed 's/^/        /' "$f" | cut -c1-300 ;; esac
    done
    [ "$found" = 1 ] || echo "    (none)"
    k=$(kit_dropins)
    echo "  an earlier test helper's drop-in: ${k:-no}"
    if [ -e "$OURS" ]; then ours=yes; else ours=no; fi
    echo "  our drop-in (zz-hwtest.conf): $ours"
    if [ -f "$STATE" ]; then echo "  our record ($STATE):"; sed 's/^/        /' "$STATE"
    else echo "  our record: none (hwtest is not on)"; fi
    f=$(running_file)
    echo "  running helper: ${f:-not found (no live process behind the status file)}"
    [ -z "$f" ] || echo "  running helper md5: $(sum "$f")"
    [ ! -f "$BASE" ] || echo "  normal helper md5:  $(sum "$BASE") ($BASE)"
    dbg=no; pid=$(field pid)
    if [ -n "$pid" ] && [ -r "$PROC/$pid/cmdline" ]; then
        if tr '\0' '\n' < "$PROC/$pid/cmdline" | grep -q '^--debug-remote$'; then dbg="yes (argument)"; fi
        if [ -r "$PROC/$pid/environ" ] && tr '\0' '\n' < "$PROC/$pid/environ" | grep -q '^SBHELPER_DEBUG_REMOTE=1$'
        then dbg="yes (environment)"; fi
    fi
    if [ -e "$SOCK" ]; then sock=present; else sock=absent; fi
    echo "  remote pad (--debug-remote): $dbg; ctl socket $SOCK: $sock"
    echo "  player: $(head -n 1 "$DEST/netlink_player.txt" 2>/dev/null | tr 'a-z' 'A-Z' | tr -d '\r')"
    echo "  status file: $(cat "$STATUS" 2>/dev/null || echo missing)"
    echo "  free disk: $("$DF" -h "$DEST" 2>/dev/null | tail -n 1)"
    if why=$(idle_why); then echo "hwswitch: DreamPi now: $why"; return 0; fi
    echo "hwswitch: DreamPi now: $why"; return 1
}

restore() {         # restore KEEP: put back what the record says; returns 0 when the helper it names runs again
    keep=$1
    d_unit=$(st_get driver_unit); orig=$(st_get orig_md5); base=$(st_get base_md5)
    do_ "$SYSTEMCTL" stop "${d_unit:-$DRIVER_UNIT}" 2>/dev/null || true       # a dead driver is fine
    do_ "$SYSTEMCTL" reset-failed "${d_unit:-$DRIVER_UNIT}" 2>/dev/null || true
    do_ rm -f "$OURS" "$OURS.new"
    if [ "$keep" = 0 ]; then
        for k in $(st_get kit_moved); do
            [ ! -e "$DROPDIR/$k.hwtest-off" ] || do_ mv -f "$DROPDIR/$k.hwtest-off" "$DROPDIR/$k"
        done
        want=$orig
    else
        want=$base
        [ -z "$(st_get kit_moved)" ] || say "left off, as asked: $(st_get kit_moved) (kept as NAME.hwtest-off)"
    fi
    do_ "$SYSTEMCTL" daemon-reload
    do_ "$SYSTEMCTL" restart "$UNIT"
    [ "$DRY" = 0 ] || return 0
    if [ "$keep" = 1 ] && [ -f "$BASE" ]; then want=$(sum "$BASE"); fi
    if wait_helper "$want"; then say "helper back: $(running_file) md5 $want"; return 0; fi
    say "the helper did not come back as recorded: running $(running_file) md5 $(running_md5), wanted $want"
    return 1
}

forget() {          # after a good restore: our own files go, the record last
    made_res=$(st_get made_results); made_dir=$(st_get made_dropdir)
    rm -f "$KEPT"
    rm -f "$RESULTS/hwdrive.jsonl"
    if [ "$made_res" = 1 ] && [ -d "$RESULTS" ]; then
        rmdir "$RESULTS" 2>/dev/null || say "kept $RESULTS: it has files that are not the driver's"
    fi
    rm -f "$STATE" "$STATE.new"
    if [ "$made_dir" = 1 ]; then rmdir "$DROPDIR" 2>/dev/null || true; fi
}

fail_on() {         # NOT READY: put back, if anything was changed
    trap - HUP INT TERM
    say "$*"
    if [ "$CHANGED" = 1 ]; then
        [ ! -s "$RESULTS/hwdrive.jsonl" ] || { say "the driver's last lines:"; tail -n 5 "$RESULTS/hwdrive.jsonl"; }
        "$JOURNALCTL" -u "$UNIT" --since "$(st_get on_time)" -o short --no-pager 2>/dev/null | tail -n 8 | cut -c1-240
        if restore 0; then forget; echo "hwswitch: NOT READY: rolled back, the DreamPi is as it was before"
        else echo "hwswitch: NOT READY: ROLLBACK INCOMPLETE, the record is kept: run 'off' to try again"; fi
    else
        echo "hwswitch: NOT READY: nothing was changed"
    fi
    exit 1
}

cmd_on() {
    HELPER=""; MD5=""; DRIVER=""; PLAN=""; TABLES=""; PAGE=""
    while [ $# -gt 0 ]; do
        case "$1" in
            --helper) HELPER=${2:-}; shift ;;
            --md5) MD5=$(lower "${2:-}"); shift ;;
            --driver) DRIVER=${2:-}; shift ;;
            --plan) PLAN=${2:-}; shift ;;
            --tables) TABLES=${2:-}; shift ;;
            --page) PAGE=${2:-}; shift ;;
            --dry-run) DRY=1 ;;
            *) usage ;;
        esac
        [ $# -eq 0 ] || shift
    done
    [ -n "$HELPER" ] && [ -n "$MD5" ] && [ -n "$DRIVER" ] && [ -n "$PLAN" ] || usage
    for p in "$HELPER" "$DRIVER" "$PLAN" "$TABLES"; do
        case "$p" in *[[:space:]]*) fail_on "a path with a space in it: $p" ;; "" | /* | [A-Za-z]:/*) ;;
            *) fail_on "not a full path: $p" ;; esac
    done
    if [ -f "$STATE" ]; then
        say "already on since $(st_get on_time) (candidate md5 $(st_get new_md5)): run 'off' first"
        echo "hwswitch: NOT READY: nothing was changed by this run"; exit 1
    fi
    [ ! -e "$OURS" ] || fail_on "our drop-in is there without its record ($OURS): look at it first"
    # the files
    [ -f "$HELPER" ] && [ -s "$HELPER" ] || fail_on "$HELPER is missing or empty"
    if has_cr "$HELPER"; then fail_on "$HELPER has CR bytes (a Windows copy?)"; fi
    grep -q "$MARKER" "$HELPER" || fail_on "$HELPER has no $MARKER line: not a helper with the remote pad"
    got=$(sum "$HELPER")
    [ "$got" = "$MD5" ] || fail_on "wrong file: $HELPER has md5 $got, not $MD5"
    [ -s "${HELPER%/*}/themes/aether.json" ] || fail_on "themes/aether.json is missing beside $HELPER"
    [ -s "$DRIVER/hwdrive.py" ] || fail_on "$DRIVER/hwdrive.py is missing or empty"
    if has_cr "$DRIVER/hwdrive.py"; then fail_on "$DRIVER/hwdrive.py has CR bytes"; fi
    [ -s "$PLAN" ] || fail_on "the plan $PLAN is missing or empty"
    [ -z "$TABLES" ] || [ -d "$TABLES" ] || fail_on "the tables folder $TABLES is not there"
    # the unit
    [ -f "$UFILE" ] || fail_on "no $UFILE on this DreamPi"
    USER_=$(unit_user)
    odd=$(foreign_exec)
    [ -z "$odd" ] || fail_on "a drop-in that is read after ours sets ExecStart: $odd"
    ARGS=$(unit_args)
    [ -n "$ARGS" ] || fail_on "the unit's arguments did not read from $UFILE and its drop-ins" \
        "(set HWSWITCH_ARGS to give them)"
    active "$UNIT" || fail_on "$UNIT is not active: there is no running helper to go back to"
    ORIG_FILE=$(running_file)
    ORIG_MD5=$(running_md5) || true
    [ -n "$ORIG_FILE" ] && [ -n "$ORIG_MD5" ] || fail_on "the running helper's file did not read (status file, $PROC)"
    BASE_MD5=$(sum "$BASE")
    say "arguments: $ARGS"
    say "running now: $ORIG_FILE md5 $ORIG_MD5; normal helper md5 ${BASE_MD5:-none}; candidate md5 $MD5"
    as_user env PYTHONDONTWRITEBYTECODE=1 "$PY" "$HELPER" --help > /dev/null ||
        fail_on "the candidate does not run here ($PY $HELPER --help)"
    set -- --plan "$PLAN"
    [ -z "$TABLES" ] || set -- "$@" --tables "$TABLES"
    as_user env PYTHONDONTWRITEBYTECODE=1 "$PY" "$DRIVER/hwdrive.py" "$@" --page http://127.0.0.1:1 --sock "$SOCK" \
        --out /dev/null --check || fail_on "the driver refuses the plan or its tables"
    # idle: the last check before the first change
    why=$(idle_why) || fail_on "a call or game is on: $why"
    say "DreamPi now: $why"
    KIT=$(kit_dropins)
    if [ -d "$DROPDIR" ]; then MADE_DIR=0; else MADE_DIR=1; fi
    if [ -e "$RESULTS" ]; then MADE_RES=0; else MADE_RES=1; fi
    [ ! -s "$RESULTS/hwdrive.jsonl" ] || fail_on "$RESULTS/hwdrive.jsonl is there from an earlier run: fetch it first"
    DROPIN="[Service]
Environment=SBHELPER_DEBUG_REMOTE=1
ExecStart=
ExecStart=$PY -u $HELPER $ARGS --player-file $DEST/netlink_player.txt --state-file $HSTATE"
    if [ "$DRY" = 1 ]; then
        say "would write the record $STATE"
        [ -z "$KIT" ] || say "would rename (kept for 'off'): $KIT -> NAME.hwtest-off"
        say "would write $OURS:"; echo "$DROPIN" | sed 's/^/    /'
    fi
    # the record first, then the changes
    trap 'fail_on "interrupted"' HUP INT TERM
    ON_TIME=$(date '+%Y-%m-%d %H:%M:%S')
    if [ "$DRY" = 0 ]; then
        mkdir -p "$DROPDIR" || fail_on "cannot make $DROPDIR"
        if ! { printf '%s\n' "version=1" "on_time=$ON_TIME" "unit=$UNIT" "orig_file=$ORIG_FILE" \
            "orig_md5=$ORIG_MD5" "base_md5=$BASE_MD5" "new_file=$HELPER" "new_md5=$MD5" "made_dropdir=$MADE_DIR" \
            "kit_moved=$KIT" "made_results=$MADE_RES" "driver_unit=$DRIVER_UNIT" > "$STATE.new" &&
            mv -f "$STATE.new" "$STATE"; }; then
            rm -f "$STATE.new"; [ "$MADE_DIR" = 0 ] || rmdir "$DROPDIR" 2>/dev/null
            fail_on "cannot write the record $STATE"
        fi
        CHANGED=1
        [ ! -f "$HSTATE" ] || cp -p "$HSTATE" "$KEPT" || fail_on "cannot keep a copy of $HSTATE"
        for k in $KIT; do mv -f "$DROPDIR/$k" "$DROPDIR/$k.hwtest-off" || fail_on "cannot rename $k"; done
        printf '%s\n' "$DROPIN" > "$OURS.new" && mv -f "$OURS.new" "$OURS" || fail_on "cannot write $OURS"
        [ -d "$RESULTS" ] || as_user mkdir -p "$RESULTS" || fail_on "cannot make $RESULTS"
    fi
    do_ "$SYSTEMCTL" daemon-reload || fail_on "daemon-reload failed"
    do_ "$SYSTEMCTL" restart "$UNIT" || fail_on "the restart of $UNIT failed"
    if [ "$DRY" = 1 ]; then
        say "would wait up to $WAIT_S s for: $UNIT active, running md5 $MD5, the ctl socket's answer, the page"
    else
        wait_helper "$MD5" "$HELPER" || fail_on "the candidate did not start (running: $(running_file))"
        n=0
        until as_user "$PY" "$HELPER" ctl --sock "$SOCK" status > /dev/null 2>&1; do
            n=$((n + 1))
            [ "$n" -le "$WAIT_S" ] || fail_on "the ctl socket $SOCK does not answer: the remote pad is off"
            sleep 1
        done
        n=0
        while [ -z "$PAGE" ]; do
            PAGE=$("$JOURNALCTL" -u "$UNIT" --since "$ON_TIME" -o short --no-pager 2>/dev/null |
                sed -n 's/.*companion page on \(http:[^ ]*[0-9]\)\/.*/\1/p' | tail -n 1)
            [ -z "$PAGE" ] || break
            n=$((n + 1)); [ "$n" -le "$WAIT_S" ] || fail_on "the helper's page address did not show in its journal" \
                "(give --page http://ADDR:7926)"
            sleep 1
        done
    fi
    set -- "$PY" -u "$DRIVER/hwdrive.py" --plan "$PLAN" --page "${PAGE:-http://ADDR:7926}" --sock "$SOCK" \
        --out "$RESULTS/hwdrive.jsonl"
    [ -z "$TABLES" ] || set -- "$@" --tables "$TABLES"
    v=$(sd_ver)                 # --collect came with systemd 236; without it "off" clears a failed unit itself
    if [ -n "$v" ] && [ "$v" -lt 236 ]; then
        RUN_OPTS=$(echo " $RUN_OPTS " | sed 's/ --collect / /')
        say "systemd $v: the driver's unit starts without --collect"
    fi
    do_ "$SYSTEMCTL" stop "$DRIVER_UNIT" 2>/dev/null || true         # a left-over of the same name
    do_ "$SYSTEMCTL" reset-failed "$DRIVER_UNIT" 2>/dev/null || true
    # shellcheck disable=SC2086
    do_ "$SYSTEMD_RUN" --unit="$DRIVER_UNIT" $RUN_OPTS -p User="$USER_" -p RuntimeMaxSec="$LIMIT_S" \
        -p WorkingDirectory="$DRIVER" "$@" || fail_on "the driver's unit did not start"
    if [ "$DRY" = 1 ]; then trap - HUP INT TERM; echo "hwswitch: DRY RUN: nothing was changed"; exit 0; fi
    sleep "$SETTLE_S"
    active "$DRIVER_UNIT" || fail_on "the driver stopped within $SETTLE_S s of its start"
    active "$UNIT" && [ "$(running_md5)" = "$MD5" ] || fail_on "the candidate is no longer running"
    trap - HUP INT TERM
    say "was running: $ORIG_FILE md5 $ORIG_MD5"
    say "running now: $(running_file) md5 $(running_md5) (asked for $MD5)"
    say "driver: unit $DRIVER_UNIT, page $PAGE, results $RESULTS/hwdrive.jsonl, ends by itself after $LIMIT_S s"
    echo "hwswitch: READY"
}

cmd_off() {
    OUT=""; KEEP=0; FORCE=0
    while [ $# -gt 0 ]; do
        case "$1" in
            --out) OUT=${2:-}; [ $# -lt 2 ] || shift ;;
            --keep-kit-off) KEEP=1 ;;
            --even-if-not-idle) FORCE=1 ;;
            --dry-run) DRY=1 ;;
            *) usage ;;
        esac
        shift
    done
    [ -n "$OUT" ] || usage
    not_done() { say "$*"; echo "hwswitch: NOT DONE"; exit 1; }
    [ -f "$STATE" ] || not_done "hwtest is not on (no record $STATE): nothing to undo, nothing was changed"
    USER_=$(unit_user)
    if why=$(idle_why); then say "DreamPi now: $why"
    elif [ "$FORCE" = 1 ]; then say "DreamPi now: $why; going on because --even-if-not-idle was given"
    else not_done "a call or game is on: $why; nothing was changed"; fi
    ON_TIME=$(st_get on_time); D_UNIT=$(st_get driver_unit)
    rc=0; restore "$KEEP" || rc=1
    if [ "$DRY" = 1 ]; then
        say "would copy to $OUT: the driver's results, the journals of $UNIT and $D_UNIT since $ON_TIME, the record"
        echo "hwswitch: DRY RUN: nothing was changed"; exit 0
    fi
    mkdir -p "$OUT" || not_done "cannot make $OUT; the record is kept, run 'off' again"
    copied=1
    "$JOURNALCTL" -u "$UNIT" --since "$ON_TIME" -o short --no-pager > "$OUT/helper.journal.txt" 2>&1 || copied=0
    "$JOURNALCTL" -u "${D_UNIT:-$DRIVER_UNIT}" --since "$ON_TIME" -o short --no-pager \
        > "$OUT/driver.journal.txt" 2>&1 || true
    cp "$STATE" "$OUT/hwswitch.record.txt" || copied=0
    [ ! -f "$KEPT" ] || cp -p "$KEPT" "$OUT/sbhelper_state.before.json" || copied=0
    if [ -f "$RESULTS/hwdrive.jsonl" ]; then
        cp "$RESULTS/hwdrive.jsonl" "$OUT/hwdrive.jsonl" && cmp -s "$RESULTS/hwdrive.jsonl" "$OUT/hwdrive.jsonl" ||
            copied=0
    else
        say "the driver left no results file ($RESULTS/hwdrive.jsonl)"
    fi
    chown -R "$USER_" "$OUT" 2>/dev/null || true
    ls -l "$OUT"
    [ "$copied" = 1 ] || not_done "a copy to $OUT failed; the record and the results are kept, run 'off' again"
    [ "$rc" = 0 ] || not_done "the units are put back but the helper is not the recorded one; the record is kept"
    forget
    say "running now: $(running_file) md5 $(running_md5); recorded before 'on': $(sed -n 's/^orig_md5=//p' \
        "$OUT/hwswitch.record.txt"); normal helper: $(sum "$BASE")"
    echo "hwswitch: DONE"
}

CMD=${1:-}
[ $# -eq 0 ] || shift
case "$CMD" in look | on | off) ;; *) usage ;; esac
[ "$("$ID" -u)" = 0 ] || { say "run it with sudo; nothing was changed"; exit 1; }
case "$CMD" in
    look) [ $# -eq 0 ] || usage; rc=0; look || rc=1; exit "$rc" ;;
    on) cmd_on "$@" ;;
    off) cmd_off "$@" ;;
esac
