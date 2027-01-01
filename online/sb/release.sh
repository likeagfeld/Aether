#!/usr/bin/env bash
# release.sh YYMMDD: the room programs and both tool discs of a release, all showing this day, and adapter/SBADAPT.md5 from the disc just built
# (package.ps1 and the Card Manager take only that disc). Nothing of it is set by hand. Needs what build.sh needs.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
case "${1:-}" in
    [0-9][0-9][01][0-9][0-3][0-9]) ;;
    *) echo "release.sh YYMMDD, for example 270102" >&2; exit 2 ;;
esac
DISC="$HERE/build/SBADAPT/SBADAPT.bin"
rm -f "$DISC"                                         # an older disc is never taken for this one
LOBBY_VERSION="$1" P2LINK=1 bash "$HERE/build.sh"
grep -qaF "$1" "$HERE/build/adapter.bin" || { echo "release.sh: the disc doesn't show $1" >&2; exit 1; }
md5sum < "$DISC" | cut -c1-32 > "$HERE/adapter/SBADAPT.md5"
echo "day $1, SBADAPT.bin md5 $(cat "$HERE/adapter/SBADAPT.md5")"
