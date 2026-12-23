#!/usr/bin/env python3
"""The quiet-window check: a session step that uses this PC starts only when the PC is idle enough.

  python3 quiet.py [--cpu 25] [--free-gb 6] [--secs 10] [--wait SECS]
exit 0: CPU use over the sample was at or under the limit and at least that much memory is free; exit 1: not quiet
(the line says which, with the numbers); exit 2: this machine could not be measured. With --wait it samples again
until quiet or until SECS have passed. It measures and says no; it stops nothing.
Python 3.7+, standard library only (Windows and Linux)."""

import argparse
import sys
import time

CPU_MAX, FREE_GB_MIN, SECS = 25.0, 6.0, 10.0


def _win_times():
    import ctypes
    from ctypes import wintypes
    idle, kern, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
    if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user)):
        raise OSError("GetSystemTimes failed")

    def n(ft):
        return (ft.dwHighDateTime << 32) | ft.dwLowDateTime
    return n(idle), n(kern) + n(user)           # the kernel's time includes the idle time


def _win_free():
    import ctypes

    class Mem(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + \
                   [(k, ctypes.c_ulonglong) for k in ("ullTotalPhys", "ullAvailPhys", "ullTotalPageFile",
                                                      "ullAvailPageFile", "ullTotalVirtual", "ullAvailVirtual",
                                                      "ullAvailExtendedVirtual")]
    m = Mem()
    m.dwLength = ctypes.sizeof(Mem)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        raise OSError("GlobalMemoryStatusEx failed")
    return m.ullAvailPhys


def _linux_times():
    with open("/proc/stat") as f:
        v = [int(x) for x in f.readline().split()[1:]]
    return v[3] + (v[4] if len(v) > 4 else 0), sum(v[:8])


def _linux_free():
    with open("/proc/meminfo") as f:
        for line in f:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) * 1024
    raise OSError("no MemAvailable in /proc/meminfo")


def samplers():
    """(times, free): times() -> (idle, total) counters; free() -> bytes of memory available."""
    return (_win_times, _win_free) if sys.platform == "win32" else (_linux_times, _linux_free)


def cpu_percent(before, after):
    idle, total = after[0] - before[0], after[1] - before[1]
    if total <= 0 or idle < 0:
        raise OSError("the CPU counters did not advance")
    return max(0.0, min(100.0, 100.0 * (1.0 - idle / float(total))))


def measure(secs=SECS, times=None, free=None, sleep=time.sleep):
    """(cpu %, free GB): the CPU over `secs`, the least free memory seen at its two ends."""
    if times is None or free is None:
        times, free = samplers()
    t0, f0 = times(), free()
    sleep(secs)
    return cpu_percent(t0, times()), min(f0, free()) / float(1 << 30)


def verdict(cpu, free_gb, cpu_max=CPU_MAX, free_min=FREE_GB_MIN):
    """(quiet, line)."""
    why = []
    if cpu > cpu_max:
        why.append("CPU %.0f %% is above %.0f %%" % (cpu, cpu_max))
    if free_gb < free_min:
        why.append("%.1f GB free is under %.0f GB" % (free_gb, free_min))
    if why:
        return False, "NOT QUIET: " + "; ".join(why)
    return True, "quiet: CPU %.0f %% (limit %.0f %%), %.1f GB free (at least %.0f GB)" % (cpu, cpu_max, free_gb, free_min)


def check(cpu_max=CPU_MAX, free_min=FREE_GB_MIN, secs=SECS, wait=0.0, times=None, free=None, sleep=time.sleep,
          clock=time.monotonic, say=print):
    """True when a sample is quiet; with wait, samples again until one is or `wait` seconds have passed."""
    end = clock() + wait
    while True:
        ok, line = verdict(*measure(secs, times, free, sleep), cpu_max=cpu_max, free_min=free_min)
        say(line)
        if ok or clock() >= end:
            return ok


def main(argv=None):
    ap = argparse.ArgumentParser(description="refuse to start a session step on a busy PC")
    ap.add_argument("--cpu", type=float, default=CPU_MAX, help="most CPU use, percent (default %(default)s)")
    ap.add_argument("--free-gb", type=float, default=FREE_GB_MIN, help="least free memory, GB (default %(default)s)")
    ap.add_argument("--secs", type=float, default=SECS, help="the sample's length (default %(default)s)")
    ap.add_argument("--wait", type=float, default=0.0, help="sample again for up to this many seconds until quiet")
    a = ap.parse_args(argv)
    if a.secs < 1 or not 0 < a.cpu <= 100 or a.free_gb < 0:
        ap.error("--secs is at least 1, --cpu is 1 to 100, --free-gb is not negative")
    try:
        return 0 if check(a.cpu, a.free_gb, a.secs, a.wait) else 1
    except OSError as e:
        print("quiet: this machine could not be measured: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
