#!/bin/bash
# online/dreampi/install.sh -- Aether Online on a DreamPi. Run it from the folder it came in:
#   sudo bash install.sh            install or update (safe to run again)
#   sudo bash install.sh --dry-run  show what it finds and would do, change nothing
# One helper per household answers dial code 7926 (Rudger's switchboard number) on 127.0.0.1:20011, lobby room -1.
# It only ADDS what is missing; DreamPi's own files and services are never edited:
#   - a 7926 route that is not ours (Rudger's switchboard installer writes one) or his sbhelper.service: that helper
#     is reused, and ours is not run beside it (an old aether-sbhelper.service of ours is removed);
#   - otherwise ~/aether-sbhelper/ and the service aether-sbhelper (our helper; aether_service.py updates it from the
#     channel's branch of Aether every 15 minutes, never in a call or a game; see ../service/README.md);
#   - our [server:7926] block in netlink_config.ini, and our old [server:199469] block (Aether's number before,
#     for discs made then) repointed to the same helper. Other sections are left as they are; a dated backup is
#     kept before each change;
#   - aether-routes.service + aether-routes.path (root): put our blocks back at boot (before DreamPi) and whenever
#     the file changes, since netlink.py rebuilds it from upstream's copy when upstream's version is newer;
#   - aether-routes.timer (root): the same check every 15 minutes (aether-routes-check.service), which also restarts
#     DreamPi when it put a route back and no call is up. Each check writes /var/lib/aether-online/routes_status.json
#     (the last check, the last time a route was put back), which the Card Manager's Aether Online setup shows.
#     These root jobs run /usr/local/lib/aether-online/aether_service.py, root's own copy: nothing in
#     ~/aether-sbhelper/ (the helper's folder, which the helper can write) is run or written by root.
# Our helper also serves the companion page (room seats, live swaps) on http://<this Pi>:7926/, on its home-network
# address only. DreamPi is restarted only when its routes changed and no call is up. uninstall.sh undoes all of it.
set -euo pipefail

DRY=0
[ "${1:-}" = "--dry-run" ] && DRY=1
[ "$DRY" = 1 ] || [ "$(id -u)" = 0 ] || { echo "run it with sudo: sudo bash $0" >&2; exit 1; }

HERE=$(cd "$(dirname "$0")" && pwd)
U=${AETHER_USER:-${SUDO_USER:-pi}}
[ "$U" = root ] && U=pi
HOME_U=${AETHER_HOME:-$(getent passwd "$U" | cut -d: -f6)}
DREAMPI=${AETHER_DREAMPI:-$HOME_U/dreampi}
DEST=$HOME_U/aether-sbhelper
ROOTLIB=${AETHER_ROOTLIB:-/usr/local/lib/aether-online}     # root-owned: the one copy the root jobs run
ROOTSTATE=${AETHER_ROOTSTATE:-/var/lib/aether-online}       # root-owned: where they write (aether_service.py reads it)
UNITDIR=${AETHER_UNITDIR:-/etc/systemd/system}
UNIT=$UNITDIR/aether-sbhelper.service
RUNIT=$UNITDIR/aether-routes.service
PUNIT=$UNITDIR/aether-routes.path
CUNIT=$UNITDIR/aether-routes-check.service
TUNIT=$UNITDIR/aether-routes.timer
PY=${AETHER_PYTHON:-/usr/bin/python3}
CONFIG=${AETHER_CONFIG:-}
if [ -z "$CONFIG" ]; then
    CONFIG="$DREAMPI/netlink_config.ini"
    [ -f /boot/netlink_config.ini ] && CONFIG=/boot/netlink_config.ini   # netlink.py prefers /boot's copy
fi

