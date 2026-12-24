#!/usr/bin/env bash
# Builds build/hook.bin in the toolchain image (SB_BUILD_IMAGE, default lobby-saturn-build:latest).
set -euo pipefail
GAME="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PATCHES="$(dirname "$GAME")"
docker run --rm --platform linux/amd64 -v "$PATCHES:/workspace" -w "/workspace/$(basename "$GAME")" \
    "${SB_BUILD_IMAGE:-lobby-saturn-build:latest}" make clean all
ls -l "$GAME/build/hook.bin"
