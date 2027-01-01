# Runs inside the lobby-saturn-build image (see build.sh). No SGL, no Jo Engine.
# Output build/switchboard.bin is the image without its payload; mkdisc.py adds it.

SATURN_SDK_ROOT ?= /opt/saturn-sdk
CC      = $(SATURN_SDK_ROOT)/bin/sh-elf-gcc
OBJCOPY = $(SATURN_SDK_ROOT)/bin/sh-elf-objcopy
OBJDUMP = $(SATURN_SDK_ROOT)/bin/sh-elf-objdump
NM      = $(SATURN_SDK_ROOT)/bin/sh-elf-nm

# saturn-libs checkout, read-only; build.sh mounts it at /libs.
SATURN_LIBS ?= /libs
LIB_ROOT  = $(SATURN_LIBS)/saturn-io
BASE_ROOT = $(SATURN_LIBS)/saturn-base
VDP1_ROOT = $(SATURN_LIBS)/saturn-vdp1
BUILDDIR  = build
NAME      = switchboard
LOBBY_VERSION ?= dev
LT_COMMIT ?= unknown
CFLAGS = -m2 -O2 -fomit-frame-pointer -ffreestanding -ffunction-sections -fdata-sections \
	-Wall -Wextra -Wno-unused-parameter -fno-common \
	-I$(LIB_ROOT)/include -I$(BASE_ROOT)/include -I$(VDP1_ROOT)/include -I. -I.. -Ipanel \
	-D__SATURN__ -DSATURN

# P2LINK=1: both modems in one program, chosen as it starts: the NetLink, or an adapter on controller port 2 that
# answers like one (p2bus.c, ../patches/common/p2link.h: GPL-3.0-only). The library's A-bus accesses go through
# p2bus.c; the pad reader leaves port 2 to the adapter when it is the one. The link test disc is the NetLink's alone: its
# RAM has no room for the second.
ifneq ($(strip $(P2LINK)),)
P2_CFLAGS = -DSATURN_UART_BUS_HOOKS -DSB_P2LINK
CFLAGS += $(P2_CFLAGS)
P2_OBJS = $(BUILDDIR)/p2bus.o
P2_FILE_OBJS = $(BUILDDIR)/p2file.o
P2_MARK = ADBLKRD1
P2_KEEP = -Wl,--require-defined=_p2file_reads
P2_SMALL = $(BUILDDIR)/small/font_8x8.o
endif

LDFLAGS = -m2 -nostartfiles -T switchboard.ld -Wl,--gc-sections -Wl,-Map,$(BUILDDIR)/$(NAME).map

# The VDP1 text aether/screen.c is built on: every screen of the switchboard and the lobby disc.
VDP1_OBJS = $(addprefix $(BUILDDIR)/vdp1/,saturn_vdp1_core.o saturn_vdp1_hw.o saturn_vdp1_text.o saturn_vdp1_regs.o \
       font.o font_builtin_8x8.o)

# The switchboard image and the lobby disc draw Aether's screens (aether/, SB_FRONT_AETHER); the link test disc does not.
FRONT_CFLAGS = -DSB_FRONT_AETHER
# A page is written beside the one on the screen (aether/lists.h). TWO_LISTS=0: over it, in one list; empty is on.
ifneq ($(strip $(TWO_LISTS)),0)
FRONT_CFLAGS += -DSB_TWO_LISTS
endif
F = $(BUILDDIR)/aether
FRONT_MAIN = $(F)/main.o
FRONT_SATCMD = $(F)/satcmd.o
FRONT_PANEL = $(F)/panel.o
FRONT_SCREEN = $(F)/screen.o $(F)/aether_mark.o $(F)/aether_icons.o $(F)/cover.o

# The speed of the call (../linkspeed.h), for every disc's program.
LINK_OBJS = $(addprefix $(BUILDDIR)/,sbdte.o linkspeed.o linkheld.o)
# The link test disc's, with the library for the NetLink alone.
LT_LINK_OBJS = $(addprefix $(BUILDDIR)/,sbdte.o linkspeed.o linktest/linkheld.o linktest/net.o)

