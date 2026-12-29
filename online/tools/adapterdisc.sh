#!/usr/bin/env bash
# One game's disc for the NetLink and the WiFi adapter, from the player's own image. Usage: adapterdisc.sh GAME IMAGE.cue OUTDIR
# GAME: a code of mkonline.py list (SBDAY). Builds the room program, the game's hook and its adapter module in the toolchain image,
# then the disc. Every byte the patches replace is compared with the image; one that differs, or another image, ends the build.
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
