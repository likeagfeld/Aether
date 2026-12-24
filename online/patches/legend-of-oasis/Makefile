# patches/common/hook.mk. -mhitachi: the game (Hitachi SHC) keeps MACL across calls.
# The two -fno-: 32 bytes smaller; NOTES.md says what is left.
HOOK_CFLAGS = -mhitachi -fno-guess-branch-probability -fno-inline-small-functions
TEXT2 = 1
include ../common/hook.mk
