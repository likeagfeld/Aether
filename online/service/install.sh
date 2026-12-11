#!/bin/bash
# online/service/install.sh -- the Aether Online helper as a service on a Linux PC (systemd) or a Mac (launchd).
# (A DreamPi uses ../dreampi/install.sh.) Run it from the folder it came in:
#   Linux: sudo bash install.sh [--netlink-dir DIR] [--dry-run]
#   Mac:   bash install.sh [--netlink-dir DIR] [--dry-run]
# --netlink-dir: the folder holding netlink.py (a PC tunnel); its netlink_config.ini gets the [server:7926] block
# (an old [server:199469] block of ours is repointed to the same helper; a 7926 route not ours is left as it is).
# It adds ~/aether-sbhelper/ (sbhelper.py, aether_service.py) and the service aether-sbhelper (net.aether.sbhelper on
# a Mac), which runs the helper and updates it hourly, never in a call or a game. uninstall.sh undoes all of it.
set -euo pipefail

DRY=0
NL=
while [ $# -gt 0 ]; do
    case "$1" in
        --dry-run) DRY=1 ;;
        --netlink-dir) NL=${2:?--netlink-dir needs a folder}; shift ;;
        *) echo "usage: bash $0 [--netlink-dir DIR] [--dry-run]" >&2; exit 2 ;;
    esac
    shift
done

HERE=$(cd "$(dirname "$0")" && pwd)
OS=$(uname)
SB=$HERE/sbhelper.py;        [ -f "$SB" ] || SB=$HERE/../switchboard/helper/sbhelper.py   # the vendored switchboard helper
THEME=$HERE/aether_theme.json; [ -f "$THEME" ] || THEME=$(dirname "$SB")/themes/aether.json  # its companion page's Aether look
SVC=$HERE/aether_service.py
[ -f "$SB" ] || { echo "sbhelper.py is missing next to install.sh" >&2; exit 1; }
[ -f "$SVC" ] || { echo "aether_service.py is missing next to install.sh" >&2; exit 1; }
PY=${AETHER_PYTHON:-$(command -v python3 || true)}
[ -n "$PY" ] || { echo "needs python3 (3.5 or newer)" >&2; exit 1; }
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 5))' || { echo "needs python3 3.5 or newer" >&2; exit 1; }

case "$OS" in
    Linux)
        [ "$DRY" = 1 ] || [ "$(id -u)" = 0 ] || { echo "run it with sudo: sudo bash $0" >&2; exit 1; }
        U=${AETHER_USER:-${SUDO_USER:-$(id -un)}}
        HOME_U=${AETHER_HOME:-$(getent passwd "$U" | cut -d: -f6)}
        UNIT=${AETHER_UNITDIR:-/etc/systemd/system}/aether-sbhelper.service ;;
    Darwin)
        [ "$(id -u)" != 0 ] || { echo "run it without sudo: bash $0" >&2; exit 1; }
        U=$(id -un)
        HOME_U=${AETHER_HOME:-$HOME}
        PLIST=$HOME_U/Library/LaunchAgents/net.aether.sbhelper.plist ;;
    *) echo "$OS: use install.ps1 on Windows" >&2; exit 1 ;;
esac
DEST=$HOME_U/aether-sbhelper
ARGS="--host 127.0.0.1 --port 20011 --udp-port 20011 --room -1 --web-port 7926 --web-host auto"

say() { echo "aether-install: $*"; }
do_() { if [ "$DRY" = 1 ]; then say "would: $*"; else "$@"; fi; }

# 1. the helper and its runner
do_ mkdir -p "$DEST"
do_ install -m 0644 "$SB" "$DEST/sbhelper.py"
do_ install -m 0644 "$SVC" "$DEST/aether_service.py"
if [ -f "$THEME" ]; then do_ mkdir -p "$DEST/themes"; do_ install -m 0644 "$THEME" "$DEST/themes/aether.json"; fi

# 2. the dial code beside netlink.py (netlink.py reads /boot/netlink_config.ini first when there is one)
if [ -n "$NL" ]; then
    CONFIG=$NL/netlink_config.ini
    [ "$OS" = Linux ] && [ -z "${AETHER_HOME:-}" ] && [ -f /boot/netlink_config.ini ] && CONFIG=/boot/netlink_config.ini
    if [ "$DRY" = 1 ]; then say "would route 7926 in $CONFIG:"; "$PY" "$SVC" ensure-routes "$CONFIG" --dry-run | sed 's/^/aether-install:   /' || true
    else
        NEW=0; [ -f "$CONFIG" ] || NEW=1
        "$PY" "$DEST/aether_service.py" add-dial-code "$CONFIG" --backup
        [ "$NEW" = 1 ] && [ "$OS" = Linux ] && chown "$U" "$CONFIG"
        printf '%s\n' "$CONFIG" > "$DEST/netlink-config.txt"
    fi
fi
[ "$DRY" = 1 ] || [ "$OS" != Linux ] || chown -R "$U" "$DEST"

# 3. the service
if [ "$OS" = Linux ]; then
    UNIT_TEXT="[Unit]
Description=Aether Online helper (dial code 7926)
After=network-online.target
Wants=network-online.target

[Service]
User=$U
WorkingDirectory=$DEST
ExecStart=$PY -u $DEST/aether_service.py run -- $ARGS
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
"
    if [ "$DRY" = 1 ]; then say "would write $UNIT"; else printf '%s' "$UNIT_TEXT" > "$UNIT"; fi
    do_ systemctl daemon-reload
    do_ systemctl enable --now aether-sbhelper.service
    do_ systemctl restart aether-sbhelper.service
else
    ARGV=""
    for a in "$PY" -u "$DEST/aether_service.py" run -- $ARGS; do ARGV="$ARGV    <string>$a</string>
"; done
    PLIST_TEXT="<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<!DOCTYPE plist PUBLIC \"-//Apple//DTD PLIST 1.0//EN\" \"http://www.apple.com/DTDs/PropertyList-1.0.dtd\">
<plist version=\"1.0\">
<dict>
  <key>Label</key><string>net.aether.sbhelper</string>
  <key>ProgramArguments</key>
  <array>
$ARGV  </array>
  <key>WorkingDirectory</key><string>$DEST</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$DEST/launchd.log</string>
  <key>StandardErrorPath</key><string>$DEST/launchd.log</string>
</dict>
</plist>
"
    if [ "$DRY" = 1 ]; then say "would write $PLIST"
    else mkdir -p "$(dirname "$PLIST")"; printf '%s' "$PLIST_TEXT" > "$PLIST"; fi
    G=gui/$(id -u)
    do_ launchctl bootout "$G" "$PLIST" 2>/dev/null || true
    do_ launchctl bootstrap "$G" "$PLIST" || do_ launchctl load -w "$PLIST"
fi
say "done: the helper listens on 127.0.0.1:20011 (logs: $DEST/aether_service.log)"
