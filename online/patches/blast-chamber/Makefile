# patches/common/hook.mk; HARNESS=1 builds the rig's mailbox hook into build-harness/.
# -mhitachi: hook_vbl runs in the vblank interrupt, and the game keeps MACL across calls.
HOOK_CFLAGS = -mhitachi -fno-guess-branch-probability -fno-inline-small-functions
TEXT2 = 1
include ../common/hook.mk
