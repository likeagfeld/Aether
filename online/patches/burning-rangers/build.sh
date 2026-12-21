#!/usr/bin/env bash
# Builds build/hook.bin (HARNESS=1: build-harness/) with patches/common/build-hook.sh: hook_boot, then the resident hook.
exec "$(dirname "${BASH_SOURCE[0]}")/../common/build-hook.sh" "$(dirname "${BASH_SOURCE[0]}")"
