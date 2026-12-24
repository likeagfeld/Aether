# Modem: compression off

**Question:** Does turning only compression off (error correction on) shorten the round trip?

**Verdict:** A little on a line test (130 to 122 ms); never tried in a game.

**Setup:** The link test disc on one Saturn; both ends are asked for `%C0`, or only the DreamPi's end (`lab/play_modem.sh comp_off`). A call counts only if the modem reports `lapm` with compression `none`.

**Read this first:** **Never done:** a game with compression off, a Japanese Saturn modem with only compression off, or a NetLink with compression off and the faster serial speed together. The test sheet of 2026-12-23 (Aether #15, comment 7979151058, `claude/latency-evening`) is ready and was not run. `comp_off` on 2026-12-08 also passed as a dial, without a separate number.

## Runs, newest first

### 2026-12-09: Does turning compression off (error correction on) lower the round trip on the NetLink?

- **Ran on:** NetLink, line test (as cited in the 12-22 test sheet)
- **Result:** Round trip 130 to 122 ms with 0 of 7,200 packets lost. Never tried in a game or on a Japanese Saturn modem.
- **Verdict:** works
- **Raw data:** gist 8ad4f76f9eaff00b462e6d5c3f48c723 (session S0FF11EF, see the next run)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7979151058)

### 2026-12-09: What are the round trips for the modem settings on our own NetLink (default, V.32bis answer, compression off, error correction off, both off)?

- **Ran on:** 1 real Saturn, NetLink, DreamPi, session S0FF11EF (also listed as 0FF11EF), 7,200-sample runs
- **Result:** Median round trip: default about 130 ms; V.32bis answer about 120 (now sent by the DreamPi by default); compression off alone about 122, 0 of 7,200 lost; error correction off 88-100, 0-3% lost; both off about 97. Rtt256 field is x256.
- **Verdict:** works
- **Raw data:** gist 8ad4f76f9eaff00b462e6d5c3f48c723 (B0FF-session-results.jsonl)
- **Source:** R11's private notes: modem setting measurements
