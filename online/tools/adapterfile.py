"""The adapter block: what a game's disc needs so that its room program can start it on the WiFi adapter (mkdisc.py --adapter).

The game's hook stays the NetLink's, byte for byte. The block holds the link as a module (patches/common/p2mod) for RAM the
game leaves alone, and the 12 bytes that each of the hook's ls_rd, ls_wr and ls_sysres begin with instead: a jump into it. The
block is one of those in the disc's payload behind the room program (roomdisc.py), so it is in memory from the start and an
update of the room program keeps it. Without it, or with one for another match id, the room uses the NetLink as ever. A hook the game's IP holds is patched there. One in a file of its own (HOOK.BIN) gets a
second file on the disc right behind it, ADHOOK.BIN, and the patch is where the IP names the file (its LBA, size and CRC). One behind the game's first program is
patched by our launcher, which reads that program. The launcher also puts the module in place, as the last thing before the
game's own start: the common code at the head of every IP unpacks the logo at 0x06001000 and clears it. Layout: sb/p2file.h.

Everything is looked for by its bytes: a hook that is somewhere else, or twice, ends the build."""

import struct
import sys
import zlib
from collections import namedtuple
from pathlib import Path

import roomdisc

MAGIC, SPLIT, HOOKFILE = b"P2A1", b"P2A2", "ADHOOK.BIN"
READER = roomdisc.READER        # in a room program that reads the block (sb/p2file.c p2file_reads)
MAX = 6144                      # sb/p2file.h P2FILE_MAX
IP_ADDR, FIRST_READ, IP_LAST = 0x06002000, 0xF0, 0xDB8  # where the IP goes; its words for where the first file goes and for
                                # the last call before the game (sb/launch.c)
# The module's rings and link state (p2mod/build.sh): the far end of the second SH-2's first stack, which starts at 06001000 and grows down
STATE, STATE_END = 0x06000C00, 0x06000CC0
DIRECTORY = (0x06000CCC, 0x06000CD0)     # the menu leaves here where on the disc the game's files are, and the game's file library reads it
# What some IPs do first, after the launcher: they copy their own 88 bytes (this is how they begin) over the boot ROM's routine that *(0x06000260) names.
IP_COPY, IP_COPIED = bytes.fromhex("060002dc06000260"), (0x06000D00, 0x06000D58)     # the two addresses its code for it has, one behind the other
LAUNCHER, LAUNCHER_END = 0x00200000, 0x00202000 + MAX    # sb/launch.h LAUNCHER_FILE
PATCHES = Path(__file__).resolve().parent.parent / "patches"

