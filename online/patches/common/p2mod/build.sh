#!/usr/bin/env bash
# Builds build/<GAME>/p2mod.bin, .sym and .flags for each GAME of tools/adapterfile.py, in the toolchain image. Usage: build.sh bomberman...
# The compiler settings after the first line are the ones that made it smallest; they change its timing a little.
# adapterfile.py takes a module only if its .flags are what GAMES says now.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$(command -v python3 || command -v python)"
ARGS=()
for g in "$@"; do ARGS+=("$g" "$("$PY" -B "$HERE/../../../tools/adapterfile.py" "$g" | tr -d '\r')"); done
for g in "$@"; do                       # a module in pieces has a linker script of its own
    s="$("$PY" -B "$HERE/../../../tools/adapterfile.py" "$g" ld | tr -d '\r')"
    mkdir -p "$HERE/build/$g"; rm -f "$HERE/build/$g/p2mod.ld"
    [ -z "$s" ] || printf '%s\n' "$s" > "$HERE/build/$g/p2mod.ld"
done
docker run --rm --platform linux/amd64 -v "$HERE/..:/workspace" -w /workspace/p2mod "${SB_BUILD_IMAGE:-lobby-saturn-build:latest}" \
    sh -euc 'T=/opt/saturn-sdk/bin/sh-elf-
while [ $# -gt 0 ]; do
    o=build/$1; f=$2; shift 2; l=p2mod.ld; [ ! -e $o/p2mod.ld ] || { cp $o/p2mod.ld /tmp/$$.ld; l=/tmp/$$.ld; }
    rm -rf $o; mkdir -p $o; [ $l = p2mod.ld ] || cp $l $o/p2mod.ld
    ${T}gcc -m2 -Os -fomit-frame-pointer -ffreestanding -mrelax -fno-common -fno-tree-loop-distribute-patterns \
        -fno-move-loop-invariants -fno-caller-saves -fno-tree-dominator-opts -fno-expensive-optimizations -fno-code-hoisting -fno-tree-forwprop -mpretend-cmove -fno-schedule-insns2 -Wall -Wextra ${f#* } -S p2mod.c -o $o/p2mod.s
    if grep -E "^[[:space:]]*(mul|dmul|mac\.|lds.*mac)" $o/p2mod.s; then echo "MACH and MACL are not saved"; exit 1; fi
    ${T}gcc -m2 -mrelax -c $o/p2mod.s -o $o/p2mod.o
    ${T}gcc -m2 -mrelax -Wl,--relax -nostdlib -nostartfiles -T $l -Wl,--defsym=BASE=${f%% *},--defsym=STATE=0x06000C00 $o/p2mod.o -o $o/p2mod.elf
    if [ $l = p2mod.ld ]; then ${T}objcopy -O binary $o/p2mod.elf $o/p2mod.bin
    else for i in 0 1 2 3; do if ${T}objdump -h $o/p2mod.elf | grep -q " \.p$i "; then ${T}objcopy -O binary -j .p$i $o/p2mod.elf $o/p2mod.$i; fi; done; cat $o/p2mod.[0-3] > $o/p2mod.bin; fi
    ${T}nm -n $o/p2mod.elf > $o/p2mod.sym
    ${T}objdump -d $o/p2mod.elf > $o/p2mod.lst
    echo "$f" > $o/p2mod.flags
done' sh "${ARGS[@]}"
for g in "$@"; do ls -l "$HERE/build/$g"/p2mod.[0-3b]*; done
