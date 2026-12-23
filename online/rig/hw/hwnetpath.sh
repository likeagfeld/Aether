#!/bin/bash
# hwnetpath.sh: which path two helpers of one household link over, for a helper that has no setting for it.
# It runs ON a DreamPi, as root:
#   sudo bash hwnetpath.sh look        reads only: the setting in force, the saved peers, the last link lines
#   sudo bash hwnetpath.sh internet    only when idle: the helper looks for no helper on the home network
#                                      (SBHELPER_LAN_ADDR=127.0.0.1 in one drop-in of ours) and forgets the saved
#                                      peers that have a private address, so a helper of the same house is reached
#                                      through the matchmaker at its public address. Last line DONE or NOT DONE.
#   sudo bash hwnetpath.sh home        only when idle: our drop-in goes, the state file from before "internet" is
#                                      put back. Last line DONE or NOT DONE.
# Changes, all of them: one file DROPDIR/zz-internet-path.conf; the helper's state file (peers with a private
# address taken out; a copy from before is kept beside it as NAME.before-internet-path); one stop and one start of
# the helper's unit. The unit's own file and every other drop-in stay as they are.
# It needs a router that sends a packet for its own public address back inside (hairpin): without that the two
# helpers of one house do not link at all on this setting, and "home" is the way back.
set -u
trap '' PIPE
R=${HWSWITCH_ROOT:-}
UNIT=${HWSWITCH_UNIT:-aether-sbhelper}
UNITDIR=${HWSWITCH_UNITDIR:-$R/etc/systemd/system}
DEST=${HWSWITCH_DIR:-$R/home/pi/aether-sbhelper}
SYSTEMCTL=${HWSWITCH_SYSTEMCTL:-systemctl}
JOURNALCTL=${HWSWITCH_JOURNALCTL:-journalctl}
PY=${HWNETPATH_PYTHON:-/usr/bin/python3}
ID=${HWSWITCH_ID:-id}
WAIT_S=${HWSWITCH_WAIT:-45}
DROPDIR=$UNITDIR/$UNIT.service.d
OURS=$DROPDIR/zz-internet-path.conf
STATE=$DEST/sbhelper_state.json
KEPT=$STATE.before-internet-path
STATUS=$DEST/sbhelper_status.json

say() { echo "hwnetpath: $*"; }
stop() { say "$*"; echo "hwnetpath: NOT DONE"; exit 1; }
idle() { [ ! -f "$STATUS" ] || grep -q '"state": *"idle"' "$STATUS"; }
peers() {       # peers MODE: "list" prints each saved peer; "strip" takes out those with a private address
    "$PY" - "$STATE" "$1" <<'PY'
import ipaddress, json, os, sys
path, mode = sys.argv[1], sys.argv[2]
try:
    with open(path) as f:
        d = json.load(f)
except (OSError, ValueError) as e:
    print("  the state file did not read: %s" % e)
    sys.exit(0 if mode == "list" else 1)
HOME = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16",
                                          "127.0.0.0/8")]
def private(a):         # a home network's address; not every range Python calls private
    try:
        ip = ipaddress.ip_address(a)
    except ValueError:
        return False
    return ip.version == 4 and any(ip in n for n in HOME)
gone = []
for k, v in sorted(d.get("peers", {}).items()):
    a = v.get("addr") or ["?", 0]
    kind = "PRIVATE (home network)" if private(str(a[0])) else "public"
    print("  saved peer %s %s at %s:%s: %s" % (k[:8], v.get("name", ""), a[0], a[1], kind))
    if private(str(a[0])):
        gone.append(k)
