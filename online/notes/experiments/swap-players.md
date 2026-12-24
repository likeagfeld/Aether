# Games: swapping players while a game runs

**Question:** Does changing who is player 1 from the host's page take effect at once?

**Verdict:** Doesn't in Virtua Fighter 2 and Oasis.

**Setup:** Two real Saturns.

## Runs, newest first

### 2026-12-18: Does swapping who is player 1 from the host's web page take effect mid-game?

- **Ran on:** 2 real Saturns, NetLink, Per player delay room
- **Result:** Tried in Virtua Fighter 2 and Legend of Oasis: nothing changed, Rudger's Saturn stayed seat 2 in every session. Farkus's log (found 12-21): both requests were accepted (seat ... -> OK) but under Per player nothing applied them; logs said "ports from frame 0" and stats read "frame 0" while runs reached 23,347. Cause: swap goes to the idle relay's port map, not the edge session.
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7861025667) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7861130637) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7910812605)
