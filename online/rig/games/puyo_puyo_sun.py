"""Puyo Puyo Sun on the rig."""

from .common import dec_bits, dec_local

GAMES = {
    "puyo": dict(dir="puyo-puyo-sun", hook_base=0x06003000, mailbox=0x06003FF8, boot=(), mk="mkpuyo.py", mb=0x06003E00,
                 save=0x002FC000),
}

# Puyo Puyo Sun: the normal game's bss, low RAM, slRandom. PUYO_NOISE: the PCM library's clock (the CPU's timer) and count,
# GFS's work area, the loader's countdown while it waits for the drive, SGL's drawing lists (its table at 0x060B0EDC).
PUYO_LOGIC = ((0x060B0F80, 0x060FF000), (0x00200000, 0x00300000), (0x060FFF3C, 0x060FFF40))
PUYO_NOISE = ((0x060B6C18, 0x060B6C20), (0x060CC7F4, 0x060CC7F8), (0x060C8C4C, 0x060CA86C), (0x060CD8D4, 0x060CD8D8),
              (0x060DC000, 0x060FC000))

SCRIPTS = {"puyo": (dec_local, dec_bits)}
LOGIC = {"puyo": (PUYO_LOGIC, PUYO_NOISE)}
