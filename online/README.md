# Aether Online

`sb/` is the switchboard image (the program an online disc boots into: lobby, rooms, the call) with its front
(`sb/aether/`), the lobby and link test discs; `patches/` holds each game's lockstep hook and its disc maker, with the
shared code in `patches/common/`, and each game's `NOTES.md` is that hook's technical record (addresses, measurements,
what was tested); `helper/` is the DreamPi helper (`sbhelper.py`) and its tests; `tools/` makes the discs and the feed
(`mkonline.py`, `mkaether.py`, `mkdisc.py`, `mkmanifest.py`, `mkcue.py`, `mkdesc.py`); `aether/` is the feed
(`games.json` and its BPS patches); `games.json` lists every disc the switchboard makes. `service/`, `dreampi/`,
`front/`, `tools/matchlocal.py` and `tools/patchscan.py` (the library addresses a new game's hook starts from, read
from its retail disc; `--explain` lists what it leaves to hand work) are Aether's own.

Build the switchboard with `sb/build.sh` and a hook with `patches/<game>/build.sh` (both run in the `switchboard-build`
Docker image, `docker/Dockerfile`; `SATURN_LIBS` is a saturn-libs checkout). Make a disc with
`tools/mkonline.py DISC SOURCE.cue OUT`.

Switchboard, its helper and the game hooks are by Rudger (originally github.com/R11/switchboard, kept as his archive),
under the licence in `LICENSE`.
