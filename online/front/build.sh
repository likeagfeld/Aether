#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ ! -d "${SATURN_LIBS:-}/saturn-io" ]; then
    echo "build.sh: set SATURN_LIBS to a saturn-libs checkout (git clone https://github.com/R11/saturn-libs.git)" >&2
    exit 1
fi
docker run --rm --platform linux/amd64 -v "$HERE:/workspace" -v "$SATURN_LIBS:/libs:ro" -w /workspace \
    "${SB_BUILD_IMAGE:-lobby-saturn-build:latest}" \
    make clean all LOBBY_VERSION="${LOBBY_VERSION:-dev}"
ls -l "$HERE/build/switchboard.bin"