OBJS = $(BUILDDIR)/crt0.o $(FRONT_MAIN) $(BUILDDIR)/nlc.o $(BUILDDIR)/sbc.o $(BUILDDIR)/sbframe.o \
       $(BUILDDIR)/launch.o $(BUILDDIR)/cdread.o $(BUILDDIR)/launcher_blob.o $(LINK_OBJS) $(BUILDDIR)/igrkeep.o $(BUILDDIR)/bupraw.o $(BUILDDIR)/saves.o $(BUILDDIR)/savepack.o $(BUILDDIR)/smpcpad.o $(BUILDDIR)/satret.o $(FRONT_SATCMD) \
       $(BUILDDIR)/satlaunch.o $(BUILDDIR)/satboot.o $(BUILDDIR)/net.o \
       $(FRONT_PANEL) $(FRONT_SCREEN) $(VDP1_OBJS) $(P2_OBJS) $(P2_FILE_OBJS)

# The lobby disc's program (lobby/): the helper call, the shared panel and Aether's screens with every game's rooms.
# SB_LOBBY_DISC is for these objects alone: it adds lobby/rows.h to panel.c and lobby/pages.h to screen.c.
LOBBY_CFLAGS = $(FRONT_CFLAGS) -DSB_LOBBY_DISC -DSB_TWO_LISTS -Wno-unused-function
LOBBY_OBJS = $(BUILDDIR)/crt0.o $(addprefix $(BUILDDIR)/lobby/,main.o panel.o screen.o) $(F)/aether_mark.o $(F)/aether_icons.o \
       $(F)/cover.o $(BUILDDIR)/satret.o $(FRONT_SATCMD) $(BUILDDIR)/smpcpad.o $(BUILDDIR)/nlc.o $(BUILDDIR)/sbc.o $(BUILDDIR)/sbframe.o $(LINK_OBJS) $(BUILDDIR)/net.o \
       $(VDP1_OBJS) $(P2_OBJS)

# The link test disc's program (linktest/): the helper call as a measured link, on VDP2 text.
LINKTEST_OBJS = $(BUILDDIR)/crt0.o $(addprefix $(BUILDDIR)/linktest/,main.o lt.o screen.o lab.o labclk.o labwire.o \
       labsd.o labprobe.o labseat.o) $(BUILDDIR)/satret.o \
       $(BUILDDIR)/satcmd.o $(BUILDDIR)/smpcpad.o $(addprefix $(BUILDDIR)/linktest/,nlc.o sbc.o) $(BUILDDIR)/sbframe.o $(LT_LINK_OBJS) \
       $(BUILDDIR)/font_8x8.o

# The WiFi adapter's tool (adapter/): Aether's screens and the adapter's link, no call. Only in a build that knows the adapter.
ADAPTER_OBJS = $(BUILDDIR)/crt0.o $(BUILDDIR)/adapter/main.o $(FRONT_SCREEN) $(BUILDDIR)/satret.o $(FRONT_SATCMD) $(BUILDDIR)/smpcpad.o \
       $(BUILDDIR)/nlc.o $(BUILDDIR)/sbc.o $(BUILDDIR)/sbframe.o $(BUILDDIR)/net.o $(VDP1_OBJS) $(P2_OBJS)
ifneq ($(strip $(P2LINK)),)
ADAPTER_BIN = $(BUILDDIR)/adapter.bin
endif

.PHONY: all clean
all: $(BUILDDIR)/$(NAME).bin $(BUILDDIR)/$(NAME).lst $(BUILDDIR)/lobby.bin $(BUILDDIR)/linktest.bin $(BUILDDIR)/loader.bin $(ADAPTER_BIN)

$(BUILDDIR):
	mkdir -p $(BUILDDIR)

$(BUILDDIR)/link%.o: ../link%.c ../linkspeed.h | $(BUILDDIR)
	$(CC) $(CFLAGS) -Os -c $< -o $@
$(BUILDDIR)/sbdte.o: sbdte.c sbdte.h ../linkspeed.h nlc.h sbc.h | $(BUILDDIR)
	$(CC) $(CFLAGS) -Os -c $< -o $@
