#!/usr/bin/env bash
# One game's disc for the NetLink and the WiFi adapter, from the player's own image. Usage: adapterdisc.sh GAME IMAGE.cue OUTDIR
# GAME: a code of mkonline.py list (SBDAY). Builds the room program, the game's hook and its adapter module in the toolchain image,
# then the disc. Every byte the patches replace is compared with the image; one that differs, or another image, ends the build.
# For a game whose row in adapterfile.py says NOT MEASURED, please send back:
# 1. all this script prints, and the row that "pins.py record --adapter GAME DISC.cue" writes;
# 2. a play over the NetLink on two emulated consoles, with 0x06000C08-0x06000CC0 and 0x06001010-0x06001C00 filled with a pattern as the
#    game starts: which bytes had changed when both had left it with A+B+C+START;
# 3. from a console with the adapter (2 is done for the seven games of that row): the helper's log from START until both are back in the room, and what was seen on the screen.
set -euo pipefail
[ $# = 3 ] || { sed -n 2,4p "$0"; exit 2; }
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$(command -v python3 || command -v python)"
DIR="$("$PY" -B -c 'import sys; sys.path.insert(0, sys.argv[1]); import mkonline; print(mkonline.GAMES[sys.argv[2]].patch[0].split("/")[0])' "$HERE" "$1" | tr -d '\r')"
P2LINK=1 bash "$HERE/../sb/build.sh"
bash "$HERE/../patches/$DIR/build.sh"
bash "$HERE/../patches/common/p2mod/build.sh" "$DIR"
mkdir -p "$3"
"$PY" -B "$HERE/mkonline.py" "$1" "$2" "$3" --adapter
