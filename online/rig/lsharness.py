#!/usr/bin/env python3
"""One console's lockstep session in Beetle, in process, for the 2-byte-pad hooks (Guardian Heroes, Fighters Megamix,
Die Hard Arcade, Death Tank Zwei, Winter Heat, Battle Garegga, Guardian Force, DoDonPachi,
Fighting Vipers, Virtua Fighter 2, Cotton Boomerang, Street Fighter Alpha, Astal, Cho Aniki: rig/chobench.py drives it):
a --plain disc built with the HARNESS=1 hook (a RAM mailbox at 0x06002800 in place of the UART), the helper's own host
relay and feed (helper/sbhelper.py) in place of the call. Seat 1 is this console (Beetle pad 1, scripted); the other
seats are bots (Death Tank: --seats, 2-7).

  RIG=<kit> $RIG/.venv/bin/python lsharness.py gh|mega|dh|dt|wh|bgg|bats|gf|ddp|fv|vf2|cb|sfa|ast PLAIN.cue OUT [--delay 6] [--runs 3000] [--jitter 0.2]
                                                                  [--window 2] [--rare] [--save FILE]

--jitter: the fraction of fields the Saturn is sent nothing; --window: the helper's queue for it (a small one makes it
wait). --rare: the helper never asks for a pad every run (a slow line). --save: a SAV1 shared save (sav1()) put in
place before the hook boots; --bup: this console's internal backup RAM at power on (bup_image()), and OUT/bup-after.bin
at the end. Prints a JSON summary line last; "pad_bad" counts runs whose pad as the helper rebuilt it
differs from the pad the hook took (the hook logs it, HARNESS only).
"""

import argparse
import ctypes
import json
import random
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SWB = HERE.parent
sys.path.insert(0, str(SWB / "helper"))
sys.path.insert(0, str(SWB / "patches" / "bomberman"))
import sbhelper as sb  # noqa: E402

MB = 0x06002800             # hook.c HARNESS: rx head, rx tail, tx head; rx ring +0x10, tx ring +0x90, pad log +0xD0,
                            # hold flags +0x150
RX_NEXT = {2: 32, 4: 36}    # lsnet.h's S.rx_next, by pad width
GAMES = {
    "gh": dict(dir="guardian-heroes", hook_base=0x06003320, mailbox=0x06003FF8, boot=("a", "start"), save=0x002FC000),
    "mega": dict(dir="megamix", hook_base=0x06002E40, mailbox=0x06003FF8, boot=()),
    "dh": dict(dir="die-hard", hook_base=0x06002E40, mailbox=0x06003FF8, boot=(), mk="mkdh.py"),
    "dt": dict(dir="death-tank", hook_base=0x06002E40, mailbox=0x06003FF8, boot=(), mk="mkdt.py", save=0x060FE000,
               late_save=True),
    "rsg": dict(dir="radiant-silvergun", hook_base=0x06002E40, mailbox=0x06002FF8, boot=(), mk="mkrsg.py",
                save=0x002FC000),
    "wh": dict(dir="winter-heat", hook_base=0x06003640, mailbox=0x06003FF8, boot=(), mk="mkwh.py", mb=0x06003E00,
               save=0x002FC000),
    "dec": dict(dir="decathlete", hook_base=0x06003240, mailbox=0x06003FF8, boot=(), mk="mkda.py", mb=0x06003E00,
                save=0x002FC000),
    "ral": dict(dir="sega-rally", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkra.py", mb=0x06003E00,
                save=0x002FC000, width=4),      # width 4: the button word, then a 3D pad's wheel and pedals
    "ral3": dict(dir="sega-rally", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkra.py", mb=0x06003E00,
                save=0x002FC000, width=4),      # width 4: the button word, then a 3D pad's wheel and pedals
    "ral4": dict(dir="sega-rally", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkra.py", mb=0x06003E00,
                save=0x002FC000, width=4),      # width 4: the button word, then a 3D pad's wheel and pedals
    "day": dict(dir="daytona", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkday.py", mb=0x06003E00,
                save=0x002FC000, width=4),
    "von": dict(dir="virtual-on", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkvon.py", mb=0x06003E00,
                save=0x002FC000, late_arm=True),
    "pb3": dict(dir="puzzle-bobble-3", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkpb3.py", mb=0x06003E00,
                save=0x002FC000),
    "vfr": dict(dir="virtua-fighter-remix", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkvfr.py", mb=0x06003E00,
                save=0x002FC000),
    "puyo": dict(dir="puyo-puyo-sun", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkpuyo.py", mb=0x06003E00,
                 save=0x002FC000),
    "wws": dict(dir="worldwide-soccer-98", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkwws.py", mb=0x06003E00,
                save=0x002FC000),
    "tusk": dict(dir="shadows-of-the-tusk", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mktusk.py", mb=0x06005800,
                 save=0x002FC000),
    "duke": dict(dir="duke-nukem-3d", hook_base=0x06002E30, mailbox=0x06003FF8, boot=(), mk="mkduke.py", mb=0x06005800,
                 save=0x002FC000, width=4),
    "manx": dict(dir="manx-tt", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkmanx.py", mb=0x0600F000,
                 save=0x002FC000, width=4),
    "vrac": dict(dir="virtua-racing", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkvr.py", mb=0x0600F000,
                 save=0x002FC000, width=4),
    "sala": dict(dir="salamander", hook_base=0x06004000, mailbox=0x06003FF8, boot=(), mk="mksala.py", mb=0x002FFD00,
                 save=0x002FC000),
    "elev": dict(dir="elevator-action", hook_base=0x060F1200, mailbox=0x06003FF8, boot=(), mk="mkelev.py", mb=0x060FFE60,
                 save=0x002FC000, late_arm=True),        # late_arm: the mailbox is the top of the game's stack
    "bats": dict(dir="batsugun", hook_base=0x06003200, mailbox=0x06003FF8, boot=(), mk="mkbats.py", mb=0x06002800,
                 save=0x002FC000),
    "sexy": dict(dir="sexy-parodius", hook_base=0x060CE000, mailbox=0x06003FF8, boot=(), mk="mksexy.py", mb=0x060CD800,
                 save=0x002FC000),
    "spf": dict(dir="puzzle-fighter", hook_base=0x0607E460, mailbox=0x06003FF8, boot=(), mk="mkspf.py", mb=0x06087800,
                save=0x002FC000),
    "nits": dict(dir="nights", hook_base=0x06071580, mailbox=0x06003FF8, boot=(), mk="mknights.py", mb=0x06002800,
                 save=0x002FC000, width=4),
    "sonr": dict(dir="sonic-r", hook_base=0x06003480, mailbox=0x06003FF8, boot=(), mk="mksonr.py", mb=0x06002800,
                 save=0x002FC000),
    "sonr5": dict(dir="sonic-r", hook_base=0x06003480, mailbox=0x06003FF8, boot=(), mk="mksonr.py", mb=0x06002800,
                 save=0x002FC000),
    "strt": dict(dir="street-racer", hook_base=0x0603FD18, mailbox=0x06003FF8, boot=(), mk="mkstreet.py", mb=0x06002800,
                 save=0x002FC000),
    "bgg": dict(dir="battle-garegga", hook_base=0x06003200, mailbox=0x06003FF8, boot=("start",), mk="mkbgg.py",
                save=0x002FC000),     # hook_base: the image; the body runs from 0x002FE000
    "gf": dict(dir="guardian-force", hook_base=0x06003310, mailbox=0x06003FF8, boot=("start",), mk="mkgf.py",
               save=0x002FC000),
    "ddp": dict(dir="dodonpachi", hook_base=0x06003300, mailbox=0x06003FF8, boot=("start",), mk="mkddp.py",
                save=0x002FC000),
    "fv": dict(dir="fighting-vipers", hook_base=0x06002E40, mailbox=0x06003FF8, boot=(), mk="mkfv.py", save=0x002FC000),
    "vf2": dict(dir="virtua-fighter-2", hook_base=0x06002E40, mailbox=0x06003FF8, boot=(), mk="mkvf2.py",
                save=0x002FC000),
    "cb": dict(dir="cotton-boomerang", hook_base=0x0604F750, mailbox=0x06003FF8, boot=(), mk="mkcb.py",
               save=0x002FC000),      # hook_base: appended to A00.BIN
    "sfa": dict(dir="street-fighter-alpha", hook_base=0x060567E0, mailbox=0x06003FF8, boot=(), mk="mksfa.py",
                save=0x002FC000, mb=0x06057600, late_arm=True),     # late_arm: it arms at the intro, after the
                # game's BUP library has taken the mailbox's RAM
    "fps": dict(dir="fire-pro-s", hook_base=0x06002E40, mailbox=0x06003FF8, boot=(), mk="mkfps.py", mb="_mb",
                save=0x002FC000),      # mb: the hook's own symbol, in its bss
    "ker": dict(dir="keriotosse", hook_base=0x060F6000, mailbox=0x060F3BF8, boot=()),     # its own boot: rig/kerplain.py
    "cho": dict(dir="cho-aniki", hook_base=0x06003200, mailbox=0x06003FF8, boot=(), mk="mkcho.py"),
    "bc": dict(dir="blast-chamber", hook_base=0x06003480, mailbox=0x06003FF8, boot=("start",), mk="mkbc.py",
               mb=0x06001400, save=0x060FE000, late_save=True),
    "br": dict(dir="burning-rangers", hook_base=0x06003800, mailbox=0x06003FF8, boot=("start",), mk="mkbr.py",
               mb=0x06001400, late_arm=True, save=0x060FE000, late_save=True, width=4),   # mb: the BIOS's work area (hook.ld .mbox);
               # late_arm: the game's CD buffer (0x06002000-0x06003FFF) takes the START mailbox before it arms;
               # width 4: the button word, then a 3D pad's stick (lsnet LS_PADW 4)
    "oasis": dict(dir="legend-of-oasis", hook_base=0x06002EF0, mailbox=0x06003FF8, boot=(), mk="mkoasis.py",
                  save=0x002FF000),
    "ast": dict(dir="astal", hook_base=0x060F5BB0, mailbox=0x06003FF8, boot=(), mk="mkastal.py", mb=0x060FE000,
                late_arm=True),        # hook_base: appended to A0SYS.BIN; late_arm: a stage's program takes the mailbox
}


DH_GO = 3000                    # Die Hard's lockstep starts before its logos: by this run the intro is up