# base, end: the RAM the game leaves free, where the module goes; padw: the
# hook's LS_PADW, for a visit as soon as a packet is written (0: none).
# Only a game whose pad request in a session is time-optimised (IREG1 08H) goes here: the module's visits run into the picture
# (p2hook.h LS_P2_LATE), and another request reads the pads there at once.
# idle, span: the game's own idle code; V-BLANK-IN visits when it interrupts that (common/p2hook.h LS_P2_SPAN), else only
# in every 4th field (a load); the helper takes a console silent for 1.5 s for one that was reset. span 0: at every one
# chain: the vector the hook puts itself in front of (common/ls_vbl.h ls_vbl_chain), 0 V-BLANK-IN, 1 V-BLANK-OUT
# own: ((vector, routine, the word with the one it displaced), ...), the hook's other chains, under names of their own
# after: V-BLANK-IN's visit comes behind the game's V-BLANK-OUT routine (LS_P2_AFTER). (the places where the main program writes the scroll, or its word
# for the frame change, then the interrupt that ends its wait for V-blank): for a game that writes it in V-blank, "in". One whose wait ends at
# V-BLANK-OUT would write it during the visit
# turns: LS_P2_TURNS, for a game whose long steps lose a picture to a visit: for that many fields after one, a visit in every other field at most
# lets: 1, a visit lets in every interrupt the program under it let in (LS_P2_LETS). For each game with others open than V-blank's two: the SCU offers
# one at a time, a lower one that waits for the visit's end keeps V-BLANK-OUT out as well, and NiGHTS then asked for its frame change too late
# (emulated; the SCU manual is silent, Sega's System Library guide, ST-162-R1, forbids to raise SR alone: p2hook.h LS_P2_LETS)
# inside: 1, the hook sends in V-BLANK-OUT, which comes in the middle of a visit (LS_P2_INSIDE)
# brief: 1, V-BLANK-IN that comes while a status read masks it is let in at once, no visit before it (LS_P2_BRIEF): for a game whose scroll came late by it
# clear: N, in V-blank a packet adds an exchange only before line N (LS_P2_CLEAR): for a game that asks for its frame change in V-BLANK-OUT
# ends: 1, with after, for a game that keeps V-BLANK-OUT shut: at the end of its pass up to three frames leave, and a pass that ends in V-blank's last
# lines waits for the picture (LS_P2_ENDS)
# full: 0, a full frame of the adapter's is all it has: no second one at once (LS_P2_FULL). For a game with two seats, for ever, and a bundle of one frame
# past: 1, with chain 0, for a hook whose chain only reads the modem there: V-BLANK-IN goes past it, straight to the game's routine (LS_P2_PAST)
# second: how far down the second SH-2's stack may come from 06001000, with a reserve: no piece below that reaches over it
# asks: (address, the long there, the long that comes there): the game's own pad request with 0AH, in a file that is not its first: 08H from the
# session's begin (LS_P2_ASK)
# until: the picture line at which a V-BLANK-IN visit is over whatever the adapter does; chunk: a frame's bytes, 16 or 8. 24 and 8 for a game
# with its own draw end routine, until it is shown that nothing waits for it
# movie: (symbol, offset) of the hook's byte that is not 0 while the movie player runs, and the game's two words that are not 0 while it waits for
# its frame change: no visit then, for the player clears a flag right after it and waits for the draw end to set it
# dense: 1, a session shows double density (TVMD bits 6-7: 3), where the line counter runs twice as high, or 240 lines (bits 4-5: 1)
# ask: 1, the hook's wait asks for the pads itself (common/lsnet.h ls_wait_leave), and with 0AH: the SMPC would read port 2 at once, maybe in a
# visit. 08H there, as the game's own request
# hang: a function of the hook that takes DTR off by the register's own address: it calls the module instead, which hangs up
# waits: 1, a packet waits for the next V-BLANK-IN (common/p2hook.h LS_P2_WAITS): for a game that steps every field and has no 2.3 ms to spare
# free: 1, it looks for V-blank itself, as its fades do: now and then a field without a visit (LS_P2_FREE; waits has it too)
# seen: a 16 bit word that the game's V-BLANK-IN routine sets when the main program waits for it, and V-BLANK-OUT's clears: no visit in such a field, for
# the word is set once and the wait would never end (LS_P2_SEEN). Or (the word, its bits that say so)
# port: ((address, the longs there, the longs that come there), ...) in the game's first file: writes of its own to port 2's registers, which would
# cut off a visit they come into; a wait that must see V-blank itself, while a visit may hide a short one (240 lines: 1.46 ms) from the main program
# code: ((function, offset, the longs there, the longs that come there), ...), the same in the hook
# pieces: ((start, end, the module's functions there), ...), at most four, for a game with no one place for the module: the ranges measured free in its
# play. The first is base and end, takes all the functions no other names, and the module's own words
# root: 1, its files are in the disc's root as well, so a piece may lie over the menu's note of its directory (DIRECTORY)
Game = namedtuple("Game", "base end padw until chunk idle span chain movie dense ask hang waits free port pieces code seen own asks root lets after turns inside brief second ends past full step clear", defaults=(100, 16, 0, 0, None, None, 0, 0, None, 0, 0, (), (), (), 0, (), None, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0))
GAMES = {
    # pad requests in a session: IREG1 08H in 26,486 of 26,486; the slave's stack is at 0x06009BEC (emulated)
    "bomberman": Game(0x06001010, 0x06001C00, 1, 100, 16, 0x06006000, 0x1400, movie=("G", 12, 0x060BB92C)),
    "cotton-boomerang": Game(0x06001010, 0x06001C00, 2, 100, 16, 0x060370D8, 0x7390),    # its draw end routine writes a colour, no flag; no dense: double density is only in
    # its menus, and there every line limit comes sooner, never later: no visit was cut in 3,315
    "dodonpachi": Game(0x06001010, 0x06001C00, 2, 48, 16, 0x06001010, 0x369C, brief=1),    # the module's status read, the hook's own reads in SGL's
    # wait, and that wait; nothing of the game's runs in between. 48: one exchange, a second came out of the step's time (159 fields lost, 43, 27; emulated)
    "fire-pro-s": Game(0x06001010, 0x06001C00, 2, 38, lets=1, chain=0, brief=1),    # 38: one exchange. Its packet is written in the middle of the first
    # one and the second follows at once, 33 lines more; a wait in V-BLANK-OUT cut 120 of those, 52 bytes queued (emulated). The second SH-2's stack came down to 0x06000E30 (emulated)
    # idle, span: its wait for the next frame, which mixes its random numbers. pieces: with that the module is too long for one place
    "battle-garegga": Game(0x06001010, 0x06001C00, 2, idle=0x0601BAE2, span=0x1C, dense=1, waits=1, after=(0x0601B888, "in"), turns=240, pieces=((0x06001010, 0x06001C00, ()),
         (0x06000D58, 0x06000F90, ("p2_off", "ls_p2_end", "ls_p2_begin", "ls_p2_vec1", "ls_p2_at", "p2_begin", "p2m_sysres_c")))),
    "decathlete": Game(0x06001010, 0x06001C00, 2, lets=1, dense=1, waits=1, brief=1),
    "fighting-vipers": Game(0x06001010, 0x06001C00, 2, lets=1, dense=1, waits=1),
    # idle, span: SGL's wait for the next frame (slSynch) with the routine it calls in there. A step that ends in V-blank has to be there before
    # V-BLANK-OUT, or it lasts a field longer. pieces: with that the module is too long for one place
    "guardian-force": Game(0x06001010, 0x06001C00, 2, idle=0x060103F0, span=0x52C, dense=1, waits=1, pieces=((0x06001010, 0x06001C00, ()),
         (0x06000D58, 0x06000F90, ("p2_off", "ls_p2_end", "ls_p2_begin", "ls_p2_vec1", "ls_p2_at")))),
    "radiant-silvergun": Game(0x06001010, 0x06001C00, 2, dense=1, waits=1),
    # until 24: a movie flag, 0x0604F218, is set in the picture; the draw end comes 19.8 ms after it
    # idle, span: its wait for the next frame; the character choice ends its steps in V-blank. pieces: with that the module is too long for one place
    "cho-aniki": Game(0x06001010, 0x06001C00, 2, 24, 8, idle=0x06012808, span=0xC, chain=1, dense=1, waits=1, pieces=((0x06001010, 0x06001C00, ()),
         (0x06000D58, 0x06000F90, ("p2_off", "ls_p2_end", "ls_p2_begin", "ls_p2_vec1", "ls_p2_at")))),
    # its wait for the picture has to see V-blank, 1.46 ms in 240 lines, and a visit hides it: the game's wait and the hook's look at the
    # finished picture first now. past: it asks for the erase of its picture's upper part in V-BLANK-IN. Over the adapter the hook's read before it took
    # that a line further, too late for the VDP1: an old scene stayed there (emulated)
    "die-hard": Game(0x06001010, 0x06001C00, 2, lets=1, chain=0, past=1, dense=1, waits=1, port=((0x06029E40,
         "DC11A001243277016260222889FBA001645374016060880189FB2C4260E088018FF23D4C",
         "DC11243260E06260222889076453606020088FFC74012C42AFF43D4C88018FF177010009"),), code=(("hook_wait", 0x24,
         "E100627022288F03E200AFFA710172016070880189FB2622312C603088018BF0",
         "E1006030627022288907E200607020088FFC72012622AFF4312C88018FF17101"),)),
    # port: the light gun's V-BLANK-OUT routine (0x06046D70) sets IOSEL, DDR2 and PDR2 in every field, and its start (0x060476A0) the external
    # latch, with which a read of EXTEN latches no line
    # no lets: where it steps every field, a packet of 9 bytes needs two exchanges in each. With lets the first ends 16 lines later, the step then
    # sends below LS_P2_LAST, the second is left out, 55 bytes queue up and 60 steps take 63 fields (without: 60, as over the NetLink; emulated)
    "manx-tt": Game(0x06001010, 0x06001C00, 4, 24, 8, dense=1, waits=1, port=((0x06046D9C, "2B90D15B", "0009D15B"), (0x06046DA4, "D15A2190",
         "D15A0009"), (0x06046DA8, "D15A2120", "D15A0009"), (0x060476BC, "00090202", "00090002"),)),
    # pieces: the main stack came down to 0x06001BE8, and a visit takes 250 bytes more
    "nights": Game(0x06001010, 0x06001A80, 4, 24, 8, lets=1, dense=1, root=1, waits=1, pieces=((0x06001010, 0x06001A80, ()), (0x06000CC0, 0x06000D00,
         ("p2m_sysres_c", )), (0x06000D58, 0x06000FE0, ("ls_p2_end", "p2_off", "ls_p2_begin", "ls_p2_vec1", "p2m_wr_c", )))),
    # seen: set by its V-BLANK-IN routine (0x0600FF58), cleared by V-BLANK-OUT's (0x06010020), waited for at 0x0600F0CE
    "street-fighter-alpha": Game(0x06001010, 0x06001C00, 2, 24, 8, dense=1, seen=0x060391E6, waits=1),
    # The next seven: 0x06000C08-0x06000CC0 and 0x06001010-0x06001C00 stayed whole in one play each over the NetLink, two emulated consoles, 6,504
    # to 18,001 steps; Street Racer, Virtua Racing, Sexy Parodius, Batsugun and Elevator Action had values changed from outside to get far. NOT
    # MEASURED: a play with the adapter, the pads' requests, the time a visit takes from the game, the draw end: 24 and 8 until then
    # until 38: 240 lines, and its own V-BLANK-IN routine takes up to 1.06 ms: a visit over at line 24 was cut off before the end of a whole exchange
    "street-racer": Game(0x06001010, 0x06001C00, 2, 38, 8, lets=1, dense=1, waits=1, inside=1),      # inside: its movies step there
    # lets: it asks for status and pads at once and tells the two answers apart by counting them from one V-BLANK-OUT to the next. A visit held the
    # first up past V-BLANK-OUT, and the game took the status for its pads
    "virtua-racing": Game(0x06001010, 0x06001C00, 4, 24, 8, dense=1, waits=1, lets=1, brief=1),
    "puzzle-fighter": Game(0x06001010, 0x06001C00, 2, 24, 8, dense=1, waits=1),
    # The four with after: their picture was broken over the adapter. 130: the visit
    # begins behind the game's V-BLANK-OUT routine, at line 45 to 55 in Sexy Parodius, and there is time for a second one while bytes wait
    "sexy-parodius": Game(0x06001010, 0x06001C00, 2, 130, 8, dense=1, waits=1, after=(0x0601D8AC, "in")),
    "salamander": Game(0x06001010, 0x06001C00, 2, 130, 8, dense=1, waits=1, after=(0x0020636C, 0x06017858, 0x06016BE0, 0x06003188, "in")),     # its menu and its three games
    "batsugun": Game(0x06001010, 0x06001C00, 2, 130, 8, dense=1, waits=1, after=(0x06021624, 0x06021914, "in"), own=((1, "hook_isr", "hook_isr_orig"),)),
    # it counts lines with the H-BLANK interrupt for the light of a dark floor, and keeps V-BLANK-OUT shut: its visits come at the end of its pass, at
    # the main program's level, and that interrupt gets in
    "elevator-action": Game(0x06001010, 0x06001C00, 2, 159, 8, dense=1, waits=1, after=(0x060073C8, "in"), ends=1),
    # its step runs in V-BLANK-OUT, which comes in the middle of a visit, and other interrupts are open under it. Every console has the 4 MB
    # RAM cartridge in the slot. Played over the adapter: two rooms of two, 3,607 and 3,617 steps (emulated)
    "xmen-vs-street-fighter": Game(0x06001010, 0x06001C00, 2, 24, 8, dense=1, waits=1, lets=1, inside=1),
    # The next six: NOT MEASURED at all, no image is here yet: neither whether the game leaves the module's place alone, nor a play with the adapter
    "daytona": Game(0x06001010, 0x06001C00, 4, 24, 8, dense=1, waits=1),
    # until 38 in the next two: 240 lines, and the game's V-BLANK-IN routine lasts to line 249 and 252: a whole frame is not over at line 24
    "puyo-puyo-sun": Game(0x06001010, 0x06001C00, 2, 38, 8, dense=1, waits=1, brief=1),
    "puzzle-bobble-3": Game(0x06001010, 0x06001C00, 2, 38, 8, dense=1, waits=1, brief=1),
    # a scrolling picture of the story sets an H-BLANK interrupt: a visit at V-BLANK-IN's level that goes on into the picture would hold it up
    "shadows-of-the-tusk": Game(0x06001010, 0x06001C00, 2, 24, 8, dense=1, waits=1),
    "virtua-fighter-remix": Game(0x06001010, 0x06001C00, 2, 24, 8, dense=1, waits=1),
    "worldwide-soccer-98": Game(0x06001010, 0x06001C00, 2, 24, 8, dense=1, waits=1),
    # idle, span: SGL's wait for the next frame (slSynch) with the routine it calls in there. A step that ends in V-blank has to be there before
    # V-BLANK-OUT, or it lasts a field longer. pieces: with that the module is too long for one place
    "blast-chamber": Game(0x06001010, 0x06001C00, 2, idle=0x0600D3D8, span=0x4E4, dense=1, waits=1, pieces=((0x06001010, 0x06001C00, ()),
         (0x06000D58, 0x06000F90, ("p2_off", "ls_p2_end", "ls_p2_begin", "ls_p2_vec1", "ls_p2_at")))),
    "megamix": Game(0x06001010, 0x06001C00, 2, lets=1, dense=1, waits=1),
    # after: here the main program's word for the frame change, not a scroll: its loops start when V-BLANK-IN is done and tell V-BLANK-OUT to
    # change (4 in 0x060AA801). Behind a visit that lasts into the picture they come too late, and every second frame was not shown (emulated)
    "sega-rally": Game(0x06001010, 0x06001C00, 4, dense=1, waits=1, brief=1, after=(0x060131A2, 0x0601416E, 0x060164A2, 0x06016596, 0x0601B2A2, 0x06025932,
                       0x0602639A, 0x06026B1E, 0x06029198, 0x06029820, 0x0602A508, "in")),
    "virtua-fighter-2": Game(0x06001010, 0x06001C00, 2, lets=1, dense=1, waits=1),
    "virtual-on": Game(0x06001010, 0x06001C00, 2, lets=1, dense=1, waits=1),
    # lets: the SMPC's answer comes in during a visit, and while it waits V-BLANK-OUT does too
    "winter-heat": Game(0x06001010, 0x06001C00, 2, dense=1, waits=1, lets=1, brief=1),
    # port: the title computes its fire for 14 ms of every field. In 240 lines a visit ends 0.9 ms after V-BLANK-OUT, where the step begins, and
    # the title ran at half speed. The fire's inner loop (0x06016AAC) with 27 instructions a point instead of 31; it writes the same bytes
    "death-tank": Game(0x06001010, 0x06001C00, 2, dense=1, waits=1, port=((0x06016AA8,
         "645334DCD21A605363406123062C7101071C633C666C677C7202336C012C337C611C331C23388D07430973FF43118900E3002430D00F05347801740138A78FE175017901", "645334DCD21A325C634066246724633C666C677C6120336C337C611C331C23388D07430973FF43118900E3002430D01105347801740172FF38A78FE57501000900097901"),)),
    # pieces: the game writes all over 0x06001010-0x06001C00 while it loads. The retail disc's network library's place is free, but for the hook,
    # the session's save at 0x06004800-0x060052EB and the stack, which comes down to 0x06006158 in a level load
    # free: its fades wait 64 times to see V-blank, and a slow adapter's visits would hide it every time
    "duke-nukem-3d": Game(0x060052F0, 0x06005B00, 0, dense=1, free=1, pieces=((0x060052F0, 0x06005B00, ()), (0x06004190, 0x06004800,
         ("p2_visit", "p2m_rd_c", "p2m_wr_c", )))),
    # behind the hook: the main stack comes down to 0x06001BB4. code: the hook clears all RAM behind itself as it starts, but for the module
    "astal": Game(0x060F9000, 0x060FA000, 2, lets=1, dense=1, waits=1, code=(("hook_boot", 0x170, "060F5F80",
         "{p2m_zero}"),)),    # its hook clears all behind itself at the start
    # pieces: the two consoles' stacks leave less than one module's room in any one place. seen: the frame countdown is below 0, and the main
    # program has to leave its wait (0x060068D8) before V-BLANK-OUT, or the next frame lasts two fields longer
    # step: in the scene 7, play, the step's exchange comes in the frame wait, whose loop is the module's (code)
    "burning-rangers": Game(0x06001010, 0x06001680, 4, 24, 16, dense=1, root=1, waits=1, step=7, port=((0x06007190, "D2332250", "D2330009"),), seen=(0x060FFC02, 0x80),
         pieces=((0x06001010, 0x06001680, ()), (0x06000CC0, 0x06000D00, ("p2m_sysres_c", )), (0x06000D58, 0x06000F00, ("ls_p2_end", "p2m_wr_c",
         "ls_p2_at")), (0x060D30F4, 0x060D3600, ("p2_visit", "p2_bits", "p2_left", "p2_crc1"))),
         code=(("hook_wait", 0x24, "6120411189FCE000", "420B00090009E000"), ("hook_wait", 0x17C, "060FFC03", "{p2m_wait}"))),
    # pieces: in play something writes 0x06001BD0-0x06001BF7 and 0x06000F90-0x06000FDF, and the IP 0x06000D00-0x06000D57 at its start
    # code: the hook has no ls_rd and ls_wr of its own, so each place that touches the modem is named. Those in its second part, which the
    # game's program brings along, are put right by the new ls_lsr
    # second: its picture unpacker is a chain of 15 routines, each calling the one before: down to 0x06000F84, and 124 bytes for an interrupt and what
    # was not seen. 0x06003EB0: behind the hook in the IP, in front of its mailbox
    # 0x06001A00: the main stack came down to 0x06001A84 in play with a visit in it
    "guardian-heroes": Game(0x06001010, 0x06001A00, 2, 24, 8, dense=1, root=1, waits=1, inside=1, second=0x06000F00, pieces=((0x06001010, 0x06001A00, ()),
         (0x06000CC0, 0x06000D00, ("p2m_sysres_c", )), (0x06000D58, 0x06000F00, ("p2_off", "ls_p2_begin", "ls_p2_vec1", "ls_p2_at", "p2_begin", "p2_chk")),
         (0x06003EB0, 0x06003FF8, ("p2m_wr_c", "p2_left"))), code=(("ls_lsr", 0x0,
         "D210E600D110632060332160C8028D11643CD30ED50E853C670377016073813C60638036E700632060332170C8018B0391062419000B604363502160AFF30009",
         "D1086212D00832008B09D008210271B4D0072102D0071101D107D0082102D103412BE4140600313025895019{p2m_rd}4D0BE418C880E00006002FC48032E008"),
         ("ls_out", 0x0, "D104655CD004E2002150D1042120402B0009000925895001", "4F222F46655CD003400B6453D00264F6402B4F26{p2m_wr}"),
         ("ls_send", 0x54, "D223E45AD9232210E200D12321208483", "D223420B6413E45AD922000900098483"), ("ls_send", 0xB0, "2210E200D10D2120",
         "420B641300090009"), ("ls_send", 0xE4, "25895001", "{p2m_wr}"), ("ls_rx", 0x38, "6D10D16B69DC2120", "410BE4006D0E69DC"),
         ("ls_rx", 0x1E4, "25895001", "{p2m_rd}"), ("hook_ovl", 0x88, "D22060702230C801", "D220470BE414C801"), ("hook_ovl", 0xB8,
         "671364502260AFE4", "6713470BE400AFE4"), ("hook_ovl", 0x104, "25895015", "{p2m_rd}"),)),
    # own: its V-BLANK-IN routine, set anew at every load of the game's
    # code: no read of the modem in V-BLANK-OUT, before the game's routine asks for the frame change there: over the adapter it took a line more, the VDP1
    # had looked already, and 1,788 of 1,872 frames came a field late (emulated; now as over the NetLink). V-BLANK-IN and the hook's wait read too
    "keriotosse": Game(0x06001010, 0x06001C00, 2, lets=1, chain=1, dense=1, waits=1, brief=1, own=((0, "ker_vbl_isr", "ker_vbl_orig"),),
         code=(("ls_vbl_core", 0x30, "D108410B", "00090009"),)),
    # ask: the hook's wait on leaving asks for the pads with 0AH
    "legend-of-oasis": Game(0x06001010, 0x06001C00, 2, lets=1, dense=1, ask=1, waits=1),
    # pieces: with a visit the main stack comes down to 0x06001BD6 or lower. 0x0603C574-0x0603C83B is the tail of the game's table of 256
    # interrupt routines, of which it sets 64, 65, 71 and 77 alone. The first piece ends where the second processor's stack was lowest
    "sonic-r": Game(0x06001020, 0x060016B0, 2, 24, 8, lets=1, dense=1, root=1, waits=1, pieces=((0x06001020, 0x060016B0, ()), (0x0603C574, 0x0603C83C,
         ("p2m_sysres_c", "p2m_rd_c", "p2m_wr_c")), (0x06000D58, 0x06000FC0, ("ls_p2_begin", "ls_p2_isr_c", "ls_p2_vblank", "ls_p2_room",
         "ls_p2_line", "ls_p2_at")), (0x06001800, 0x06001A80, ("p2_begin", "p2_left", "p2_rd", "p2_wr", "p2_pump*", "ls_p2_end", "p2_off",
         "ls_p2_vec1")))),
    # asks: the game's one pad request, in 0BOOT.DAT. until 24: with 100 the module would be 28 bytes too long for its place
    # clear: an exchange is 23 lines at most (emulated), and a quarter more is kept for a slower adapter (assumed); V-BLANK-OUT is in line 262
    "three-dirty-dwarves": Game(0x06001010, 0x06001C00, 2, 24, 8, chain=1, dense=1, waits=1, asks=(0x0602EB48, 0xE10A2210, 0xE1082210), clear=233),
    # padw 12: a packet carries twelve bytes. idle, span: its two waits, 0x06004628 and 0x06004670; two visits take 6.7 ms, and a step that has
    # much to do got a third picture. own: its V-BLANK-IN routine. asks: its request, in 1.BIN
    "warcraft-ii": Game(0x06001010, 0x06001C00, 12, full=0, idle=0x06004628, span=0x68, chain=1, dense=1, hang="xb_hangup_modem", waits=1, inside=1,
         pieces=((0x06001010, 0x06001C00, ()), (0x06000CD0, 0x06000F60, ("p2m_sysres_c", "ls_p2_end", "p2_off", "p2_begin", "ls_p2_begin",
         "ls_p2_vec1", "ls_p2_room", "ls_p2_vblank"))), own=((0, "xb_vbl_isr", "xb_vbl_orig"),), asks=(0x0604AA24, 0xE10A2210, 0xE1082210)),
}


