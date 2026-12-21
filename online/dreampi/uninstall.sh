#!/bin/bash
# online/dreampi/uninstall.sh -- removes what install.sh added (sudo bash uninstall.sh [--dry-run]): our services
# (aether-sbhelper, aether-routes and its 15-minute timer), ~/aether-sbhelper/, root's own copy and status
# (/usr/local/lib/aether-online, /var/lib/aether-online) and our [server:7926] /
# [server:199469] blocks (a dated backup of netlink_config.ini is kept). A 7926 route or helper that is not ours (R11's switchboard) is left as it is.
# DreamPi is restarted only when its routes changed and no call is up.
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
UNITDIR=${AETHER_UNITDIR:-/etc/systemd/system}
PY=${AETHER_PYTHON:-/usr/bin/python3}
CONFIG=${AETHER_CONFIG:-}
if [ -z "$CONFIG" ]; then
    CONFIG="$DREAMPI/netlink_config.ini"
    [ -f /boot/netlink_config.ini ] && CONFIG=/boot/netlink_config.ini
fi
ROOTLIB=${AETHER_ROOTLIB:-/usr/local/lib/aether-online}
ROOTSTATE=${AETHER_ROOTSTATE:-/var/lib/aether-online}
# root's copy, else the kit's: never the one in $DEST, which the helper can rewrite
SVC=$ROOTLIB/aether_service.py
[ -f "$SVC" ] || SVC=$HERE/aether_service.py
[ -f "$SVC" ] || SVC=$HERE/../service/aether_service.py

say() { echo "aether-uninstall: $*"; }
do_() { if [ "$DRY" = 1 ]; then say "would: $*"; else "$@"; fi; }

# the guard first, or it would put the routes back
for u in aether-routes.timer aether-routes-check.service aether-routes.path aether-routes.service aether-sbhelper.service; do
    if [ -f "$UNITDIR/$u" ]; then
        do_ systemctl disable --now "$u" || true
        do_ rm -f "$UNITDIR/$u"
    fi
done
if [ -f "$UNITDIR/aether-sbhelper.service.d/hardening.conf" ]; then    # the helper's sandbox
    do_ rm -f "$UNITDIR/aether-sbhelper.service.d/hardening.conf"
    [ "$DRY" = 1 ] || rmdir "$UNITDIR/aether-sbhelper.service.d" 2>/dev/null || true
fi
do_ systemctl daemon-reload

CHANGED=0
if [ -f "$CONFIG" ] && [ -f "$SVC" ]; then
    if [ "$DRY" = 1 ]; then
        say "would remove our [server:7926] / [server:199469] blocks from $CONFIG (backup first), others left"
    else
        OUT=$("$PY" "$SVC" remove-dial-code "$CONFIG" --backup)
        say "$OUT"
        case "$OUT" in removed*) CHANGED=1 ;; esac
    fi
fi
do_ rm -rf "$DEST" "$ROOTLIB" "$ROOTSTATE"

dreampi_busy() {
    pgrep -x pppd >/dev/null 2>&1 && return 0
    local pid
    pid=$(systemctl show -p MainPID --value dreampi 2>/dev/null || echo 0)
    [ -n "$pid" ] && [ "$pid" != 0 ] || return 1
    ss -Htnp state established 2>/dev/null | grep -q "pid=$pid," && return 0
    ss -Hunp 2>/dev/null | grep -q "pid=$pid," && return 0
    return 1
}
if [ "$CHANGED" = 1 ]; then
    if dreampi_busy; then say "DreamPi has a call up: not restarting it; the routes go at its next start"
    else systemctl restart dreampi.service; fi
fi
say "done"
