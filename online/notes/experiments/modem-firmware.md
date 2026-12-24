# Modem: reading the NetLink's firmware

**Question:** Where does the NetLink spend its time, and could a setting shorten it?

**Verdict:** Unclear: reading only, nothing sent to a modem.

**Setup:** A community decompile of the NetLink's firmware, not verified.

**Read this first:** The next step it suggests is a line test at 14400, 28800 and 57600, each with and without `AT%C0`, on a real NetLink. **Not done.**

## Runs, newest first

### 2026-12-24: What does NetLink firmware (decompile read, nothing sent to a modem) say about delay, and what did Rudger's side measure before?

- **Ran on:** Reading of an unverified firmware decompile; earlier own measurements on a NetLink (dates not given)
- **Result:** Error-correction frame closes at 128 bytes or when a timer runs out after the last byte, with compression on the wait happens twice; timer chosen by the Saturn's serial speed from a 14-entry table (values at offset 0x0FB92 missing from the export, no AT command found); earlier own measurements on a NetLink: serial 28800 gave 84 ms round trip instead of 95-102, compression off alone 122 instead of 130; both together about 15-22 ms (estimate); asked for a line test: serial 14400, 28800, 57600 each with and without AT%C0; Japanese Saturn modem: 28800 unusable
- **Verdict:** unclear
- **Raw data:** switchboard issue 20 firmware export (EPROM image md5 e9f37729...)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8033025256)
- **Second record of this run:** Estimated: a frame closes at 128 bytes or when a timer runs out after the last byte, twice with compression; the timer comes from a 14-entry table chosen by the Saturn's serial speed (values not in the export). Estimates: serial 28800 plus AT%C0 together about 15-22 ms a round trip on a real NetLink (28800 serial measured 11-18 ms less on our NetLink, 95-102 -> 84 ms; %C0 130 -> 122 earlier); new firmware only 2-6 ms more; about 70 ms out of reach; error correction + compression cost about 33 ms (130 -> 97 both off). Plan: ask for the 14 table bytes at 0x0FB92; line test at 14400/28800/57600 with and without %C0 after the tunnel fix. AT\*\* and EEPROM writes are never sent. (\~/Projects/scratchpad/aether-delay-evidence/2026-12-24-netlink-firmware.md; R11's private notes: modem setting measurements)