def direct(g):
    """Does the hook call the module's p2m_rd or p2m_wr itself?"""
    return "{p2m_rd}" in str(g.code) or "{p2m_wr}" in str(g.code)


def behind_out(name, g):
    """A visit behind V-BLANK-OUT is for a game that has been read: nothing else says that its scroll is written by then."""
    try:
        *at, ends = g.after
    except TypeError:
        raise SystemExit("%s: after= names the place of the scroll's write and the interrupt that ends the wait before it" % name)
    if not at or not all(0x06003000 <= a < 0x06100000 or 0x00200000 <= a < 0x00300000 for a in at):
        raise SystemExit("%s: the scroll's write is not in the game's memory" % name)
    if ends != "in":
        raise SystemExit("%s: its wait ends at V-BLANK-OUT: a visit there comes before the scroll's write" % name)
    if g.movie:
        raise SystemExit("%s: its movie waits for a draw end's flag that is cleared after V-BLANK-OUT" % name)
    if g.until < 100:       # behind the game's routine it may begin at line 55, and it takes 35 lines: one that is cut each time leaves the ring full
        raise SystemExit("%s: a visit that begins behind V-BLANK-OUT does not end before line %d" % (name, g.until))


def flags(name):
    """What patches/common/p2mod/build.sh builds this game's module with: its address, then the compiler's defines."""
    g = GAMES[name]
    out = [("LS_P2_PADW", g.padw), ("LS_P2_UNTIL", g.until), ("P2_CHUNK", g.chunk), ("LS_P2_IDLE", g.idle), ("LS_P2_SPAN", g.span)]
    if g.movie:
        out.append(("LS_P2_CHANGE", g.movie[2]))
    if g.dense:
        out.append(("LS_P2_DENSE", 1))
    if g.free:
        out.append(("LS_P2_FREE", 1))
    if g.waits:
        out.append(("LS_P2_WAITS", 1))
    if g.seen:
        seen, bits = g.seen if isinstance(g.seen, tuple) else (g.seen, 0)
        out += [("LS_P2_SEEN", seen)] + ([("LS_P2_SEEN_BITS", bits)] if bits else [])
    if g.lets:
        out.append(("LS_P2_LETS", 1))
    if g.after:
        behind_out(name, g)
        out.append(("LS_P2_AFTER", 1))
    if g.turns:
        out.append(("LS_P2_TURNS", g.turns))
    if g.inside:
        out.append(("LS_P2_INSIDE", 1))
    if g.brief:
        out.append(("LS_P2_BRIEF", 1))
    if g.ends:
        out.append(("LS_P2_ENDS", 1))
    if not g.full:
        out.append(("LS_P2_FULL", 0))
    if g.step:
        out.append(("LS_P2_STEP", g.step))
    if g.clear:
        out.append(("LS_P2_CLEAR", g.clear))
    if g.past:
        if g.chain != 0:
            raise SystemExit("%s: past= is for a hook that chains itself into V-BLANK-IN" % name)
        out.append(("LS_P2_PAST", 1))
    if g.asks:
        out += zip(("LS_P2_ASK", "LS_P2_ASK_WAS", "LS_P2_ASK_NEW"), g.asks)
    if g.hang:
        out.append(("LS_P2_HANG", 1))
    if direct(g):
        out.append(("LS_P2_DIRECT", 1))
    if "{p2m_zero}" in str(g.code):
        out += [("LS_P2_ZERO", g.base), ("LS_P2_ZERO_N", g.end - g.base)]
    if g.pieces:
        out.append(("P2_PIECES", len(g.pieces)))
    return " ".join(["0x%08X" % g.base] + (["-ffunction-sections"] if g.pieces else []) + ["-D%s=%s" % (k, v if v < 256 else "0x%08X" % v) for k, v in out])


