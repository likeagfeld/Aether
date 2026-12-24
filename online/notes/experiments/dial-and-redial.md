# DreamPi: dialling again

**Question:** How long do a dial, a redial and a dropped call take to come back?

**Verdict:** About 26-60 s when nothing goes wrong; slow cases explained in part.

**Setup:** Logs of real DreamPis, and helper tests for the timers.

## Runs, newest first

### 2026-12-22: How long until a seat is freed after each kind of call drop?

- **Ran on:** Host test harness (Dropped), merged with AO d56f850e
- **Result:** Seat gone after: from the menu 121 s; from a disc's room screen 121 s; Lite disc with no menu 241 s; in a game after GO 241 s; while loading 241 s; while returning 241 s; each returned in time to the same seat. A Saturn switched off mid-game still shows 240 s.
- **Verdict:** works
- **Raw data:** branch claude/room-ghosts (410f498f0)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7962504035)

### 2026-12-22: How long do in-room call drops take to come back?

- **Ran on:** Logs of Farkus's DreamPis
- **Result:** Of 14 in-room drops in the logs, 8 were back in 90 s and 10 in 120 s. 120 s chosen (matches GONE_LEAVE_S).
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7959794272) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7959952824)

### 2026-12-18: How long does a real redial take?

- **Ran on:** 1 real Saturn on Farkus's DreamPi, log of Dec 18
- **Result:** One real redial: call ended 15:07:22, Saturn back 15:08:01, so 39 s (after a game). Single sample; asked to measure a full power-off and boot back into the room too.
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7955180270)

### 2026-12-10: What do dropped DTMF "726" dial and Farkus's second Saturn link-test drift mean?

- **Ran on:** Real Saturns, link tests
- **Result:** Dropped DTMF 726: nothing captured, blocked until the DreamPi journal of that redial is kept; Farkus's second Saturn drift +-230 in link tests while it reports 59.8 fields/s, not a gameplay issue, meaning of drift unclear
- **Verdict:** never finished
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7605850572)

### 2026-12-09: Why did first dial attempts fail in session 0FF11EF?

- **Ran on:** 1 real Saturn + DreamPi vs Farkus's real Saturn on his DreamPi, lab mode
- **Result:** Every failed first attempt came right after a DreamPi service switch: 7 of 7 first-attempt dial failures on A, 0 failures on dials with no switch before them (e.g. switch at 03:01:37, Starting dcvoip 03:01:49, first Heard 03:02:46, 57 s later); DreamPi startup takes about 35-45 s before listening; B's S0 probe, S1 #0, S2 default #2, ec_off/ec_comp_off no-RESULTs and S8 #0 fit the same race; fix: wait for LISTENING before DIAL (cap 180 s)
- **Verdict:** works
- **Raw data:** gist https://gist.github.com/likeagfeld/7dd9ce309d213137ee2c0d86511ffb65 (A), gist 8ad4f76f9eaff00b462e6d5c3f48c723 (B)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7536926407) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7537350276) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7539271573) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7539560423)

### 2026-12-08: Does a Saturn redial by itself after the helper restarts or the line drops?

- **Ran on:** 1 real Saturn (Farkus's) in SBLINK, DreamPi
- **Result:** Restarting the helper made the Saturn redial and reconnect at 14400 by itself within about 40-60 s each time (21:54 -> 21:55:14, 22:17:52 -> 22:18:54, 23:22, 00:56:29 -> 00:57, 04:41:33 -> 04:42:10); later Rudger's real Saturn redialled about 80 s after a DreamPi restart that had hung for about 72 min (corrects an earlier claim that SBLINK does not redial)
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7532513077) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7548614245) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7549619260) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7551627039)

### 2026-12-08: Why did some dials take 75-135 s to come up, and is the DreamPi the slow part?

- **Ran on:** Real DreamPi journal, about 55 calls 12:44-15:14, session S92161FE
- **Result:** Good dials accepted 26-29 s after line_down and up 0.3 s later; late accepts 75-85 s; one type accepted at about 35.7 s then about 150 s with no frames (EC off). DreamPi: re-listen about 2 s after NO CARRIER, Heard to ATA 3-4 s, ATA to Modem Linked 13-14 s (sometimes 22-24 s), only 3 ATA failures (no CONNECT in 25 s); NO CARRIER to Heard 51, 58, 82 and 135 s against 8-11 s or 27-29 s normally, so slow cases sit on the Saturn side; Saturn's dial record on bad calls read "AT? Z no answer"
- **Verdict:** unclear
- **Raw data:** gist dd862af0052d52a86aae98c4ca908fbf (B921-sb-lab-dreampi.log, B921-dreampi.log)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7525957288) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7526436269)

### 2026-12-08: How fast does a real DreamPi answer the next call after a hang-up?

- **Ran on:** 1 real Saturn, NetLink, DreamPi (Rudger's) in lab session S900A3D3
- **Result:** First-attempt dials failed with call lost: the DreamPi accepted again 82.4 s after the call went down (line_down to accepted 75 s), after which the Saturn's dial had given up; the retry accepted 26.3 s after line_down with derived recovery 1.7 s; also an earlier "ATA: no CONNECT in 25 s; listening again" cycle. Every retry passed
- **Verdict:** works
- **Raw data:** gist 97d59415a6ab33b59a4e4ec6cc17c8c1
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7507308743)