$(BUILDDIR)/crt0.o: crt0.S | $(BUILDDIR)
	$(CC) -m2 -c $< -o $@
$(BUILDDIR)/p2bus.o: ../patches/common/p2link.h nlpower.h
$(BUILDDIR)/%.o: %.c p2bus.h p2dial.h p2file.h launch.h cdread.h cdwait.h cdsay.h aether/coversay.h aether/cover.h igrkeep.h ../patches/common/igrdiag.h ../patches/common/cdfail.h bupraw.h saves.h savepack.h nlc.h sbc.h sbdte.h ../linkspeed.h ../linkrtt.h sbframe.h smpcpad.h satret.h satcmd.h satlaunch.h panel/panel.h | $(BUILDDIR)
	$(CC) $(CFLAGS) -DLOBBY_VERSION='"$(LOBBY_VERSION)"' -c $< -o $@
# satboot.o runs from low RAM alone (switchboard.ld .low): no calls out, no library memset, no .bss (the boot overwrites it).
$(BUILDDIR)/satboot.o: satboot.c satlaunch.h cdread.h cdwait.h | $(BUILDDIR)
	$(CC) $(CFLAGS) -fno-function-sections -fno-data-sections -fno-tree-loop-distribute-patterns \
	    -fno-zero-initialized-in-bss -c $< -o $@