def script(name):
    """The linker script of a module in pieces, for build.sh; "" for one in one place (p2mod.ld)."""
    g = GAMES[name]
    if not g.pieces:
        return ""
    if len(g.pieces) > 4 or g.pieces[0][:2] != (g.base, g.end) or len(g.pieces) < 2:
        raise SystemExit("%s: two to four pieces, base and end the first" % name)
    if g.second and any(lo < 0x06001000 and hi > g.second for lo, hi, _ in g.pieces):
        raise SystemExit("%s: a piece reaches into the second SH-2's stack, which may come down to 0x%08X" % (name, g.second))
    named = "".join("    .p%d 0x%08X : { %s . = ALIGN(4); }\n    ASSERT(ADDR(.p%d) + SIZEOF(.p%d) <= 0x%08X, \"piece %d is too long\")\n" % (
        i, lo, " ".join("KEEP(*(.text.%s))" % f for f in names), i, i, hi, i) for i, (lo, hi, names) in enumerate(g.pieces) if i)
    return ("ENTRY(_p2m_rd)\nSECTIONS\n{\n    .state 0x%08X (NOLOAD) : { *(.state) }\n    ASSERT(SIZEOF(.state) <= 0x%X, \"STATE_END\")\n" % (STATE, STATE_END - STATE) +
            named + "    .p0 0x%08X : { *(.text .text.*) *(.rodata*) *(.data*) *(.bss*) *(COMMON) . = ALIGN(4); }\n" % g.base +
            "    ASSERT(ADDR(.p0) + SIZEOF(.p0) <= 0x%08X, \"piece 0 is too long\")\n    /DISCARD/ : { *(.comment) *(.eh_frame*) }\n}\n" % g.end)


