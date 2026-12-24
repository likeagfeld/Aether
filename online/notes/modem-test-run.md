# Modem test: what to do at the Saturn

One Saturn at a time, on its own DreamPi. The DreamPi's own service stays as it is. Nothing is stored in the modem.

1. On the DreamPi (or the PC the helper runs on), stop the usual helper: `sudo systemctl stop aether-sbhelper`
2. In the test branch's folder, start the test helper and leave it running:
   - real NetLink: `python3 online/helper/sbhelper.py --lab --lab-plan serial --lobby off` (15-20 minutes; never on the XBAND modem)
   - Japanese XBAND modem: `python3 online/helper/sbhelper.py --lab --lab-plan comp --lobby off` (about 10 minutes)
3. Start the link test disc (SBLINK) built from this branch. Touch nothing: it dials, measures and hangs up by itself.
4. The end: the Saturn shows `MODEM TEST ...: DONE`, a row per call and a line `CHOICE ...`. Take a photo.
5. The helper's log ends with the same table; `modem-test.txt` is in the newest `online/helper/lab/S...` folder. Send that folder.
6. Stop the test helper (Ctrl+C), then `sudo systemctl start aether-sbhelper`.

If the helper says it cannot listen, step 1 was missed. If nothing moves for 10 minutes, send what the log says.
