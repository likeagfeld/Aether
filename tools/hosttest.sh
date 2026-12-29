#!/bin/sh
# The menu's tests, from the repo root: sh tools/hosttest.sh [test_browse ...]   (none named: all of them)
# /tmp in memory: the tests' cards list their files in another order on the container's own file system.
MSYS_NO_PATHCONV=1 exec docker run --rm --tmpfs /tmp -v "$(pwd -W 2>/dev/null || pwd):/work" -w /work gcc:12 \
    make -s -j4 --output-sync=target -C menu/host-tests "${@:-run}"