def clear_of_first(to, first, pieces):
    """The first file, read to the address to, leaves the launcher, the state and the pieces their places. The launcher writes the pieces
    behind that read: one may lie in the file where that has nothing but zeros."""
    for lo, hi, may in [(LAUNCHER, LAUNCHER_END, 0), (STATE, STATE_END, 0)] + [(at, at + len(code), 1) for at, code in pieces]:
        if to < hi and to + len(first) > lo and not (may and to <= lo and hi <= to + len(first) and not any(first[lo - to:hi - to])):
            raise SystemExit("the game's first file is read over the launcher or the module")


def symbols(path):
    out = {}
    for line in Path(path).read_text().splitlines():
        v, _, name = line.split(None, 2)
        out[name.lstrip("_")] = int(v, 16)
    return out


RTS = bytes.fromhex("000B0009")    # rts; nop


def sealed(block):
    """The block with its check: zlib's CRC-32 of all behind it, 0 as 1 (the room's sbc_disc_id)."""
    return block[:12] + struct.pack(">I", zlib.crc32(block[16:]) or 1) + block[16:]


def jump(to):
    """mov.l r0,@-r15; mov.l @(4,pc),r0; jmp @r0; nop; the address: 12 bytes for a place that is a multiple of 4."""
    return bytes.fromhex("2F06D001402B0009") + struct.pack(">I", to)