# The switchboard's own main, panel and satcmd objects (SB_FRONT_AETHER), and aether/
AETHER_HDRS = verline.h aether/screen.h aether/lists.h aether/aether_mark.h aether/aether_icons.h aether/cover.h panel/panel.h sbc.h
$(BUILDDIR)/aether/main.o: main.c p2bus.h p2dial.h p2upd.h aether/updbox.h padline.h dirhold.h launch.h cdread.h igrkeep.h ../patches/common/igrdiag.h bupraw.h saves.h savepack.h nlc.h sbc.h sbdte.h ../linkspeed.h sbframe.h smpcpad.h satret.h satcmd.h $(AETHER_HDRS) | $(BUILDDIR)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) $(FRONT_CFLAGS) -DLOBBY_VERSION='"$(LOBBY_VERSION)"' -c $< -o $@
$(BUILDDIR)/aether/panel.o: panel/panel.c panel/panel.h sbc.h | $(BUILDDIR)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) $(FRONT_CFLAGS) -c $< -o $@
$(BUILDDIR)/aether/satcmd.o: satcmd.c satcmd.h aether/screen.h | $(BUILDDIR)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) $(FRONT_CFLAGS) -c $< -o $@
$(BUILDDIR)/aether/%.o: aether/%.c $(AETHER_HDRS) | $(BUILDDIR)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) $(FRONT_CFLAGS) -c $< -o $@
LOBBY_HDRS = $(AETHER_HDRS) sbdte.h ../linkspeed.h lobby/page.h lobby/rows.h lobby/pages.h
$(BUILDDIR)/lobby/main.o: lobby/main.c p2bus.h p2dial.h p2upd.h aether/updbox.h lobby/pads.h dirhold.h nlc.h smpcpad.h satret.h satcmd.h $(LOBBY_HDRS) | $(BUILDDIR)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) $(LOBBY_CFLAGS) -DLOBBY_VERSION='"$(LOBBY_VERSION)"' -c $< -o $@
$(BUILDDIR)/adapter/main.o: adapter/main.c adapter/tool.h p2bus.h lobby/pads.h dirhold.h nlc.h smpcpad.h satret.h $(AETHER_HDRS) | $(BUILDDIR)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) $(FRONT_CFLAGS) -Wno-unused-function -DLOBBY_VERSION='"$(LOBBY_VERSION)"' -c $< -o $@
$(BUILDDIR)/lobby/panel.o: panel/panel.c $(LOBBY_HDRS) | $(BUILDDIR)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) $(LOBBY_CFLAGS) -c $< -o $@
$(BUILDDIR)/lobby/screen.o: aether/screen.c $(LOBBY_HDRS) | $(BUILDDIR)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) $(LOBBY_CFLAGS) -c $< -o $@
LT_HDRS = $(wildcard linktest/*.h) sbc.h sbdte.h ../linkspeed.h sbframe.h nlc.h smpcpad.h satret.h satcmd.h ../patches/common/lsnet.h
# Lab mode at the hooks' own flags (patches/common/hook.mk): labseat.c times lsnet.h as they build it.
$(BUILDDIR)/linktest/lab%.o: linktest/lab%.c $(LT_HDRS) | $(BUILDDIR)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) $(LT_CFLAGS) -Os -fno-tree-loop-distribute-patterns -DLOBBY_VERSION='"$(LOBBY_VERSION)"' \
	    -DLT_COMMIT='"$(LT_COMMIT)"' -c $< -o $@
# The control channel and the modem commands, small: neither runs while the stream is timed.
$(addprefix $(BUILDDIR)/linktest/,nlc.o sbc.o): $(BUILDDIR)/linktest/%.o: %.c $(LT_HDRS) | $(BUILDDIR)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -DSB_NO_RTT -Os -c $< -o $@
$(BUILDDIR)/linktest/%.o: linktest/%.c $(LT_HDRS) | $(BUILDDIR)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) $(LT_CFLAGS) -DLOBBY_VERSION='"$(LOBBY_VERSION)"' -DLT_COMMIT='"$(LT_COMMIT)"' -c $< -o $@
$(BUILDDIR)/vdp1/%.o: $(VDP1_ROOT)/core/%.c | $(BUILDDIR)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILDDIR)/vdp1/%.o: $(VDP1_ROOT)/saturn/%.c | $(BUILDDIR)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILDDIR)/vdp1/%.o: $(BASE_ROOT)/%.c | $(BUILDDIR)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILDDIR)/vdp1/%.o: $(BASE_ROOT)/fonts/%.c | $(BUILDDIR)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -c $< -o $@
$(BUILDDIR)/net.o: $(LIB_ROOT)/src/net.c | $(BUILDDIR)
	$(CC) $(CFLAGS) -I$(LIB_ROOT)/src -c $< -o $@
$(BUILDDIR)/linktest/%.o: CFLAGS := $(filter-out $(P2_CFLAGS),$(CFLAGS))
$(BUILDDIR)/linktest/linkheld.o: ../linkheld.c ../linkspeed.h | $(BUILDDIR)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -Os -c $< -o $@
$(BUILDDIR)/linktest/net.o: $(LIB_ROOT)/src/net.c | $(BUILDDIR)
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -I$(LIB_ROOT)/src -c $< -o $@
$(BUILDDIR)/font_8x8.o: $(BASE_ROOT)/font_8x8.c | $(BUILDDIR)
	$(CC) $(CFLAGS) -c $< -o $@

$(BUILDDIR)/$(NAME).elf: $(OBJS) switchboard.ld
	$(CC) $(LDFLAGS) $(P2_KEEP) $(OBJS) -lc -lgcc -o $@

$(BUILDDIR)/lobby.elf: $(LOBBY_OBJS) lobby/lobby.ld
	$(CC) -m2 -nostartfiles -T lobby/lobby.ld -Wl,--gc-sections -Wl,-Map,$(BUILDDIR)/lobby.map $(LOBBY_OBJS) -lc -lgcc -o $@

$(BUILDDIR)/linktest.elf: $(LINKTEST_OBJS) lobby/lobby.ld
	$(CC) -m2 -nostartfiles -T lobby/lobby.ld -Wl,--gc-sections -Wl,-Map,$(BUILDDIR)/linktest.map $(LINKTEST_OBJS) -lc -lgcc -o $@

$(BUILDDIR)/adapter.elf: $(ADAPTER_OBJS) lobby/lobby.ld
	$(CC) -m2 -nostartfiles -T lobby/lobby.ld -Wl,--gc-sections -Wl,-Map,$(BUILDDIR)/adapter.map $(ADAPTER_OBJS) -lc -lgcc -o $@

# The lab interface's budget (notes/lab-interface.md section 7): RAM ends below 0x06070000, far under the stack.
$(BUILDDIR)/linktest.bin: $(BUILDDIR)/linktest.elf
	$(OBJCOPY) -O binary $< $@
	$(NM) -n $< | grep -E ' (start|__bss_start|__bss_end)$$'
	@end=$$($(NM) $< | awk '$$3 == "__bss_end" { print $$1 }'); \
	  if [ $$((0x$$end)) -gt $$((0x06070000)) ]; then echo "linktest: RAM ends at 0x$$end, past 0x06070000" >&2; exit 1; fi

$(BUILDDIR)/adapter.bin: $(BUILDDIR)/adapter.elf
	$(OBJCOPY) -O binary $< $@
	@end=$$($(NM) $< | awk '$$3 == "__bss_end" { print $$1 }'); \
	  if [ $$((0x$$end)) -gt $$((0x06070000)) ]; then echo "adapter: RAM ends at 0x$$end, past 0x06070000" >&2; exit 1; fi

# The same budget for the lobby disc.
$(BUILDDIR)/lobby.bin: $(BUILDDIR)/lobby.elf
	$(OBJCOPY) -O binary $< $@
	$(NM) -n $< | grep -E ' (start|__bss_start|__bss_end)$$'
	@end=$$($(NM) $< | awk '$$3 == "__bss_end" { print $$1 }'); \
	  if [ $$((0x$$end)) -gt $$((0x06070000)) ]; then echo "lobby: RAM ends at 0x$$end, past 0x06070000" >&2; exit 1; fi

$(BUILDDIR)/$(NAME).lst: $(BUILDDIR)/$(NAME).elf
	$(OBJDUMP) -d $< > $@
	$(NM) -n $< | grep -E ' (start|___payload|__bss_start|__bss_end)$$'

$(BUILDDIR)/$(NAME).bin: $(BUILDDIR)/$(NAME).elf
	$(OBJCOPY) -O binary $< $@
ifneq ($(P2_MARK),)
	@grep -aq $(P2_MARK) $@ || { echo "$@: the marker $(P2_MARK) (p2file.c) is not in it" >&2; rm -f $@; exit 1; }
endif

# Root file `0` (mkdisc.py --loader) and the launcher launch.c puts at 0x00200000: no library, only their own code (and gcc's shifts).
SMALL_CFLAGS = -m2 -Os -ffreestanding -fno-tree-loop-distribute-patterns -fno-common -Wall -Wextra
$(BUILDDIR)/small/%.o: %.c launch.h cdread.h cdwait.h cdsay.h ../patches/common/cdfail.h | $(BUILDDIR)
	@mkdir -p $(dir $@)
	$(CC) $(SMALL_CFLAGS) $(if $(strip $(P2LINK)),-DSB_P2LINK -I$(BASE_ROOT)/include) -c $< -o $@
$(BUILDDIR)/small/font_8x8.o: $(BASE_ROOT)/font_8x8.c | $(BUILDDIR)
	@mkdir -p $(dir $@)
	$(CC) $(SMALL_CFLAGS) -I$(BASE_ROOT)/include -c $< -o $@
$(BUILDDIR)/loader.elf: $(BUILDDIR)/small/loader.o $(BUILDDIR)/small/cdread.o loader.ld
	$(CC) -m2 -nostartfiles -nostdlib -T loader.ld -Wl,-Map,$(BUILDDIR)/loader.map $(filter %.o,$^) -o $@
$(BUILDDIR)/launcher.elf: $(BUILDDIR)/small/launcher.o $(BUILDDIR)/small/cdread.o $(P2_SMALL) launcher.ld
	$(CC) -m2 -nostartfiles -nostdlib -T launcher.ld -Wl,-Map,$(BUILDDIR)/launcher.map $(filter %.o,$^) -lgcc -o $@
$(BUILDDIR)/%.bin: $(BUILDDIR)/%.elf
	$(OBJCOPY) -O binary -j .text -j .rodata -j .data $< $@
$(BUILDDIR)/launcher_blob.o: launcher_blob.S $(BUILDDIR)/launcher.bin
	$(CC) -m2 -c $< -o $@

clean:
	rm -rf $(BUILDDIR)