say() { echo "aether-install: $*"; }
do_() { if [ "$DRY" = 1 ]; then say "would: $*"; else "$@"; fi; }
# $DEST is the helper's to write: root never writes there itself, so a link planted in it cannot aim a root write
as_user() { if command -v runuser >/dev/null 2>&1; then runuser -u "$U" -- "$@"; else sudo -u "$U" -- "$@"; fi; }
put() {    # put SRC DST: root reads SRC, $U writes DST
    if [ "$DRY" = 1 ]; then say "would: install -m 0644 $1 $2"; return; fi
    as_user sh -c 'umask 022 && cat > "$1.new" && mv -f "$1.new" "$1"' _ "$2" < "$1"
}

# Rudger's sandbox for the helper (a drop-in): nothing outside $DEST is writable, no privilege can be gained. Kept only
# when the running helper shows NoNewPrivs 1; otherwise it is removed and the helper restarted without it.
SANDBOX=${UNIT:-}.d/hardening.conf
SANDBOX_TEXT="[Service]
NoNewPrivileges=yes
ProtectSystem=strict
ReadWritePaths=$DEST
PrivateTmp=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
LockPersonality=yes
"
sandbox_write() {
    if [ "$DRY" = 1 ]; then say "would write $SANDBOX (the helper writes only in $DEST)"; return; fi
    mkdir -p "$UNIT.d"
    printf '%s' "$SANDBOX_TEXT" > "$SANDBOX"
}
sandbox_check() {      # after the helper's restart
    [ "$DRY" = 1 ] && return
    local pid i
    for i in 1 2 3 4 5 6 7 8 9 10; do
        pid=$(systemctl show -p MainPID --value aether-sbhelper.service 2>/dev/null || true)
        if [ -n "$pid" ] && [ "$pid" != 0 ] && systemctl is-active --quiet aether-sbhelper.service &&
           grep -Eq '^NoNewPrivs:[[:space:]]+1$' "${AETHER_PROC:-/proc}/$pid/status" 2>/dev/null; then
            say "helper sandboxed (NoNewPrivs 1; writes only in $DEST)"
            return
        fi
        sleep 1
    done
    rm -f "$SANDBOX"
    rmdir "$UNIT.d" 2>/dev/null || true
    systemctl daemon-reload
    systemctl restart aether-sbhelper.service
    say "helper sandbox rolled back: it did not run under it (NoNewPrivs not 1); the helper runs without it"
}
sandbox_remove() {
    if [ -f "$SANDBOX" ]; then do_ rm -f "$SANDBOX"; [ "$DRY" = 1 ] || rmdir "$UNIT.d" 2>/dev/null || true; fi
}

# beside install.sh, or where they are in the repo
SB=$HERE/sbhelper.py;        [ -f "$SB" ] || SB=$HERE/../helper/sbhelper.py   # the switchboard helper
THEME=$HERE/aether_theme.json; [ -f "$THEME" ] || THEME=$(dirname "$SB")/themes/aether.json  # its companion page's Aether look
SVC=$HERE/aether_service.py; [ -f "$SVC" ] || SVC=$HERE/../service/aether_service.py
[ -f "$SB" ] || { echo "sbhelper.py is missing next to install.sh" >&2; exit 1; }
[ -f "$SVC" ] || { echo "aether_service.py is missing next to install.sh" >&2; exit 1; }
[ -f "$DREAMPI/netlink.py" ] || { echo "no $DREAMPI/netlink.py: this does not look like a DreamPi with NetLink" >&2; exit 1; }
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 5))' || { echo "needs $PY 3.5 or newer" >&2; exit 1; }

# 0. what is there: the routes (read only), and a switchboard helper of Rudger's
rc=0
PLAN=$("$PY" "$SVC" ensure-routes "$CONFIG" --dry-run) || rc=$?
echo "$PLAN" | sed 's/^/aether-install: routes: /'
if [ "$rc" = 3 ]; then
    echo "[server:7926] in $CONFIG goes to another host: not changing it, nothing installed" >&2
    exit 1