def dh_local(run):
    """Die Hard: Start at the intro and the title menu (DIE HARD ARCADE), then walk and punch; Start again every 1200
    runs (a continue, or a new game from the attract)."""
    if run < DH_GO:
        return []
    k = (run - DH_GO) % 1200
    if run in range(DH_GO, DH_GO + 4) or run in range(DH_GO + 130, DH_GO + 134) or (run > DH_GO + 1200 and k < 4):
        return ["start"]
    if run < DH_GO + 400:
        return []
    d = DIRS[(run // 24) % len(DIRS)]
    return ([d] if d else []) + (["a"] if run % 20 < 2 else [])


def dh_bot(frame):
    """Die Hard's seat 2: Start to join once the game runs, then walk and punch (R L D U St A C B | R X Y Z L 0 0 0)."""
    if frame < DH_GO + 700:
        return 0
    if frame < DH_GO + 704 or (frame - DH_GO) % 1200 in (700, 701, 702, 703):
        return 0x0800
    return (0x8000 if (frame >> 6) & 1 else 0x4000) | (0x0400 if frame % 16 < 2 else 0)


DT_PERIOD = 1200


def dt_bits(run, seat):
    """Death Tank, every seat by run (2-byte pad): Start, A (PLAY GAME, join, fire), aim and drive; seats past the first
    fire straight up (their own shells end their round), and every third period self-destruct (hold Start, then A B C:
    they leave the game, which ends it); Start carries through results and the shop. Seat 1 presses left in the join
    screen (fewer rounds, 5 at the least) and aims with it later."""
    k = run % DT_PERIOD
    quit = (run // DT_PERIOD) % 3 == 2
    if k < 3 or k in range(600, 1001, 100) and k % 100 < 3 or (k - 600) % 100 < 3 and 600 <= k <= 1000:
        return 0x0800
    if 60 + 10 * seat <= k < 63 + 10 * seat:
        return 0x0400
    if seat and quit and 500 <= k < 520:
        return 0x0800
    if seat and quit and 520 <= k < 530:
        return 0x0F00
    if seat and 100 <= k < 500:
        return 0x0400 if (k + 7 * seat) % 30 < 2 else 0
    if 100 <= k < 500:
        f = run + 37 * seat
        if not seat and run < DT_PERIOD and k % 20 < 4 and k < 340:
            return 0x4000
        d = (0x1000, 0x2000, 0, 0x8000, 0x4000, 0)[(f // 30) % 6]
        return d | (0x0400 if f % 50 < 2 else 0) | (0x0008 if (f // 70) & 1 else 0x0080)
    return 0


def dt_local(run):
    v = dt_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def dt_bot(frame, seat=1):
    return dt_bits(frame, seat)


WH_PERIOD = 2400


def wh_bits(run, seat):
    """Winter Heat, every seat by run (2-byte pad): seat 1 takes the title (START) and 11 EVENT HEAT (A); the others
    join at character select with START; then everyone mashes A (the events' run and push), a few seats at their own
    pace, holds still for 60 runs in every 600 (a start waits for no buttons), and taps B now and then (jump, tuck)."""
    if run < 400:
        if not seat and run in (60, 61, 62, 63, 260, 261, 262, 263):
            return 0x0800 if run < 200 else 0x0400
        if seat and run in range(330 + 8 * seat, 334 + 8 * seat):
            return 0x0800
        return 0
    k = (run + 13 * seat) % 600
    if k < 60:
        return 0
    return (0x0400 if (run // (1 + seat % 2)) % 2 else 0) | (0x0100 if k % 97 < 2 else 0)


def wh_local(run):
    v = wh_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def wh_bot(frame, seat=1):
    return wh_bits(frame, seat)


def dec_bits(run, seat):
    """DecAthlete, both seats by run (2-byte pad): START, then A (rig scripts pass their own with --script)."""
    k = run % 240
    if k in range(20 + 60 * seat, 24 + 60 * seat):
        return 0x0800 if run % 480 < 240 else 0x0400
    return 0


SALA_MENU = ((700, 0x0800), (1000, 0x0800), (1500, 0x0800), (1800, 0x8000), (1850, 0x0800))


def sala_bits(run, seat=1):
    """Salamander Deluxe Pack Plus, both seats by run (2-byte pad): logo and film skipped, Salamander, 2 PLAYERS; then both play."""
    for r, b in SALA_MENU:
        if seat == 0 and r <= run < r + 5:
            return b
    if run < 1950:
        return 0
    return (0x1000, 0x2000, 0x8000, 0, 0x4000, 0)[(run + 37 * seat) // 40 % 6] | (0x0400 if run % 8 < 4 else 0)


def sala_local(run):
    v = sala_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


ELEV_MENU = {0: ((900, 0x0800), (1100, 0x0800), (1460, 0x0400)), 1: ((1300, 0x0800), (1400, 0x8000), (1520, 0x0400))}


def elev_bits(run, seat=1):
    """Elevator Action Returns, both seats by run (2-byte pad): START in the opening, GAME START, player 2 joins, both pick; a
    mission begins at about 2250 (with a drive 300 ms slower, too); then both walk, shoot and jump."""
    for r, b in ELEV_MENU[seat]:
        if r <= run < r + 5:
            return b
    if run < 1700:
        return 0
    k = run + 37 * seat
    return (0x8000, 0x8000, 0x1000, 0x8000, 0x2000, 0x4000)[k // 50 % 6] | (0x0400 if k % 16 < 4 else 0x0100 if k % 90 < 4 else 0)


def elev_local(run):
    v = elev_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


BATS_MENU = ((700, 0, 0x0800), (780, 1, 0x0800), (840, 0, 0x0800), (900, 1, 0x0800), (960, 0, 0x0400), (1020, 1, 0x0400))


def bats_bits(run, seat=1):
    """Batsugun, both seats by run (2-byte pad): title, GAME START, both players in, A picks; then both fly about and shoot."""
    for r, s, b in BATS_MENU:
        if s == seat and r <= run < r + 5:
            return b
    if run < 1100:
        return 0
    return (0x1000, 0x2000, 0x8000, 0, 0x4000, 0)[(run + 37 * seat) // 40 % 6] | (0x0400 if run % 8 < 4 else 0)


def bats_local(run):
    v = bats_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


SEXY_MENU = {0: ((700, 0x0800), (780, 0x2000), (840, 0x0800), (960, 0x8000), (1300, 0x0800), (1500, 0x8000), (1560, 0x0800)), 1: ()}


def sexy_bits(run, seat=1):
    """Sexy Parodius, both seats by run (2-byte pad): OPTION, a life more for player 1, out, 2 PLAYERS; then A picks and shoots."""
    for r, b in SEXY_MENU[seat]:
        if r <= run < r + 5:
            return b
    if run < 1700:
        return 0
    if run < 2600:
        return 0x0400 if (run + 20 * seat) % 80 < 5 else 0
    return (0x1000, 0x2000, 0x8000, 0, 0x4000, 0)[(run + 37 * seat) // 40 % 6] | (0x0400 if run % 24 < 16 else 0)


def sexy_local(run):
    v = sexy_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def dec_local(run):
    v = dec_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def dec_bot(frame, seat=1):
    return dec_bits(frame, seat)


GH_MOVIE = 400                  # the intro movie's runs: seat 2 skips it at run 100; at this run both end it (SYNC)


def gh_bits(run, seat):
    """Guardian Heroes, every seat by run from the intro movie (rig/gh6.py's story timings after it): seat 2 skips the
    movie (START), seat 1 takes the title (START) and STORY MODE (A), seat 2 joins at player select (START, right, A),
    seat 1 picks (A); C through the dialogue, then both walk and attack."""
    if run <= GH_MOVIE:
        return 0xFFFF if run == GH_MOVIE else 0x0800 if seat and 100 <= run < 104 else 0
    run -= GH_MOVIE + 1
    hit = lambda at: at <= run < at + 4      # noqa: E731
    if not seat:
        if hit(180):
            return 0x0800
        if hit(330) or hit(1070):
            return 0x0400
    elif hit(930):
        return 0x0800
    elif hit(990):
        return 0x8000
    elif hit(1030):
        return 0x0400
    if run < 2270:
        return 0
    if run < 3770:
        return 0x0200 if run % 30 < 2 else 0
    d = (0x8000, 0x2000, 0x8000, 0x1000, 0x4000)[(run // 40 + seat) % 5]
    return d | ((0x0400, 0x0100, 0x0200)[(run // 60) % 3] if run % 20 < 3 else 0)


def gh_local(run):
    v = gh_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b and v != 0xFFFF]


def gh_bot(frame, seat=1):
    return gh_bits(frame, seat)


RSG_GO = 900                    # Radiant Silvergun: by this run after the lockstep starts (GAME.BIN's logos) the title is up
RSG_JOIN = 2900                 # Saturn mode's Stage 3 is playing by this run


RSG_MENU = None               # seat 1's presses by run (--rsg-arcade: ARCADE mode and a coin, L), then RSG_ARC_JOIN
RSG_ARC_MENU = dict([(900, 0x0800), (960, 0x2000), (1000, 0x2000), (1040, 0x0400)] +
                    [(1200 + 30 * k, 0x1000) for k in range(4)] +
                    [(1330, 0x0400), (1400, 0x8000), (1450, 0x0100), (1500, 0x0800), (1650, 0x0800), (1720, 0x0008),
                     (1780, 0x0800), (1830, 0x0400)])
RSG_ARC_JOIN = 3800


def rsg_stage_menu(k):
    """--rsg-stage K: seat 1's presses by run to OPTION+'s Stage Select, RIGHT K times (3, 2, 4, 5, 6), GAME START."""
    m = [(900, 0x0800), (960, 0x2000), (1000, 0x2000), (1040, 0x0400)] + [(1200 + 30 * i, 0x1000) for i in range(5)]
    m += [(1360, 0x0400)] + [(1420 + 40 * i, 0x8000) for i in range(k)]
    t = 1420 + 40 * k
    return dict(m + [(t + 20, 0x0100), (t + 80, 0x0800), (t + 230, 0x0800), (t + 300, 0x0400)])


RSG_MOVIE_NOISE = ((0x00240000, 0x002B0000), (0x0601AE5C, 0x0601AE60))    # the movie decoder's buffers, CD status
RSG_ATTRACT = None             # --rsg-attract: (skip, sync, end) runs, the title idles into the attract movie first


def rsg_bits(run, seat):
    """Radiant Silvergun, every seat by run (2-byte pad): seat 1 takes the title (START) and GAME START (A); seat 2
    joins the stage with START; then both weave and fire A, B and C in turn (each its own weapon). --rsg-attract: the
    title idles into the attract movie, seat 2 skips it with START and, a console, ends its movie at a fixed run
    (LS_PAD_SYNC until the old script resumes, RSG_ATTRACT's end runs later). --rsg-arcade:
    OPTION's GAME CONFIG to ARCADE, a coin and START, seat 2 a coin and START at RSG_ARC_JOIN."""
    if RSG_ATTRACT:
        skip, sync, end = RSG_ATTRACT
        if run < end:
            return 0x0800 if seat and skip <= run < skip + 4 else 0xFFFF if seat and run >= sync else 0
        run -= end - RSG_GO + 100
    if RSG_MENU:
        if run < RSG_ARC_JOIN - 100:
            return next((v for r, v in RSG_MENU.items() if not seat and r <= run < r + 4), 0)
        if seat and run in range(RSG_ARC_JOIN, RSG_ARC_JOIN + 4):
            return 0x0008 if RSG_MENU is RSG_ARC_MENU else 0
        if seat and run in range(RSG_ARC_JOIN + 40, RSG_ARC_JOIN + 44):
            return 0x0800
        run -= RSG_ARC_JOIN - RSG_JOIN
    if run < RSG_JOIN - 100:
        return 0x0800 if not seat and run in range(RSG_GO, RSG_GO + 4) else \
            0x0400 if not seat and run in range(RSG_GO + 150, RSG_GO + 154) else 0
    if seat and run in range(RSG_JOIN, RSG_JOIN + 4):
        return 0x0800
    if run < RSG_JOIN + 60:
        return 0
    d = (0x8000, 0x1000, 0x4000, 0x2000, 0, 0x9000, 0x6000)[((run + 53 * seat) // 40) % 7]
    return d | (0x0400, 0x0100, 0x0200, 0x0400)[((run + 97 * seat) // 300) % 4]


def rsg_local(run):
    v = rsg_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def rsg_bot(frame, seat=1):
    return rsg_bits(frame, seat)


def rsg_lives(h):
    """Both ships' lives held at 2 (a stage's play, not a game over), poked at a held step on every console alike."""
    for a in (0x06076AB6, 0x06076AB7):
        if h.s.peek(a, 1)[0] == 1:
            h.s.poke(a, b"\x02")


BGG_PERIOD = 1800


def bgg_bits(run, seat):
    """Battle Garegga, both seats by run (2-byte pad): seat 1 Start at the title, Start on GAME START, A on a plane;
    seat 2 joins with Start and picks with A; both again every period (a continue or a new game); between, each ship
    moves its own way, fires (A, every other run) and bombs (B) now and then."""
    k = run % BGG_PERIOD
    if not seat and (k in range(200, 204) or k in range(400, 404)) or seat and k in range(650, 654):
        return 0x0800
    if not seat and k in range(600, 604) or seat and k in range(800, 804):
        return 0x0400
    if k < 900:
        return 0
    d = (0x1000, 0x8000, 0, 0x2000, 0x4000, 0)[((run + 97 * seat) // (20 + 7 * seat)) % 6]
    return d | (0x0400 if (run + seat) & 1 else 0) | (0x0100 if (k + 50 * seat) % 400 < 2 else 0)


def bgg_local(run):
    v = bgg_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def bgg_bot(frame, seat=1):
    return bgg_bits(frame, seat)


GF_PERIOD = 1800


def gf_bits(run, seat):
    """Guardian Force, both seats by run (2-byte pad): seat 1 presses Start at the title twice, seat 2 joins with Start
    once the stage runs, and both again every period (a continue or a new game); between, each tank moves its own way,
    fires (A, every other run), turns its turret (B, held a while) and bombs (C) now and then."""
    k = run % GF_PERIOD
    if not seat and (k in range(200, 204) or k in range(400, 404)) or seat and k in range(700, 704):
        return 0x0800
    if k < 600:
        return 0
    d = (0x1000, 0x8000, 0, 0x2000, 0x4000, 0)[((run + 97 * seat) // (20 + 7 * seat)) % 6]
    return d | (0x0400 if (run + seat) & 1 else 0) | (0x0100 if (k + 90 * seat) % 300 < 40 else 0) | \
        (0x0200 if (k + 50 * seat) % 500 < 2 else 0)


def gf_local(run):
    v = gf_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def gf_bot(frame, seat=1):
    return gf_bits(frame, seat)


DDP_PERIOD = 1500


def ddp_bits(run, seat):
    """DoDonPachi, both seats by run (2-byte pad): seat 1 presses Start at the title twice and A through the selects,
    seat 2 joins with Start and A, both again every period (a continue or a new game); between, each ship moves its own
    way, holds A (the laser) in bursts, taps C (shot) and now and then B (bomb). The menu timings are not calibrated."""
    k = run % DDP_PERIOD
    if not seat and (k in range(200, 204) or k in range(400, 404)) or seat and k in range(450, 454):
        return 0x0800
    if not seat and (k in range(500, 504) or k in range(560, 564)) or seat and k in range(520, 524):
        return 0x0400
    if k < 600:
        return 0
    d = (0x1000, 0x8000, 0, 0x2000, 0x4000, 0)[((run + 97 * seat) // (20 + 7 * seat)) % 6]
    fire = 0x0400 if ((run + 31 * seat) // 90) & 1 else (0x0200 if (run + seat) & 1 else 0)
    return d | fire | (0x0100 if (k + 50 * seat) % 400 < 2 else 0)


def ddp_local(run):
    v = ddp_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def ddp_bot(frame, seat=1):
    return ddp_bits(frame, seat)


CB_GO = 1600


def cb_bits(run, seat):
    """Cotton Boomerang, both seats by run (2-byte pad): seat 1 presses Start at the title and on GAME START and picks
    three characters with A; seat 2 joins in play with Start and picks its three. Then each witch moves its own way and
    holds A (shot) in bursts, now and then B; every 1200 runs each seat presses Start twice (a pause and its end in
    play, a continue or a new pick after a game over). The menu timings are not calibrated."""
    if run < CB_GO:
        if not seat and (run in range(100, 104) or run in range(400, 404) or run in range(500, 504)):
            return 0x0800
        if not seat and (run in range(640, 644) or run in range(700, 704) or run in range(760, 764)):
            return 0x0400
        if seat and run in range(1300, 1304):
            return 0x0800
        if seat and (run in range(1400, 1404) or run in range(1460, 1464) or run in range(1520, 1524)):
            return 0x0400
        if run < 900 or seat:
            return 0
    k = (run + 600 * seat) % 1200
    if k in range(0, 4) or k in range(60, 64):
        return 0x0800
    d = (0x1000, 0x8000, 0, 0x2000, 0x4000, 0)[((run + 97 * seat) // (20 + 7 * seat)) % 6]
    fire = 0x0400 if ((run + 31 * seat) // 90) & 1 else 0
    return d | fire | (0x0100 if (run + 50 * seat) % 500 < 2 else 0)


def cb_local(run):
    v = cb_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def cb_bot(frame, seat=1):
    return cb_bits(frame, seat)


SFA_MENU = ((110, 0, 0x0800), (190, 0, 0x0800), (250, 0, 0x2000), (290, 0, 0x0800), (370, 1, 0x8000),
            (390, 0, 0x0400), (410, 1, 0x0400))
SFA_GO = 470
SFA_BACKUP = ((110, 0, 0x0800), (190, 0, 0x0800), (250, 0, 0x1000), (290, 0, 0x0800), (400, 0, 0x0400),
              (480, 0, 0x0400), (560, 0, 0x0400), (640, 0, 0x0400))
SFA_BUTTONS = (0x0400, 0x0100, 0x0200, 0x0040, 0x0020, 0x0010)
SFA_SCRIPT = SFA_MENU               # --sfa-backup: SFA_BACKUP


def sfa_bits(run, seat):
    """Street Fighter Alpha, both seats by run (2-byte pad), from the intro's first pass: seat 1 skips the intro and
    takes VERSUS MODE, both pick, seat 2 one to the right (SFA_MENU); from SFA_GO each fighter mostly walks at the other
    and presses a punch or kick every few runs, which also takes the screens between matches. SFA_BACKUP takes the
    BACKUP row and saves. Never Start in play (a pause)."""
    if SFA_SCRIPT is SFA_BACKUP:
        return next((v for at, who, v in SFA_BACKUP if who == seat and at <= run < at + 4), 0)
    if run < SFA_GO:
        return next((v for at, who, v in SFA_MENU if who == seat and at <= run < at + 4), 0)
    toward, away = (0x8000, 0x4000) if not seat else (0x4000, 0x8000)
    d = (toward, toward, 0x2000 | toward, toward, away, 0x1000 | toward, 0)[((run + 97 * seat) // (24 + 5 * seat)) % 7]
    b = SFA_BUTTONS[((run + 31 * seat) // 5) % 6] if (run + seat) % 4 < 2 else 0
    return d | b


def sfa_local(run):
    v = sfa_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def sfa_bot(frame, seat=1):
    return sfa_bits(frame, seat)


BC_MENU = ((100, 0, 0x0800), (220, 0, 0x0800), (340, 0, 0x0400), (380, 1, 0x0400), (420, 2, 0x0400), (460, 3, 0x0400),
           (540, 0, 0x0800))
BC_GO = 900


BC_AT = {}                      # start: a Start has gone down in a boot movie; title: the first run after that movie


def bc_seen(run, bundle):
    """Each bundle, in order: Blast Chamber's lockstep starts at the first boot movie, a Start there skips to the title,
    and every console leaves the movie at the first bundle with SYNC in every seat."""
    pads = [int.from_bytes(bundle[i:i + 2], "big") for i in range(0, len(bundle), 2)]
    if "title" not in BC_AT:
        if any(p & 0x0800 and p < 0xFFFE for p in pads):
            BC_AT["start"] = run
        elif "start" in BC_AT and all(p == 0xFFFF for p in pads):
            BC_AT["title"] = run + 1


def bc_bits(run, seat):
    """Blast Chamber, every seat by run (2-byte pad): seat 1 skips the boot movies; then, by run from the title, seat 1
    takes the title and the main menu's PLAY, every seat joins the player select, seat 1 starts; from BC_GO each player walks the chamber and
    presses A now and then; every 600 runs all let go for 80 and press A once (the score screens). Never Start in a
    match (a pause)."""
    if "title" not in BC_AT:
        return 0x0800 if not seat and 60 <= run < 64 else 0
    run -= BC_AT["title"]
    if run < BC_GO:
        return next((v for at, who, v in BC_MENU if who == seat and at <= run < at + 4), 0)
    if run % 600 >= 520:                # every seat lets go together now and then: the score screens wait for it
        return 0x0400 if run % 600 in (560, 561, 562) else 0
    d = (0x8000, 0x1000, 0x4000, 0x2000, 0, 0x8000)[((run + 37 * seat) // (18 + 5 * seat)) % 6]
    return d | (0x0400 if (run + 11 * seat) % 60 < 3 else 0)


def bc_local(run):
    v = bc_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def br_bot_past(now, due, own):
    """The bot's voice bit (its line ended / passed the point) at run NOW: from DUE on, unless this console's own came
    later (or has not come yet): then from the next multiple of BR_VOICE_Q after the console's own run."""
    if own is not None and own < due:
        return now >= due
    if own is None:                 # the console's own still runs: never ahead of it
        return False
    return now >= (own // BR_VOICE_Q + 1) * BR_VOICE_Q


def bc_bot(frame, seat=1):
    return bc_bits(frame, seat)


BR_MENU = 510                   # Burning Rangers: by this run seat 1's Starts have taken the title, NEW GAME and the
BR_PROBE = 32                   # mission's start; the first runs carry each console's seat probe (hook.c G.nonce)
BR_VOICE_RUNS = 200             # the bot ends each voice line this many runs after the console started it
BR_VOICE_Q = 64                 # ... or, when the console's own line ends (or passes its point) later than that, at the
                                # next multiple of this after the console's own (a partner never ahead of either console of
                                # a seat pair: each pair run's console ends a long line at its own CD's run, 4488 vs 4490)
                                # still a model: two consoles' own ends that straddle a multiple split the pair by Q runs
BR_TELEPORT = ()                # --br-teleport SEAT,RUN[;SEAT,RUN...]: that seat holds L+R for 40 runs from RUN
BR_START = ()                   # --br-start SEAT,RUN[;SEAT,RUN...]: that seat presses Start (2 runs) at RUN (a movie skip)
BR_PRESS = ()                   # --br-press SEAT,RUN,HEX[;...]: that seat's wire pad HEX for 2 runs at RUN
BR_ANALOG = ()                  # --br-analog SEAT[,SEAT]: that seat plays a 3D pad in analog mode (this console's: Beetle's)
BR_STICK = 16384                # the stick's push for a D-pad step (libretro)
BR_STICK_BYTE = {0: 0x80, BR_STICK: 0xBF, -BR_STICK: 0x40}     # ... as Beetle's 3D pad gives it to the parser (measured)
BR_QUIET = ()                   # --br-quiet LO:HI[,...]: both seats press nothing in those runs (but --br-press/-start)
BR_MOVIE_END = ()               # --br-movie-end RUN[,RUN...]: the bot's movie (each in turn) is over from RUN (it sends SYNC from there until this
                                # console has left its movie): the same partner in the A and C runs of an A/B


def br_script(run, seat):
    """Burning Rangers, both seats by run from the title (lockstep starts there), as (buttons, D-pad) in the wire's
    button word: seat 1 presses Start every 50 runs until BR_MENU (the title, the menus, NEW GAME, the mission's start;
    no Start after it: a pause); then each ranger walks its own way, jumps (A) and fires (B) now and then. Never L or R
    (the camera turns, the teleport) except --br-teleport's hold."""
    if any(seat == ts and tr <= run < tr + 40 for ts, tr in BR_TELEPORT):
        return 0x0088, 0
    if any(seat == ts and tr <= run < tr + 2 for ts, tr in BR_START):
        return 0x0800, 0
    for ps, pr, pv in BR_PRESS:
        if seat == ps and pr <= run < pr + 2:
            return pv & 0x0FFF, pv & 0xF000
    if any(lo <= run < hi for lo, hi in BR_QUIET):
        return 0, 0
    if run < BR_MENU:
        return (0x0800 if not seat and run % 50 < 2 and run >= 20 else 0), 0
    d = (0x1000, 0x9000, 0x8000, 0, 0x2000, 0x4000, 0x5000, 0x1000)[((run + 37 * seat) // (45 + 14 * seat)) % 8]
    return (0x0400 if (run + 11 * seat) % 37 < 3 else 0) | (0x0100 if ((run + 5 * seat) // 11) % 5 == 0 else 0), d


def br_bits(run, seat):
    """A seat's button word by run (br_script): an --br-analog seat walks with its stick (br_dir_stick), not its D-pad."""
    b, d = br_script(run, seat)
    return b if seat in BR_ANALOG else b | d


def br_dir_stick(d):
    """The 3D pad's stick (libretro x, y) for the D-pad bits d: right/down +BR_STICK, left/up -BR_STICK."""
    return ((BR_STICK if d & 0x8000 else -BR_STICK if d & 0x4000 else 0),
            (BR_STICK if d & 0x2000 else -BR_STICK if d & 0x1000 else 0))


def br_stick(run, seat):
    """A seat's stick on the wire by run (hook.c br_stick of the parser's bytes): an --br-analog seat's from its
    script's D-pad (centred when it walks nowhere), 0 for a digital seat."""
    if seat not in BR_ANALOG:
        return 0
    x, y = (BR_STICK_BYTE[v] for v in br_dir_stick(br_script(run, seat)[1]))
    return (x & 0xFC) << 8 | (y & 0xFC) | 1


def br_wide(run, seat):
    """A seat's 4-byte pad by run: the button word, then the stick."""
    return br_bits(run, seat) << 16 | br_stick(run, seat)


def br_local(run):
    v = br_bits(run, BR_SEAT)
    return [n for n, b in PAD_BITS.items() if v & b]


def br_bot(frame, seat=1):
    return br_wide(frame, seat)


BR_SEAT = 0                     # --as-seat: the seat this console plays (the bot takes the other)
BR_TRACE = None                 # --br-trace LO:HI: print the bundles of those frames
# --plant stub: 0x152 longs at 0x06002800 summing to OM_IGR_SEAL 0xFFFFFFA5, and at 0x060003C0 a guard that sums them as
# menu/launcher/igrguard.c does, stores the sum at 0x060003FC and "STUB" (sealed: the stub's path) or "SRES" (its SYSRES
# fallback) at 0x060003F8, then spins
IGR_HOME = b"".join(struct.pack(">I", (0x49470000 + i * 0x01010101) & 0xFFFFFFFF) for i in range(0x151))
IGR_HOME += struct.pack(">I", (0xFFFFFFA5 - sum(struct.unpack(">337I", IGR_HOME))) & 0xFFFFFFFF)


def igr_seal(img):
    """menu/launcher/igrcheck.c om_igr_seal: the image's last long makes its 0x152 longs sum to 0xFFFFFFA5."""
    w = list(struct.unpack(">338I", img[:0x548]))
    w[-1] = (0xFFFFFFA5 - sum(w[:-1])) & 0xFFFFFFFF
    return struct.pack(">338I", *w)


IGR_CHECK = bytes.fromhex("d108930de000621643108ffc302cd1061101d20688a58900d2052122affe000901520009"
                          "06002800060003f85354554253524553")   # no PC-relative load in a delay slot (Beetle reads the wrong word)
IGR_WATCH = (0x06002800, 0x06002D48)
IGR_GUARD_PAD = b"GRD!" * 14            # the guard's bytes past IGR_CHECK, to its marks (0x060003F8)
HOME_AFTER = 30                         # fields run after the guard is entered (--home)


class Uart(ctypes.Structure):
    """The core's 16550 at 0x25895001 (rig/beetle-uart.patch): rx is the line to the Saturn, tx from it."""
    _fields_ = [("rxh", ctypes.c_uint32), ("rxt", ctypes.c_uint32), ("txh", ctypes.c_uint32), ("on", ctypes.c_uint32),
                ("rx", ctypes.c_uint8 * 4096), ("tx", ctypes.c_uint8 * 4096)]


class Home:
    """--home: the planted stub home and guard compared with RAM after every field; the write watch names who wrote
    (each writer's first and last field). After the guard is entered the console runs HOME_AFTER fields more: the real
    stub runs from the home, so a second CPU still writing there then is a failure too."""

    def __init__(self, h):
        c = h.s.core
        c.watch_log.restype = ctypes.c_void_p
        c.watch_count.restype = ctypes.c_uint32
        self.h, self.planted, self.first_break, self.breaks, self.who = h, False, None, 0, {}
        self.left, self.after, self.after_broken = None, 0, 0

    def plant(self):
        s = self.h.s
        s.poke(0x060003C0, (IGR_CHECK + IGR_GUARD_PAD)[:0x38] + bytes(8))
        self.guard = s.peek(0x060003C0, 0x38)
        self.planted = True
        self.arm()

    def arm(self):
        self.h.s.core.watch_set(ctypes.c_uint32(IGR_WATCH[0]), ctypes.c_uint32(IGR_WATCH[1]))

    def tick(self):
        if not self.planted:
            return
        h, c = self.h, self.h.s.core
        run = h.state()["run"] if h.armed else -1
        n = c.watch_count()
        if n:
            raw = ctypes.string_at(c.watch_log(), n * 28)
            for i in range(n):
                pc, pr, wa, _, cpu, sz, _ = struct.unpack_from("<7I", raw, i * 28)
                k = (cpu, pc, pr if pc >> 24 not in (0xDA, 0x5C) else 0)    # a DMA's PR is its source: one entry
                w = self.who.setdefault(k, dict(run=run, field=h.fields, n=0, lo=wa, hi=wa, src=pr))
                w["n"] += 1
                w["last"] = h.fields
                w["lo"], w["hi"] = min(w["lo"], wa), max(w["hi"], wa + sz - 1)
            self.arm()
        if self.left:
            self.after += 1
            self.after_broken += h.s.peek(IGR_WATCH[0], len(IGR_HOME)) != IGR_HOME
            return
        if h.s.peek(IGR_WATCH[0], len(IGR_HOME)) != IGR_HOME:
            self.breaks += 1
            if self.first_break is None:
                self.first_break = dict(run=run, field=h.fields)
                print("home broken at run %d field %d" % (run, h.fields), flush=True)
        if h.s.peek(0x060003F8, 4) in (b"STUB", b"SRES"):
            self.left = dict(run=run, field=h.fields)

    def report(self):
        s = self.h.s
        mark = s.peek(0x060003F8, 4)
        w = struct.unpack(">338I", s.peek(IGR_WATCH[0], 0x548))
        return dict(planted=self.planted, mark=mark.decode() if mark in (b"STUB", b"SRES") else None,
                    sum="%08X" % (sum(w) & 0xFFFFFFFF), intact=s.peek(IGR_WATCH[0], 0x548) == IGR_HOME,
                    guard_ok=self.planted and s.peek(0x060003C0, 0x38) == self.guard,
                    cell_ok=s.peek(0x0600026C, 4) == bytes.fromhex("060003c0"), first_break=self.first_break,
                    broken_fields=self.breaks, left_run=self.left and self.left["run"],
                    left_field=self.left and self.left["field"], after=self.after, after_broken=self.after_broken,
                    writers=[dict(cpu=k[0], pc="%08X" % k[1], pr="%08X" % v["src"], run=v["run"], field=v["field"], n=v["n"],
                                  last=v["last"], lo="%08X" % v["lo"], hi="%08X" % v["hi"])
                             for k, v in sorted(self.who.items(), key=lambda x: x[1]["field"])])


AST_PLAYS = ("all", "stand", "walk", "bird", "ride", "pause", "over", "idle", "end")
AST = dict(h=None, t0=None, b0=None, still=0, cam=None, play="all", skip=((1, 150), (0, 230)))
AST_IDLES = (300, 1799, 1800, 300, 1801, 300, 60, 2400, 200, 1802, 120, 1800)   # runs the bird's player rests between two
#                                                                     turns: at 1800 the computer has it again


def ast_stage(h):
    """Astal: the main loop is in a stage's program and that is running (its state, sub-state and step)."""
    return [int.from_bytes(h.s.peek(a, 2), "big") for a in (0x060DBB82, 0x060DBB84, 0x060DBBA0, 0x060DBB86)] == [5, 2, 1, 1]


def ast_help(h, stage, life):
    """Equally on both consoles, at a held step: the game's own stage choice (N of 0x060C2830) as the title's menu leaves it,
    and Astal's health full."""
    if stage and h.u32(0x060DBB82) >> 16 == 8:
        for at, v in ((0x060DBCB4, 1), (0x060DBCB8, 1), (0x060DBCBC, stage)):
            h.s.poke(at, v.to_bytes(4, "big"))
    if life and ast_stage(h):
        h.s.poke(0x060DBD38, b"\x03")


AST_RESTS = (100, 179, 180, 181, 182, 300, 60, 200)     # 4-3, where both ride: past 180 player 1's pad steers for player 2's


def ast_bird(t):
    """The second player's turns with the bird: 40 runs of flying and calling, then a rest from AST_IDLES."""
    for rest in (AST_RESTS if AST["play"] == "ride" else AST_IDLES) * 40:
        if t < 40:
            return (0x8000, 0x1000, 0x4000, 0x2000)[t // 10] | (0x0400 if t in (5, 6, 25, 26) else 0)
        t -= 40
        if t < rest:
            return 0
        t -= rest
    return 0


def ast_foes(h):
    """1-1: x, y and function of every task that can be hit and is flagged so (+12 bit 12), but Astal and the bird."""
    own = h.u32(0x06052AA0), h.u32(0x06052AA4)
    out, at = [], h.u32(0x060C74F8)
    for _ in range(255):
        if not 0x060C74F4 < at < 0x060CF4F4:
            break
        if at not in own and h.u32(at + 12) >> 28 & 1 and h.u32(at + 88):
            out.append((h.u32(at + 36) >> 16, h.u32(at + 40) >> 16, h.u32(at)))
        at = h.u32(at + 4)
    return out


def ast_end(h, t):
    """1-1's room with the cage (its camera stands at 0x0A41): Astal goes for the nearest of them, jumps to a high one and hits."""
    a = h.u32(0x06052AA0)
    x, y = h.u32(a + 36) >> 16, h.u32(a + 40) >> 16
    foes = sorted(ast_foes(h), key=lambda f: abs(f[0] - x) + abs(f[1] - y))
    if not foes:
        return 0x8000
    fx, fy = foes[0][:2]
    if abs(fx - x) > 40:
        v = 0x8000 if fx > x else 0x4000
    else:
        v = (0x8000 if fx > x else 0x4000) if t % 24 < 3 else 0
    if fy < y - 40 and t % 60 < 25:
        v |= 0x0200
    return v | (0x0100 if t % 12 < 3 and abs(fx - x) < 90 else 0)


def ast_play(t, b, seat):
    """A stage by its run (t) and the runs with the bird (b, None in 1-1, where he has to free it). 300 runs still, then Astal
    walks right, jumps (C), hits (B) and sends the computer's bird. AST["play"]: "stand", "walk" (nobody takes the bird),
    "all" (seat 2 takes it at 300), "bird" (so too, and Astal only steps to and fro from then on), "ride" (4-3's rests),
    "pause" (START and START again every 400), "end" (1-1 played through, ast_end), "over" (START too where a lost game asks) or "idle" (nobody, ever)."""
    mode = AST["play"]
    if mode == "stand" or t < 300:
        return 0
    if mode == "pause" and t % 400 < 100:           # START, some rest in the pause, START again; then both play on
        return 0x0800 if not seat and (t % 400 < 4 or 60 <= t % 400 < 64) else 0
    if seat:
        return 0 if mode in ("walk", "over") or b is None or b < 300 else ast_bird(b - 300)
    if mode == "bird" and b is not None:
        return (0x8000, 0, 0x4000, 0)[b // 30 % 4]
    k = t % 60
    jump, hit = 0x0200 if k < 20 else 0, 0x0100 if 40 <= k < 44 else 0
    if AST["still"] > 300 and t % 240 < 60:        # the camera waits: enemies on the left, too
        return (0x4000 if t % 240 < 30 else 0) | hit
    if t % 240 >= 210:                              # he stands and sends the bird: X, Y, Z in turn
        return (0x0040, 0x0020, 0x0010)[t // 240 % 3] if t % 240 < 214 else 0
    return 0x8000 | jump | hit


def ast_bits(run, seat):
    """Astal, both seats by run (2-byte pad). The way in follows the game's state, as its loads take their own time: START
    ends the opening movie (AST["skip"]: seat, run), then seat 1 presses it every 90 runs through the title and its menu
    (GAME START); in a stage ast_play. Without a console (AST["h"]) only the presses by run."""
    h = AST["h"]
    if h is None or h.u32(0x060DBB82) >> 16 in (0, 2):
        return 0x0800 if AST["play"] != "idle" and any(s == seat and at <= run < at + 4 for s, at in AST["skip"]) else 0
    if AST["play"] != "idle" and ast_stage(h):
        if AST["t0"] is None:
            AST["t0"] = run
        if AST["b0"] is None and h.u32(0x060DBB8A) != 0x00010001:
            AST["b0"] = run
        if AST["play"] == "end" and h.u32(0x060DBB8A) == 0x00010001 and h.u32(0x060CF5B0) >> 16 == 0x0A41:
            return 0 if seat else ast_end(h, run)
        cam = h.s.peek(0x060CF5B0, 2)
        AST.update(cam=cam, still=AST["still"] + 1 if cam == AST["cam"] else 0)
        return ast_play(run - AST["t0"], None if AST["b0"] is None else run - AST["b0"], seat)
    if AST["play"] == "idle":
        return 0
    return 0x0800 if not seat and run % 90 < 4 and (h.u32(0x060DBB82) >> 16 != 5 or AST["play"] == "over") else 0


def ast_local(run):
    v = ast_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


def ast_bot(frame, seat=1):
    return ast_bits(frame, seat)


def mash_bits(run, seat=1):
    """--mash, any game: Start twice (menus; a pause and its end in play) and A twice every 400 runs, seat 2 40 runs
    after seat 1; between them a direction and a button in turn. It reaches what mashing reaches: see the shots."""
    k = (run - 40 * seat) % 400
    if run >= 100 and (k < 4 or 60 <= k < 64):
        return 0x0800
    if k < 160:
        return 0x0400 if k in range(100, 104) or k in range(130, 134) else 0
    d = (0x8000, 0x8000, 0x2000, 0x4000, 0x1000, 0)[((run + 97 * seat) // (24 + 5 * seat)) % 6]
    return d | ((0x0400, 0x0100, 0x0200, 0)[((run + 31 * seat) // 9) % 4] if run % 9 < 4 else 0)


def mash_local(run):
    v = mash_bits(run, 0)
    return [n for n, b in PAD_BITS.items() if v & b]


CANARY = None                   # --canary LO:HI: laid at seed() (the IP with the hook in RAM), read back at the end


def canary_pattern(lo, hi):
    return b"".join(struct.pack(">I", ((a * 0x9E3779B1) ^ 0x5AC3) & 0xFFFFFFFF) for a in range(lo, hi, 4))


PLANT = None                    # --plant lite|guard: what sits at 0x060003C0 before the hook boots (the three launches)
LITE_STUB = bytes.fromhex("d10c411ee603c463c8018bfcc461c8208901e040c001c463c8018ffce001c063"
                          "e00dc01fe340432843108bfd46108bea000b000920100000")    # sb/igrkeep.c igr_lite_stub, 56 B
SCRIPTS = {
    "strt": (dec_local, dec_bits),
    "br": (br_local, br_bot),
    "bc": (bc_local, bc_bot),
    "dh": (dh_local, dh_bot),
    "dt": (dt_local, dt_bot),
    "wh": (wh_local, wh_bot),
    "dec": (dec_local, dec_bot),
    "nits": (dec_local, dec_bits),
    "manx": (dec_local, dec_bits),
    "vrac": (dec_local, dec_bits),
    "von": (dec_local, dec_bits),
    "pb3": (dec_local, dec_bits),
    "vfr": (dec_local, dec_bits),
    "puyo": (dec_local, dec_bits),
    "wws": (dec_local, dec_bits),
    "tusk": (dec_local, dec_bits),
    "sonr": (dec_local, dec_bits),
    "duke": (dec_local, lambda f, seat=1: dec_bits(f, seat) << 16),
    "day": (dec_local, lambda f, seat=1: dec_bits(f, seat) << 16),
    "ral": (dec_local, lambda f, seat=1: dec_bits(f, seat) << 16),
    "rsg": (rsg_local, rsg_bot),
    "bats": (bats_local, bats_bits),
    "elev": (elev_local, elev_bits),
    "sala": (sala_local, sala_bits),
    "sexy": (sexy_local, sexy_bits),
    "spf": (dec_local, dec_bits),
    "ral3": (dec_local, lambda f, seat=1: dec_bits(f, seat) << 16),
    "ral4": (dec_local, lambda f, seat=1: dec_bits(f, seat) << 16),
    "bgg": (bgg_local, bgg_bot),
    "gf": (gf_local, gf_bot),
    "ddp": (ddp_local, ddp_bot),
    "cb": (cb_local, cb_bot),
    "sfa": (sfa_local, sfa_bot),
    "ast": (ast_local, ast_bot),
}
SCRIPTED_ONLY = {"gh": (gh_local, gh_bot)}     # only with --scripted: the game's other runs keep the default walk
# Die Hard's game state for an A/B: its data and objects, and the malloc heap. DH_NOISE is each console's own timing,
# zeroed before the hash: CD status, GFS's work area, the frame sync, SBL's raw pads, slave counters, the SCU DMA list.
DH_LOGIC = ((0x06094000, 0x060AB000), (0x060CB970, 0x060F8000))
DH_NOISE = ((0x0609D5D8, 0x0609D5E4), (0x0609E8A4, 0x0609FA44), (0x0609FA48, 0x0609FA4C), (0x0609FC20, 0x0609FC34),
            (0x0609FD48, 0x0609FD58), (0x0609FD64, 0x0609FD6C), (0x0609FD98, 0x0609FDAC))
# Death Tank: its data and bss and its low RAM heap. DT_NOISE is each console's own timing: the field counters, the
# vblank-in's colour cycle, SBL's PER work and buffers, the RTC, the stack, the slave's smoke bitmap (a copy of VDP2's),
# the VDP1 command list and gouraud table being built (their VRAM pointers, counts and staging).
DT_LOGIC = ((0x0602E000, 0x060E5AC8), (0x00200000, 0x00226000))
DT_NOISE = ((0x0602EDA4, 0x0602EDAC), (0x0602EDB4, 0x0602EDB8), (0x0603C52C, 0x0603C5C0), (0x0603DA0C, 0x0603DBA4),
            (0x0603E300, 0x0603E308), (0x0603E94C, 0x0603E950), (0x0603E970, 0x0603E974), (0x06058000, 0x0605AA30),
            (0x0605AA54, 0x0605AA58), (0x0605AC74, 0x06096C74), (0x06035908, 0x06035918), (0x06036118, 0x06038930))
# DecAthlete: the main program's data and bss, the event program and the heap, low RAM, slRandom.
DEC_LOGIC = ((0x0603B9B0, 0x06055754), (0x06056000, 0x060E0000), (0x00200000, 0x00300000), (0x060FFF3C, 0x060FFF40))
DEC_NOISE = ((0x0604741C, 0x06049040), (0x0604F12C, 0x0604F12E), (0x0604FA0C, 0x0604FA0E), (0x0604FA20, 0x0604FA24), (0x0604FFC0, 0x0604FFC1), (0x06050260, 0x06050262), (0x00250000, 0x002EF000), )
# Winter Heat: the game's data and bss, the overlay region and the heap above it, low RAM, slRandom. WH_NOISE is each
# console's own timing: the sound channel tables the sequencer fills from the sound CPU's status and its count of
# busy retries, GFS's work area.
WH_LOGIC = ((0x06052000, 0x060C0000), (0x00200000, 0x00300000), (0x060FFF3C, 0x060FFF40))
WH_NOISE = ((0x06062C80, 0x06062CF8), (0x0606BAC8, 0x0606C900))
# Guardian Heroes: NOTES.md's replay values: the RNG state, the step count and the globals, low RAM.
GH_LOGIC = ((0x0601D6A0, 0x0601D6A4), (0x0601D6B8, 0x0601DFC0), (0x00200000, 0x00300000))
# Radiant Silvergun: 0BIOS and everything above it, low RAM, SGL's work. RSG_NOISE is each console's own timing: the
# vblank count and the main loop's copy of it, the play-time stamps (0BIOS 0x0600B402-), the stack, SGL's field work,
# the staged save (its own flag is per seat; dead after BACK_CHK's Read), the BIOS's BUP work (only the host writes),
# GFS's last CD status and position (0x06010014), SGL's SMPC command queue indices (its SMPC interrupt).
RSG_LOGIC = ((0x06003000, 0x06100000), (0x00200000, 0x00300000))
RSG_NOISE = ((0x06003C40, 0x06004000), (0x0601AE18, 0x0601AE1C), (0x0601AE40, 0x0601AE58), (0x0601D560, 0x0601D564), (0x0601D920, 0x0601D9A0), (0x060162F4, 0x06016300), (0x06018410, 0x06018414), (0x06076714, 0x0607693C), (0x0601CDD0, 0x0601CDD4), (0x0601D54C, 0x0601D550), (0x06041988, 0x0604198C),
             (0x06041994, 0x06041998), (0x060FE000, 0x060FFC00), (0x060FFC20, 0x060FFC24), (0x060FFC34, 0x060FFC38), (0x060FFCB0, 0x060FFCD0), (0x060C0000, 0x060FE000),
             (0x002FC000, 0x002FC778), (0x060B9000, 0x060C0000), (0x06042264, 0x0604226C), (0x060FFF90, 0x060FFFA0))
# Battle Garegga: the 68000 register file and arcade work RAM, the shell's variables (the random pool among them) and
# the save image. BGG_NOISE is each console's own timing: the SCU mask copy and DMA-end flags, the vblank wait's armed
# flag and spin count, GFS's work area, the CD-DA step's countdowns and the VDP1 mode copies.
BGG_LOGIC = ((0x060A7FE0, 0x060C0000), (0x0601A840, 0x0601AF10), (0x060C6000, 0x060C74D0))
BGG_NOISE = ((0x0601A844, 0x0601A850), (0x0601A878, 0x0601A87C), (0x0601A884, 0x0601A888), (0x060AF000, 0x060AF900),
             (0x0601A9D4, 0x0601A9F0))
# Guardian Force: both players and the options in 0.BIN's shared block, the kernel's data and bss (the generator, the
# pads, the frame count), the overlay and its bss. GF_NOISE is each console's own timing: the vblank count, dropped
# frames and the frame-ready flags, the character stream's ring state, the BGM request flags the sound loader clears.
# The heaps (low RAM, 0x060B8000-) are left out until the bench names their writers (the stream's ring is in one).
GF_LOGIC = ((0x06004000, 0x06004300), (0x06044000, 0x06064000), (0x06064000, 0x060B8000))
GF_NOISE = ((0x0604AEA8, 0x0604AEB8), (0x060498E8, 0x060498EC), (0x06058580, 0x060585A8), (0x0604ABB0, 0x0604ABC0))
# DoDonPachi: 01AAAAAA.BIN's game variables in its data (0x06015000-0x06019000) and its bss. DDP_NOISE is each
# console's own timing: GFS's work area (GFS_Init's r5 at 0x0601F5F6, 24 files).
DDP_LOGIC = ((0x06015000, 0x06019000), (0x060AAC10, 0x060C3D8C))
DDP_NOISE = ((0x060B9670, 0x060BB000),)
# Cotton Boomerang: A00.BIN's data and bss (the game block 0x0604E770 among them), the overlay and its bss. CB_NOISE is
# each console's own timing: the vblank's late-frame flag, the sound driver's tables, the CD and GFS libraries' state
# and work, the vblank and late-frame counts, the VDP2 scroll parameters the vblank computes when a frame runs late.
CB_LOGIC = ((0x06040000, 0x0604F750), (0x0605A000, 0x060C0000))
CB_NOISE = ((0x06043534, 0x06043536), (0x06044790, 0x06044C00), (0x06046E68, 0x06046EC4), (0x06046EF0, 0x06046EF8),
            (0x06047150, 0x06047170), (0x0604F600, 0x0604F750))
# Astal: the stage's program, the resident one with its data, low RAM. AST_NOISE is each console's own timing: see its
# NOTES.md, What the comparison leaves out.
AST_LOGIC = ((0x06002000, 0x060F5BB0), (0x00200000, 0x00300000))
AST_NOISE = ((0x0603E950, 0x0603E954), (0x060406BC, 0x060406C0), (0x060CF578, 0x060CF584), (0x060CF5E4, 0x060CF5F8),
             (0x060CFC32, 0x060D0C32), (0x060D26A8, 0x060D28C8), (0x060D2E28, 0x060D2EDC),
             (0x060D7A00, 0x060DBB60), (0x060DBBD4, 0x060DBBD8), (0x060DBC80, 0x060DBC88), (0x060DBD70, 0x060DC6B8),
             (0x060DE9DC, 0x060DFB60), (0x060F29D0, 0x060F2A78), (0x060F45F8, 0x060F52C8), (0x060F59AC, 0x060F5B08), (0x060F5B0C, 0x060F5BB0),
             (0x00240000, 0x002E0000))
AST_TASKS = (0x060B8BE8, 0x060B8EA2, 0x060B2780, 0x060B3390)     # music, voice, scenery: tasks that follow the drive


# A sound's slot, kept to stop it (0x060B97FC): the sound chip's timing. The byte of a task's record, by its function (each
# in the program of one stage, 1-1 1-2 1-3 1-4 2-1 2-3 3-3 4-2 5-3 9-5), and the fixed bytes, by 0x060DBB8A.
AST_SLOTS = {0x06025C78: 23, 0x060287D4: 104, 0x06027C92: 26, 0x06027FF6: 26, 0x0602AB5C: 104, 0x06023890: 15, 0x0601B7F8: 26,
             0x06027042: 104, 0x060284B4: 104, 0x060295B4: 104, 0x06029E96: 104, 0x060200CC: 104, 0x0601F620: 15,
             0x06029930: 104, 0x06026CF8: 15, 0x06026D1A: 104, 0x060281BC: 104, 0x060292F0: 104, 0x06029BF8: 104,
             0x06025572: 104, 0x06026A14: 104, 0x06027B48: 104, 0x06028450: 104, 0x06022914: 110, 0x0602B6BC: 110}
# The start of an ornament's task (0x0602DBD0 in 1-2, in all 25): with a kind it does not know its place comes from a stack
# word nobody set, so from the last interrupt there. It has no box to be hit; only its own picture reads the place.
AST_ORNAMENT = "2fe663432fd66e4373686d432fc67e142fb6ec002fa62f962f864f224f127fe45ad26230"
AST_SLOT_AT = {0x00010004: (0x060557D8, 0x060557D9, 0x060557DA), 0x00020001: (0x06053D5C,), 0x00020002: (0x06052CC8,),
               0x00040003: (0x060544EC,), 0x00090004: (0x0603FB8C, 0x0603FB94)}


def ast_dyn_noise(rd):
    """The records (0x80 bytes) of the tasks that follow this console's own drive, but their links. Where no stage, title,
    story or demo runs (a movie, a load before its question opens): the RAM it goes to and the tasks."""
    out = []
    if rd(0x060DBB82, 4).hex() not in ("00050002", "00070001", "00080001", "00090001"):
        return [(0x06002000, 0x060B0000), (0x00200000, 0x00300000), (0x060C74F4, 0x060CF4F4)]
    out += [(x, x + 1) for x in AST_SLOT_AT.get(int.from_bytes(rd(0x060DBB8A, 4), "big"), ())]
    prog = rd(0x06002000, 0x5C000)      # the program's own count of the bird's time, a debug picture's (NOTES.md)
    k = prog.find(bytes.fromhex("63306220633C622C4318232BD2"))
    if k >= 0:
        lit = (k + 12 & ~3) + 4 + 4 * prog[k + 13]
        at = int.from_bytes(prog[lit:lit + 4], "big")
        out.append((at, at + 4))
    ornament = 0x06002000 + prog.find(bytes.fromhex(AST_ORNAMENT))
    for at in range(0x060C74F4, 0x060CF4F4, 0x80):
        what = int.from_bytes(rd(at, 4), "big")
        if what in AST_TASKS:
            out.append((at + 8, at + 0x80))
        elif not what:                  # an ended task's: cleared that far when the next one gets it (0x060BAFB8)
            out.append((at + 8, at + 0x7D))
        elif what == ornament:
            out.append((at + 36, at + 44))
        elif what in AST_SLOTS:
            out.append((at + AST_SLOTS[what], at + AST_SLOTS[what] + 1))
    return out


SFA_LOGIC = ((0x0600B880, 0x060567E0), (0x06058000, 0x06100000), (0x00200000, 0x00300000))
SFA_NOISE = ((0x060391E0, 0x060391F2), (0x060532C4, 0x060532C8), (0x06055E60, 0x06055E70), (0x060566A0, 0x06056700),
             (0x060567A0, 0x060567E0), (0x06066204, 0x06066206), (0x060B48D0, 0x060B4970))
# Cho Aniki: 0KRNL.BIN with its data and bss, the stage data and stacks above it, all of low RAM. CHO_NOISE is each
# console's own timing (two dumps compared every 60-100 runs, one CD 150 ms slower: patches/cho-aniki/NOTES.md): the
# screen fade the vblank steps each field; and the CD, stream, movie and sound libraries' state, tables and work.
CHO_LOGIC = ((0x06010000, 0x06100000), (0x00200000, 0x00300000))
CHO_NOISE = ((0x060139E4, 0x060139EC), (0x060620A4, 0x060620C4), (0x060622BC, 0x06062300), (0x06068DD0, 0x06069FF0),
             (0x060832A0, 0x06083400), (0x06083AE8, 0x06083C00), (0x060849A8, 0x06084B54), (0x060FC000, 0x060FE200))


def dec_dyn_noise(rd):
    """The heap's bytes nobody owns: its blocks go down from the header at 0x060DFFF0 (+4 the next lower header, +8 the
    size of the block above it, +12 bit 7 in use), and a session clears each as it is given (hook.c alloc_end)."""
    out, h, above = [], 0x060DFFF0, 0
    for _ in range(4096):
        low = int.from_bytes(rd(h + 4, 4), "big")
        size = int.from_bytes(rd(h + 8, 4), "big")
        if not 0x06060000 <= low < h:
            return out + [(0x06060000, h)]
        if not rd(h + 12, 1)[0] & 0x80 or (size, above) == (0x2000, 0x4000):
            out.append((low + 16, h))       # free, or the BIOS's backup RAM work, under its program
        h, above = low, size
    return out


def cho_dyn_noise(rd):
    """Outside a stage (mode 9, sub-mode 0x13) also the movie's stream and frame buffers, which hold each console's own
    CD timing in a movie and until a stage loads over them; in a stage they are compared."""
    if rd(0x060557A4, 4) == b"\x00\x09\x00\x13":
        return []
    return [(0x06090000, 0x060B5800), (0x060B9000, 0x060FC000)]


# Blast Chamber: 1STPROG's data and bss and the heap above it, 2NDPROG and low RAM. BC_NOISE is each console's own
# timing (see patches/blast-chamber/NOTES.md, Desync audit).
BC_LOGIC = ((0x06004000, 0x060FF000), (0x00200000, 0x00300000))
BC_NOISE = ((0x0600C5C8, 0x0600C5F0), (0x0600C7DC, 0x0600C9F4), (0x060576A4, 0x060576A8), (0x0605A930, 0x0605A940),
            (0x0606AAB0, 0x0606AAB8), (0x06044590, 0x060445A0), (0x060576B0, 0x060576D0), (0x0605A818, 0x0605A81C),
            (0x0606A79C, 0x0606A7A0), (0x0606A7CC, 0x0606A7D0), (0x0606AECC, 0x0606AFBC), (0x0606B7F4, 0x0606B7FC),
            (0x0021AEA0, 0x0021AEA2), (0x0021DB38, 0x0021DB3C),
            # the movie program's own (its only literals: 0x06034654-0x06035860; the decoder's table 0x06004330), as a
            # boot movie skipped at a different frame of each console's leaves them
            (0x06004330, 0x06004370), (0x06054E9C, 0x06054EA0), (0x0605851C, 0x06058524), (0x0605A1D8, 0x0605A1DC),
            (0x0605B578, 0x0605B5A0), (0x06062D84, 0x06062D8C), (0x06063344, 0x06063348), (0x06064998, 0x0606499C),
            (0x0606A050, 0x0606A054), (0x0606A060, 0x0606A064), (0x0606A70C, 0x0606A710), (0x0606B7CC, 0x0606B7D0))
# Burning Rangers: 0.BIN, its data and the work RAM above it (not the hook's home), low RAM. BR_NOISE: see its NOTES.md.
BR_LOGIC = ((0x06004000, 0x060D0000), (0x060D3800, 0x06100000), (0x00200000, 0x00300000))
BR_NOISE = (   # its NOTES.md, Desync audit: each range's writer and why no step reads it
    (0x06000000, 0x06002000),   # BIOS work and the stack
    (0x06008D6C, 0x06009200),   # the matrix stack: the view matrix the local camera leaves (hook_cam)
    (0x06013B80, 0x06014C00),   # the drawing's matrix copies and the drawing code that patches its own instructions
                                # for the view (0x06013C78, 0x06014946: literals 0x06013FC0, 0x06014920, 0x06014A34)
    (0x06032E54, 0x06032E60),   # the camera's map cell (0x06037690 from GBR+0xB0-0xB8): which map blocks are drawn
    (0x06009CA0, 0x06009EA0),   # the lit vertices' shades (0x06009F5C from GBR+0x94's view matrix, 0x06009FCC; literals
                                # 0x0600A004 (the writer's two loads) and 0x06033D20/0x060346F4/0x060347FC, the model
                                # draws' reads; the next literal 0x06009EA0): seat pair y0/y1, runs 3000-4000
    (0x060F8F70, 0x060F9000),   # the hook's own variables past the session's save (hook.ld .savetail): this console's
                                # view pointers view_ptr and zone_obj, and the hook's scratch (cam_regs, near_cell)
    (0x00249C86, 0x00249C87),   # node 0x060DB420's (handler 0x06039F98) shading table, freed and no longer pointed
    (0x00249CA1, 0x00249CA2),   # at (br_dyn_noise misses it), rewritten from each console's view by its owner's draw
    (0x0024BA86, 0x0024BA87),   # only: table 0x00249BD4 at the mission's first load, 0x0024B9D4 after the game over's
    (0x0024BAA1, 0x0024BAA2),   # reload (NOTES.md, Mission 1's end: seat pair m1c/m1d; y0/y1 runs 1520-3500)
    (0x06009A80, 0x06009B80),   # the projection's scratch (to 0x06009B7F: write watch w13c, PC 0x06009F14): 0x060099C4 (the camera's angles) and the vertex transforms
                                # 0x06009EA0/0x06009F5C (GBR+0x94's matrix) write it, the model draws read it
                                # (0x060314F8, 0x06033C94, 0x060346F8, 0x0603477C)
    (0x0600F17C, 0x0600F57C),   # the sound slots (0x200 words, cleared by 0x0600F57C): 0x0600F6CE's volume is the
                                # distance to the local camera (0x0600F782); none of its 98 calls reads the result
    (0x06033C14, 0x06033C40),   # the model draw's scratch: 0x06033C20 = the drawn object's +0x40 (0x060341E0),
                                # read by 0x060336B8/0x0603440C; 0x06033C14/34/3C by 0x06033660/0x060337A4/0x06033954
    (0x0603491C, 0x06034950),   # the map draw's view matrix (0x060348CC copies 12 longs from GBR+0x94's matrix; read
                                # by 0x06037690 only) and the bucket walk's scratch (0x060349xx: the map's drawing)
    (0x06035000, 0x06036100),   # the drawing's shade table
    (0x06036100, 0x0603634C),   # the rest of the map's cell grid 0x0603574C (0x40 bytes a row): 0x06037690 clears and
                                # fills it each frame from the local camera; read by 0x060349F0 and 0x06035644 (whose
                                # one call, in the drawing's 0x06014CC6, takes only its T flag)
    (0x0605B000, 0x0605BD30),   # the CD and stream library's work and sector buffer (not the clock's copy at
    (0x0605BD40, 0x0605F000),   # 0x0605BD30: the hook makes it the session's)
    (0x0606A000, 0x0606C200),   # the sound driver's state
    (0x060AA000, 0x060AC000),   # the drawing's double-buffered lists (0x06011E14: literals 0x06011EA4-0x06012230)
    (0x060A5000, 0x060AA000),   # gouraud/colour tables, as below
    (0x060B0000, 0x060C7000),   # gouraud/colour tables (RGB555 words, bit 15 set) written through computed pointers:
                                # differ with timing, never with the seat (writer not identified: NOTES.md)
    (0x060F8510, 0x060F8520),   # the checkpoint record's camera part (0x060232C8 from *0x060FB09C; restored only into
                                # the camera object, 0x060233E0, where each camera keeps its own motion)
    (0x060C7000, 0x060C9000),   # the drawing's command lists 0x060C7000/0x060C8000 (0x06011E14, 0x0601207C)
    (0x060CB700, 0x060D0000),   # the map's polygon pool (0x06037690, rebuilt each frame from the local camera; read
                                # only by the bucket walks to VDP1, 0x06034A3C, 0x06035184), capped by the hook
    (0x0029DC20, 0x0029F000),   # ... and where the hook lets a full pool go on (hook.c POOL_MORE)
    (0x060E2000, 0x060F3000),   # VBlank-In's and the drawing's buffers
    (0x060F8000, 0x060F8010),
    (0x060F9000, 0x060FA000),
    (0x060FE8C0, 0x060FE900),   # a stack's top (the drawing's return addresses and saved registers at a held run;
                                # lowest byte used 0x060FE8F8 over 75 dumps; no literal into 0x060FE000-0x060FE8FF)
    (0x060FE900, 0x060FEF00),   # the sound commands (positions from the local camera) and their queue
    (0x060FEFC2, 0x060FEFE6),   # the parser's raw pad words (this console's pads; the session's go to 0x060FEF92)
    (0x060FEF62, 0x060FEF7A),   # ... and its other tables of this console's pads (a 3D pad's: the inverted word, the
    (0x060FF06A, 0x060FF076),   # stick's third byte, each port's type): written by the parser 0x060071CC and the pad
    (0x060FF08E, 0x060FF090),   # init 0x06006F94 only, read by the parser only (0 literals in the 15 overlays)
    (0x060FFC03, 0x060FFC04),   # the frame countdown (each console's pacing)
    (0x060FFC22, 0x060FFC24),   # VBlank-Out's field byte
    (0x060FFC26, 0x060FFC27),   # the map draw's zone index (the slave's 0x060349F0 from P1's position, PC 0x06034A60):
    (0x06034C93, 0x06034C95),   # and its zone pair (PC 0x06034A58/5C); on a slowed console the slave's first draw after a
                                # load can run before the round's set-up (A/B runs 1573, 3468); 0 loads of GBR+0x26 over
                                # runs 1560-3479 (read watch tbA/tbB; its one static reader 0x060250C8 never ran)
    (0x06026514, 0x0602651C),   # the results camera's stream clock (camera mode 0x06023F08: 0x0604BEA6's CD stream position,
                                # each console's own) and its last value; read only by 0x06023F10 and the camera's cue walk
                                # 0x06024028 (the camera object and statics): read watch tcA/tcB/tcC, runs 2360-2439
    (0x060FFC2E, 0x060FFC30),   # the camera's (hook_cam keeps it per seat)
    (0x060FFC41, 0x060FFC42),   # VBlank's "drawing handed to VDP1" flag (set 0x0600667C, cleared 0x06006BBE; read only
                                # in the interrupt handlers, 0x06006638 and 0x06006AD0)
    (0x060FFC44, 0x060FFC47),   # the sound queue's indices
    (0x060FFC6C, 0x060FFC70),   # the slave's four draw-job flags (GBR+0x6C-0x6F): a model draw (0x0601241A, 0x06013E66)
                                # posts a job (0x06006F30: 0xFF) or draws itself when all four are busy; the slave's loop
                                # (0x06006E38) draws it and clears the flag when it gets to it. Read watch pr0/pr1 (runs
                                # 3600-4799): loaded only there; A/B run 3683 one flag 0xFF vs 0, equal the next run
    (0x060FFD74, 0x060FFD78),   # the hook's view copies of this console's camera (VIEW_C0, VIEW_C4, VIEW_B0: read
    (0x060FFDC4, 0x060FFDC8),   # only by the view readers patched to them, hook.c sess16)
    (0x060FFF64, 0x060FFF70),
    (0x060FFC54, 0x060FFC58),
    (0x060FFC72, 0x060FFC84),   # the drawing's buffer pointers
    (0x060FFC84, 0x060FFC88),   # the drawing's counters (GBR+0x84/0x86: 0x0601327E, 0x060136B0, 0x060138A2, 0x06014CC6)
    (0x060FFC93, 0x060FFC94),
    (0x060FFD50, 0x060FFD58),   # the sky's scroll (GBR+0x150/0x154: written by the camera-following object 0x060102F0)
    (0x060FFEEC, 0x060FFEF8),   # the drawing's state (GBR+0x2EC-0x2F7: 0x060136B0, 0x060138A2, 0x06014CC6)
    (0x060FFCB0, 0x060FFCBE),   # the camera block (this console's camera)
    (0x060FFCC0, 0x060FFCD8),
    (0x060FFECC, 0x060FFED0),   # the view-dependent accumulator
    (0x060FFF28, 0x060FFF30),   # the drawing's list pointers (GBR+0x328-0x32F: VBlank-Out, 0x06011E14-0x06012600)
    (0x060AD000, 0x060AD800),   # the BIOS BUP library's work (BUP_Init's, 3 literals; the next user 0x060AD800): the
                                # host's own write-back of the session's save runs there, read by the BIOS's BUP only
    (0x060F8806, 0x060F8808),   # the session's save's "own" (lssave.h): the host's 1, read only by ls_bup's write-back
)

def br_dyn_noise(rd):
    """Burning Rangers' noise that moves (rd(addr, n) -> bytes): the camera object (its +0x00-0x4F, hook_cam's per-seat
    copy), the sky (0x060102F0: its +0x18-0x3B follow the camera object, +0x18 its angle), the camera's statics."""
    out = []
    for node in range(0x060D3800, 0x060E7300, 0x10):
        hd = int.from_bytes(rd(node + 12, 4), "big")
        if hd == 0x060102F0:
            out.append((node + 0x10 + 0x18, node + 0x10 + 0x3C))
        elif hd == 0xFFFFFFFF and all(0x060D3800 <= v < 0x060E7300 or 0x060FFF00 <= v < 0x06100000
                                      for v in (int.from_bytes(rd(node + k, 4), "big") for k in (0, 4))):
            out.append((node + 0x10 + 0x18, node + 0x10 + 0x3C))    # ... and a freed node's stale copy of it until a
            # new owner's init (the sky freed at a round change: chain pair d5a/d5b run 8483, node 0x060D8D20, rewritten
            # by the next owner at 8484)
    cam = int.from_bytes(rd(0x060FB09C, 4), "big")
    if 0x06000000 <= cam < 0x06100000:
        out.append((cam, cam + 0x50))
    for lo, n in ((0x0602370C, 0x14), (0x060237AC, 0x0C), (0x060237B8, 0x10), (0x06023CC8, 0x18), (0x060245B8, 0x14),
                  (0x06026420, 0x14), (0x060264D8, 0x10), (0x060FB0C8, 0x18)):   # hook.c cam_spans
        out.append((lo, lo + n))
    # The models' shading tables in low RAM: each drawn object's at its +0x40 (body; node+0x50: 0x060341E0 makes it
    # the low-RAM allocator 0x00200004 for the draw), rewritten whole at each draw from the view's lighting
    # (0x06034696/0x060346C8/0x06034804, the projection's 0x06009AA0) and read only by that draw; so is the allocator's
    # free space above its top (a destroyed object's stale table: a new owner's draw rewrites it before reading it).
    # Measured with the write watch (probe/beetle-watch.patch): every store into 0x0024CE44-0x0024F944 over round 01.
    tabs = set()
    for node in range(0x060D3800, 0x060E7300, 0x10):
        nx, pv, hd = (int.from_bytes(rd(node + k, 4), "big") for k in (0, 4, 12))
        linked = all(0x060D3800 <= v < 0x060E7300 or 0x060FFF00 <= v < 0x06100000 for v in (nx, pv))  # a node (its
        live = linked and 0x06004000 <= hd < 0x060A0000     # links: nodes or the list heads 0x060FFFxx), not other data
        # whose +12 reads -1 on one console only (p13c/d run 4096: 0x060E42A0, view data, gave B a table A lacked)
        if live or (linked and hd == 0xFFFFFFFF):   # ... or a freed node's (handler -1) stale table, read by no one until a
            t = int.from_bytes(rd(node + 0x50, 4), "big")   # new owner's draw rewrites it (Mission 1, run m1c 1050)
            if 0x00240000 <= t < 0x00300000:
                tabs.add(t)
    top = int.from_bytes(rd(0x00200004, 4), "big")
    tabs = sorted(tabs)
    for i, t in enumerate(tabs):
        out.append((t, min(t + 0x800, tabs[i + 1] if i + 1 < len(tabs) else t + 0x800)))
    if 0x00240000 <= top < 0x00300000:
        out.append((top, min(top + 0x2000, 0x00300000)))
    # The opening movie's leftovers (MOV.BIN at 0x06078000: its Cinepak frames 0x80RRGGBB from 0x060819C8-0x06081C94,
    # PR 0x06080CA8, its decoder state 0x060810E4/0x06080040, its stream sectors by SH-2 DMA) from each console's own boot
    # (before arming: a slowed console decodes fewer frames); untouched while the title program PRGTTL is resident until
    # the first round load: 0 loads from them over runs 1-853 and 2700-3465 (read watch tpA/tpB).
    if rd(0x06078000, 8) == bytes.fromhex("06078040060780fc"):
        # An intro skipped in a session leaves each console at its own place in the stream: its sectors (OP.CAK's) in low RAM
        # and its last frames.
        out += [(0x00200000, 0x002A6600), (0x0608228E, 0x06082E60), (0x06084000, 0x060A5000), (0x060AC000, 0x060AD000),
                (0x060AD800, 0x060B0000), (0x060C9000, 0x060C9024)]
        # ... and the movie task's wait count (its node +0x10, handler 0x060782C0, PC 0x060782D4, counted by each console's
        # own timing), left in its node after the movie until the title frees it (0x0600E95C): 0 loads after the movie
        # (read watch td2A/td2B, runs 2728-2765)
        for node in range(0x060D3800, 0x060E7300, 0x10):
            if int.from_bytes(rd(node + 12, 4), "big") == 0x060782C0:
                out.append((node + 0x10, node + 0x12))
    if rd(0x06078000, 8) == bytes.fromhex("060780044f22d045"):   # the staff credits' PRGSTF after the ending movie:
        out.append((0x06082290, 0x06082E60))    # MOV's decoder state as the ending movie left it on each console (its
        # 0x06082290 read only by MOV itself, PC 0x06080024: 0 loads of 0x06082290-0x06082E5F over the credits, runs
        # 13600-27658 of chain pair c6a/c6b, the first at 27659 in the next opening movie)
    # Mission 3's star field (PRG31, handler 0x0607AFA4): its +0x30/+0x34 are rewritten every frame from the sky's
    # scroll (GBR+0x150/0x154, this console's camera) and read only by its draw 0x0601327E (write watch w13b); a freed
    # star's node (handler -1, its +0x2C still the star's sprite list 0x0604ECD2) keeps them until a new owner's init.
    star = rd(0x0607AFB6, 4) == bytes.fromhex("c654581f")
    for node in range(0x060D3800, 0x060E7300, 0x10):
        hd = int.from_bytes(rd(node + 12, 4), "big")
        linked = all(0x060D3800 <= v < 0x060E7300 or 0x060FFF00 <= v < 0x06100000
                     for v in (int.from_bytes(rd(node + k, 4), "big") for k in (0, 4)))
        if linked and ((star and hd == 0x0607AFA4) or (hd == 0xFFFFFFFF and rd(node + 0x2C + 0x10, 4) == bytes.fromhex("0604ecd2"))):
            out.append((node + 0x10 + 0x30, node + 0x10 + 0x38))
    return out


# Fire Pro Wrestling S: the rand state and the frame counter, which the wire's hash covers (--logic on more: FPS_LOGIC).
FPS_LOGIC = ((0x06056250, 0x06056254), (0x0605E538, 0x0605E53C))
# Sega Rally: both cars, and the computer's (from +0x194 on what is drawn from the own view).
RAL_LOGIC = ((0x060AA990, 0x060AA9B8), (0x060B0000, 0x060B0C00)) + tuple(
    (c, c + 0x194) for c in range(0x060B0C00, 0x060B2400, 0x400))
RAL_NOISE = tuple((c + lo, c + hi) for c in (0x060B0000, 0x060B0600) for lo, hi in (     # drawn from the own view
    (0xAC, 0xB0), (0xC6, 0xC8), (0xCE, 0xCF), (0xF2, 0xF4), (0x3C0, 0x3E4), (0x57C, 0x5C8),
    (0x130, 0x160)))    # a matrix: the goal's camera (0x06015150) leaves its own there, a step (0x0600D42C) starts it anew
# Three or four cars (twocon.py ral3 --seats 3, ral4 --seats 4): from 0x060B0C00 on. The gap is the one on the own screen.
def ral_more(n):
    cars = [0x060B0000 + 0x600 * i for i in range(n)]
    computers = tuple((c, c + 0x194) for c in range(0x060B1200, 0x060B2600, 0x400)) if n == 3 else ()
    return ((0x060AA990, 0x060AA9B8), (cars[0], cars[-1] + 0x600)) + computers, tuple(
        (c + lo - 0x060B0000, c + hi - 0x060B0000) for c in cars for lo, hi in RAL_NOISE[:len(RAL_NOISE) // 2]) + tuple(
        (c + lo, c + hi) for c in cars for lo, hi in ((0x500, 0x504), (0x528, 0x530), (0x564, 0x568)))


# Daytona USA: both cars' state, but for the marks at +0x30 (a horse's hoofbeats near our camera) and +0x33, and each car's place
# at +0x1CA: a console counts the computer's cars before its own car alone, and sets the other player's one before or behind.
DAY_LOGIC, DAY_NOISE = ((0x060081BC, 0x060081D4), (0x06052290, 0x06052640)), tuple(
    (0x06052290 + 0x1D8 * i + a, 0x06052291 + 0x1D8 * i + a) for i in (0, 1) for a in (0x30, 0x33, 0x1CA))
# Virtual-On (the network game): its block, with both robots' records.
VON_LOGIC, VON_NOISE = ((0x0603E000, 0x0603E800),), ()
# Puzzle Bobble 3: the main program's bss, low RAM, slRandom. PB3_NOISE: the drive's state, the disc library's work area, the title's "PLAYER n SIDE".
PB3_LOGIC, PB3_NOISE = ((0x060AA768, 0x060FF000), (0x00200000, 0x00300000), (0x060FFF3C, 0x060FFF40)), ((0x060AEFF0, 0x060B1018), (0x060B483E, 0x060B4840))
# Virtua Fighter Remix: the main program's data and bss, low RAM. VFR_NOISE: the vblank's own counts and jobs, the picture buffer in turn, the drive's state, the disc library's work area, its load buffer, the date a save would get.
VFR_LOGIC, VFR_NOISE = ((0x0604B000, 0x06050000), (0x06064000, 0x06074000), (0x06086748, 0x060FF000), (0x00200000, 0x00300000)), \
    ((0x0604C0B8, 0x0604C0BC), (0x0604C180, 0x0604C184), (0x0604C238, 0x0604C23C), (0x0604C268, 0x0604C270), (0x0606442C, 0x06064430), (0x06065BDC, 0x06065BE4), (0x060714F8, 0x060727E8), \
     (0x0029A000, 0x002FD000), (0x002FF6F8, 0x002FF704), (0x06073680, 0x060736A0), (0x06073798, 0x060737AC))
# Puyo Puyo Sun: the normal game's bss, low RAM, slRandom. PUYO_NOISE: the PCM library's clock (the CPU's timer) and count,
# GFS's work area, the loader's countdown while it waits for the drive, SGL's drawing lists (its table at 0x060B0EDC).
PUYO_LOGIC = ((0x060B0F80, 0x060FF000), (0x00200000, 0x00300000), (0x060FFF3C, 0x060FFF40))
PUYO_NOISE = ((0x060B6C18, 0x060B6C20), (0x060CC7F4, 0x060CC7F8), (0x060C8C4C, 0x060CA86C), (0x060CD8D4, 0x060CD8D8),
              (0x060DC000, 0x060FC000))
# Worldwide Soccer 98: the kernel's data, the overlays' memory, low RAM. WWS_NOISE, all the kernel's: the pad library
# and the raw pads, the DMA and drive libraries, the count of the wait for the vblank, the file tables and the drive's loader.
WWS_LOGIC = ((0x06010AF0, 0x0601B3FC), (0x06020000, 0x060FF000), (0x00200000, 0x00300000))
WWS_NOISE = ((0x06010C14, 0x06010CB0), (0x06010D34, 0x06010D74), (0x06010DC8, 0x06010EBC), (0x060116EC, 0x060116F0),
             (0x06012F54, 0x06012F58), (0x06012F60, 0x06018EC8))
TUSK_LOGIC = ((0x0601C400, 0x0601F000), (0x06070000, 0x060FF000), (0x00200000, 0x00300000))
# TUSK_NOISE: the count of the vblanks, the file library's work area, the drive library's and the backup library's (the
# host alone writes the save), in the menus and in the duel.
TUSK_NOISE = ((0x060C4180, 0x060C4240), (0x060709C4, 0x060709C8), (0x06086E48, 0x06088138), (0x060951A0, 0x060951BC), (0x0609B740, 0x0609D7B8),
              (0x060777F4, 0x060777F8), (0x060929B8, 0x06093CA8), (0x060999B0, 0x060999CC), (0x0609FF50, 0x060A1FC8))
DUKE_LOGIC = ((0x0607ECA0, 0x0607ED68), (0x0607FB00, 0x06088D40))
# DUKE_NOISE: the mark of the player shown; bytes 2 and 3 of every object, the picture it was last drawn with.
DUKE_NOISE = ((0x0607ECA0, 0x0607ECA1), (0x0607ED04, 0x0607ED05)) + tuple((0x0607FB00 + 76 * i + 2, 0x0607FB00 + 76 * i + 4) for i in range(449))
SONR_LOGIC = ((0x0600B100, 0x0600BDB0), (0x0600C908, 0x0600C98C), (0x0600D040, 0x0600D200), (0x060389E0, 0x0603C040),
              (0x0603C250, 0x0603C8A0))       # without what the picture leaves behind: each console's is of its own view
SONR_NOISE = ((0x0600BD2C, 0x0600BD30), (0x0600BDA8, 0x0600BDAC), (0x0603BDE0, 0x0603BFD4), (0x060389FB, 0x060389FC), (0x0600C92C, 0x0600C930), (0x0600C950, 0x0600C958), (0x0603C418, 0x0603C420)) + tuple(
    (0x0600B3D8 + a + 0x1D0 * i, 0x0600B3D8 + b + 0x1D0 * i) for i in range(5) for a, b in ((0x3C, 0x40), (0xDC, 0xE0), (0xE8, 0xEA)))
# the pad library's counter; how long GO stays on the screen; the sounds, as loud as they are near; a runner's place on the screen, its shown count, and that it is in the picture
# the Grand Prix of people ("sonr5"): each console has a camera of its own, and with it who is heard and seen
SONR5_NOISE = SONR_NOISE + ((0x0600B188, 0x0600B19C), (0x0603C258, 0x0603C25C), (0x0603C268, 0x0603C26C), (0x0600BD9C, 0x0600BDA0), (0x0600C95C, 0x0600C9AC), (0x0603B39C, 0x0603B3B0), (0x0603BDDC, 0x0603C044)) + tuple((0x0600B4BE + 0x1D0 * i, 0x0600B4C2 + 0x1D0 * i) for i in range(5))
# NiGHTS: the objects and their lists, both players' records, the pads, times, scores, random numbers.
NITS_LOGIC, NITS_NOISE = ((0x060D0000, 0x060D9000), (0x060FFFA0, 0x060FFFE8), (0x060F3064, 0x060F3100), (0x06021A3C, 0x06021C60),
                          (0x060FFC0C, 0x060FFC1C), (0x060FFC3C, 0x060FFC40), (0x060FFC46, 0x060FFC48), (0x060FFC4C, 0x060FFC5C),
                          (0x060FFE20, 0x060FFED8), (0x060FFEF0, 0x060FFEF4)), tuple(
    (0x060D002E + 0x60 * i, 0x060D002F + 0x60 * i) for i in range(384)) + (     # a sprite off the picture's edge flips that bit when drawn
    (0x060D07F0, 0x060D0840), (0x060FFC3E, 0x060FFC3F)) + tuple(        # the arena's floor; a list is ready for the picture
    (0x060D004C + 0x60 * i, 0x060D0050 + 0x60 * i) for i in range(384))     # Twin Seeds: some keep what a register held (0x060C06C2)
# Street Racer Extra: all of the program's variables, less the CD and pad libraries' and what drawing a console's own view leaves
# behind: scratch, matrices, the list of what is seen, the cars that are heard, the cameras, the objects' and cars' places on the screen.
STRT_LOGIC, STRT_NOISE = ((0x060C5700, 0x060F5DA0),), tuple((x, x + n) for x, n in (
    (0x060C5758, 4), (0x060C5784, 0x12), (0x060DB058, 0x10), (0x060C58E8, 0x20), (0x060C61C0, 0x10), (0x060C75E4, 0x10), (0x060C7B14, 0xE50),
    (0x060C8970, 0x14), (0x060C8994, 0x18), (0x060C89C4, 4), (0x060C8CCC, 0x5C), (0x060DB270, 0x10), (0x060CE050, 4), (0x060D2E78, 0x18), (0x060D2F94, 4),
    (0x060D2FCC, 4), (0x060D47F0, 4), (0x060D4AE4, 0x180), (0x060D4C64, 0x80), (0x060D4EF0, 0x90), (0x060D4FE8, 0x800), (0x060D64A8, 8),
    (0x060D650C, 0xC), (0x060F1958, 2), (0x060DB2A8, 2), (0x060DA7E4, 4), (0x060DA80C, 4), (0x060EBD8C, 0x178), (0x060F1824, 0x90), (0x060F1908, 2), (0x060F1950, 2), (0x060F17E4, 4),
    (0x060F198C, 0x3200), (0x060F4C00, 4), (0x060F52E4, 0x14C), (0x060C631C, 0x20), (0x060C65F0, 0x920))) + tuple(
    (0x060EC650 + 32 * i + 8, 0x060EC650 + 32 * i + 0x14) for i in range(651)) + tuple(
    (0x060D5800 + 0x18C * i + x, 0x060D5800 + 0x18C * i + x + n) for i in range(8) for x, n in (
        (8, 8), (0x7E, 0x30), (0xF4, 4), (0x124, 0x48)))
MANX_LOGIC, MANX_NOISE = ((0x0606B000, 0x06089FE0), ), (
    (0x0607C48C, 0x0607C4F4), (0x0607C540, 0x0607C548), (0x0607CA20, 0x0607CA24), (0x0607D630, 0x0607F214), (0x06087624, 0x06087628), (0x060894E4, 0x060894E8),
    (0x06089608, 0x06089610), (0x06089FD0, 0x06089FD4), (0x06080A18, 0x06080A1C), (0x06088C70, 0x06088C74), (0x0607F770, 0x0607F774), (0x060892B0, 0x060892B4), (0x06089B54, 0x06089B58), (0x0608967C, 0x06089680), (0x06089FA8, 0x06089FAC), (0x06089DEC, 0x06089DF0), (0x0607F214, 0x0607F230), (0x0607C488, 0x0607C48C), (0x06088AA4, 0x06088AA8), (0x0607C6E8, 0x0607C6F4), (0x0607FD34, 0x0607FD3C), (0x060701C4, 0x060701C8), (0x06084BD4, 0x06085E14), (0x06071240, 0x06071424), (0x06076824, 0x06077034), (0x06071670, 0x06071671), (0x0606F6E0, 0x0606F7A0), (0x0606FFD8, 0x0606FFDC), (0x060716A0, 0x060716A8), (0x0607C6FC, 0x0607C700), (0x0607C73C, 0x0607C8B0), (0x060803FC, 0x06080654), (0x06084BB8, 0x06084BBC), (0x06085E18, 0x06085E1C), (0x06085E2C, 0x06085E2D), (0x06085E54, 0x06085E55), (0x0607FD3C, 0x0607FD3D), (0x06080A30, 0x06080A34), (0x06080A30, 0x06080A34), (0x0607169C, 0x060716A0), (0x0606FF14, 0x0606FF18), (0x0608954C, 0x060895F8), (0x06071930, 0x060725A8), (0x0607C700, 0x0607C734), (0x0607C8B0, 0x0607C974), (0x0607C99C, 0x0607C9A8), (0x06088F24, 0x06088F28), (0x060739E4, 0x060739E8), (0x06089B58, 0x06089B5C), (0x06079174, 0x06079184), (0x06072730, 0x06072BF0))
# Virtua Racing: the menus' and records' variables in the low RAM; the players, the cars, the times.
VRAC_LOGIC, VRAC_NOISE = ((0x00200000, 0x002F0000), (0x0602C830, 0x0602D680), (0x0602EE34, 0x0602F0C0), (0x06034390, 0x06038050),
                          (0x0604E420, 0x0604F380), (0x060714E0, 0x06074F90)), (
    (0x002126C0, 0x002146C0), (0x00234000, 0x00238000), (0x00216D68, 0x00216DCC), (0x0604F2E8, 0x0604F2EC), (0x06071B60, 0x06071B64), (0x06071B70, 0x06071CA8), (0x06071CAC, 0x06071CB0), (0x06071CC0, 0x06071E98), (0x06072710, 0x06074C30), (0x06074E98, 0x06074E9A),   # the BIOS's library of saves; the sky; LOADING's letters; the disc's library;
    # the sprites' list, the scene's, the picture chip's registers, being drawn
    (0x06034968, 0x0603496C), (0x06034AB8, 0x06034ABC))     # a mark on each player's own car's model
# Puzzle Fighter: the program's variables, its tasks' memory, low RAM.
SPF_LOGIC, SPF_NOISE = ((0x06053C00, 0x0607E454), (0x0600B800, 0x0600C000), (0x00200000, 0x00300000)), (
    # the vblank's counts and flags; the music from the disc, the libraries of drive, sound and pads
    (0x06060AE8, 0x06060B00), (0x06060BA0, 0x06060BB0), (0x0605CDA0, 0x0605CDF8), (0x0607A000, 0x0607E454),
    (0x0605D138, 0x0605D13C), (0x0605D3E4, 0x0605D3E8))        # a player's +1FC: 0x060380DC stores locals it never set; nobody reads it
# Sexy Parodius: the program's variables, low RAM; 0x060D0000-0x060EFFFF holds the music on its way from the disc.
SEXY_LOGIC, SEXY_NOISE = ((0x060A8480, 0x060CD200), (0x060F0000, 0x060F8000), (0x060FC000, 0x060FC100), (0x00200000, 0x00300000)), (
    # the libraries of sound, drive, pads and backup RAM: nothing else in the program names these
    (0x060A8A8C, 0x060A9704), (0x060A973C, 0x060A984C), (0x060A9880, 0x060A9A74), (0x060A9A90, 0x060ABA90),
    (0x060AC3F0, 0x060AD5A0), (0x060AD5B0, 0x060B11A4), (0x060CCBD4, 0x060CD128),
    # the background read's server; the second processor's jobs and its busy word, which only waits read
    (0x060A872C, 0x060A8734), (0x060B6460, 0x060B6462), (0x060B6464, 0x060B646C), (0x060B12C8, 0x060B12CA),
    (0x060B11EE, 0x060B11F0), (0x060B6360, 0x060B6460))
# Elevator Action Returns: the program's variables, the mission's map, low RAM.
ELEV_LOGIC, ELEV_NOISE = ((0x0609FCC0, 0x060F0CD4), (0x060F2000, 0x060FFE58), (0x00200000, 0x00300000)), (
    # the vblank's flags and the brightness by lines; the copies to video memory still to be done; the tasks' stacks, with
    # what interrupts leave on them
    (0x0609FCCC, 0x0609FCD6), (0x060A09E0, 0x060A0C14), (0x060A1168, 0x060A5168),
    # the libraries of drive, backup RAM (its work area too, the host alone writes) and pads; the sound driver
    (0x060C6AC8, 0x060C9A08), (0x060F6000, 0x060F8000), (0x060E9180, 0x060E97F0))
# Salamander: the program that runs is the hook's to say (SALA_AT, its G.prog); its variables and low RAM.
SALA_LOGIC, SALA_NOISE = ((0x06080000, 0x060D0000), (0x00200000, 0x002FDC00)), ()
# Batsugun: the shell's variables, the recompiled program's 68000 registers and work RAM, the save's picture, low RAM.
BATS_LOGIC, BATS_NOISE = ((0x06020B90, 0x06020E00), (0x0602A088, 0x0602A0A8), (0x060B0000, 0x060C0000), (0x060C6000, 0x060C62D0),
                          (0x00200000, 0x00300000)), (
    # the SCU's interrupt mask: the pad's is open while the hook reads it in a wait; "the picture list is on its way", never read
    (0x06020B9C, 0x06020BA0), (0x06020BA0, 0x06020BA4))
LOGIC = {
    "strt": (STRT_LOGIC, STRT_NOISE),
    "vrac": (VRAC_LOGIC, VRAC_NOISE),
    "manx": (MANX_LOGIC, MANX_NOISE),
    "nits": (NITS_LOGIC, NITS_NOISE),
    "sonr": (SONR_LOGIC, SONR_NOISE),
    "sonr5": (SONR_LOGIC, SONR5_NOISE),
    "duke": (DUKE_LOGIC, DUKE_NOISE),
    "tusk": (TUSK_LOGIC, TUSK_NOISE),
    "wws": (WWS_LOGIC, WWS_NOISE),
    "puyo": (PUYO_LOGIC, PUYO_NOISE),
    "vfr": (VFR_LOGIC, VFR_NOISE),
    "pb3": (PB3_LOGIC, PB3_NOISE),
    "von": (VON_LOGIC, VON_NOISE),
    "day": (DAY_LOGIC, DAY_NOISE),
    "ral": (RAL_LOGIC, RAL_NOISE),
    "fps": (FPS_LOGIC, ()),
    "br": (BR_LOGIC, BR_NOISE),
    "bc": (BC_LOGIC, BC_NOISE),
    "dh": (DH_LOGIC, DH_NOISE),
    "dt": (DT_LOGIC, DT_NOISE),
    "wh": (WH_LOGIC, WH_NOISE),
    "dec": (DEC_LOGIC, DEC_NOISE),
    "gh": (GH_LOGIC, ()),
    "bats": (BATS_LOGIC, BATS_NOISE),
    "elev": (ELEV_LOGIC, ELEV_NOISE),
    "sala": (SALA_LOGIC, SALA_NOISE),
    "sexy": (SEXY_LOGIC, SEXY_NOISE),
    "spf": (SPF_LOGIC, SPF_NOISE),
    "ral3": ral_more(3),
    "ral4": ral_more(4),
    "rsg": (RSG_LOGIC, RSG_NOISE),
    "bgg": (BGG_LOGIC, BGG_NOISE),
    "gf": (GF_LOGIC, GF_NOISE),
    "ddp": (DDP_LOGIC, DDP_NOISE),
    "cb": (CB_LOGIC, CB_NOISE),
    "sfa": (SFA_LOGIC, SFA_NOISE),
    "cho": (CHO_LOGIC, CHO_NOISE),
    "ast": (AST_LOGIC, AST_NOISE),
}
SALA_NOISES = (     # the menu first, it loads a game while it runs; a program by its save's name; its libraries of sound, drive, pads and backup RAM, the vblanks since the last pass,
    # a word that only the vblank-out reads; Salamander 2's background read and second processor
    (0x00203184, ((0x06002000, 0x06100000), (0x002C7AE0, 0x002C8220), (0x002C8698, 0x002C87A4), (0x002CB780, 0x002CB974), (0x002CC120, 0x002CD030), (0x002CD040, 0x002CF040), (0x002CF088, 0x002CF4E4),
                  (0x002195D0, 0x002195D4), (0x00283B5C, 0x00283B60), (0x002CB5D0, 0x002CB5D2))),
    (0x06015444, ((0x060AC608, 0x060AD3B0), (0x060AD3C0, 0x060B14A4), (0x060B1760, 0x060B395C), (0x060C5F84, 0x060C64D4), (0x06080000, 0x06083990), (0x060B5FD0, 0x060B5FD2))),
    (0x060149DC, ((0x060AA4B8, 0x060AB260), (0x060AB270, 0x060AF354), (0x060AF610, 0x060B180C), (0x060C3E34, 0x060C4384), (0x06080000, 0x06082AB4), (0x060B3E80, 0x060B3E82))),
    (0x06007F00, ((0x060AAF7C, 0x060ABD60), (0x060AC248, 0x060AC380), (0x060AC390, 0x060AC584),
                  (0x060AC5A0, 0x060AC6A0), (0x060AC6B0, 0x060B3944), (0x060BAA46, 0x060BAA58), (0x060BA910, 0x060BA912))))


def sala_noise(peek):
    for at, noise in SALA_NOISES:
        if peek(at, 11) == b"SALAMAND_ON":
            return noise + (((0x00200000, 0x00300000), ) if at == 0x06007F00 and any(peek(0x002FFE58, 1)) else ())
    return ((0x00200000, 0x00300000), (0x06000000, 0x06100000))


def sexy_noise(peek):
    """Sexy Parodius: where files go and are unpacked to, while one is on its way (the hook's GATE, the same step on every console)."""
    return ((0x00200000, 0x00300000), (0x060F0000, 0x060F8000)) if any(peek(0x060B6462, 2)) else ()


def elev_noise(peek):
    """Elevator Action Returns: where files go, while one is on its way (the hook's G.busy, the same step on every console)."""
    return ((0x00200000, 0x00300000), (0x060F2000, 0x060FFE58)) if any(peek(0x060FFFB8, 1)) else ()


DYN_NOISE = {"elev": elev_noise, "sala": sala_noise, "sexy": sexy_noise, "dec": dec_dyn_noise, "br": br_dyn_noise, "cho": cho_dyn_noise, "ast": ast_dyn_noise}
BR_ROUNDS = {}                  # --br-rounds RUN:ROUND,...: Burning Rangers' round advance taken at those runs (in play)


BR_POKES = {}                   # --br-poke RUN:ADDR:HEX,...: bytes written at that held run (crystal counts)
BR_HURT = {}                    # --br-hurt RUN:SEAT,...: the hook's test hit (HARNESS: MB+0x170 = seat + 1)


def br_addr(h, a):
    """A poke address: HEX, P1/P2 (that player's object), or [EXPR] (the long at EXPR), each with an optional +OFF or
    -OFF (hex): [060FB094]-4 is the boss object's handler slot, [[060FB094]]+2 a byte of its first pointer's block."""
    a = a.replace("P1", "[060FB064]").replace("P2", "[060FB068]")
    m = re.fullmatch(r"(.*?)([+-][0-9A-Fa-f]+)?", a)
    base, off = m.group(1), int(m.group(2), 16) if m.group(2) else 0
    if base.startswith("[") and base.endswith("]"):
        return int.from_bytes(h.s.peek(br_addr(h, base[1:-1]), 4), "big") + off
    return int(base, 16) + off


def br_rounds(h):
    """At a held step, the same run on every console: in play (scene 7), the game's own round advance to that round;
    the test pokes and hits."""
    r = h.state()["run"]
    for a, v in BR_POKES.get(r, ()):
        h.s.poke(br_addr(h, a), v)
    if r in BR_HURT:
        h.s.poke(MB + 0x170, bytes([BR_HURT[r] + 1]))
    if r in BR_ROUNDS and h.s.peek(0x060FFC00, 1)[0] == 7:
        h.s.poke(0x060FFC15, bytes([BR_ROUNDS[r]]))
        h.s.poke(0x060FFC00, b"")


HELD_FIX = {"rsg": rsg_lives, "br": br_rounds}
PAD_BITS = {"right": 0x8000, "left": 0x4000, "down": 0x2000, "up": 0x1000, "start": 0x0800, "a": 0x0400,
            "c": 0x0200, "b": 0x0100, "r": 0x0080, "x": 0x0040, "y": 0x0020, "z": 0x0010, "l": 0x0008}


def dh_pad(buttons):
    """Beetle button names as a 2-byte pad (R L D U St A C B | R X Y Z L 0 0 0)."""
    v = 0
    for b in buttons:
        v |= PAD_BITS[b]
    return v


SAVE_ADDR = 0x06003A58
DIRS = ("right", "right", None, "left", "down", None, None, "up")


class Harness:
    def __init__(self, game, cue, out, delay, jitter=0.0, window=None, rare=False, seed=1, cache="full", seats=2,
                 bdir=None, uart=False, home=False):
        from beetle import Saturn       # the kit's venv (PIL); the tests only call run()
        global MB, SAVE_ADDR
        self.g = GAMES[game]
        self.game = game
        MB, SAVE_ADDR = self.g.get("mb", 0x06002800), self.g.get("save", 0x06003A58)
        self.seats = seats
        self.s = Saturn(cue, out, pads=1, cache=cache)
        bdir = Path(bdir) if bdir else SWB / "patches" / self.g["dir"] / "build-harness"
        sym = dict((l.split()[2], int(l.split()[0], 16)) for l in (bdir / "hook.sym").read_text().splitlines()
                   if len(l.split()) == 3)
        MB = sym.get(MB, MB)
        self.hook = (bdir / "hook.bin").read_bytes()
        self.S = sym["_S"]
        self.uart = None
        if uart:                        # the release hook: the core's UART in the mailbox's place
            self.s.core.watch_uart.restype = ctypes.c_void_p
            self.uart = Uart.from_address(self.s.core.watch_uart())
            self.uart.on = 1
        self.home = Home(self) if home else None
        self.fields = self.leave_at = 0
        self.sub = 0.0                  # seconds into the field: the helper's pump wakes within it (pump)
        self.ring_max = 0               # the most bytes the rx ring held for the hook
        self.width = self.g.get("width", 2)        # bytes per pad (lsnet LS_PADW)
        self.relay = sb.LsRelay(seats, delay, clock=lambda: 0.0, width=self.width)
        self.relay.consoles = {0}
        self.feed = sb.LsFeed(0, seats, delay, clock=lambda: self.fields * sb.LS_FIELD_S + self.sub, width=self.width)
        if window:
            self.feed.queue = self.feed.queue_v2 = window
        if rare:
            self.feed.want_every = lambda: False
        self.jitter, self.rng = jitter, random.Random(seed)
        self.tx = 0
        self.bot_next = 0
        self.local = None               # by run: seat 1's pad in place of the console's own (an A/B needs equal input)
        self.bot = SCRIPTS[game][1] if game in SCRIPTS else (lambda f, seat=1: 0x8000 if (f >> 7) & 1 else 0)
        if game == "gh":                # its lockstep starts at the intro movie: seat 2 skips it
            self.bot = lambda f, seat=1: 0x0800 if 100 <= f < 104 else 0x8000 if (f >> 7) & 1 else 0
        if game == "ast":
            AST.update(h=self, t0=None, b0=None, still=0, cam=None)
        self.seeded = False
        self.armed = False
        self.taken = {}             # run -> the pad the hook took (its log)
        self.rebuilt = {}           # run -> the pad the helper rebuilt from the packets
        self.last_run = 0
        self.up = sb.LsUpParser(self.width)
        self.up_bytes = self.down_bytes = 0     # the line's bytes each way (up: the hook's, down: the helper's)
        self.stick_up = self.stick_match = 0    # runs whose up pad had a stick; ... equal to the script's (by run)
        self.stick_runs = []
        self.stall_run, self.wait_ends = None, 0     # wait_ends: a packet for the run just waited on, without STALL
        self.snap = None                # every run's work RAM hashed while the hook holds
        self.dump_at = set()            # runs whose whole work RAM is written beside the screenshots
        self.logic = None               # [logic_hash() at each held step], with --logic
        self.hold_at, self.held = set(), {}
        self.late_save = None           # a save the plain boot's BIOS first-read call would clear: kept until hook_boot
        self.mortal = False             # HELD_FIX's lives hold off: game over and continue
        self.as_seat = 0                # the seat this console's pad plays (--as-seat)
        self.br_voice, self.br_voice_at = 1, -10000     # Burning Rangers: the console's voice bits, its line's start
        self.br_own_end = self.br_own_pos = None        # ... and when this console's own line ended / passed its point
        self.watch = None
        self.hold_waits = []            # --hold-wait: [run, fields, line], the next first
        self.held_for, self.gate, self.gating = 0, None, False
        self.checks = {}                # run: the check the hook sent for it
        self.hold_log = []              # per hold done: [run, fields, line, the field its wait began, ... ended]
        self.pool = {}                  # br: pool_note

    def watched(self, specs):
        """--fwatch / --runlog: each ADDR:N ([ADDR]:N through the long at ADDR) as hex, "?" outside Work RAM."""
        out = []
        for w in specs:
            ad, n = w.split(":")
            at = self.u32(int(ad[1:-1], 16)) if ad[0] == "[" else int(ad, 16)
            out.append(self.s.peek(at, int(n)).hex() if 0x00200000 <= at < 0x06100000 else "?")
        return out

    def u32(self, a):
        return int.from_bytes(self.s.peek(a, 4), "big")

    def state(self):
        b = self.s.peek(self.S, 6)
        return dict(run=int.from_bytes(b[0:4], "big"), seats=b[4], armed=b[5])

    def seed(self, save=None):
        """Once the IP (with the hook) is in RAM and before the hook reads it: START's seed for two seats."""
        if self.seeded or self.s.peek(self.g["hook_base"], 16) != self.hook[:16]:
            return
        mb = self.g["mailbox"]
        self.s.poke(mb, (0x1234567).to_bytes(4, "big") + sb.ls_start_seed(self.seats, self.width).to_bytes(4, "big"))
        if save:
            self.s.poke(SAVE_ADDR, save)
            self.late_save = save if self.g.get("late_save") else None
        if PLANT == "lite":             # sb/igrkeep.c igr_lite_mark: no Aether guard, the switchboard's mark and stub
            self.s.poke(0x060003C0, struct.pack(">II", 0x4C495445, 0xB3B6ABBA) + LITE_STUB)
        elif PLANT == "guard":          # an Aether guard stand-in: SYS_EXECDMP's cell at it; it marks GUAR and stops
            self.s.poke(0x060003C0, bytes.fromhex("d103d0042102affe0009000900000000") +
                        struct.pack(">II", 0x060003F8, 0x47554152))
            self.s.poke(0x0600026C, struct.pack(">I", 0x060003C0))
        elif PLANT == "stub":           # Aether's sealed stub home (menu/launcher/igr.h) and a guard that checks the seal as
            self.s.poke(0x06002800, IGR_HOME)   # igrguard.c does; it marks STUB (sealed) or SRES (its SYSRES fallback)
            self.s.poke(0x060003C0, IGR_CHECK)
            self.s.poke(0x0600026C, struct.pack(">I", 0x060003C0))
            if self.home:
                self.home.plant()
            print("stub planted at field %d" % self.fields, flush=True)
        if CANARY:                      # --canary: an address pattern from here to the end (canary_pattern)
            self.s.poke(CANARY[0], canary_pattern(*CANARY))
            print("canary laid at field %d" % self.fields, flush=True)
        self.s.poke(MB, bytes(0x152))
        if not self.uart:
            self.s.poke(MB, bytes(0x152))
            self.s.poke(MB + 0x160, b"\0")       # --bup-slow's count
        if self.game == "wh" and not self.uart:
            self.s.poke(MB + 0x1F0, bytes(4))     # hook.c: the phase test's late-step spin (rig/whphase.py)
        self.seeded = True

    def pump(self):
        st = self.state()
        if not self.armed:              # Megamix's S is IP code until hook_boot zeroes it
            if not (self.seeded and st["armed"] == 1 and st["seats"] == self.seats and
                    (self.g.get("late_arm") or not self.u32(self.g["mailbox"] + 4))):
                return st
        self.armed = True
        log = self.s.peek(MB + 0xD0, 128) if not self.uart else b""
        for r in () if self.uart else range(max(self.last_run, st["run"] - 63), st["run"] + 1):     # the log holds 64 runs
            k = (r & 63) * 2
            self.taken[r] = int.from_bytes(log[k:k + 2], "big")
        self.last_run = max(self.last_run, st["run"] - 1)
        head = self.s.peek(MB + 2, 1)[0] if not self.uart else self.tx
        data = b""
        if self.uart:
            while self.tx != self.uart.txh:
                data += bytes([self.uart.tx[self.tx & 4095]])
                self.tx = head = (self.tx + 1) & 0xFFFFFFFF
        while self.tx != head:
            data += self.s.peek(MB + 0x90 + self.tx, 1)
            self.tx = (self.tx + 1) & 0x3F
        self.up_bytes += len(data)
        for fr8, _, info, _ in self.up.feed(data):
            if info & sb.LS_VALID and not info & sb.LS_STALL:
                r = st["run"] - (st["run"] - fr8 & 0xFF)
                self.checks.setdefault(r, info & 0x3F)
            if info & sb.LS_STALL:
                self.stall_run = fr8
            elif fr8 == self.stall_run:
                self.wait_ends += 1
                self.stall_run = None
        sync, absent = sb.LS_SYNC[self.width], sb.LS_ABSENT[self.width]
        sh = 16 if self.width == 4 else 0           # the button word's place in a pad
        for frame, pad in self.feed.feed(data):
            self.rebuilt[frame - self.feed.delay] = pad
            me = self.as_seat
            probe = self.game == "br" and frame - self.feed.delay < BR_PROBE     # the console's own probe goes up
            voice = pad & 7 if self.game in ("ast", "sexy", "sala", "elev") and pad < absent else 0     # ast_gate.h's answers: kept under a script
            if self.game == "br" and pad < absent and not probe:
                voice = pad >> sh & 7               # the hook's voice bits ride the spare bits: kept under a script
                if sh and pad & 0xFFFF:             # the console's own stick went up (its 3D pad, analog)
                    self.stick_up += 1
                    if len(self.stick_runs) < 12:   # which runs, and the pads the script gives both seats there
                        r = frame - self.feed.delay
                        self.stick_runs.append(["%d" % r, "%08x" % pad] + ["%08x" % br_wide(r, k) for k in (0, 1)])
                    self.stick_match += (pad & 0xFFFF) == br_stick(frame - self.feed.delay, me)
                if (voice ^ self.br_voice) & 2:
                    self.br_voice_at = frame        # a new line: the bot (a slower partner) ends it BR_VOICE_RUNS on
                    self.br_own_end = self.br_own_pos = None
                if voice & 1 and self.br_own_end is None:
                    self.br_own_end = frame
                if voice & 4 and self.br_own_pos is None:
                    self.br_own_pos = frame
                self.br_voice = voice
            self.relay.put(me, frame, self.local(frame - self.feed.delay) | voice << sh if self.local and pad != sync
                           and not probe else pad)
            while self.bot_next <= frame:
                for seat in (s for s in range(self.seats) if s != me):
                    if self.game == "br" and BR_MOVIE_END:
                        k = getattr(self, "br_movie_k", 0)
                        if pad == sync:
                            self.br_synced = True
                        elif getattr(self, "br_synced", False):
                            self.br_synced = False          # this console has left its movie: the next one's end
                            self.br_movie_k = k = k + 1
                        if k < len(BR_MOVIE_END) and self.bot_next >= BR_MOVIE_END[k]:
                            self.relay.put(seat, self.bot_next, sync)       # the partner's movie is over
                            continue
                        if k >= len(BR_MOVIE_END) and pad == sync and self.bot_next == frame:
                            self.relay.put(seat, frame, sync)       # past the listed ends: it ends with this one's
                            continue
                    elif self.game in ("bc", "br") and pad == sync and self.bot_next == frame:
                        self.relay.put(seat, frame, sync)       # Blast Chamber, Burning Rangers: their movies end
                        continue                                # with this one's
                    at = self.bot_next - (self.feed.delay if self.game == "br" else 0)   # br: by run, as the local
                    v = self.bot(at) if seat == 1 and self.seats == 2 else self.bot(at, seat)
                    if self.game == "br" and at >= BR_PROBE:
                        v |= (self.br_voice & 2 | (1 if br_bot_past(self.bot_next, self.br_voice_at + BR_VOICE_RUNS,
                                                                    self.br_own_end) else 0) |                             (4 if br_bot_past(self.bot_next, self.br_voice_at + BR_VOICE_RUNS // 2, self.br_own_pos) else 0)) << sh
                    self.relay.put(seat, self.bot_next, v)
                self.bot_next += 1
        for f in self.relay.emit():
            self.feed.add(f, self.relay.bundles[f])
            if self.game == "bc":
                bc_seen(f, self.relay.bundles[f])
            if BR_TRACE and BR_TRACE[0] <= f < BR_TRACE[1]:     # --br-trace LO:HI: each bundle in that window
                print("bundle %d %s" % (f, self.relay.bundles[f]), flush=True)
        if self.jitter and self.rng.random() < self.jitter or self.holding(st):
            return st
        f = self.feed
        self.send(f.out())
        # the helper's pump also wakes within the field when its FIFO window frees (next_due, wake_in): those bytes
        # are in the ring before the field runs
        while f.v2 and f.sent < f.have and not self.s.peek(MB + 4, 1)[0]:
            w = f.wake_in(f.clock())
            if self.sub + w >= sb.LS_FIELD_S:
                break
            self.sub += w
            self.send(f.out())
        self.sub = 0.0
        return st

    def holding(self, st):
        """--hold-wait: from the listed run on nothing is sent until the hook has waited N fields, then the next bytes
        reach it only as the beam comes to the line (the hook's beam_gate). True: send nothing."""
        if self.gating:
            if self.s.peek(MB + 4, 1)[0]:
                return True
            self.gating, self.hold_log[-1][4] = False, self.fields
        if not self.hold_waits or st["run"] < self.hold_waits[0][0]:
            return False
        if int.from_bytes(self.s.peek(self.S + RX_NEXT[self.width], 4), "big") > st["run"]:
            return True                 # it still has bundles to play
        n, line = self.hold_waits[0][1:]
        if self.held_for == 0:
            self.hold_log.append([st["run"], n, line, self.fields, None])
        self.held_for += 1
        if self.held_for <= n:
            return True
        self.hold_waits.pop(0)
        self.held_for, self.gate, self.gating = 0, line, True
        return False

    def send(self, out):
        self.down_bytes += len(out)
        if self.uart:
            assert self.uart.rxh - self.uart.rxt + len(out) < 128, "the hook left %d bytes unread" % (self.uart.rxh - self.uart.rxt)
            for b in out:
                self.uart.rx[self.uart.rxh & 4095] = b
                self.uart.rxh += 1
            self.ring_max = max(self.ring_max, self.uart.rxh - self.uart.rxt)
            return
        rh, rt = self.s.peek(MB, 2)
        room = (rt - rh - 1) & 0x7F
        assert len(out) <= room, "rx ring full"
        for b in out:
            self.s.poke(MB + 0x10 + rh, bytes([b]))
            rh = (rh + 1) & 0x7F
        if self.gate is not None:       # the whole frame's bytes: out() again only once they are taken
            self.s.poke(MB + 4, bytes([1, rh]) + self.gate.to_bytes(2, "big"))
            self.gate = None
            return
        self.s.poke(MB, bytes([rh]))
        self.ring_max = max(self.ring_max, (rh - rt) & 0x7F)

    def logic_hash(self):
        """The game's state at a held step: its LOGIC ranges of work RAM, its NOISE bytes zeroed. Beetle holds work RAM
        as byte-swapped 16-bit words: the hash takes it in the guest's order, so an odd noise bound masks its byte."""
        import hashlib
        raw = C_ram(self.s)
        ram = bytearray(len(raw))
        ram[0::2], ram[1::2] = raw[1::2], raw[0::2]
        h = hashlib.blake2b(digest_size=8)
        logic, noise = LOGIC[self.game]
        if self.game in DYN_NOISE:
            def at(x):
                return 0x100000 + x - 0x06000000 if x >= 0x06000000 else x - 0x00200000
            noise = tuple(noise) + tuple(DYN_NOISE[self.game](lambda x, n: bytes(ram[at(x):at(x) + n])))
        for lo, hi in logic:
            base = 0x100000 - 0x06000000 if lo >= 0x06000000 else -0x00200000
            b = bytearray(ram[lo + base:hi + base])
            for nlo, nhi in noise:
                if nlo < hi and nhi > lo:
                    b[max(nlo, lo) - lo:min(nhi, hi) - lo] = bytes(min(nhi, hi) - max(nlo, lo))
            h.update(b)
        return h.hexdigest()

    def snapshot(self):
        """HARNESS hooks that hold each step (MB+0x150) until released: hash work RAM in 4 KB pieces, per run."""
        import hashlib
        if not self.armed or self.s.peek(MB + 0x151, 1) != b"\x01":
            if self.armed and self.snap:
                self.s.poke(MB + 0x151, b"\x01")
            return
        if self.s.peek(MB + 0x150, 1) != b"\x01":
            return
        run = self.state()["run"]
        if self.logic is not None:
            self.logic.append(self.logic_hash())
            self.logic_at.append(run)
            if self.game in HELD_FIX and not self.mortal:
                HELD_FIX[self.game](self)
            if self.snap is True:
                if run in self.dump_at:
                    (self.s.out / ("ram%06d.bin" % run)).write_bytes(C_ram(self.s))
                self.s.poke(MB + 0x150, b"\x00")
                return
        ram = C_ram(self.s)
        out = bytearray(run.to_bytes(4, "big"))
        for k in range(0, len(ram), 0x1000):
            out += hashlib.blake2b(ram[k:k + 0x1000], digest_size=4).digest()
        self.snap.write(out)
        if run in self.dump_at:
            (self.s.out / ("ram%06d.bin" % run)).write_bytes(ram)
        self.s.poke(MB + 0x150, b"\x00")

    def hold_once(self):
        """--hold-at: hold the hook at those runs only (an unheld session otherwise) and hash the game's state there."""
        if not self.armed or not self.hold_at:
            return
        run = self.state()["run"]
        if self.s.peek(MB + 0x150, 1) == b"\x01":
            self.held[run] = self.logic_hash() if self.game in LOGIC else None
            if run in self.dump_at:
                (self.s.out / ("ram%06d.bin" % run)).write_bytes(C_ram(self.s))
            self.s.poke(MB + 0x151, b"\x00")
            self.s.poke(MB + 0x150, b"\x00")
        elif run in self.hold_at and run not in self.held:
            self.s.poke(MB + 0x151, b"\x01")

    def field(self, pads=None, save=None):
        if not self.seeded:
            self.seed(save)
        elif self.late_save:            # hook_boot takes the mailbox's seed: the switchboard's save is in place by then
            if self.u32(self.g["mailbox"]):
                self.s.poke(SAVE_ADDR, self.late_save)
            else:
                self.late_save = None
        self.hold_once()
        if self.snap:
            self.snapshot()
        st = self.pump()
        self.s.run(1, pads)
        self.fields += 1
        if self.hold_log and self.fields - self.hold_log[-1][3] <= self.hold_log[-1][1] + 8:
            self.s.shot("hold%05d-%02d.png" % (self.hold_log[-1][0], self.fields - self.hold_log[-1][3] - 1))
        if self.game == "br" and self.armed:
            pool_note(self.pool, st["run"], self.u32(MB + 0x178))
            self.s.poke(MB + 0x178, bytes(4))
        if self.home:
            self.home.tick()
        return st


def flashes(out, run):
    """--hold-wait's shots of one wait: [[shot, first line, last line]] of each picture shown for one field only,
    between two that are the same: a stopped console repeats its picture."""
    from PIL import Image, ImageChops
    im = [Image.open(f).convert("RGB") for f in sorted(Path(out).glob("hold%05d-*.png" % run))]
    got = []
    for k in range(1, len(im) - 1):
        if im[k - 1].size == im[k].size == im[k + 1].size and im[k - 1].tobytes() == im[k + 1].tobytes():
            box = ImageChops.difference(im[k - 1], im[k]).getbbox()
            if box:
                got.append([k, box[1], box[3] - 1])
    return got


def cd_delay(s, spec):
    """MS[:RND[:SEED]]: every CD seek of this console takes MS ms longer, and a pseudo-random part up to RND ms (the
    kit's core built with rig/cd-delay.patch). Its loads, movies and music then end later than another console's."""
    v = [int(x) for x in spec.split(":")] + [0, 1]
    if not hasattr(s.core, "cd_delay_set"):
        raise SystemExit("--cd-delay: the kit's core has no cd_delay_set (rig/cd-delay.patch)")
    s.core.cd_delay_set(ctypes.c_uint32(v[0]), ctypes.c_uint32(v[1]), ctypes.c_uint32(v[2] if len(v) > 4 else 1))


POOL_HOLDS = 1022                   # Burning Rangers: the map polygons its pool holds, 810 + 212 (hook.c POOL_CAP, POOL_MORE)


def pool_note(p, run, wanted):
    """Keep in p what a field's fills of the map's polygon pool wanted at most (the HARNESS hook's count, refused ones too)."""
    if not wanted:
        return
    p["fields"] = p.get("fields", 0) + 1
    if wanted > p.get("most", 0):
        p.update(most=wanted, at=run)
    p.setdefault("refused", 0)
    p.setdefault("in", 0)
    if wanted > POOL_HOLDS:
        p["refused"] += wanted - POOL_HOLDS
        p["in"] += 1


def pool_line(p):
    if not p:
        return "map polygon pool: not counted (no map drawn, or a hook without the HARNESS count)"
    return ("map polygon pool: at most %d of %d entries wanted, at run %d; refused %d entries in %d fields of %d" %
            (p["most"], POOL_HOLDS, p["at"], p["refused"], p["in"], p["fields"]))


def C_ram(s):
    """Work RAM low then high, as the emulator holds them (byte-swapped pairs: equal either way)."""
    import ctypes
    return ctypes.string_at(s.ram, 0x200000)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("game", choices=sorted(GAMES))
    ap.add_argument("cue")
    ap.add_argument("out")
    ap.add_argument("--delay", type=int, default=6)
    ap.add_argument("--runs", type=int, default=3000)
    ap.add_argument("--jitter", type=float, default=0.0)
    ap.add_argument("--window", type=int)
    ap.add_argument("--rare", action="store_true")
    ap.add_argument("--save", help="a shared save image (SAV1 header + BupDir + data) for the hook's save address")
    ap.add_argument("--bup", help="this console's internal backup RAM (32 KB) at power on; OUT/bup-after.bin at the end")
    ap.add_argument("--offline", type=int, help="no session: the disc boots as with no modem, for this many fields")
    ap.add_argument("--peek", action="append", default=[], help="ADDR:N, printed at the end")
    ap.add_argument("--shots", type=int, default=0, help="a screenshot every N runs")
    ap.add_argument("--snap", help="write every run's work RAM hashes here (HARNESS hooks that hold, e.g. dh)")
    ap.add_argument("--logic", action="store_true", help="each held step's DH_LOGIC hash, in the summary")
    ap.add_argument("--dump-at", type=int, action="append", default=[], help="with --snap, --logic or --hold-at: work RAM at this run")
    ap.add_argument("--state-at", type=int, action="append", default=[], help="Beetle's savestate at this run (stateRUN.state)")
    ap.add_argument("--scripted", action="store_true", help="seat 1 plays the script by run, not the console's pad")
    ap.add_argument("--idle", action="store_true", help="no seat presses anything (not even a game's script)")
    ap.add_argument("--boot-every", type=int, default=120, help="fields between boot presses (each console's own boot)")
    ap.add_argument("--seed", type=int, default=1, help="the jitter's random seed")
    ap.add_argument("--stuck", type=int, default=3600, help="stop (stuck.png, stuck.bin) after this many fields with no "
                    "step; 0: never")
    ap.add_argument("--cache", default="full", help="Beetle's CPU cache emulation (full, data_only, fast): CPU timing")
    ap.add_argument("--cd-delay", help="MS[:RND[:SEED]]: this console's every CD seek takes that much longer (cd_delay)")
    ap.add_argument("--reset-at", type=int, help="at this run the helper sends LS_RESET: the console must boot again")
    ap.add_argument("--seats", type=int, default=2, help="the session's seats (Death Tank: 2-7)")
    ap.add_argument("--abcs-at", type=int, help="seat 2 holds START A C B for 240 frames from this one (a soft reset)")
    ap.add_argument("--abcs-pad", type=lambda v: int(v, 16), default=0x0F00, help="... or this pad (hex) instead")
    ap.add_argument("--local-abcs-at", type=int, help="seat 1 (this console) holds START A B C for 30 runs from this run")
    ap.add_argument("--trap", action="store_true", help="with --abcs-at: SYS_EXECDMP becomes a stub that stores PR at "
                    "0x06002A10 and spins (which call sends the console to the BIOS)")
    ap.add_argument("--rsg-arcade", action="store_true", help="Radiant Silvergun's script plays ARCADE mode")
    ap.add_argument("--rsg-attract", help="SKIP,SYNC,END: Radiant Silvergun's script first idles into the attract "
                    "movie; seat 2 (a console) skips it at SKIP and is SYNC from SYNC to END")
    ap.add_argument("--rsg-stage", type=int, help="... or Saturn mode from Stage Select after this many RIGHTs")
    ap.add_argument("--sfa-backup", action="store_true", help="Street Fighter Alpha's script takes the mode select's "
                    "BACKUP row and saves (SFA_BACKUP), not VERSUS MODE")
    ap.add_argument("--mortal", action="store_true", help="no HELD_FIX (Radiant Silvergun's lives hold): a game over")
    ap.add_argument("--hold-at", type=int, action="append", default=[], help="hash the game's state held at this run "
                    "only (HARNESS hooks that hold), in the summary's held")
    ap.add_argument("--as-seat", type=int, default=0, help="the seat this console plays (Burning Rangers: 0 or 1)")
    ap.add_argument("--watch", type=lambda v: int(v, 16), help="ADDR: print the run whenever this byte changes")
    ap.add_argument("--watch-n", type=int, default=1, help="--watch: this many bytes from ADDR")
    ap.add_argument("--watch-write", help="LO:HI (hex): every SH-2 store into [LO, HI) with its PC, from RUN_FROM on "
                    "(a Beetle core built with patches/burning-rangers/probe/beetle-watch.patch), to OUT/watch.json")
    ap.add_argument("--watch-read", help="LO:HI (hex): every SH-2 data load from [LO, HI) (a core with the read watch, "
                    "probe/beetle-watch.patch), grouped per run by CPU, PC and PR, to OUT/rwatch.json")
    ap.add_argument("--rwatch-from", type=int, default=0, help="the first run the read watch logs")
    ap.add_argument("--watch-from", type=int, default=0, help="the first run the write watch logs (-1: from power on, the boot's stores as run -1)")
    ap.add_argument("--bdir", help="the HARNESS build the disc's hook came from (default: the game's build-harness)")
    ap.add_argument("--br-teleport", help="SEAT,RUN: Burning Rangers' script holds L+R for that seat from RUN")
    ap.add_argument("--gaps", type=int, help="print every stretch of N fields or more with no step (a load): its run and fields")
    ap.add_argument("--bup-slow", help="RUN:N: at RUN a HARNESS hook with lssave.h's LS_SAVE_RIG writes its file to this "
                    "console's backup RAM once, N spins (some 0.7 field each) inside the call first")
    ap.add_argument("--press", help="RUN:AFTER:HOLD: this console holds START A B C for HOLD fields, from the first field at "
                    "or past RUN that is AFTER fields past the last step (AFTER 0: in play; more: inside a load). With "
                    "--plant guard: prints LEFT with the field and run the guard was entered at, or NOT LEFT after "
                    "900 more fields")
    ap.add_argument("--fwatch", action="append", default=[], help="ADDR:N (hex:dec): those bytes printed at every field "
                    "with no step and through a --press ([ADDR]:N: the long at ADDR is the address)")
    ap.add_argument("--runlog", action="append", default=[], help="ADDR:N, as --fwatch: those bytes at every new run, in "
                    "OUT/runlog.txt (two builds under the same script compare run by run)")
    ap.add_argument("--plant", choices=("lite", "guard", "stub"), help="0x060003C0 before the hook boots: the Lite mark and "
                    "stub (booted without Aether) or an Aether guard stand-in (SYS_EXECDMP's cell at it)")
    ap.add_argument("--br-zone", action="store_true", help="Burning Rangers: each run's scene, both players' y, the map "
                    "draw's zone GBR+0x26 and its table 0x06034C8E, MODE SELECT's cap/cursor/row, to OUT/zone.json")
    ap.add_argument("--stub-image", help="with --plant stub: Aether's stub image (launcher.elf's .igrstub, 1,352 B), "
                    "sealed as arming seals it, in place of the pattern")
    ap.add_argument("--canary", help="LO:HI (hex): an address pattern laid there with START's seed, the changed 256-byte "
                    "blocks in the summary")
    ap.add_argument("--canary-late", action="store_true", help="... laid again once the session starts, for RAM hook_boot zeroes")
    ap.add_argument("--ast-play", choices=AST_PLAYS, default="all", help="Astal's script in a stage")
    ap.add_argument("--br-press", help="SEAT,RUN,HEX[;...]: Burning Rangers' script: that wire pad for 2 runs at RUN")
    ap.add_argument("--br-analog", help="SEAT[,SEAT]: Burning Rangers: that seat plays a 3D pad in analog mode, its "
                    "script's D-pad steps on the stick (this console's seat: Beetle's 3D pad)")
    ap.add_argument("--br-pos", type=int, help="N: every N runs print the line's bytes each way, the bundles ahead and "
                    "both rangers' positions")
    ap.add_argument("--br-quiet", help="LO:HI[,...]: Burning Rangers' script presses nothing for both seats in those runs")
    ap.add_argument("--br-menu", type=int, help="Burning Rangers' script: the run its title Starts stop (default 510)")
    ap.add_argument("--br-trace", help="LO:HI: print each bundle of frames LO-HI (Burning Rangers' A/B debugging)")
    ap.add_argument("--br-movie-end", help="RUN[,RUN...]: Burning Rangers: the bot's movie (each in turn) is over from "
                    "that run (SYNC until this console has left it)")
    ap.add_argument("--br-start", help="SEAT,RUN[;SEAT,RUN...]: Burning Rangers' script presses Start for that seat at RUN")
    ap.add_argument("--br-rounds", help="RUN:ROUND,...: Burning Rangers' round advance at those runs")
    ap.add_argument("--br-poke", help="RUN[-RUN]:ADDR:HEX,...: bytes written at those held runs (ADDR: hex, P1/P2 or [ADDR], +OFF/-OFF)")
    ap.add_argument("--br-hurt", help="RUN:SEAT,...: the hook's test hit on that seat's ranger (HARNESS)")
    ap.add_argument("--uart", action="store_true", help="the release hook (--bdir its build/), its line the core's UART "
                    "(a kit core with rig/beetle-uart.patch), not a HARNESS mailbox; no --snap, --logic or --hold-at")
    ap.add_argument("--mash", action="store_true", help="both seats by mash_bits, not the game's own script")
    ap.add_argument("--home", action="store_true", help="--plant stub, and whether the stub's home still holds it each "
                    "field and at the leave, with every writer (rig/returncheck.py judges it)")
    ap.add_argument("--hold-wait", action="append", default=[], help="RUN:N:LINE: from that run on the first wait takes N "
                    "fields more and ends as the beam reaches LINE (511: a vblank's last), with a shot of each field to "
                    "OUT/holdRUN-K.png (HARNESS hooks with beam_gate)")
    a = ap.parse_args()
    if a.home:
        a.plant = "stub"
    if a.uart:
        assert a.bdir, "--uart needs --bdir (the release build)"
    h = Harness(a.game, a.cue, a.out, a.delay, a.jitter, a.window, a.rare, a.seed, a.cache, a.seats, bdir=a.bdir,
                uart=a.uart, home=a.home)
    if a.cd_delay:
        cd_delay(h.s, a.cd_delay)
    if a.mash:
        SCRIPTS[a.game] = (mash_local, mash_bits)
        h.bot = mash_bits
    if a.abcs_at is not None:
        bot = h.bot
        h.bot = lambda f, seat=1: a.abcs_pad if seat == 1 and a.abcs_at <= f < a.abcs_at + 240 else bot(f, seat)
    if a.scripted:
        local, bot = {**SCRIPTS, **SCRIPTED_ONLY}[a.game]
        h.local = (lambda r: br_wide(r, BR_SEAT)) if a.game == "br" else lambda r: dh_pad(local(r))
        if a.game in SCRIPTED_ONLY:
            h.bot = bot
    if a.idle:
        h.bot = lambda f, seat=1: 0
    h.dump_at = set(a.dump_at)
    if a.snap:
        h.snap = open(a.snap, "wb")
    h.hold_at = set(a.hold_at)
    h.hold_waits = sorted([int(x) for x in w.split(":")] for w in a.hold_wait)
    h.mortal = a.mortal
    global BR_SEAT, BR_TELEPORT, BR_START, BR_MOVIE_END, PLANT, BR_TRACE, BR_PRESS, BR_MENU, BR_QUIET, BR_ANALOG
    BR_ANALOG = tuple(int(x) for x in a.br_analog.split(",")) if a.br_analog else ()
    BR_QUIET = tuple(tuple(int(v) for v in x.split(":")) for x in a.br_quiet.split(",")) if a.br_quiet else ()
    BR_PRESS = tuple((int(x.split(",")[0]), int(x.split(",")[1]), int(x.split(",")[2], 16))
                     for x in a.br_press.split(";")) if a.br_press else ()
    BR_MENU = a.br_menu if a.br_menu is not None else BR_MENU
    BR_TRACE = tuple(int(x) for x in a.br_trace.split(":")) if a.br_trace else None
    PLANT = a.plant
    if a.stub_image:
        global IGR_HOME
        IGR_HOME = igr_seal(Path(a.stub_image).read_bytes())
    if a.canary:
        global CANARY
        CANARY = tuple(int(x, 16) for x in a.canary.split(":"))
    BR_MOVIE_END = tuple(int(x) for x in a.br_movie_end.split(",")) if a.br_movie_end else ()
    h.as_seat = BR_SEAT = a.as_seat
    if a.game == "br" and BR_SEAT in BR_ANALOG:
        from beetle import PAD_3D
        h.s.set_device(0, PAD_3D)       # this console's seat plays a 3D pad (analog at power on)
    h.relay.consoles = {a.as_seat}
    if BR_MOVIE_END:                    # the partner is a console (not a bench seat the helper syncs with this one)
        h.relay.consoles = {0, 1}
    h.watch = a.watch
    for x in (a.br_poke.split(",") if a.br_poke else []):
        r, ad, v = x.split(":")
        lo, hi = (int(n) for n in r.split("-")) if "-" in r else (int(r), int(r))
        for k in range(lo, hi + 1):     # LO-HI: every run in that span
            BR_POKES.setdefault(k, []).append((ad, bytes.fromhex(v)))
    for x in (a.br_hurt.split(",") if a.br_hurt else []):
        BR_HURT[int(x.split(":")[0])] = int(x.split(":")[1])
    if a.br_rounds:
        BR_ROUNDS.update((int(x.split(":")[0]), int(x.split(":")[1], 16)) for x in a.br_rounds.split(","))
    if a.br_teleport:
        BR_TELEPORT = tuple(tuple(int(x) for x in t.split(",")) for t in a.br_teleport.split(";"))
    if a.br_start:
        BR_START = tuple(tuple(int(x) for x in t.split(",")) for t in a.br_start.split(";"))
    AST["play"] = a.ast_play
    global RSG_MENU, SFA_SCRIPT
    SFA_SCRIPT = SFA_BACKUP if a.sfa_backup else SFA_MENU
    RSG_MENU = RSG_ARC_MENU if a.rsg_arcade else rsg_stage_menu(a.rsg_stage) if a.rsg_stage else None
    global RSG_ATTRACT
    if a.rsg_attract:
        RSG_ATTRACT = tuple(int(x) for x in a.rsg_attract.split(","))
        h.relay.consoles = {0, 1}
        LOGIC["rsg"] = (RSG_LOGIC, RSG_NOISE + RSG_MOVIE_NOISE)
    if a.logic:
        h.logic, h.logic_at = [], []
        h.snap = h.snap or True
    save = Path(a.save).read_bytes() if a.save else None
    if a.bup:
        h.s.set_bup(Path(a.bup).read_bytes())
    if a.offline:
        for k in range(a.offline):
            h.s.run(1, {0: ["start"]} if k % 240 < 4 else None)
        (Path(a.out) / "bup-after.bin").write_bytes(h.s.bup())
        print(json.dumps(dict(("peek_" + p.split(":")[0].lower(), h.s.peek(int(p.split(":")[0], 16),
                                                                         int(p.split(":")[1])).hex()) for p in a.peek)))
        return
    k = 0
    bootlog = []
    if a.watch_write and a.watch_from < 0:      # --watch-from -1: the console's own boot too (run -1, its field)
        wlo, whi = (int(x, 16) for x in a.watch_write.split(":"))
        h.s.core.watch_log.restype = ctypes.c_void_p
        h.s.core.watch_count.restype = ctypes.c_uint32
        h.s.core.watch_set(ctypes.c_uint32(wlo), ctypes.c_uint32(whi))
    while not h.armed:                          # each console's own boot: GH's save prompt (A) and movie (Start)
        boot = h.g["boot"]
        btn = boot[(k // a.boot_every) % len(boot)] if boot and a.boot_every and k % a.boot_every < 4 else None
        h.field({0: [btn]} if btn else None, save)
        if a.watch_write and a.watch_from < 0:
            n = h.s.core.watch_count()
            raw = ctypes.string_at(h.s.core.watch_log(), n * 28) if n else b""
            for i in range(n):
                pc, pr, wa, wv, cpu, sz, fr = struct.unpack_from("<7I", raw, i * 28)
                bootlog.append(dict(run=-1, field=k, pc="%08X" % pc, pr="%08X" % pr, a="%08X" % wa, v="%X" % wv,
                                    cpu=cpu, sz=sz))
            h.s.core.watch_set(ctypes.c_uint32(wlo), ctypes.c_uint32(whi))
        k += 1
        if k > 20000:
            h.s.shot("never_armed.png")
            (h.s.out / "never_armed.bin").write_bytes(C_ram(h.s))
            if hasattr(h.s.core, "watch_pc"):     # the write-watch core: where each CPU is, sampled over 60 fields
                import collections
                h.s.core.watch_pc.restype = ctypes.c_uint32
                seen = collections.Counter()
                for _ in range(60):
                    h.s.run(1)
                    seen[tuple("%08X" % h.s.core.watch_pc(c, w) for c in (0, 1) for w in (0, 1))] += 1
                print("PC/PR master, slave:", seen.most_common(6), flush=True)
            raise SystemExit("never armed (scene %02X, round %02X)%s" % (
                h.s.peek(0x060FFC00, 1)[0], h.s.peek(0x060FFC14, 1)[0],
                " (is the disc's hook build-harness's? the rig reads the hook's S from it: --bdir for another build)"))
    armed_at = h.fields
    if CANARY and a.canary_late:
        h.s.poke(CANARY[0], canary_pattern(*CANARY))
    shot_at = None
    wlog = bootlog
    rlog = {}
    zlog = []
    if a.watch_write:
        wlo, whi = (int(x, 16) for x in a.watch_write.split(":"))
        h.s.core.watch_log.restype = ctypes.c_void_p
        h.s.core.watch_count.restype = ctypes.c_uint32
        h.s.core.watch_set(ctypes.c_uint32(0), ctypes.c_uint32(0))
    print("armed at field %d" % armed_at, flush=True)
    while h.state()["run"] < (a.reset_at or a.runs) or h.home and not h.home.left and a.local_abcs_at is not None and \
            h.fields - armed_at <= a.runs * 8:
        st = h.state()
        if a.trap and st["run"] >= a.abcs_at - 20 and not getattr(h, "trapped", False):
            h.s.poke(0x06002A00, bytes.fromhex("012ad0022012affe00090009") + (0x06002A10).to_bytes(4, "big") + bytes(4))
            h.s.poke(0x0600026C, (0x06002A00).to_bytes(4, "big"))
            h.trapped = True
        watch = a.abcs_at if a.abcs_at is not None else a.local_abcs_at
        if watch is not None and not 0 <= st["run"] - h.last_run < 1000:     # S was reset or reloaded
            print("the run went from %d to %d: the console restarted" % (h.last_run, st["run"]), flush=True)
            h.s.shot("restarted.png")
            break
        if a.bup_slow:                      # lssave.h ls_save_rig: one write of its file, N spins inside the call
            sl = [int(x) for x in a.bup_slow.split(":")]
            if not getattr(h, "slow", None) and st["run"] >= sl[0]:
                h.slow = h.fields
                h.s.poke(MB + 0x160, bytes([sl[1]]))
                h.slow_at = [h.fields, None]
                print("slow write: asked at field %d, run %d" % (h.fields, st["run"]), flush=True)
            elif getattr(h, "slow", None) and h.slow > 0 and h.s.peek(MB + 0x160, 1) == b"\0":
                print("slow write: over by field %d (%d fields), run %d" % (h.fields, h.fields - h.slow, st["run"]),
                      flush=True)
                h.slow_at[1] = h.fields
                h.slow = -1
        pr = [int(x) for x in a.press.split(":")] if a.press else None
        gap = h.fields - getattr(h, "step_at", h.fields)
        press = getattr(h, "press", None)
        if pr and not press and st["run"] >= pr[0] and gap >= pr[1] and (pr[1] or gap == 0):
            press = h.press = [h.fields, h.fields + pr[2], st["run"]]
            print("press: START A B C from field %d for %d fields, run %d, %d fields after the last step" % (
                h.fields, pr[2], st["run"], gap), flush=True)
        if press and h.fields == press[1]:
            print("press: let go at field %d, run %d (%d steps since it began)" % (h.fields, st["run"], st["run"] - press[2]),
                  flush=True)
        if a.fwatch and (gap >= 2 or press and h.fields <= press[1] + 4):
            print("f %d run %d gap %d: %s" % (h.fields, st["run"], gap, " ".join(h.watched(a.fwatch))), flush=True)
        if press and h.s.peek(0x060003F8, 4) in (b"GUAR", b"STUB", b"SRES"):
            print("LEFT: the guard was entered by field %d (%d fields after the press began), run %d, %d steps after it "
                  "began; %s" % (h.fields, h.fields - press[0], st["run"], st["run"] - press[2],
                                 "in the press" if h.fields <= press[1] + 1 else "AFTER the press was let go"), flush=True)
            h.left = h.fields
            break
        if press and h.fields > press[1] + 900:
            print("NOT LEFT: 900 fields after the press was let go, run %d" % st["run"], flush=True)
            break
        if press and press[0] <= h.fields < press[1]:
            h.field({0: ["start", "a", "b", "c"]})
        elif a.idle:
            h.field(None)
        elif a.game == "br" and a.local_abcs_at is not None and a.local_abcs_at <= st["run"] < a.local_abcs_at + 30:
            h.field({0: ["start", "a", "b", "c"]})      # this console's player leaves (A+B+C+Start), any scene
        elif a.home and a.local_abcs_at is not None and st["run"] >= a.local_abcs_at:
            if not h.feed.leaving:                      # ... held until the guard is entered, whatever the game's script
                h.leave_at = h.fields
            if h.fields - h.leave_at < 120:
                h.field({0: ["start", "a", "b", "c"]})
            else:                                       # no vblank watch (Megamix): let go, and the helper's RESET
                if h.fields - h.leave_at == 121:
                    h.send(sb.ls_reset())
                    print("the helper's RESET at run %d" % st["run"], flush=True)
                h.field(None)
        elif a.game in SCRIPTS:
            btn = SCRIPTS[a.game][0](st["run"])
            if a.game == "br" and BR_SEAT in BR_ANALOG:
                h.s.sticks[0] = br_dir_stick(br_script(st["run"], BR_SEAT)[1])
            h.field({0: btn} if btn else None)
        elif a.local_abcs_at is not None and a.local_abcs_at <= st["run"] < a.local_abcs_at + 30:
            h.field({0: ["start", "a", "b", "c"]})
        else:
            d = DIRS[(st["run"] // 16) % len(DIRS)] if st["run"] % 400 < 300 else None     # then 100 runs idle
            h.field({0: [d]} if d else None)
        if h.home and h.home.left:
            print("left at run %d" % st["run"], flush=True)
            for _ in range(HOME_AFTER):         # the guard spins; nothing is sent
                h.s.run(1)
                h.fields += 1
                h.home.tick()
            break
        if a.br_zone:                   # the map draw's zone (GBR+0x26) and each player's height, once a run
            o1, o2 = h.u32(0x060FB064), h.u32(0x060FB068)
            y = [h.u32(o + 0x34) if 0x06000000 <= o < 0x06100000 else None for o in (o1, o2)]
            menu, n = None, h.u32(0x060FFFA8)      # MODE SELECT's task (PRGTTL 0x06079F80): its cap, cursor, row drawn
            for _ in range(64 if h.s.peek(0x060FFC00, 1)[0] == 1 else 0):
                if not 0x06000000 <= n < 0x06100000:
                    break
                if h.u32(n + 12) == 0x06079F80:
                    menu = h.s.peek(n + 16, 3).hex()
                    break
                n = h.u32(n)
            zlog.append((st["run"], h.s.peek(0x060FFC00, 1)[0], y[0], y[1], o1 == o2, h.s.peek(0x060FFC26, 1)[0],
                         h.s.peek(0x06034C8E, 10).hex(), menu))
        if a.br_pos and st["run"] % a.br_pos == 0 and st["run"] != getattr(h, "pos_run", None):
            h.pos_run = st["run"]
            pos = []
            for o in (0x060FB064, 0x060FB068):
                ob = h.u32(o)
                pos.append([int.from_bytes(h.s.peek(ob + k, 4), "big", signed=True) >> 16 for k in (0x30, 0x34, 0x38)]
                           if 0x06000000 <= ob < 0x06100000 else None)
            print(json.dumps(dict(pos=st["run"], field=h.fields, scene=h.s.peek(0x060FFC00, 1)[0], up=h.up_bytes,
                                  down=h.down_bytes, ahead=h.feed.have - st["run"], waits=h.feed.waits,
                                  wait_ends=h.wait_ends, p1=pos[0], p2=pos[1],
                                  pads=["%08x" % br_wide(st["run"], k) for k in (0, 1)])), flush=True)
        if a.watch_write:
            n = h.s.core.watch_count()
            if n:
                raw = ctypes.string_at(h.s.core.watch_log(), n * 28)
                for i in range(n):
                    pc, pr, wa, wv, cpu, sz, fr = struct.unpack_from("<7I", raw, i * 28)
                    wlog.append(dict(run=st["run"], pc="%08X" % pc, pr="%08X" % pr, a="%08X" % wa, v="%X" % wv, cpu=cpu, sz=sz))
                h.s.core.watch_set(ctypes.c_uint32(wlo if st["run"] >= a.watch_from else 0), ctypes.c_uint32(whi if st["run"] >= a.watch_from else 0))
            elif st["run"] >= a.watch_from:
                h.s.core.watch_set(ctypes.c_uint32(wlo), ctypes.c_uint32(whi))
        if a.watch_read:
            rlo, rhi = (int(x, 16) for x in a.watch_read.split(":"))
            h.s.core.watch_rlog.restype = ctypes.c_void_p
            h.s.core.watch_rcount.restype = ctypes.c_uint32
            n = h.s.core.watch_rcount()
            raw = ctypes.string_at(h.s.core.watch_rlog(), n * 28) if n else b""
            for i in range(n):
                pc, pr, ra, _, cpu, sz, _ = struct.unpack_from("<7I", raw, i * 28)
                g = rlog.setdefault((st["run"], cpu, pc, pr), [0, ra, ra])
                g[0] += 1
                g[1], g[2] = min(g[1], ra), max(g[2], ra)
            on = st["run"] >= a.rwatch_from
            h.s.core.watch_rset(ctypes.c_uint32(rlo if on else 0), ctypes.c_uint32(rhi if on else 0))
        if h.watch is not None:
            v = bytes(h.s.peek(h.watch, a.watch_n)).hex().upper()
            if v != getattr(h, "watch_v", None):
                h.watch_v = v
                print("watch run %d field %d: %s" % (st["run"], h.fields, v), flush=True)
                h.s.shot("watch%06d_%s.png" % (st["run"], v))
        if st["run"] in a.state_at and st["run"] not in getattr(h, "states", set()):
            h.states = getattr(h, "states", set()) | {st["run"]}
            h.s.save("state%06d.state" % st["run"])
        if a.shots and st["run"] and st["run"] % a.shots == 0 and st["run"] != shot_at:
            shot_at = st["run"]
            h.s.shot("run%06d.png" % st["run"])
        if h.fields - armed_at > a.runs * 8:
            break
        if st["run"] != getattr(h, "step_run", None):
            if a.gaps and getattr(h, "step_run", None) is not None and h.fields - h.step_at >= a.gaps:
                print("gap: %d fields with no step, fields %d-%d, after run %d" % (h.fields - h.step_at, h.step_at, h.fields,
                                                                                 h.step_run), flush=True)
            h.step_run, h.step_at = st["run"], h.fields
            if a.runlog:
                h.rl = getattr(h, "rl", None) or open(h.s.out / "runlog.txt", "w")
                h.rl.write("%d %s\n" % (st["run"], " ".join(h.watched(a.runlog))))
                h.rl.flush()
        elif a.stuck and h.fields - h.step_at > a.stuck:      # the game stopped stepping (a hang or a wait loop)
            print("stuck: no step for %d fields from run %d" % (a.stuck, st["run"]), flush=True)
            h.s.shot("stuck.png")
            (h.s.out / "stuck.bin").write_bytes(C_ram(h.s))
            h.s.save("stuck.state")
            break
        if watch is not None and st["run"] > watch:              # the held pad stopped the steps: say so, stop
            if st["run"] != getattr(h, "last_seen", None):
                h.last_seen, h.seen_at = st["run"], h.fields
            elif h.fields - h.seen_at > 600:
                print("no step for 600 fields from run %d" % st["run"], flush=True)
                break
    reset = None
    if a.reset_at:
        at = h.state()["run"]
        rh = h.s.peek(MB, 1)[0]
        for b in sb.ls_reset():
            h.s.poke(MB + 0x10 + rh, bytes([b]))
            rh = (rh + 1) & 0x7F
        h.s.poke(MB, bytes([rh]))
        h.s.shot("before_reset.png")
        for k in range(1200):           # the hook's run count starts again only if the console booted again
            h.s.run(1, None)
            if h.state()["run"] < at // 2:
                reset = dict(at_run=at, fields=k + 1)
                break
        h.s.run(240, None)
        h.s.shot("after_reset.png")
        print(json.dumps(dict(reset=reset)), flush=True)
        return
    st = h.state()
    h.s.shot("end.png")
    (Path(a.out) / "bup-after.bin").write_bytes(h.s.bup())
    runs = [r for r in sorted(h.rebuilt) if r in h.taken and r < st["run"] - 2]
    bad = [r for r in runs if h.rebuilt[r] >> (16 if h.width == 4 else 0) != h.taken[r]]    # the log: the button word
    f = h.feed
    out = dict(st, fields=h.fields - armed_at, packets=f.packets, up_bad=f.parser.bad, v2=f.v2, v3=f.v3,
               every=f.every, spare=f.spare(), rtt=f.rtt, waits=f.waits, queue=f.queue, aux=f.aux, naks=f.naks,
               bundles=f.have, wait_ends=h.wait_ends, pads_checked=len(runs), pad_bad=len(bad), first_bad=bad[:3],
               changed=sum(1 for r in runs if r and h.taken.get(r - 1) is not None and h.taken[r] != h.taken[r - 1]),
               leaving=getattr(f, "leaving", None), ring_max=h.ring_max, up_bytes=h.up_bytes,
               down_bytes=h.down_bytes, stick_up=h.stick_up, stick_match=h.stick_match, stick_runs=h.stick_runs)
    (Path(a.out) / "checks.json").write_text(json.dumps(sorted(h.checks.items())))
    out["digest"] = f.digest.hexdigest()[:16]
    if a.hold_wait:
        out["holds"] = [x + [flashes(h.s.out, x[0])] for x in h.hold_log]
    if h.home:
        out["home"] = h.home.report()
    if h.logic is not None:
        out.update(logic=h.logic, logic_at=h.logic_at, logic_runs=len(h.logic))
    if h.held:
        out.update(held=dict((str(k), v) for k, v in sorted(h.held.items())))
    if a.press:                         # [its first field, the field it was let go], the field the guard was entered
        out.update(press=getattr(h, "press", None) and h.press[:2], left=getattr(h, "left", None))
    if a.bup_slow:                      # [the field the write was asked, the first field it was seen over]
        out.update(slow=getattr(h, "slow_at", None))
    for p in a.peek:
        ad, n = p.split(":")
        out["peek_" + ad.lower()] = h.s.peek(int(ad, 16), int(n)).hex()
    if CANARY:                          # 256-byte blocks whose canary changed, as spans
        lo, hi = CANARY
        got, want = h.s.peek(lo, hi - lo), canary_pattern(lo, hi)
        bad = [lo + k for k in range(0, hi - lo, 256) if got[k:k + 256] != want[k:k + 256]]
        spans = []
        for b in bad:
            if spans and spans[-1][1] == b:
                spans[-1][1] = b + 256
            else:
                spans.append([b, b + 256])
        out["canary_changed"] = ["%08X-%08X" % (x, y - 1) for x, y in spans]
        out["canary_blocks"] = "%d of %d" % (len(bad), (hi - lo) // 256)
    if a.br_zone:
        (h.s.out / "zone.json").write_text(json.dumps(zlog))
    if a.watch_write:
        (h.s.out / "watch.json").write_text(json.dumps(wlog))
    if a.watch_read:
        (h.s.out / "rwatch.json").write_text(json.dumps([dict(run=k[0], cpu=k[1], pc="%08X" % k[2], pr="%08X" % k[3],
                                                             n=v[0], lo="%08X" % v[1], hi="%08X" % v[2])
                                                        for k, v in sorted(rlog.items())]))
    if a.game == "br":
        out["pool"] = h.pool
        print(pool_line(h.pool), flush=True)
    print(json.dumps(out), flush=True)


def sav1(save, own=False):
    """The session's save as the switchboard leaves it (launch.c): SAV1, data length, own, then the BupDir and data
    (save: b"" for a host with none)."""
    return b"SAV1" + struct.pack(">HH", max(len(save) - 36, 0), int(own)) + save


def bup_image(files):
    """A formatted 32 KB internal backup RAM holding files [(BupDir + data)], laid out as the BIOS keeps them
    (bupraw.c): a first block with the BupDir and a block list, the data running on through the listed blocks."""
    img = bytearray(b"BackUpRam Format" * 4 + bytes(32768 - 64))
    nxt = 2
    for f in files:
        d, data = f[:36], f[36:]
        n = 1
        while 30 + 60 * (n - 1) < 2 * (n - 1) + 2 + len(data):
            n += 1
        blocks = list(range(nxt, nxt + n))
        nxt += n
        stream = b"".join(struct.pack(">H", b) for b in blocks[1:]) + b"\0\0" + data
        a = blocks[0] * 64
        img[a:a + 34] = b"\x80\0\0\0" + d[:11] + d[23:24] + d[12:22] + d[24:32]
        img[a + 34:a + 64] = stream[:30].ljust(30, b"\0")
        for k, b in enumerate(blocks[1:]):
            img[b * 64 + 4:b * 64 + 64] = stream[30 + 60 * k:90 + 60 * k].ljust(60, b"\0")
    return bytes(img)


def bup_file(img, name):
    """The data of file name in a 32 KB internal backup RAM image (bup_image's layout, which the BIOS writes), or None."""
    for b in range(2, 512):
        a = b * 64
        if not img[a] & 0x80 or img[a + 4:a + 15].rstrip(b"\0") != name:
            continue
        size = struct.unpack(">I", img[a + 30:a + 34])[0]
        stream, blocks, used, i = bytearray(img[a + 34:a + 64]), [], 0, 0
        while True:
            while len(stream) < i + (size if blocks and not blocks[-1] else 2):
                if used >= len(blocks) or not 2 <= blocks[used] < 512:
                    return None
                stream += img[blocks[used] * 64 + 4:blocks[used] * 64 + 64]
                used += 1
            if blocks and not blocks[-1]:
                return bytes(stream[i:i + size])
            blocks.append(stream[i] << 8 | stream[i + 1])
            i += 2
    return None


def plain_disc(game, cue, out):
    """A --plain disc of the stock image with the HARNESS=1 hook (build-harness/), for this harness."""
    import subprocess
    g = GAMES[game]
    mk = SWB / "patches" / g["dir"] / g.get("mk", "mkgh.py" if game == "gh" else "mkfm.py")
    subprocess.run(["/usr/bin/python3", "-I", str(mk), cue, out, "--name", "LSH", "--plain",
                    "--hook", str(SWB / "patches" / g["dir"] / "build-harness" / "hook.bin")],
                   check=True, stdout=subprocess.DEVNULL)
    return str(Path(out) / "LSH.cue")


def run(game, cue, *extra, out=None):
    """One harness process (its own Beetle): the summary dict (OUT: its screenshots and bup-after.bin)."""
    import subprocess
    import tempfile
    sys.path.insert(0, str(HERE))
    from kit import kit
    out = out or tempfile.mkdtemp(prefix="lsh-%s-" % game)
    r = subprocess.run([str(kit() / ".venv" / "bin" / "python"), str(HERE / "lsharness.py"), game, cue, out] +
                       [str(x) for x in extra], capture_output=True, text=True, timeout=3600)
    last = [l for l in r.stdout.splitlines() if l.startswith("{")]
    if not last:
        raise AssertionError("harness failed: %s" % (r.stdout[-2000:] + r.stderr[-2000:]))
    return json.loads(last[-1])


if __name__ == "__main__":
    main()
