#!/bin/sh
# The #20 lab run on a DreamPi: one transient unit, sb-lab-dreampi, owns the whole change. It stops dreampi.service
# (ExecStartPre), runs dreampi_lab.py (DreamPi unchanged, the lab wraps in memory), and however it ends, systemd starts
# dreampi.service again (ExecStopPost). No script stops dreampi.service itself, so killing one leaves nothing undone.
#   sh dreampi_lab.sh start [max_seconds] | stop | status | busy      (as root; dreampi_lab.py sits in the folder above)
# stop ends with dreampi.service running, or exits nonzero and says what to type. busy: exit 0 (and why) if a call is
# up or it cannot tell, 3 if idle; any other exit is no answer. At max_seconds the wrapper leaves
# once no call is up; GRACE_S later systemd ends it.
# The control and results files live in SB_LAB_DIR (default /run/sb-lab), mode 0700, owned by SB_LAB_USER (default
# pi, the lab helper's user). The wrapper trusts a control file only from root or that user, never group or world
# writable. dreampi.service's own SB_DREAMPI and SB_ANSWER_* are passed through to the lab unit.
set -eu
HERE="$(cd "$(dirname "$0")/.." && pwd)"
DIR="${SB_LAB_DIR:-/run/sb-lab}"
USER_="${SB_LAB_USER:-pi}"
STOP_S="${SB_LAB_STOP_S:-30}"
GRACE_S="${SB_LAB_GRACE_S:-1800}"
PORT="${SB_PLAY_PORT:-20011}"
R="${SB_LAB_ROOT:-}"
W=sb-lab-dreampi.service
D=dreampi.service

state_of() { timeout 20 systemctl show -p ActiveState --value "$1" 2>/dev/null || echo unknown; }
main_of() { timeout 20 systemctl show -p MainPID --value "$1" 2>/dev/null || echo 0; }
live() { case "$(state_of "$1")" in inactive|failed) return 1 ;; esac; }
up() { read -r u _ < "$R/proc/uptime"; echo "${u%%.*}"; }          # a Pi's clock may still jump to NTP's
clock() { at=$(($(date +%s) + $1 - $(up))); date -d "@$at" +%H:%M:%S 2>/dev/null || date -r "$at" +%H:%M:%S; }
kit_on() { [ -f "$R/run/sbtest/state.env" ] || live sbtest-dreampi.service; }
session() { set -- ${1##*) }; echo "${4:-}"; }                      # of a /proc/PID/stat line
no() { echo "lab: $*; nothing was changed" >&2; exit 1; }
loud() {
    echo "lab: !!! DREAMPI IS NOT RUNNING: $1" >&2
    echo "lab: !!! type:  $2" >&2
    exit 1
}

# A stop that hangs (dreampi with a call up held one for 72 min) is killed and stopped again; nothing waits unbounded.
stop_unit() {
    timeout "$STOP_S" systemctl stop "$1" && return 0
    echo "lab: $1 did not stop in $STOP_S s; killing it" >&2
    systemctl kill -s KILL "$1" || true
    timeout "$STOP_S" systemctl stop "$1"
}

# Starts dreampi.service until it is active and still the same process 3 looks later; 1 if not within $1 s.
bring_back() {
    until=$(($(up) + $1)) same=0 pid=""
    while [ "$(up)" -lt $until ]; do
        if [ "$(state_of "$D")" = active ]; then
            m=$(main_of "$D")
            if [ "$m" = "$pid" ]; then same=$((same + 1)); else pid="$m" same=0; fi
            [ $same -lt 3 ] || return 0
        else
            same=0
            systemctl reset-failed "$D" >/dev/null 2>&1 || true
            systemctl --no-block start "$D" || true
        fi
        sleep 1
    done
    return 1
}

procs_of() {
    cg=$(systemctl show -p ControlGroup --value "$1") && [ -n "$cg" ] || return 1
    for b in /systemd /unified ""; do               # cgroup v1, hybrid, v2
        [ -r "$R/sys/fs/cgroup$b$cg/cgroup.procs" ] || continue
        cat "$R/sys/fs/cgroup$b$cg/cgroup.procs" && return 0
    done
    return 1
}

unsure() { echo "cannot tell: $*"; }
picked() { grep -E "$1" || [ $? = 1 ]; }        # nothing found is an answer, a grep that failed is not

# A call on the DreamPi that runs as unit $1: 0 and why, or 3 when every look answered and says idle. Beside the
# modem's own marks in its log: any program it started (pppd and pon for a Dreamcast, dcnet.rpi for DCNet, tail while
# pppd runs), any TCP connection, any UDP socket. set -e is off in here, so every look checks its own failure.
unit_call() {
    [ "$(id -u)" = 0 ] || { unsure "only root sees whose sockets they are"; return 0; }
    main=$(main_of "$1")
    [ "${main:-0}" != 0 ] || { unsure "$1 has no main process"; return 0; }
    pids=$(procs_of "$1") || { unsure "no process list for $1"; return 0; }
    # shellcheck disable=SC2086
    case " $(echo $pids) " in
        *" $main "*) ;;
        *) unsure "the process list of $1 lacks its main process"; return 0 ;;
    esac
    read -r me 2>/dev/null < "$R/proc/$$/stat" || me=""
    for p in $pids; do
        [ "$p" = "$main" ] && continue
        { read -r st < "$R/proc/$p/stat" && cmd=$(tr '\0' ' ' < "$R/proc/$p/cmdline"); } 2>/dev/null || {
            [ -e "$R/proc/$p" ] || continue             # it has just ended
            unsure "process $p of DreamPi cannot be read"; return 0; }
        # the wrapper asks this itself at its limit (dreampi_lab.py), in a session of its own: not a call
        [ "$(session "$me")" != $$ ] || [ "$(session "$st")" != $$ ] || continue
        case "${st##*) }" in Z*|X*) continue ;; esac    # its update fetch ends as a zombie
        # its own forks, and what it runs while starting up
        case "$cmd" in *--no-daemon*|*fetch_updates.py*) continue ;; esac
        exe=${cmd%% *}
        case "${exe##*/}" in sudo|systemctl|service|iptables|ip|arp|ifconfig|wvdialconf|killall) continue ;; esac
        echo "DreamPi runs ${exe##*/}"; return 0
    done
    # its web page (config_server.py, port 1998) is no call
    tcp=$(ss -Htnp state established '( sport != :1998 )') || { unsure "ss failed"; return 0; }
    case "$tcp" in *"pid=$main,"*) echo "DreamPi has a TCP connection"; return 0 ;; esac
    udp=$(ss -Hunap) || { unsure "ss failed"; return 0; }
    udp=$(printf '%s\n' "$udp" | picked "pid=$main,") || { unsure "grep failed"; return 0; }
    case "$udp" in *ESTAB*) echo "DreamPi has a UDP connection"; return 0 ;; esac
    marks=$(journalctl "_SYSTEMD_UNIT=$1" "_PID=$main" -b -q -o cat --no-pager) && [ -n "$marks" ] ||
        { unsure "DreamPi's journal cannot be read"; return 0; }
    marks=$(printf '%s\n' "$marks" | picked '<LISTENING>|Heard: |Dial prefix: ') || { unsure "grep failed"; return 0; }
    case "${marks##*
}" in
        *"Heard: "*) echo "DreamPi answered a call and has not listened again since"; return 0 ;;
        *"<LISTENING>"*) return 3 ;;                            # a failed match leaves netlink.py's UDP socket open
    esac
    [ -z "$udp" ] || { echo "DreamPi has a UDP socket open"; return 0; }
    return 3
}