fi
[ "$rc" = 0 ] || { echo "could not read $CONFIG" >&2; exit 1; }
HELPER=$(echo "$PLAN" | sed -n 's/^helper=//p')
PORT=$(echo "$PLAN" | sed -n 's/^port=//p')
OLD=$(echo "$PLAN" | sed -n 's/^old=//p')
OLDFLAG=""; [ "$OLD" = yes ] && OLDFLAG=" --old"
SHARED=0
[ "$HELPER" = shared ] && SHARED=1
[ -f "$UNITDIR/sbhelper.service" ] && SHARED=1 && say "found Rudger's switchboard helper ($UNITDIR/sbhelper.service)"
if [ "$SHARED" = 1 ]; then say "the household's helper on 7926 is already there: it is reused (ours is not run)"
else say "our helper answers 7926 on 127.0.0.1:$PORT, lobby room -1"; fi

# 1. our files: root's copy of aether_service.py keeps the routes; the helper's folder holds the user's copy (the
#    helper's runner, the Card Manager's status) and sbhelper.py, only when ours runs
do_ mkdir -p "$ROOTLIB" "$ROOTSTATE"
do_ install -m 0644 "$SVC" "$ROOTLIB/aether_service.py"
if [ "$DRY" = 0 ]; then
    chown -R root:root "$ROOTLIB" "$ROOTSTATE"
    chmod 0755 "$ROOTLIB" "$ROOTSTATE"
    [ ! -e "$DEST" ] || chown -hR "$U:$U" "$DEST"
    as_user mkdir -p "$DEST"
    as_user rm -f "$DEST/routes_status.json"     # an earlier install's: root's is in $ROOTSTATE now
else
    say "would: mkdir -p $DEST"
fi
put "$SVC" "$DEST/aether_service.py"
[ "$SHARED" = 1 ] || put "$SB" "$DEST/sbhelper.py"
if [ "$SHARED" != 1 ] && [ -f "$THEME" ]; then
    if [ "$DRY" = 1 ]; then say "would: mkdir -p $DEST/themes"; else as_user mkdir -p "$DEST/themes"; fi
    put "$THEME" "$DEST/themes/aether.json"
fi

# 2. our helper's service, or none beside the shared one
if [ "$SHARED" = 1 ]; then
    say "companion page: the shared helper's own (ours is not run)"
    if [ -f "$UNIT" ]; then
        do_ systemctl disable --now aether-sbhelper.service
        do_ rm -f "$UNIT"
        say "our earlier aether-sbhelper.service is removed: one helper per household"
    fi
    sandbox_remove
else
    UNIT_TEXT="[Unit]
Description=Aether Online helper (dial code 7926)
After=network-online.target
Wants=network-online.target

[Service]
User=$U
WorkingDirectory=$DEST
ExecStart=$PY -u $DEST/aether_service.py run -- --host 127.0.0.1 --port $PORT --udp-port $PORT --room -1 --web-port 7926 --web-host auto --keep-line 60
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
"
    # the companion page (the host's seats, live swaps, requests): sbhelper serves it only on a home-network address
    LAN=$("$PY" -c 'import sys; sys.path.insert(0, sys.argv[1]); import sbhelper; print(sbhelper.lan_address() or "")'         "$(dirname "$SB")" 2>/dev/null || true)
    if [ -n "$LAN" ]; then say "companion page: http://$LAN:7926/ (home network only; never a public address)"
    else say "companion page: off until this Pi has a home-network address (port 7926; never a public address)"; fi
    if [ "$DRY" = 1 ]; then say "would write $UNIT (--port $PORT --udp-port $PORT --room -1 --web-port 7926 --web-host auto)"
    else printf '%s' "$UNIT_TEXT" > "$UNIT"; fi
    sandbox_write
fi

# 3. the routes guard: our blocks back at boot (before DreamPi reads the file) and after any rewrite of it
RUNIT_TEXT="[Unit]
Description=Aether Online dial-code routes in $CONFIG
Before=dreampi.service
After=local-fs.target

[Service]
Type=oneshot
TimeoutStartSec=30
ExecStart=$PY $ROOTLIB/aether_service.py ensure-routes $CONFIG --backup$OLDFLAG --status $ROOTSTATE/routes_status.json

[Install]
WantedBy=multi-user.target
"
PUNIT_TEXT="[Unit]
Description=Aether Online: watch $CONFIG for our routes

