#!/bin/sh
# adapter/tests/run.sh [OUT]: the adapter tool's host tests, on any machine with a C compiler
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=${1:-$(mktemp -d)}
cc -std=c99 -D_GNU_SOURCE -Wall -Wextra -Werror -Wno-unused-function -fsanitize=address,undefined -fno-sanitize-recover=all -o "$OUT/test_tool" "$HERE/test_tool.c"
"$OUT/test_tool"
