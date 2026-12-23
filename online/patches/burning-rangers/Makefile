# patches/common/hook.mk; HARNESS=1 builds the rig's mailbox hook into build-harness/.
# -mhitachi: hook_parse runs in the vblank interrupt, and the game keeps MACL across calls. hook.bin is hook_boot (.text,
# BRIP.BIN's tail) then the resident hook's sections by load address (hook.ld: .cold .slow .text2).
HOOK_CFLAGS = -mhitachi $(if $(CANARY),-DCANARY) $(if $(STUCK),-DSTUCK)
HOOK_BIN = -R .bss
include ../common/hook.mk
