# The menu's tests on the host's GCC. From the repo root: sh tools/hosttest.sh [test_browse ...]
CC      ?= gcc
GEN     := ../../build/host-tests
SRC     := ../src
# No AddressSanitizer: its binaries hang at start-up under WSL2 in the container.
CFLAGS  := -std=gnu99 -Wall -Wextra -Werror -O1 -g -fsanitize=undefined -fno-sanitize-recover=undefined \
           -I$(SRC) -I$(GEN) -I. -I../lib/satiator -I../launcher -I../app -I../../online
TESTS   := $(basename $(wildcard test_*.c))
# sdwrite.c calls libsatiator, so it links only into the tests that bring a satiator fake
# savegen.c (the save folders' reader rule) calls libsatiator too
SRCS    := $(filter-out $(SRC)/sdwrite.c $(SRC)/savegen.c $(SRC)/impscan.c $(SRC)/cheatfile.c,$(wildcard $(SRC)/*.c)) ../../online/linkspeed.c
SDW     := $(SRC)/sdwrite.c $(SRC)/savegen.c $(SRC)/impscan.c $(SRC)/cheatfile.c
EXTRA_test_desc := ../launcher/cdparse.c ../launcher/cue2desc.c
# upstream MPL code (Task 17) is compiled as-is: its warnings are reported but not fatal
CFLAGS_test_desc := -Wno-error
# 2026-11-24 (the lid swap): the launcher's descriptors for one disc or a set, through the real cue2desc (warnings as test_desc)
EXTRA_test_ldesc := ../launcher/cdparse.c ../launcher/cue2desc.c ../launcher/ldesc.c
CFLAGS_test_ldesc := -Wno-error
# LIBUPD.BIN's files (tools/sbuild.py libupd_files)
LIBUPD  := $(filter-out ../app/libupdld.c,$(wildcard ../app/libupd*.c))
EXTRA_test_card := $(SDW) ../app/sd.c ../app/satfs.c ../app/card.c $(LIBUPD) fake_satiator.c
# 2026-12-02: a stale LIBRARY.IDX brought up to date by the console (libupd.h), scan_tree.json as a card
EXTRA_test_libupd := $(EXTRA_test_card)
# boot-animation gaps (2026-11-23): the real card load over a big fake card, on fake_satiator's virtual clock
EXTRA_test_bootgaps := $(SDW) ../app/sd.c ../app/satfs.c ../app/card.c $(LIBUPD) ../app/persist.c fake_satiator.c fake_drive.c
# 2026-12-02: the loading screen's frame pacing (framepace.h) over the same start-up, frame gaps and total time
EXTRA_test_framepace := $(EXTRA_test_bootgaps)
# the REAL vendored satiator.c, built with its SAT_HOST_TEST shim (see that
# file's top-of-file comment) so exec_cmd's bounded HIRQ wait is tested directly, not reimplemented.
EXTRA_test_sattimeout := ../lib/satiator/satiator.c
CFLAGS_test_sattimeout := -DSAT_HOST_TEST
# ONLINE.BIN's own files (tools/sbuild.py online_files) build for the host; a test links what it calls of them
ONPARTS := -ffunction-sections -fdata-sections -Wl,--gc-sections -Istub_art -I../ui -I../views -I../../online
GLUE    := $(addprefix ../app/,onglue.c ongluerooms.c ongluedisc.c onglueact.c onplayergames.c onidxscan.c)
# 2026-12-22 (a card that stopped answering while online): what its HANG trace and the lobby then showed, over the real
# satiator.c and sd.c and the overlay's card reads
EXTRA_test_hang1 := ../lib/satiator/satiator.c ../app/sd.c $(SRC)/sdwrite.c ../app/satfs.c $(GLUE) \
                    $(addprefix ../app/,onidx.c oncache.c ontitles.c onpicker.c onlink.c)
CFLAGS_test_hang1 := -DSAT_HOST_TEST $(ONPARTS) -I../../online/helper/tests/stub
# the start-up's card work through the drive table (app/drive.h), over the real satiator.c: with a Satiator, and with none
EXTRA_test_drive := ../lib/satiator/satiator.c $(SDW) ../app/sd.c ../app/satfs.c ../app/card.c $(LIBUPD) ../app/persist.c ../app/drive.c
CFLAGS_test_drive := -DSAT_HOST_TEST -Istub -I../views -I../ui
EXTRA_test_launch := $(SDW) ../app/sd.c ../app/satfs.c ../app/info.c ../app/launch.c fake_satiator.c
EXTRA_test_artdisc := $(SDW) ../app/sd.c ../app/artjob.c fake_cdstream.c fake_satiator.c
EXTRA_test_artjob := $(SDW) ../app/sd.c ../app/artjob.c fake_satiator.c fake_cdstream.c
# Aether Online's cover through the menu's art loader (ui/art.c: om_art_want_lib, om_art_hold), the art job faked
EXTRA_test_artonline := ../ui/art.c
CFLAGS_test_artonline := -Istub_art -I../ui -I../views -Wno-int-to-pointer-cast
# big-card stutter (2026-11-23): path commands per rest frame / per ART.PAK cover
EXTRA_test_navwalks := $(SDW) ../app/sd.c ../app/artjob.c fake_satiator.c fake_cdstream.c
# hardware report on 3c64908: 200 launch-panel open/close cycles, the SD side (art job, IP.BIN read, read-ahead)
EXTRA_test_pgcycle := $(SDW) ../app/sd.c ../app/satfs.c ../app/info.c ../app/artjob.c fake_satiator.c fake_cdstream.c
# no card: the settings in the save memory (app/keep.c)
EXTRA_test_keep := $(SDW) ../app/sd.c ../app/persist.c ../app/keep.c fake_bram.c fake_satiator.c
# Online settings' record, on a card and in the save memory
EXTRA_test_inikeep := $(SDW) ../app/sd.c ../app/keep.c ../app/onprefs.c fake_bram.c fake_satiator.c
CFLAGS_test_inikeep := $(ONPARTS) -I../../online/helper/tests/stub
EXTRA_test_persist := $(SDW) ../app/sd.c ../app/persist.c fake_satiator.c fake_drive.c
# 0.2: the cheat trip marker at boot (sd.c om_sd_trip_probe)
EXTRA_test_tripprobe := $(SDW) ../app/sd.c fake_satiator.c
# a disc's own ids (2026-12-23): the stamp's reader and trailer, and its read from an image on the card
EXTRA_test_onstamp := $(SDW) ../app/sd.c ../app/satfs.c fake_satiator.c
EXTRA_test_ptrip := $(SDW) ../app/sd.c ../app/info.c ../app/satfs.c ../pop/ptrip.c fake_satiator.c
CFLAGS_test_ptrip := -Istub -I../views -I../ui
# one game's CHEATS.PAK record through the real sd.c
EXTRA_test_cheatpak := $(SDW) ../app/sd.c ../app/cheats.c fake_satiator.c
# 0.2: cheatfile.c's append under cuts and faults
EXTRA_test_cheatfile := $(SDW) ../app/sd.c ../app/cheats.c fake_satiator.c
EXTRA_test_sdwrite := $(SDW) fake_satiator.c
# 0.2: the overlays' loader (app/popup.c) over the fake card: POPUP.BIN, and DIAG.BIN missing, foreign or good
EXTRA_test_popup := $(SDW) ../app/sd.c ../app/popup.c fake_satiator.c
CFLAGS_test_popup := -Istub -I../views -I../ui -Wno-int-to-pointer-cast -Wno-pointer-to-int-cast
# hardware 2026-11-27 (a slow card): a file read in order with no seek per piece (sd.c om_sd_read_seq)
EXTRA_test_sdseq := $(SDW) ../app/sd.c fake_satiator.c
# the save swap (launcher/pgsparts.h says which file has what) and the backup it makes first
SWAP := $(addprefix ../launcher/,pgsrun.c pgsswap.c pgsops.c pgscheck.c pgsset.c pgsvers.c pgsstate.c pgsbram.c pgscard.c \
                                 pgsutil.c pgsbak.c)
# the import from Kai and Rings (launcher/pgsimp.h)
IMPORT := $(addprefix ../launcher/,pgsimp.c pgsimpgame.c pgsimpslot.c pgsimpfile.c)
# the per-game-save executor over the BRAM and SD fakes
EXTRA_test_pgsrun := $(SDW) $(SWAP) fake_bram.c fake_satiator.c
# hardware 2026-11-24 (a very long save swap on the big card): the Satiator commands of each launch, against budgets
EXTRA_test_pgscost := $(EXTRA_test_pgsrun)
# the same sweep with absolute names (the swap's fallback when its chdir does not take)
EXTRA_test_pgsrun_abs := $(EXTRA_test_pgsrun)
# the Kai/Rings import and the BRAM backup, with the clock's formatter (smpcwait.c)
EXTRA_test_pgsbak := $(SDW) ../app/sd.c $(SWAP) $(IMPORT) ../launcher/smpcwait.c fake_bram.c fake_satiator.c
# the save memory's own calls, over a stand-in for the library's header
EXTRA_test_bram := ../launcher/bram.c
CFLAGS_test_bram := -Istub_bup
# the save manager (svmgr.c) over the same fakes, with the BRAM backup it runs before a console save goes
EXTRA_test_svmgr := $(SDW) ../launcher/svmgr.c ../launcher/svcard.c $(SWAP) $(IMPORT) ../launcher/smpcwait.c fake_bram.c fake_satiator.c
CFLAGS_test_svmgr := -DOM_SV_POPUP
# the save swap and the save manager with an error at one command
EXTRA_test_saveerr := $(EXTRA_test_svmgr)
EXTRA_test_savestory := $(EXTRA_test_svmgr)
CFLAGS_test_savestory := -DOM_SV_POPUP
EXTRA_test_svmgrerr := $(EXTRA_test_svmgr)
CFLAGS_test_svmgrerr := -DOM_SV_POPUP
EXTRA_test_imperr := $(EXTRA_test_svmgr)
# the in-menu popups (2026-11-25): Manage saves' model over svmgr, and the Cheats popup's file side
EXTRA_test_psave := $(EXTRA_test_svmgr) ../pop/psave.c ../pop/psavenames.c ../pop/psaveimport.c
CFLAGS_test_psave := -I../pop -DOM_SV_POPUP
EXTRA_test_pcheat := $(SDW) ../app/sd.c ../app/cheats.c ../pop/pcheat.c ../launcher/chedit.c ../launcher/chkai.c fake_satiator.c
CFLAGS_test_pcheat := -I../pop
# pgeom.c writes its numbers with chedit.c's om_ced_put_u (one decimal writer in POPUP.BIN)
PGEOM := ../pop/pgeom.c ../launcher/chedit.c ../launcher/chkai.c
EXTRA_test_popgeom := $(EXTRA_test_psave) $(PGEOM)
CFLAGS_test_popgeom := -I../pop -DOM_SV_POPUP
# the popups' text slots in their VDP1 range, and every name at its widest against them (pgeom.c om_pd_slots)
EXTRA_test_popslots := $(EXTRA_test_popgeom)
CFLAGS_test_popslots := -I../pop -DOM_SV_POPUP
# Settings > About as a popup (2026-11-27): its layout, the credits wrapped and scrolled, and CREDITS.md row by row
EXTRA_test_pabout := ../pop/pabout.c $(PGEOM)
CFLAGS_test_pabout := -I../pop
# 2026-12-02: the Aether Online popup (A on the library's Aether Online row): its model, layout and VDP1 share
EXTRA_test_ponline := ../pop/ponline.c $(PGEOM)
CFLAGS_test_ponline := -I../pop
# 2026-12-03: its folder art -- the shipped logos baked into DIAG.BIN (tools/omsat/pontiles.py), else read from ART.PAK
EXTRA_test_ponbake := ../pop/pon.c ../pop/ponline.c $(GEN)/pontiles.c
CFLAGS_test_ponbake := -I../pop -I../ui -I../views -Istub -DOM_SV_POPUP
EXTRA_test_fakefs := $(SDW) ../app/fake/fakesat.c ../app/sd.c ../app/satfs.c ../app/card.c $(LIBUPD)
CFLAGS_test_fakefs := -I../app/fake
# 2026-11-23 hardware report (a 699-name card root hung the library load): the real loader over a large fake card
EXTRA_test_bigcard := $(EXTRA_test_fakefs)
CFLAGS_test_bigcard := -I../app/fake
# the launcher's exception-vector names (pure C; the linked table is checked by sbuild check_vectab)
EXTRA_test_lvec := ../launcher/lvecname.c
# the Aether rename (D9): the tilted orbit's extents, from cos/sin
EXTRA_test_istlgeom := -lm
# INTBACK issue timing (pure C sequencer; the launcher feeds it TVSTAT)
EXTRA_test_smpcwait := ../launcher/smpcwait.c
EXTRA_test_padfall := ../launcher/smpcwait.c
# the in-game reset stub against a fake register bank (IGR_HOST_TEST) and the IP check (pure C)
EXTRA_test_igr := ../launcher/igrstub.c ../launcher/igrcheck.c
EXTRA_test_cwx := ../launcher/cwxplan.c
# Kai's cheat method (the planner, the layout, the arming over simulated RAM)
EXTRA_test_chkai := ../launcher/chkai.c
# 0.2 (the JHL location sweep, emulator tier): the L1 harness launcher's sweep plan, OM_L1_HARNESS only
EXTRA_test_l1sweep := ../launcher/l1sweep.c ../launcher/chkai.c
CFLAGS_test_l1sweep := -DOM_L1_HARNESS
# the launcher's cheat editor model and the CHEATS.PAK rewrite
EXTRA_test_chedit := ../launcher/chedit.c ../launcher/chkai.c
CFLAGS_test_igr := -DIGR_HOST_TEST
# the same checks over the return's diagnostic build (sbuild.py --ret-diag)
EXTRA_test_igrcolours := $(EXTRA_test_igr)
CFLAGS_test_igrcolours := -DIGR_HOST_TEST -DOM_IGR_STAGE_COLOURS=1
# Astal (2026-11-23): SYS_EXECDMP's guard enters the stub only while it is intact, otherwise resets the console
EXTRA_test_igrguard := ../launcher/igrguard.c ../launcher/igrcheck.c
# IGRDIAG.TXT's line (igrdiag.c's pure part) and the IP's place in descriptors from the real cdparse
EXTRA_test_igrdiag := ../launcher/igrdiag.c ../launcher/igrcheck.c ../launcher/cdparse.c ../launcher/cue2desc.c
CFLAGS_test_igrdiag := -DOM_IGRD_HOST -Wno-error
CFLAGS_test_igrguard := -DIGR_HOST_TEST
# the direct SMPC SSHOFF against a fake register bank (SSHOFF_HOST_TEST) and the shared issue window
EXTRA_test_sshoff := ../launcher/sshoff.c ../launcher/smpcwait.c
CFLAGS_test_sshoff := -DSSHOFF_HOST_TEST
# hardware 2026-11-25 (MK II, step 1 address error): the loading screen's LOADBG.BIN reads, every s_read word-aligned
EXTRA_test_lgread := fake_satiator.c
# hardware 2026-11-27 (Aether 0.1: the eye stalled through the save swap): the launch's chances to pump it, over the real swap
EXTRA_test_lgpace := $(SDW) $(SWAP) ../launcher/lgread.c fake_bram.c fake_satiator.c
# a return's screen over the real swap. s_blg: the console's compiler puts a "_" before a C name; -pie: the test maps the
# console's addresses, where a fixed program's heap may lie
EXTRA_test_lreturn := $(EXTRA_test_pgsrun) $(addprefix ../launcher/,lswap.c lstep.c lreturn.c lorb.c lorbpage.c lpace.c vdp2txt.c)
CFLAGS_test_lreturn := -Wno-int-to-pointer-cast -Wno-pointer-to-int-cast -Wa,-I../.. -Ds_blg=_s_blg -Ds_blg_end=_s_blg_end \
                         -fPIE -pie
# the console setup file (setup.h): written only when the setup differs, through the real sd.c
EXTRA_test_setup := $(SDW) ../app/sd.c ../app/setupw.c fake_satiator.c
# CWX hardware debug (2026-11-23): cdblk.c's takes against a model of LIBCD's command gate and the CD block (fake_cdc.c)
# step-9 return hang (2026-12-10): the launcher's V-blank wait bounded on the FRC, TVSTAT and the FRC modelled
EXTRA_test_vbwait := ../launcher/vbwait.c
CFLAGS_test_vbwait := -DVBWAIT_HOST_TEST
EXTRA_test_cdtake := ../launcher/cdblk.c fake_cdc.c
CFLAGS_test_cdtake := -DCDBLK_HOST_TEST -DOM_CD_DIAG
# Aether Online (plan Task 5): the link glue against R11's real client over a fake UART (R11's saturn_io stub header)
# OM_GLUE_CAP_SEATS: a stand-in for the helper's bit (onglue.h: 0 there)
ONNET_TESTS := test_onnet test_onpoll test_onlinkroom test_oncount test_oninvite test_onremove test_onleave test_onload \
               test_onbrowse test_ondisc test_onmygames test_onplayergames
define onnet_test
EXTRA_$(1) := $$(GLUE) $$(addprefix ../app/,ongames.c onlobbyfill.c onpicker.c) ../../online/sbc.c ../../online/sbframe.c
CFLAGS_$(1) := $$(ONPARTS) -I../../online/helper/tests/stub -DOM_GLUE_CAP_SEATS=0x01000000u
endef
$(foreach t,$(ONNET_TESTS),$(eval $(call onnet_test,$(t))))
# Change game with a full card: the card's games by id (the real oncache.c) told to the helper and listed
$(eval $(call onnet_test,test_onfulllist))
EXTRA_test_onfulllist += ../app/oncache.c
# the adapter's own update between the modem and the call: the real onupdate.c and online/sb/p2upd.h under the real link and screens
$(eval $(call onnet_test,test_onupdate))
CFLAGS_test_onupdate += -DSB_P2LINK -DOM_TEST_UPDATE
# Aether Online (plan Task 7): its turn at the SMPC around saturn-io's real modem power-up (uart.h, the overlay's issue hook)
CFLAGS_test_onsmpc := -I../lib/saturn-io/include -Wno-unused-variable -Wno-unused-function
# hardware test 1 (2026-12-02, "No modem found"): saturn-io's modem open on a cold modem, the real net.c over a fake A-bus
EXTRA_test_onmodem := ../lib/saturn-io/src/net.c ../../online/linkheld.c
CFLAGS_test_onmodem := -DSATURN_UART_BUS_HOOKS -I../lib/saturn-io/include -I../lib/saturn-io/src -Wno-unused-variable -Wno-unused-function -Wno-unused-parameter
# a call nobody answers on, hung up at its own speed: onmodem.c's modem_drop over the same bus
EXTRA_test_linkdrop := ../app/onmodem.c ../lib/saturn-io/src/net.c ../../online/linkheld.c ../../online/nlc.c fake_console.c
CFLAGS_test_linkdrop := $(CFLAGS_test_onmodem) $(ONPARTS) -DTVSTAT=0u
# the reset's Start on the Online screens: the real pad reading over a scripted pad
EXTRA_test_padstart := ../ui/pad.c
CFLAGS_test_padstart := -Istub_sgl -I../ui
# the WiFi adapter on controller port 2 beside SGL's pad reading
CFLAGS_test_onport2 := -Istub $(ONPARTS) -DSB_P2LINK
# every register access of a call, in its order
EXTRA_test_modembus := $(EXTRA_test_linkdrop)
CFLAGS_test_modembus := $(CFLAGS_test_linkdrop) -DSATURN_UART_NO_SETTLE
# Aether Online's screens (tools/sbuild.py online_files)
ONVIEWS := $(filter-out ../views/onlinerow.c,$(wildcard ../views/on*.c))
# 2026-12-02 (the Online chip garbled after a popup or the saver): the real screens and popup slot layout over a VRAM model
EXTRA_test_chipvram := $(PGEOM) $(ONVIEWS) fake_screen.c
CFLAGS_test_chipvram := -I../pop -I../views -I../ui -Istub -Wno-enum-compare
# 2026-12-03 (the room's wait line, "carefully check spacing"): the real screens' room layouts and the Lobby's
# classic row, every quad and text box recorded
EXTRA_test_roomgeom := $(ONVIEWS) fake_screen.c
CFLAGS_test_roomgeom := -I../views -I../ui -Istub -Wno-enum-compare
# PR #12 review: the overlay's hint pair over the real ovdraw.c, rasterised only on a page, wait or map change
EXTRA_test_ovdraw := ../views/ovdraw.c fake_screen.c
CFLAGS_test_ovdraw := -I../views -I../ui -Istub -Wno-enum-compare
# a text's texture and the lists that draw it: the real uitext.c, VDP1 recorded
EXTRA_test_uitext := ../ui/uitext.c
CFLAGS_test_uitext := -I../ui -I../views -Istub -Wno-int-to-pointer-cast
CFLAGS_test_diagtitle := -I../pop
# the Online screens' texts over the real uitext.c, frame by frame
EXTRA_test_onsteady := $(ONVIEWS) ../ui/uitext.c fake_screen.c
CFLAGS_test_onsteady := -I../views -I../ui -Istub -Wno-enum-compare -Wno-int-to-pointer-cast
# Aether Online opened a second time: its screens' tables in the menu's work RAM hold what was left there
EXTRA_test_onagain := $(filter-out ../views/onpaint.c,$(ONVIEWS)) ../ui/uitext.c fake_screen.c
CFLAGS_test_onagain := -I../views -I../ui -Istub -Wno-enum-compare -Wno-int-to-pointer-cast
# a box over the connect screen: out of the eye's memory, in front of the eye
EXTRA_test_onconbox := $(filter-out ../views/onpaint.c,$(ONVIEWS)) ../ui/uitext.c fake_screen.c
# what a view leaves unset is never empty by luck (GitHub, 2026-12-31: the button bar drew its stack in one run and nothing in another)
CFLAGS_test_onconbox := -I../views -I../ui -Istub -Wno-enum-compare -Wno-int-to-pointer-cast -ftrivial-auto-var-init=pattern
# 2026-12-10: every Online screen's layout, each art shape (test_ongeom.c)
EXTRA_test_ongeom := $(ONVIEWS) fake_screen.c
CFLAGS_test_ongeom := -I../views -I../ui -Istub -Wno-enum-compare -fstack-protector-all
# hardware 2026-12-02 (the library's header kept AETHER over ONLINE): the header's wordmark by ONLINE.BIN's flags
CFLAGS_test_hdrmark := -I../views -I../ui -Istub
# a numbered beta build (tools/sbuild.py passes -DOM_BETA from manager/release/BETA)
CFLAGS_test_betatag := -DOM_BETA=7
CFLAGS_test_betatest := -DOM_BETA=8 -DOM_BETA_TEST

.PHONY: run clean FORCE $(TESTS)
run: $(addprefix $(GEN)/,$(TESTS)) compiles
	@set -e; for t in $(TESTS); do $(GEN)/$$t; done; echo "host-tests: $(words $(TESTS)) binaries passed"

# The console's own files, most of them in no test: they are only compiled, against stub_sgl/sgl.h, so a wrong call or a
# missing include shows here. Not main.c (SH-2 assembly) and the overlays' entries (32-bit addresses in their headers).
CONSOLE := $(filter-out ../app/main.c ../app/onnet.c ../pop/pmain.c ../pop/pdiag.c,$(wildcard ../app/*.c ../views/*.c ../ui/*.c ../pop/*.c))
compiles: $(addprefix compiles-,$(CONSOLE))
	@echo "compiles: $(words $(CONSOLE)) of the console's files"
$(addprefix compiles-,$(CONSOLE)): compiles-%:
	@$(CC) -std=gnu99 -fsyntax-only -w -Werror=implicit-function-declaration -Werror=incompatible-pointer-types \
	    -Werror=int-conversion -DOM_SV_POPUP -DSB_P2LINK -DSATURN_UART_BUS_HOOKS -Istub_sgl -I$(SRC) -I../app -I../views \
	    -I../ui -I../pop -I../launcher -I../lib/satiator -I../lib/saturn-io/include -I../lib/saturn-io/src \
	    -I../../online -I../../online/helper/tests/stub $*
.PHONY: compiles $(addprefix compiles-,$(CONSOLE))

$(GEN)/cases.inc: gen_cases.py $(wildcard ../../contract/fixtures/*.json) ../../tools/omsat/lnchhdr.py
	mkdir -p $(GEN)
	python3 gen_cases.py $@

$(GEN)/libupd_cases.inc: gen_libupd.py ../../contract/fixtures/scan_tree.json ../../contract/fixtures/discsets.json ../../contract/fixtures/tiny.games.db $(wildcard ../../tools/omsat/*.py)
	mkdir -p $(GEN)
	python3 gen_libupd.py $@
$(GEN)/test_libupd: $(GEN)/libupd_cases.inc

$(GEN)/pontiles.c $(GEN)/ponheroes.inc: ../../tools/omsat/pontiles.py $(wildcard ../../manager/VibeMenuCardManager.Core/Online/Art/*_folder.png)
	mkdir -p $(GEN)
	cd ../../tools && python3 -m omsat.pontiles --c $(abspath $(GEN))/pontiles.c --heroes $(abspath $(GEN))/ponheroes.inc
$(GEN)/test_ponbake: $(GEN)/pontiles.c $(GEN)/ponheroes.inc

# menu/src is compiled once for each set of -D and -f flags a test asks for: obj/<the flags>/
empty :=
space := $(empty) $(empty)
switches = $(filter -D% -f%,$(CFLAGS_$1))
objdir = $(GEN)/obj/$(or $(subst $(space),,$(subst =,_,$(call switches,$1))),plain)
objs = $(patsubst %.c,$(call objdir,$1)/%.o,$(notdir $2))
define src_rules
$1/%.o: $(SRC)/%.c
	@mkdir -p $$(@D)
	$$(CC) $$(CFLAGS) $2 -MD -MP -c -o $$@ $$<
$1/%.o: ../../online/%.c
	@mkdir -p $$(@D)
	$$(CC) $$(CFLAGS) $2 -MD -MP -c -o $$@ $$<
endef
tests_in = $(foreach t,$(TESTS),$(if $(filter $1,$(call objdir,$t)),$t))
$(foreach d,$(sort $(foreach t,$(TESTS),$(call objdir,$t))),$(eval $(call src_rules,$d,$(call switches,$(firstword $(call tests_in,$d))))))

# A test's own sources (EXTRA_) are compiled with it; $@.d lists every file they include (-M, not -MM: the stubs are
# <sgl.h>), so it is rebuilt when one changes (depcheck.sh)
own_srcs = $(filter-out $(SDW),$(filter %.c,$(EXTRA_$1)))
linked = $(call objs,$1,$(SRCS) $(filter $(SDW),$(EXTRA_$1)))
$(TESTS): %: $(GEN)/%
	$<

# kept: make would drop them as intermediate
.SECONDARY:
.SECONDEXPANSION:
$(GEN)/%: %.c $(GEN)/cases.inc $$(call linked,$$*) $$(call own_srcs,$$*) $$(if $$(wildcard $$@.d),,FORCE)
	$(CC) $(CFLAGS) $(CFLAGS_$*) -o $@ $< $(call linked,$*) $(call own_srcs,$*) $(filter-out %.c,$(EXTRA_$*))
	$(CC) $(CFLAGS) $(CFLAGS_$*) -M -MP -MT $@ $< $(call own_srcs,$*) > $@.d

-include $(wildcard $(GEN)/*.d $(GEN)/obj/*/*.d)
# a binary built before its .d existed is rebuilt once
FORCE:

clean:
	rm -rf $(GEN)
