# Aether Online helper as a service

The helper is the switchboard helper in Aether (`../helper/sbhelper.py`, and its page theme
`themes/aether.json`). It runs under `aether_service.py`, which starts it at boot or log-on, starts it again if it
stops, and checks every 15 minutes for a new `sbhelper.py` on the channel's branch of Aether (`../channel.json` on
Aether's `main` names the branch and the helper's path there), so a helper fix reaches every
install without an Aether release. A new file is used only when its git blob SHA matches GitHub's for that commit, it
serves this Aether (AETHER_COMPAT), it compiles, and it says idle when started alone on spare loopback ports; the
helper is restarted only while it is idle,
never during a call or a game (it says which in `sbhelper_status.json`). If the new helper fails to start, the
previous one (`sbhelper.py.prev`) is put back and that release is skipped. Logs: `aether_service.log` in the
install folder; the last update check is in `aether_service_status.json`, and `aether_service.py status` prints it all.
On Linux the service runs sandboxed (Rudger's drop-in, `aether-sbhelper.service.d/hardening.conf`): it can write only
its install folder. The installer keeps it only if the running helper shows `NoNewPrivs: 1`, else removes it and says so.

`aether` in a file `update_source` beside the service (or `run --source aether`) follows the old pin (the `helper` in
`online/switchboard.json` on Aether's `main`). Rudger's switchboard repository is archived: an install set to `r11`
follows the channel, and its `update_source` is rewritten to say so.

| Where | Install | Remove |
|---|---|---|
| DreamPi | `sudo bash ../dreampi/install.sh` | `sudo bash ../dreampi/uninstall.sh` |
| Linux PC | `sudo bash install.sh --netlink-dir ~/netlink/tunnel` | `sudo bash uninstall.sh` |
| Mac | `bash install.sh --netlink-dir ~/netlink/tunnel` | `bash uninstall.sh` |
| Windows | `powershell -ExecutionPolicy Bypass -File install.ps1 -NetlinkDir C:\netlink\tunnel` | `powershell -ExecutionPolicy Bypass -File uninstall.ps1` |

All of them take `--dry-run` (`-DryRun` on Windows) to show what they would do.

The Card Manager runs these same installers for you: File > Set up Aether Online (a DreamPi over SSH, or this
computer), with the dry run shown first.

Needs Python 3.5 or newer. On Windows, install it from python.org (tick "Add python.exe to PATH", or pass
`-Python C:\path\to\python.exe`); the Store's `python` shortcut is not enough. If Windows asks, allow Python on
private networks. On a Mac, `python3` comes with the Command Line Tools or Homebrew.

## One helper per household

The helper answers dial code 7926 on 127.0.0.1:20011 and joins the matchmaker's lobby room -1, as Rudger's
switchboard helper does, so Aether and switchboard discs share one helper. When Rudger's helper is already on a DreamPi
(a `[server:7926]` route that is not ours, or `sbhelper.service`), `../dreampi/install.sh` reuses it and runs none of
ours; Aether's own additions (pings, going back to Aether after a room's game, its own update checks) then wait for Rudger's
helper to take them. A `[server:199469]` block of ours (Aether's number before) is pointed at the same helper, for
discs made with it. netlink.py rebuilds `netlink_config.ini` from its upstream copy when that copy is newer; on a
DreamPi, `aether-routes.path` puts our blocks back after every change to the file and at boot, and leaves every
other section as it is (`aether_service.py ensure-routes`). `aether-routes.timer` runs the same check every 15
minutes and restarts DreamPi only when it put a route back and no call is up; each check is written to
`/var/lib/aether-online/routes_status.json` (`aether_service.py status` shows it). These jobs run as root, from root's
own copy in `/usr/local/lib/aether-online/`; they run and write nothing in `~/aether-sbhelper/`, the helper's folder.

## The PC tunnel

On a PC, the Saturn's NetLink reaches the internet through eaudunord's `netlink.py` (eaudunord/Netlink, `tunnel/`). It reads
the dial codes from `netlink_config.ini` beside it (on Linux, `/boot/netlink_config.ini` comes first when there is
one). `--netlink-dir` / `-NetlinkDir` is that folder: the installer adds this block to the file, and the uninstaller
takes it out again. `netlink.py` itself is not changed, and its own config updates keep a local `[server:...]` block.

```
[server:7926]
name = Aether Online
host = 127.0.0.1
port = 20011
handler = transparent
```

To do it by hand: `python3 aether_service.py add-dial-code <folder>/netlink_config.ini` (and `remove-dial-code`).
Restart the tunnel (`netlink.py`) after installing or removing, so it reads the file again.

The Card Manager's own tunnel on Windows (`%LOCALAPPDATA%\aether-netlink\tunnel`, beside the helper in `helper`) is
kept current by the service too: every 15 minutes it asks GitHub for eaudunord's Netlink `main` (one request; two when
it moved), and a new `netlink.py`, `tunnel.py`, `modemClass.py` or `dial-tone.wav` is used only when all four match
their git blob SHAs at that commit and the scripts compile. They are swapped while the helper is idle (the old ones kept
as `*.prev`) and used from the tunnel's next start (`AETHER_PENDING`): a running tunnel is never restarted for an
update, since a classic NetLink call through it to another dial code is not visible to the helper. A tunnel
that stops within 30 s of starting on new files is answered with `AETHER_FAILED`: the previous files go back, the
tunnel starts again on them, and those files are not tried again (`AETHER_REFUSED`).
`netlink_config.ini` is never touched by it: `netlink.py` merges eaudunord's newer settings itself, and the Card Manager
puts dial code 7926 back before every start. A tunnel or other user setup that is not the Card Manager's own is never
updated.

## A new helper

No Aether release is needed for a helper fix. By default every install follows the channel: once a new
`online/helper/sbhelper.py` lands on the branch `online/channel.json` names (kept beside the service as
`channel.json`; branch AO when neither can be read), each service picks it up at its next 15-minute check, after its blob SHA, its
AETHER_COMPAT, a compile and the self-test check out, and swaps it in only between games. A helper that would no longer
serve this Aether build (`incompatible()`) is left alone, and the running one stays.

Aether's own pin stays as an opt-in (`update_source` saying `aether`, or `run --source aether`): it reads
`online/switchboard.json` on Aether's `main`. A
Card Manager setup (Install or Update helper) installs the helper this build carries; the service then moves on to the
channel's branch by itself.