other = sorted(k for k in d if k not in ("id", "peers", "room"))
print("  other keys in the state file: %s" % (", ".join(other) or "none"))
if mode == "strip" and gone:
    for k in gone:
        del d["peers"][k]
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    print("  taken out of the state file: %d saved peer(s) with a private address" % len(gone))
PY
}
look() {
    say "look (reads only)"
    echo "  unit $UNIT: $("$SYSTEMCTL" is-active "$UNIT" 2>/dev/null || true)"
    if [ -f "$OURS" ]; then ours=there; else ours="not there"; fi
    echo "  our drop-in zz-internet-path.conf: $ours"
    echo "  lan-addr in the unit and its drop-ins:"
    grep -H -n -e 'lan-addr' -e 'SBHELPER_LAN_ADDR' "$UNITDIR/$UNIT.service" "$DROPDIR"/*.conf 2>/dev/null |
        sed 's/^/    /' | cut -c1-300
    [ ! -e "$DROPDIR/zz-hwtest.state" ] || echo "  the session's test helper is ON (run its 'off' first)"
    peers list
    [ ! -f "$KEPT" ] || echo "  a state file from before 'internet' is kept: $KEPT"
    echo "  status: $(cat "$STATUS" 2>/dev/null || echo missing)"
    echo "  the helper's last link lines:"
    "$JOURNALCTL" -u "$UNIT" -o short --no-pager -n 4000 2>/dev/null |
        grep -e 'linked to ' -e 'household link' -e 'via LAN broadcast' | tail -n 6 | cut -c1-260 | sed 's/^/    /'
}
restart() {     # stop, CHANGE (a function), start; the helper is never left stopped
    "$SYSTEMCTL" stop "$UNIT" || stop "the helper's unit did not stop; nothing was changed"
    "$1"; rc=$?
    "$SYSTEMCTL" daemon-reload
    "$SYSTEMCTL" restart "$UNIT"
    n=0
    until "$SYSTEMCTL" is-active --quiet "$UNIT"; do
        n=$((n + 1)); [ "$n" -le "$WAIT_S" ] || stop "the helper's unit did not come back: look at it now"
        sleep 1
    done
    return "$rc"
}
to_internet() {
    [ -f "$KEPT" ] || cp -p "$STATE" "$KEPT" || return 1
    peers strip || return 1
    mkdir -p "$DROPDIR" && printf '%s\n' "[Service]" "Environment=SBHELPER_LAN_ADDR=127.0.0.1" > "$OURS"
}
to_home() {
    rm -f "$OURS"
    [ ! -f "$KEPT" ] || { cp -p "$KEPT" "$STATE" && rm -f "$KEPT"; }
}

CMD=${1:-}
case "$CMD" in look | internet | home) ;; *) echo "usage: sudo bash hwnetpath.sh look | internet | home" >&2
    exit 2 ;; esac
[ "$("$ID" -u)" = 0 ] || stop "run it with sudo; nothing was changed"
[ $# -eq 1 ] || { echo "usage: sudo bash hwnetpath.sh look | internet | home" >&2; exit 2; }
if [ "$CMD" = look ]; then look; exit 0; fi
[ ! -e "$DROPDIR/zz-hwtest.state" ] || stop "the session's test helper is on: run its 'off' first; nothing was changed"
[ -f "$STATE" ] || stop "no state file $STATE; nothing was changed"
idle || stop "a call or game is on ($(cat "$STATUS" 2>/dev/null)); nothing was changed"
if grep -q -e '--lan-addr' "$UNITDIR/$UNIT.service" "$DROPDIR"/*.conf 2>/dev/null; then
    stop "the unit or a drop-in gives --lan-addr itself, which wins over our setting: look first; nothing was changed"
fi
if [ "$CMD" = internet ]; then
    restart to_internet || stop "the change did not complete: run 'home' to put everything back"
    look
    say "now: internet path asked for. PROOF is the next 'linked to NAME#N(id ADDR:PORT)' line of the other helper of"
    say "this house: ADDR must be the public address, not a home-network one, and never 'via LAN broadcast'."
else
    restart to_home || stop "the way back did not complete: look"
    look
    say "now: as before 'internet' (our drop-in gone, the kept state file back)."
fi
echo "hwnetpath: DONE"
