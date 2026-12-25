"""Checked edits of a game's program file, and the slRandom and hit test that Sega AM2's fighters get from them."""

# Virtua Fighter 2's vf2_rand (its hook.c), over copy routines of Sega's library that neither game calls: the master SH-2
# draws as slRandom does, the slave, which does player 2's step, from a state of its own.
RAND_AT = 0x060040A8
COPIES = ("3540 890C E700 3670 8909 3546 8909 356C 346C 75FF 6750 4610 2474 8FFB 75FF 000B 0009 6754 4610 2470 8FFB 7401"
          "000B 0009 3540 890E E700 3670 890B 6763 3546 8D0A 4601 357C 347C 75FC 6751 4610 2475 8FFB 75FE 000B 0009 6755"
          "4610 2471 8FFB 7402 000B 0009 3540 890E E700 3670 890B 6763 3546 8D0A 4609 357C 347C 75FC 6752 4610 2476 8FFB"
          "75FC 000B 0009 6756").replace(" ", "")
RAND = ("E0E0 6002 4028 4000 8907 D10C C6CF 0017 D10B 001A 301C A009 C2CF D10A 6012 D107 0017 D107 001A 301C"
        "D106 2102 6109 4029 431A 4100 E100 000B 301E 0009 41C6 4E6D 0000 3039")      # then the state's address

# The hit test's second pass has both SH-2s "or" hits into the same longs with no lock; the master sets each bit again.
WHOLE_AT = 0x060040F0
WHOLE = ("D40C D20D D50D E716 E601 6146 6026 2008 890A 6353 2118 8907 4101 8B02 6032 206B 2302 2118 8FF8 7304"
         "4710 8FEE 4600 D104 000B 0009")


def over_copies(at, new, first=RAND_AT):
    """The edit that puts new at `at`; first: where the copy routines begin in this game."""
    off = 2 * (at - first)
    return at, COPIES[off:off + len(new.replace(" ", ""))], new


def whole_hits(rows, radii, columns, result, at=WHOLE_AT, first=RAND_AT):
    """Per sphere of player 2 a long of hits and a radius (0: no sphere); the hits by player 1's sphere; r1 on return."""
    return over_copies(at, WHOLE + "%08X %08X %08X %08X" % (rows + 0x20000000, radii, columns + 0x20000000, result), first)


def own_random(slrandom, literal, state):
    """slRandom's address, that of its multiplier literal (which nothing else may read), the slave's state (a long)."""
    return ((slrandom + 2, "C6CF", "412B"),                             # jmp @r1, the literal
            (literal, "41C64E6D", "%08X" % RAND_AT),
            over_copies(RAND_AT, RAND + "%08X" % (state + 0x20000000)))     # past both caches


def edit(blob, base, name, edits):
    """edits: (address, stock words, new words) in hex; every stock word is checked before any is written."""
    edits = [(at - base, bytes.fromhex(old), bytes.fromhex(new)) for at, old, new in edits]
    for off, old, new in edits:
        if len(old) != len(new) or blob[off:off + len(old)] != old:
            raise SystemExit("%s at %08X does not hold the words this patch was written for" % (name, base + off))
    for off, _, new in edits:
        blob[off:off + len(new)] = new