def once(data, what, name):
    at = data.find(what)
    if at < 0 or data.find(what, at + 1) >= 0:
        raise SystemExit("the hook's %s is %s" % (name, "not where the adapter's jump can go" if at < 0 else "there twice"))
    if at % 4:
        raise SystemExit("the hook's %s is not at a multiple of 4" % name)
    return at


def code_at(elf, at, n):
    """n bytes at the address at, from a 32-bit big-endian ELF's sections; None: in none."""
    table, = struct.unpack_from(">I", elf, 32)
    for i in range(struct.unpack_from(">H", elf, 48)[0]):
        _, kind, flags, addr, off, size = struct.unpack_from(">6I", elf, table + 40 * i)
        if kind == 1 and flags & 2 and addr <= at and at + n <= addr + size:
            return elf[off + at - addr:off + at - addr + n]
    return None


def hook_places(hook_bin, sym, inline=False):
    """{ls_rd, ls_wr, ls_sysres (and cdf_line, when it is there): (address, its first 24 bytes)} out of a built hook, by its
    hook.elf: an address does not say where in hook.bin a part of it is. inline: a hook without ls_rd and ls_wr, whose places GAMES names
    one by one."""
    elf, out = Path(hook_bin).with_suffix(".elf").read_bytes(), {}
    for f in (() if inline else ("ls_rd", "ls_wr")) + ("ls_sysres",) + (("cdf_line",) if "cdf_line" in sym else ()):
        if f not in sym:
            raise SystemExit("the hook has no %s of its own" % f)
        code = code_at(elf, sym[f], 24)
        if code is None:
            raise SystemExit("%s is not in the hook's image" % f)
        out[f] = sym[f], code
    return out


def check_places(patches, lo, size, what):
    """SystemExit when a patch (address, what is there, what comes there) is not inside the size bytes at lo, or two of them
    overlap: the room and the launcher write where the block says."""
    end = 0
    for at, old, new in sorted(patches):
        if at % 4 or not old or len(old) % 4 or len(old) != len(new):
            raise SystemExit("the patch at %08X is not in whole longs" % at)
        if at < lo or at + len(old) > lo + size:
            raise SystemExit("the patch at %08X is outside %s" % (at, what))
        if at < end:
            raise SystemExit("the patch at %08X overlaps the one before it" % at)
        end = at + len(old)


def apart(pieces, patches=()):
    """SystemExit when two of the module's pieces (address, bytes) overlap, or one of them and a patch. The room asks the same (sb/p2file.c)."""
    for i, (at, code) in enumerate(pieces):
        for to, n in [(a, len(c)) for a, c in pieces[:i]] + [(p[0], len(p[1])) for p in patches]:
            if at < to + n and to < at + len(code):
                raise SystemExit("the module's piece at %08X lies over %08X" % (at, to))


