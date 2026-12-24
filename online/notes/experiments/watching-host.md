# Rooms: a host who only watches

**Question:** What happens when the host watches and every player leaves?

**Verdict:** The helper hung; fixed, tested in the helper only.

**Setup:** Helper tests, after an emulator run got stuck.

**Read this first:** Whether a watching console's picture moves through Bomberman's opening is **unclear**: it was only tried against a scripted player.

## Runs, newest first

### 2026-12-23: Does a host helper with only watchers left hang, and does the fix hold?

- **Ran on:** Helper tests and repro
- **Result:** Host's helper looped forever and answered nothing when host watched and every player left or dropped (Per player games hung or ran on with idle pads); fix: 28 new tests of which 23 fail on the old helper, 1,956 run in all with only the known test_dreampi_testkit failure; not tried with a real Saturn; Bomberman doesn't read leave buttons while it waits for a frame so A+B+C+Start did nothing during the hang
- **Verdict:** works (host tests)
- **Raw data:** claude/watch-host-end 10a1a77b7
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8013412331)

### 2026-12-23: Does a room host who only watches hang the helper when every player leaves?

- **Ran on:** Emulator/helper repro on 93cd6bc1f's helper
- **Result:** Host's helper goes into an endless loop and stops answering, host Saturn stands still; fine as long as one player stays; reproduced, fix helper only not in today's build
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8006037604)
