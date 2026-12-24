# The hook image: link.c (the network calls over lsnet.h), LikeAGFeld's glue (glue/) and WarCraft II port (game/),
# boot.c (hook_boot in .text2, the RAM sites). Runs inside the toolchain image (build.sh). build/hook.bin is the image
# (.guard .lib .text .data, to _image_end) then .text2; mkwc2.py splits it by build/hook.sym. build/link.s:
# test_wc2.py refuses any multiply or MACH/MACL in link.c's own assembly.
SATURN_SDK_ROOT ?= /opt/saturn-sdk
CC      = $(SATURN_SDK_ROOT)/bin/sh-elf-gcc
OBJCOPY = $(SATURN_SDK_ROOT)/bin/sh-elf-objcopy
OBJDUMP = $(SATURN_SDK_ROOT)/bin/sh-elf-objdump
NM      = $(SATURN_SDK_ROOT)/bin/sh-elf-nm
CFLAGS  = -m2 -mb -Os -fomit-frame-pointer -ffreestanding -fno-builtin -fno-pic -fno-asynchronous-unwind-tables \
          -fno-common -fno-tree-loop-distribute-patterns -Wall -Wextra -Wno-unused-parameter \
          -DXB_OPEN_RETRY -DXB_BARRIER_PACE -DXB_NO_DEAD_API -I. -Iglue -Igame -I../common \
          $(if $(LEAVE),-DLS_LEAVE_SET=$(LEAVE))
B       = build$(if $(LEAVE),-leave$(LEAVE))
GLUE    = barrier cdreset font halter lockstep uart vblank
OBJS    = $(B)/link.o $(B)/boot.o $(addprefix $(B)/,$(addsuffix .o,$(GLUE))) $(B)/glue_asm.o $(B)/port.o $(B)/wc2_net.o
HDRS    = $(wildcard *.h glue/*.h game/*.h ../common/*.h)

all: $(B)/hook.bin $(B)/link.s

$(B)/%.o: %.c $(HDRS)
	mkdir -p $(B)
	$(CC) $(CFLAGS) -c $< -o $@
$(B)/%.o: glue/%.c $(HDRS)
	mkdir -p $(B)
	$(CC) $(CFLAGS) -c $< -o $@
$(B)/%.o: game/%.c $(HDRS)
	mkdir -p $(B)
	$(CC) $(CFLAGS) -c $< -o $@
$(B)/glue_asm.o: glue/glue_asm.S
	mkdir -p $(B)
	$(CC) -m2 -mb -c $< -o $@
$(B)/link.s: link.c $(HDRS)
	mkdir -p $(B)
	$(CC) $(CFLAGS) -S $< -o $@

$(B)/hook.elf: $(OBJS) wc2.ld
	$(CC) -m2 -mb -nostdlib -nostartfiles -T wc2.ld $(OBJS) -o $@ -lgcc

$(B)/hook.bin: $(B)/hook.elf
	$(OBJCOPY) -j .guard -j .lib -j .text -j .data -O binary $< $(B)/tail.bin
	$(OBJCOPY) -j .text2 -O binary $< $(B)/text2.bin
	cat $(B)/tail.bin $(B)/text2.bin > $@
	$(OBJDUMP) -d $< > $(B)/hook.lst
	$(NM) -n $< > $(B)/hook.sym

clean:
	rm -rf $(B)
