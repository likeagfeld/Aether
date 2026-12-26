# Games: swapping players while a game runs

**Question:** Does changing who is player 1 from the host's page take effect at once?

**Verdict:** Doesn't in Virtua Fighter 2 and Oasis.

**Setup:** Two real Saturns.

## Runs, newest first

### 2026-12-26: Does a swap still work once a port only goes to a console that is up to date?

- **Ran on:** Emulator, a room of three with our Sega Rally disc, Adaptive, line model 14400,15; helper of `claude/port-handover` 287ecf5fa
- **Result:** The watcher took seat 2 in the race at frame 1314. All three consoles got the same bundles (four digests), 0 splits over 709 compared checks; both leavers were back in the room after 14 s. The refusals themselves (still starting, too far behind, back to the room) ran in helper tests only.
- **Verdict:** works
- **Raw data:** `~/sblab/all34/room-handover` on R11's Mac
- **Source:** this run

### 2026-12-18: Does swapping who is player 1 from the host's web page take effect mid-game?

- **Ran on:** 2 real Saturns, NetLink, Per player delay room
- **Result:** Tried in Virtua Fighter 2 and Legend of Oasis: nothing changed, Rudger's Saturn stayed seat 2 in every session. Farkus's log (found 12-21): both requests were accepted (seat ... -> OK) but under Per player nothing applied them; logs said "ports from frame 0" and stats read "frame 0" while runs reached 23,347. Cause: swap goes to the idle relay's port map, not the edge session.
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7861025667) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7861130637) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7910812605)