# Why the line is taken (0), or nothing (3): on whichever DreamPi runs, and on the helper's own port.
line_taken() {
    got=0; pgrep -x pppd >/dev/null 2>&1 || got=$?
    [ $got = 0 ] && { echo "pppd runs"; return 0; }
    [ $got = 1 ] || { unsure "pgrep failed"; return 0; }
    conns=$(ss -Htn state established "( sport = :$PORT )") || { unsure "ss failed"; return 0; }
    [ -z "$conns" ] || { echo "a console is on the helper (port $PORT)"; return 0; }
    for unit in "$W" "$D"; do
        s=$(state_of "$unit")
        case "$s" in
            inactive|failed) ;;
            active|activating|deactivating|reloading) got=0; unit_call "$unit" || got=$?; [ $got = 3 ] || return $got ;;
            *) unsure "$unit is '$s'"; return 0 ;;
        esac
    done
    return 3
}

case "${1:-}" in
start)                                  # SB_LAB_NEXT: a control file to put in place with the wrapper (play_modem.sh)
    max="${2:-7200}"
    case "$max" in ''|0*|*[!0-9]*|???????*) no "the time limit must be seconds, not '$max'" ;; esac
    v=$(systemctl --version | awk 'NR == 1 { print $2 }')
    # below 236 a failed ExecStartPre skips ExecStopPost (DreamPi 2.1 has 241)
    [ "${v:-0}" -ge 236 ] 2>/dev/null || no "systemd $v is too old (236 or newer is needed)"
    [ "${SB_LAB_LOCKED:-}" = 1 ] || exec 9> "$DIR.lock"             # or play_modem.sh's, inherited
    flock -n 9 || no "another start or stop is under way"
    live "$W" && no "sb-lab-dreampi is already running; not starting a second DreamPi on the modem"
    kit_on && no "the test kit (sbtest.sh) runs DreamPi; stop it first"
    [ "$(systemctl show -p LoadState --value "$D")" = loaded ] || no "there is no dreampi.service here to put back"
    uid="$(id -u "$USER_")"
    mkdir -p "$DIR"
    chmod 0700 "$DIR"
    chown "$USER_" "$DIR"
    cp "$0" "$DIR.sh.new" && mv "$DIR.sh.new" "$DIR.sh"             # the unit's own copy: the checkout may change
    passed=""
    for kv in $(systemctl show -p Environment --value "$D"); do
        case "$kv" in SB_DREAMPI=*|SB_ANSWER_CODES=*|SB_ANSWER_MS=*|SB_ANSWER_S=*) passed="$passed --setenv=$kv" ;; esac
    done
    # dreampi.service has no ordering against this unit, so starting or stopping it from inside cannot deadlock. The
    # first ExecStopPost needs none of our files; the second tries again until it holds.
    # shellcheck disable=SC2086
    systemd-run --unit=sb-lab-dreampi --collect -p "ExecStartPre=/bin/sh $DIR.sh pre $max" \
        -p "TimeoutStartSec=$((STOP_S * 2 + 30))" -p "RuntimeMaxSec=$((max + GRACE_S))" -p TimeoutStopSec=40 \
        -p "ExecStopPost=-/bin/systemctl --no-block start dreampi.service" -p "ExecStopPost=/bin/sh $DIR.sh post" \
        --setenv="SB_LAB_DIR=$DIR" --setenv="SB_LAB_STOP_S=$STOP_S" --setenv="SB_LAB_GRACE_S=$GRACE_S" \
        --setenv="SB_PLAY_PORT=$PORT" --setenv="SB_LAB_NEXT=${SB_LAB_NEXT:-}" --setenv="SB_LAB_SH=$DIR.sh" \
        --setenv="SB_LAB_CTL=$DIR/ctl.json" --setenv="SB_LAB_OUT=$DIR/out.jsonl" --setenv="SB_LAB_UID=$uid" $passed \
        /usr/bin/env python "$HERE/dreampi_lab.py" --no-daemon ;;
