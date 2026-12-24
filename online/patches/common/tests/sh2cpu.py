"""Runs a built hook (build/hook.elf) on the host, on sh2cpu.c's SH-2. traps: {address: function(cpu)}, called in place of
the code there; r4-r7 are the arguments and the return value goes to r0."""

import ctypes
import os
import shutil
import struct
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
U32 = ctypes.c_uint32
RETURN = 0x0FFE             # call()'s return address


class State(ctypes.Structure):
    _fields_ = [("r", U32 * 16)] + [(n, U32) for n in ("pc", "pr", "gbr", "vbr", "mach", "macl", "sr", "t", "q", "m")] + [
        ("stop", U32 * 16), ("nstop", U32), ("fixed", (U32 * 2) * 16), ("nfixed", U32), ("inside", (U32 * 2) * 16),
        ("ninside", U32), ("hi", ctypes.c_uint8 * 0x100000), ("lo", ctypes.c_uint8 * 0x100000)]


def library():
    """sh2cpu.c built for this host (None: no cc)."""
    cc = shutil.which("cc")
    if not cc:
        return None
    tmp = tempfile.mkdtemp()
    try:
        so = os.path.join(tmp, "sh2cpu.so")
        subprocess.check_call([cc, "-O2", "-std=c99", "-Wall", "-Wextra", "-Werror", "-Wno-implicit-fallthrough", "-shared",
                               "-fPIC", "-o", so, os.path.join(HERE, "sh2cpu.c")])
        lib = ctypes.CDLL(so)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    lib.sh2_run.restype = lib.sh2_size.restype = U32
    assert lib.sh2_size() == ctypes.sizeof(State)
    return lib


def sections(elf):
    """[(address, bytes)] of a 32-bit big-endian ELF's loaded sections."""
    off, num = struct.unpack(">I", elf[32:36])[0], struct.unpack(">H", elf[48:50])[0]
    out = []
    for i in range(num):
        _, kind, flags, addr, at, size = struct.unpack(">6I", elf[off + 40 * i:off + 40 * i + 24])
        if kind == 1 and flags & 2 and size:
            out.append((addr, elf[at:at + size]))
    return out


class Cpu:
    def __init__(self, lib):
        self.lib, self.s, self.traps = lib, State(), {}
        self.s.sr = 0xF0

    def at(self, a):
        a &= 0x1FFFFFFF
        return ctypes.addressof(self.s.hi) + a - 0x06000000 if a >= 0x06000000 else ctypes.addressof(self.s.lo) + a - 0x00200000

    def get(self, a, n):
        return ctypes.string_at(self.at(a), n)

    def put(self, a, data):
        ctypes.memmove(self.at(a), bytes(data), len(data))

    def word(self, a):
        return struct.unpack(">I", self.get(a, 4))[0]

    def set_word(self, a, v):
        self.put(a, struct.pack(">I", v))

    def ranges(self, name, spans):
        for i, (lo, hi) in enumerate(spans):
            getattr(self.s, name)[i][0], getattr(self.s, name)[i][1] = lo, hi
        setattr(self.s, "n" + name, len(spans))

    def run(self):
        """To RETURN, or out of the inside ranges when those are set; the traps on the way are called."""
        s = self.s
        far = [a for a in self.traps if a >= 0x1000]
        for i, a in enumerate(far):
            s.stop[i] = a
        s.nstop = len(far)
        while True:
            x = self.lib.sh2_run(ctypes.byref(s), 50000000)
            if x:
                raise RuntimeError("%08X at %08X" % (x, s.pc))
            f = self.traps.get(s.pc)
            if f is None:
                return
            s.r[0] = (f(self) or 0) & 0xFFFFFFFF
            s.pc = s.pr

    def call(self, f, *args):
        """f(*args), a fifth argument on the stack."""
        for i, a in enumerate(args[:4]):
            self.s.r[4 + i] = a & 0xFFFFFFFF
        self.s.r[15], self.s.pr, self.s.pc = 0x060FFB00, RETURN, f
        if len(args) > 4:
            self.set_word(0x060FFB00, args[4])
        self.run()
        assert self.s.pc == RETURN, "%08X" % self.s.pc
        return ctypes.c_int32(self.s.r[0]).value
