# patches/common/hook.mk. -mhitachi: the game (Hitachi SHC) keeps MACL across calls.
# The two -fno-: 32 bytes smaller, the hook has 16 free.
HOOK_CFLAGS = -mhitachi -fno-guess-branch-probability -fno-inline-small-functions
TEXT2 = 1
include ../common/hook.mk