pre)                                    # the unit's ExecStartPre
    now=$(up)
    echo "$((now + $2)) $((now + $2 + GRACE_S))" > "$DIR/end"
    rm -f "$DIR/ctl.json"
    [ -z "${SB_LAB_NEXT:-}" ] || mv "$SB_LAB_NEXT" "$DIR/ctl.json"
    stop_unit "$D" ;;
post)                                   # the unit's ExecStopPost, well within its TimeoutStopSec
    rm -f "$DIR/ctl.json" "$DIR/end"
    printf '{"ev": "end", "t": %s, "why": "%s"}\n' "$(date +%s)" "${SERVICE_RESULT:-unknown}" >> "$DIR/out.jsonl"
    bring_back 25 ;;
stop)
    exec 9> "$DIR.lock"
    flock -w 60 9 || no "another start or stop is still under way; type again:  sudo sh $0 stop"
    kit_on && loud "the test kit (sbtest.sh) has the modem" "sudo sh sbtest.sh stop"
    timeout 150 systemctl stop "$W" || true             # with its ExecStopPost; never killed from here, that is too
    live "$W" && loud "the wrapper does not stop" "sudo reboot"
    rm -f "$DIR/ctl.json"
    bring_back 45 || loud "dreampi.service is $(state_of "$D") (journalctl -u dreampi says why)" \
        "sudo systemctl start dreampi.service   or  sudo reboot" ;;
limit)                                  # the time from now, never past the unit's own end; prints the seconds given
    read -r end hard < "$DIR/end"
    now=$(up) end=$((now + $2))
    if [ $end -gt "$hard" ]; then
        end=$hard
        echo "lab: $2 s is past the wrapper's own end: capped to $((hard - now)) s, until $(clock "$hard")" >&2
    fi
    [ "$end" -gt "$now" ] || { echo "lab: the wrapper is at its own end" >&2; exit 1; }
    echo "$end $hard" > "$DIR/end.new" && mv "$DIR/end.new" "$DIR/end"
    echo $((end - now)) ;;
busy)   rc=0; line_taken || rc=$?; exit $rc ;;
status)
    w=$(state_of "$W") d=$(state_of "$D")
    if [ "$w" = active ] && read -r end hard < "$DIR/end"; then
        echo "wrapper: running until $(clock "$end"); a call up then may finish, until $(clock "$hard") at the latest"
    else echo "wrapper: $w"; fi
    echo "dreampi.service: $d"
    rc=0; call=$(line_taken) || rc=$?
    case $rc in 0) echo "call: $call" ;; 3) echo "call: none" ;; *) echo "call: cannot tell (exit $rc)" ;; esac
    if [ "$w" = active ] || [ "$d" = active ]; then exit 0; fi
    if kit_on; then echo "the test kit (sbtest.sh) runs DreamPi"; exit 0; fi
    loud "neither dreampi.service nor the wrapper runs" "sudo systemctl start dreampi.service" ;;
*)      echo "usage: $0 start [max_seconds] | stop | status | busy" >&2; exit 2 ;;
esac