def words_at(elf, value):
    """The addresses of all words of this value in the image."""
    table, out = struct.unpack_from(">I", elf, 32)[0], []
    for i in range(struct.unpack_from(">H", elf, 48)[0]):
        _, kind, flags, addr, off, size = struct.unpack_from(">6I", elf, table + 40 * i)
        if kind == 1 and flags & 2:
            out += [addr + a for a in range(0, size - 3, 4) if struct.unpack_from(">I", elf, off + a)[0] == value]
    return out


ASKS = bytes.fromhex("8032E00A")    # mov.b r0,@(2,r3); mov #10,r0
DTR = 0x25895011                    # the modem's MCR
DROPS = bytes.fromhex("6030C9FE2300")       # mov.b @r3,r0; and #-2,r0; mov.b r0,@r3: all registers but r0 are used after it


def own_patches(elf, sym, game, module):
    """[(the 24 bytes from 8 before a long, the long that comes there)] for what the hook does beside ls_rd, ls_wr and ls_sysres."""
    out, ends = [], sorted(set(sym.values()))

    def long_in(name, what, size=4):
        """The one place of these bytes in the function, as a multiple of 4."""
        if name not in sym:
            raise SystemExit("the hook has no %s of its own" % name)
        at = sym[name]
        code = code_at(elf, at, min([v for v in ends if v > at] or [at + 0x200]) - at)
        if code is None or code.count(what) != 1 or (at + code.find(what)) % 4:
            raise SystemExit("%s is not as the adapter's patch expects" % name)
        return at + code.find(what)

    for name, off, old, new in game.code:
        for entry in ("p2m_rd", "p2m_wr"):              # "{p2m_rd}" in what comes there: the module's address of it
            if "{%s}" % entry in new:
                new = new.replace("{%s}" % entry, "%08X" % module[entry + "0"])      # called without the jump: with its r0 of its own
        if "{p2m_zero}" in new:                         # the hook's zero() clears the module's place: the module's own in its stead
            new = new.replace("{p2m_zero}", "%08X" % module["p2m_zero"])
        if "{p2m_wait}" in new:                         # the hook's loop in the frame wait: the module's
            new = new.replace("{p2m_wait}", "%08X" % module["p2m_wait"])
        old, new, at = bytes.fromhex(old), bytes.fromhex(new), sym.get(name, 0) + off
        if name not in sym or at % 4 or not old or len(old) % 4 or len(old) != len(new) or code_at(elf, at, len(old)) != old:
            raise SystemExit("%s + %X is not as the adapter's patch expects" % (name, off))
        out += [(code_at(elf, at + k - 8, 24), new[k:k + 4]) for k in range(0, len(old), 4) if old[k:k + 4] != new[k:k + 4]]
    if game.ask:
        at = long_in("ls_wait_leave", ASKS)
        out.append((code_at(elf, at - 8, 24), ASKS[:3] + b"\x08"))
    if game.hang:
        at, lit = long_in(game.hang, DROPS), long_in(game.hang, struct.pack(">I", DTR))
        load = code_at(elf, at - 2, 2)      # mov.l @(d,pc),r3: this very literal
        if load[0] != 0xD3 or (at - 2 & ~3) + 4 + 4 * load[1] != lit:
            raise SystemExit("%s is not as the adapter's patch expects" % game.hang)
        out += [(code_at(elf, at - 8, 24), bytes.fromhex("430B0009")),          # jsr @r3; nop
                (code_at(elf, at - 4, 24), b"\0\x09" + code_at(elf, at + 6, 2)),
                (code_at(elf, lit - 8, 24), struct.pack(">I", module["p2m_hang"]))]
    return out


