# Modem test: what to do at the Saturn

One Saturn at a time, on its own DreamPi. The DreamPi's own service stays as it is. Nothing is stored in the modem.

1. On that DreamPi, in a checkout of this branch, stop the usual helper: `sudo systemctl stop aether-sbhelper`
2. There too, start the test helper and leave it running (it must be on the DreamPi itself: the call goes to its port 20011):
   - real NetLink: `python3 online/helper/sbhelper.py --lab --lab-plan serial --lobby off` (15-20 minutes; never on the XBAND modem)
   - Japanese XBAND modem: `python3 online/helper/sbhelper.py --lab --lab-plan comp --lobby off` (about 10 minutes)
3. Start the link test disc (SBLINK, below). Touch nothing: it dials, measures and hangs up by itself.
4. The end: the Saturn shows `MODEM TEST ...: DONE`, a row per call and a line `CHOICE ...`. Take a photo.
5. Send `modem-test.txt` from the newest `online/helper/lab/S...` folder first, that file alone. Keep the folder for later.
6. Stop the test helper (Ctrl+C), then `sudo systemctl start aether-sbhelper`.

If the helper says it cannot listen, step 1 was missed. If nothing moves for 10 minutes, send what the log says.

## Making the discs, and the short game

- **SBLINK**, in this branch: `LT_COMMIT=e6c34a4 LOBBY_VERSION=261224 online/sb/build.sh` makes `online/sb/build/SBLINK/`. Track 01 (`SBLINK.bin`) md5: f9a0525368fa252eb45b88c688134726.
- **Room programs**, in a second checkout at the release source e46a6592: `git show <this branch>:online/notes/modem-test-room.patch | git apply`, then `ROOMS="4-c0 8-c0" LOBBY_VERSION=261225 online/sb/build.sh`.
- Check: `python3 -c "import sys,zlib;[print(f,'%08X'%zlib.crc32(open(f,'rb').read())) for f in sys.argv[1:]]" online/sb/build/switchboard*.bin`. switchboard.bin (as without ROOMS) 4B52C71D, -4-c0 (28800, NetLink only) 7C5394EC, -8-c0 (14400, XBAND) 80E66B37.
- **Discs**, still there, for each: `python3 online/tools/mkdisc.py --room online/sb/build/switchboard-4-c0.bin "Death Tank Zwei (Aether).cue" NEW_FOLDER`. It prints `room 4B52C71D ... -> 7C5394EC`.
- **Helper**, on both DreamPis, for both halves: this branch's, `python3 online/helper/sbhelper.py --keep-line 60`, the usual one stopped. It has no list of known discs, so it needs no option. The release's refuses two unlike discs in one room, also with `--allow-unknown-disc`.
- **Game:** Adaptive, 5 minutes with today's discs, then 5 with the new ones. Start each new disc by itself with no call up, never from an Aether room. Back in the menu, a 28800 call is lost: that is expected.
