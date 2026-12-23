# libsatiator (vendored, locally patched)

libsatiator (James Laird-Wah / abrasive, https://github.com/satiator/libsatiator, public domain). License headers are kept in each file; see CREDITS.md.

Local change (2026-11-27): exec_cmd/buffer_xfer count completed and timed-out commands in `s_diag` (satiator.h), read by the menu's hang watchdog row and the music's timeout recovery; no protocol change.

Local change (2026-11-27, hardware: a 477 GB card held one command ~2.5 s): `s_diag.busy` holds the CR1 word of the command whose exec_cmd wait (CMOK, then the caller's bit) is running; an answer clears it, a timeout leaves it set until the next answer. Two stores in exec_cmd, no callback from the poll loop (the V-blank interrupt already runs during the wait, HWF-57): the menu's V-blank hook reads it so a long wait shows as "card busy", not a hang. No protocol change.

Local change (0.2, the launcher's full-speed eye): `s_wait_fn` (satiator.h), NULL by default; while set, exec_cmd's CMOK and completion waits call it every `SAT_WAIT_POLLS` (256) polls with the HIRQ register and the awaited bit, so LAUNCHER.BIN decodes its loading-screen frames in the time the CPU only waits for the card. The hook issues no command; no protocol change. `buffer_xfer`'s DRDY wait and data loop do not call it.

Local change (2026-12-03, live test: online, the card stalled on a path upload): `s_cmdlog` (satiator.h) keeps the last 16 commands' CR1 words, the last 7 printable bytes of each buffer upload (the file name of the path before an open, stat, chdir, opendir or emulate), and the files open now and at most (s_open answered, s_close sent). exec_cmd stores the CR1 word, buffer_xfer's write side calls one cold helper for the bytes, before the command is issued (2026-12-22: after DRDY, an upload that was never answered showed no path); the menu's hang watchdog shows them. No protocol change.

Local change (2026-12-23): `s_absent` (declared in menu/app/drive.h: satiator.h is pinned by manager/golden/sources.txt), 0 by default and set by the menu (menu/app/drive.c) when the drive answered as an ordinary CD drive: exec_cmd then returns `-FR_NO_FILE` without issuing a command. Not compiled into LAUNCHER.BIN. No protocol change.