[Path]
PathChanged=$CONFIG
Unit=aether-routes.service

[Install]
WantedBy=multi-user.target
"
# the watchdog: the same check every 15 minutes; not ordered against DreamPi (the boot unit is Before=dreampi, and a
# restart of DreamPi from inside it would wait on itself), so this one may restart DreamPi when it put a route back
CUNIT_TEXT="[Unit]
Description=Aether Online: check the dial-code routes in $CONFIG

[Service]
Type=oneshot
TimeoutStartSec=60
ExecStart=$PY $ROOTLIB/aether_service.py ensure-routes $CONFIG --backup$OLDFLAG --status $ROOTSTATE/routes_status.json --restart-if-idle
"
TUNIT_TEXT="[Unit]
Description=Aether Online: check the dial-code routes every 15 minutes

[Timer]
OnBootSec=15min
OnUnitActiveSec=15min
Unit=aether-routes-check.service

[Install]
WantedBy=timers.target
"
if [ "$DRY" = 1 ]; then
    say "would write $RUNIT and $PUNIT (ensure-routes $CONFIG --backup$OLDFLAG)"
    say "would write $TUNIT and $CUNIT (the same check every 15 minutes; DreamPi restarted only if a route was put back and no call is up)"
else
    printf '%s' "$RUNIT_TEXT" > "$RUNIT"; printf '%s' "$PUNIT_TEXT" > "$PUNIT"
    printf '%s' "$CUNIT_TEXT" > "$CUNIT"; printf '%s' "$TUNIT_TEXT" > "$TUNIT"
fi

# 4. the routes now
CHANGED=0
echo "$PLAN" | grep -q '^would: ' && CHANGED=1
if [ "$DRY" = 1 ]; then
    [ "$CHANGED" = 1 ] && say "would change $CONFIG as above (backup .bak-aether-<date> first)"
else
    "$PY" "$ROOTLIB/aether_service.py" ensure-routes "$CONFIG" --backup$OLDFLAG | sed 's/^/aether-install: routes: /'
    # a first check, so the status is there from now (an update's old one went with the helper's folder copy)
    "$PY" "$ROOTLIB/aether_service.py" ensure-routes "$CONFIG"$OLDFLAG --status "$ROOTSTATE/routes_status.json" >/dev/null || true
fi

# 5. start it; DreamPi reads its routes only when it starts, so it is restarted when they changed and it is idle
dreampi_busy() {
    pgrep -x pppd >/dev/null 2>&1 && return 0
    local pid
    pid=$(systemctl show -p MainPID --value dreampi 2>/dev/null || echo 0)
    [ -n "$pid" ] && [ "$pid" != 0 ] || return 1
    ss -Htnp state established 2>/dev/null | grep -q "pid=$pid," && return 0
    ss -Hunp 2>/dev/null | grep -q "pid=$pid," && return 0
    return 1
}
do_ systemctl daemon-reload
do_ systemctl enable aether-routes.service
do_ systemctl enable --now aether-routes.path
do_ systemctl enable --now aether-routes.timer
if [ "$SHARED" = 0 ]; then
    do_ systemctl enable aether-sbhelper.service
    do_ systemctl restart aether-sbhelper.service
    sandbox_check
fi
if [ "$CHANGED" = 1 ]; then
    if [ "$DRY" = 1 ]; then say "would restart dreampi.service if no call is up"
    elif dreampi_busy; then say "DreamPi has a call up: not restarting it; the new routes apply at its next start"
    else systemctl restart dreampi.service; say "DreamPi restarted (idle) to read the new routes"; fi
fi
if [ "$DRY" = 0 ] && [ "$SHARED" = 0 ]; then
    sleep 3
    systemctl is-active --quiet aether-sbhelper && say "aether-sbhelper is running on 127.0.0.1:$PORT" \
        || { say "aether-sbhelper did not start: journalctl -u aether-sbhelper -n 30"; exit 1; }
fi
say "done. On the Saturn: Aether Online in the library."