class Adapter:
    """The files for one disc. hook: patches/<game>/build/hook.bin, its hook.sym beside it."""

    def __init__(self, hook, ip, hookfile=None, first=None):
        """ip: the game's IP as it is on the disc; hookfile: (lba, bytes) of its HOOK.BIN, when it has one;
        first: the game directory's first file."""
        hook = Path(hook)
        name = hook.resolve().parent.parent.name
        if name not in GAMES:
            raise SystemExit("%s: not made for the adapter yet (adapterfile.py GAMES)" % name)
        self.game = GAMES[name]
        build = PATCHES / "common/p2mod/build" / name
        if not (build / "p2mod.bin").is_file():
            raise SystemExit("run patches/common/p2mod/build.sh %s" % name)
        if (build / "p2mod.flags").read_text().strip() != flags(name):
            raise SystemExit("%s: its module was built for other values than GAMES has: run patches/common/p2mod/build.sh %s" % (name, name))
        if self.game.pieces and (build / "p2mod.ld").read_text() != script(name):
            raise SystemExit("%s: its module was built for other pieces than GAMES has: run patches/common/p2mod/build.sh %s" % (name, name))
        m = symbols(build / "p2mod.sym")
        module = bytearray((build / ("p2mod.0" if self.game.pieces else "p2mod.bin")).read_bytes())     # with the module's words
        for f in ("p2m_rd", "p2m_wr") if direct(self.game) else ():        # bra to the entry; mov.l r0,@-r15
            at = m[f + "0"]
            if module[at - self.game.base:][:4] != struct.pack(">2H", 0xA000 | (m[f] - at - 4) // 2 & 0xFFF, 0x2F06):
                raise SystemExit("%s: the module's %s0 does not lead to %s" % (name, f, f))
        sym = symbols(hook.with_suffix(".sym"))
        inline = [f for f in ("ls_rd", "ls_wr") if f not in sym]
        if inline and not all("{p2m_%s}" % f[3:] in "".join(c[3] for c in self.game.code) for f in inline):
            raise SystemExit("the hook has no %s of its own" % inline[0])
        places = hook_places(hook, sym, bool(inline))
        par = m["p2m_par"] - self.game.base
        movie = sym[self.game.movie[0]] + self.game.movie[1] if self.game.movie else 0
        struct.pack_into(">I12sI", module, par, places["ls_sysres"][0], places["ls_sysres"][1][:12], movie)
        stubs = []
        own = (() if self.game.chain is None else ((self.game.chain, "ls_vbl_isr", "ls_vbl_orig"),)) + self.game.own
        if {f for f in sym if f.endswith("_isr") and (f + "_orig" in sym or f[:-4] + "_orig" in sym)} != {f for _, f, _ in own}:
            raise SystemExit("%s: the hook's chains and GAMES do not agree" % name)
        for vector, f, orig in own:         # the hook then puts the module's stub in the vector, and the stub enters the hook's
            isr, stub = sym[f], struct.pack(">I", m[("ls_p2_isr", "ls_p2_out")[vector]])
            struct.pack_into(">I8xI", module, m["ls_p2_v"] - self.game.base + 16 * vector, isr, sym[orig])
            elf = hook.with_suffix(".elf").read_bytes()
            chain = [code_at(elf, at - 8, 24) for at in words_at(elf, isr)]
            if hookfile and code_at(elf, isr, 24) == hookfile[1][:24]:      # it stands first in HOOK.BIN: the IP's words are where it reads the file to
                chain = [c for c in chain if c is None or c in hookfile[1] or c not in ip]
            if not chain or None in chain:
                raise SystemExit("%s: the hook's chain was not found" % name)
            stubs += [(c, stub) for c in chain]
        self.module = bytes(module) + bytes(-len(module) % 4)
        self.pieces = [(self.game.base, self.module)] + [(p[0], (build / ("p2mod.%d" % i)).read_bytes()) for i, p in enumerate(self.game.pieces) if i]
        for (at, code), (lo, hi) in zip(self.pieces, [p[:2] for p in self.game.pieces] or [(self.game.base, self.game.end)]):
            if at + len(code) > hi or not code or len(code) % 4:
                raise SystemExit("the module's %d bytes at %08X do not fit into what the game leaves free" % (len(code), at))
        apart(self.pieces)
        if not self.game.root and any(at < DIRECTORY[1] and at + len(code) > DIRECTORY[0] for at, code in self.pieces):
            raise SystemExit("a piece of the module lies over the game's directory at %08X" % DIRECTORY[0])
        self.ip, self.first = len(ip), (struct.unpack_from(">I", ip, FIRST_READ)[0], len(first or b""))
        self.record, self.hookfile, self.jumps, self.late = None, None, [], []
        if self.game.pieces and IP_COPY in ip and any(at < IP_COPIED[1] and at + len(code) > IP_COPIED[0] for at, code in self.pieces):
            raise SystemExit("the game's IP writes %08X-%08X at its start, over a piece of the module" % IP_COPIED)
        if any(at < IP_ADDR + len(ip) and at + len(code) > IP_ADDR and any(ip[max(at - IP_ADDR, 0):at + len(code) - IP_ADDR]) for at, code in self.pieces):
            raise SystemExit("a piece of the module lies over something in the game's IP")
        if struct.unpack_from(">I", ip, IP_LAST)[0] != 0x5EC:
            raise SystemExit("the IP's last call is not the boot ROM's: the module cannot be put in place")
        if first:
            to = struct.unpack_from(">I", ip, FIRST_READ)[0] & 0x07FFFFFF
            clear_of_first(to, first, self.pieces)
        jumps = {f: jump(m[e]) for f, e in (("ls_rd", "p2m_rd"), ("ls_wr", "p2m_wr"), ("ls_sysres", "p2m_sysres")) if f in places}
        if "cdf_line" in places:            # its report on a disc read waits for the NetLink, and the helper would not get it
            jumps["cdf_line"] = RTS
        words = stubs + own_patches(hook.with_suffix(".elf").read_bytes(), sym, self.game, m)
        if hookfile:
            lba, data = hookfile
            new = bytearray(data)
            for f, j in jumps.items():
                code = places[f][1]
                if code in ip and code not in data:         # the part that reads the file stands in the IP
                    self.jumps.append((IP_ADDR + once(ip, code, f), code[:len(j)], j))
                    continue
                at = once(data, code, f)
                new[at:at + len(j)] = j
            for c, new_word in words:
                at = once(data, c, "own code") + 8
                new[at:at + 4] = new_word
            self.hookfile = bytes(new)
            old = struct.pack(">3I", lba, len(data), zlib.crc32(data))
            self.record = once(ip, old, "file record"), old
        else:
            for f, j in jumps.items():
                code = places[f][1]
                if first and code in first and code not in ip:
                    self.late.append((struct.unpack_from(">I", ip, FIRST_READ)[0] + once(first, code, f), code[:len(j)], j))
                else:
                    self.jumps.append((IP_ADDR + once(ip, code, f), code[:len(j)], j))
            for c, new_word in words:
                late = first and c in first and c not in ip
                at = struct.unpack_from(">I", ip, FIRST_READ)[0] + once(first, c, "own code") if late else IP_ADDR + once(ip, c, "own code")
                (self.late if late else self.jumps).append((at + 8, c[8:12], new_word))
        for at, old, new in self.game.port:
            old, k = bytes.fromhex(old), at - self.first[0]
            if not first or k < 0 or first[k:k + len(old)] != old:
                raise SystemExit("the game's own code at %08X is not as the adapter's patch expects" % at)
            self.late.append((at, old, bytes.fromhex(new)))

    def block(self, match_id, hook_lba=0):
        """The adapter block, with ADHOOK.BIN (when there is one) at hook_lba. Its length does not depend on either."""
        if self.record:
            at, old = self.record
            patches = [(IP_ADDR + at, old, struct.pack(">3I", hook_lba, len(self.hookfile), zlib.crc32(self.hookfile)))] + self.jumps
        else:
            patches = self.jumps
        check_places(patches, IP_ADDR, self.ip, "the game's IP")
        check_places(self.late, *self.first, "the game's first file")
        apart(self.pieces, patches + self.late)
        split = bool(self.game.pieces)
        body = b"".join(struct.pack(">2I", at, len(code)) + code for at, code in self.pieces) if split else self.module
        body += b"".join(struct.pack(">2I", at, len(old)) + old + new for at, old, new in patches + self.late)
        head = [struct.unpack(">I", MAGIC)[0], match_id, 32 + len(body), 0, self.game.base, len(self.module), len(patches), len(self.late)]
        if split:
            head[0], head[4:] = struct.unpack(">I", SPLIT)[0], [len(self.pieces), len(patches), len(self.late), 0]
        out = sealed(struct.pack(">8I", *head) + body)
        if len(out) > MAX:
            raise SystemExit("the adapter block is %d bytes, over %d" % (len(out), MAX))
        return out


if __name__ == "__main__":
    print(script(sys.argv[1]) if sys.argv[2:] == ["ld"] else flags(sys.argv[1]), end="" if sys.argv[2:] else "\n")
