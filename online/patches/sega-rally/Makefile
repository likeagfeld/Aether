# patches/common/hook.mk; HARNESS=1 builds the rig's mailbox hook into build-harness/.
# -mhitachi: the game's backup library (Hitachi SHC) keeps MACL across calls.
HOOK_CFLAGS = -mhitachi
TEXT2 = 1
include ../common/hook.mk
# .text3 and .text4 (hook.ld) at the end of hook.bin.
all: $(B)/more.bin
$(B)/more.bin: $(B)/hook.bin
	$(OBJCOPY) -j .text3 -O binary $(B)/hook.elf $@
	cat $@ >> $<
	$(OBJCOPY) -j .text4 -O binary $(B)/hook.elf $@
	cat $@ >> $<
