# Linking: two helpers finding each other

**Question:** Do helpers find each other through the matchmaker, in one house and across the internet?

**Verdict:** Works; two in one house need the newer helper.

**Setup:** Real routers and DreamPis, and helper tests with many made-up players.

## Runs, newest first

### 2026-12-23: Does Farkus's second helper log of 4:40 to 4:50 PM match the matchmaker request loop?

- **Ran on:** Real helper log, 48 lines
- **Result:** Last wait went in at 21:40:53, requests began at 21:47:41 (6 min 48 s later, refresh comes 5 to 7 minutes after the wait), a "nobody waiting" every 3 s, stopped when the Saturn went away for the start at 21:49:12; Rudger's side: this is the fault fixed in lobby-look 409f4a46f; Farkus's runner recount: matches in worst 92 s after a lost entry 31 -> 2 (5 seeds), entry back at matchmaker 98-99% of next 15 minutes vs 0%; healthy lobby 54 of 54 logs identical; old code single newcomer still linked after 9.5 s in 10 of 10 runs, cost was matchmaker load about 40 requests a minute
- **Verdict:** works
- **Raw data:** claude/lobby-look 409f4a46f
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8018152797) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8018254238) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8022445925)

### 2026-12-23: Why did a helper send a matchmaker request every 3 s for 92 s?

- **Ran on:** Real helper log (Farkus's second helper 4:47:41 to 4:49:13 PM, 31 requests, all "nobody waiting") plus Rudger's simulation
- **Result:** Real: 31 requests in 92 s while its Saturn was away; simulated: 31 matches in 92 s becomes 2 with the fix; cause: waiting helper's entry gone from matchmaker, next refresh (5-7 min) finds nobody and starts again at once forever; same code in AO; Rudger's simulation stops once the helper knows its Saturn is away, which does not match Farkus's case (log of 4:40 to 4:50 PM requested); 11 new tests, 10 prove_fail entries caught, not run on real helpers
- **Verdict:** works (simulation), unclear whether it explains the real log
- **Raw data:** claude/lobby-look 409f4a46f
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8015636691) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8016147805) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8015479674)

### 2026-12-23: Do two helpers joining the lobby together find each other sooner with the lobby-look fix?

- **Ran on:** Simulation, 200 tries each
- **Result:** Tries over 40 s before to after: 2 players 0 s 47 to 4%, 0.5 s 54 to 5%; 3 players 32 to 10% and 18 to 0%; 6 players 28 to 23% and 26 to 26%; one new plus one AO helper 47% and 54% to 0%; one new plus two AO stays 32%; requests in an hour 1,225 to 1,230; joining 6-40 s after a lone player: 3.4 s average, up from 2.8; Farkus's recount: 2 players 28 to 3 of 60 and 32 to 3; 3 players 12 to 1 and 18 to 0; 6 players 6 to 4 and 6 to 6; one new plus AO 0 of 60; one new plus two AO 11 of 40 vs 12 and 18 vs 18; Farkus's real logs of the night do not show the fault (helpers joined unlinked only once, 5.7 s apart)
- **Verdict:** works (simulation)
- **Raw data:** claude/lobby-look 9f058968e
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8013413554) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8015479674)

### 2026-12-23: Does house-public-first (Automatic tries the public address first) hold up in tests?

- **Ran on:** Helper tests on GitHub runners (Python 3.7, 3.13), code reading; no real router
- **Result:** 10 + 1 tests: 7 red on c04013a7 then all green; cost where router cannot hairpin 5.0-5.5 s more per household link, a house with no internet 5 s; runners 3.7 1,343 run all pass (1 skip); 3.13 2,003 run, 1 failure (needs file owner's uid), 10 skips; online, tools and manager jobs red in files not touched (7, 1 and 1 failures); no hardware run; Rudger's review: asks to store that a public IP did not answer, no mutations yet
- **Verdict:** unclear
- **Raw data:** claude/house-public-first 3f08f06
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8010699670) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8010929929)

### 2026-12-23: Do two helpers arriving at the matchmaker together find each other?

- **Ran on:** Emulator/helper rig, branch claude/lobby-look
- **Result:** Two helpers arriving together pop their own matchmaker entries and miss each other; fix is up to 3 looks after 4-10 s (later: a lost entry made a request every 3 s for ever, fixed). No numbers given in the note; tables in report.md.
- **Verdict:** works
- **Raw data:** \~/sblab/linking-2026-12-23 (report.md)
- **Source:** R11's private notes: aether online plan

### 2026-12-22: Do two restarted helpers relink when both routers rewrote the port and both mappings are gone?

- **Ran on:** Host test harness (Hairpin); no router or DreamPi
- **Result:** Two restarted helpers never relinked when both ports were rewritten and both mappings gone; with one side rewritten they did. Fixed by saving ext_port and calling both ports; tests pass. No real router has run it.
- **Verdict:** works
- **Raw data:** branch claude/nat-port-rewrite (977e919)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7962613468)

### 2026-12-22: Do two DreamPis behind one home router link quickly through the public address (hairpin)?

- **Ran on:** 2 DreamPis, one router, helper at AO 5551453c
- **Result:** Link took about 90 s. A HELLO arrived from a rewritten source port (:1266 instead of 20011) and was refused; the other direction was dropped (no HELLO from it logged 12:39:20-51); it linked at 12:40:54-55 only when both 10 s finds ran at the same moment. Cause of the dropped direction unknown (router state left from morning restarts is a guess, unchecked).
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7951836572) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7951894768)

### 2026-12-18: Can Farkus's second DreamPi join Rudger's room on the session helper?

- **Ran on:** 2 real Saturns, NetLink, two DreamPis behind one router
- **Result:** Farkus2 was not visible: both DreamPis registered the same public address on UDP 20011, so introductions timed out ("no link in 30s"). Moving that DreamPi to UDP 20012 fixed it.
- **Verdict:** works
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7849770068) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7849797739)

### 2026-12-17: How much matchmaker traffic and how fast do lobby merges happen with one waiting "door" per lobby instead of every member waiting?

- **Ran on:** Simulation (test_e2e matchmaker model)
- **Result:** 6-player lobby: about 204 matchmaker requests in 10 minutes, down from 1216. Cold-start merges: 289/300 within 120 s and all by 158 s, against all by 377 s before. Handover 5 s after BYE, 8 s after a silent drop.
- **Verdict:** works
- **Raw data:** branch claude/lobby-door (df6f3a309)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7798977652)

### 2026-12-10: Can two helpers in one household link out through one public endpoint?

- **Ran on:** 2 real Saturns' helpers (Farkus's Saturn and Farkus's second Saturn) behind one NAT, plus Rudger's Saturn
- **Result:** Failed: both on local UDP 20011 behind a port-preserving NAT get the same public endpoint, second helper never links ("no link in 30s", "did not answer HELLO in 10s"), Rudger's Saturn ignores intro because address already linked; confirmed by capture; workaround helper on link port 20012 plus router forward; adding the forward reset the router's NAT mappings and Farkus's public port moved from 20011 to 1237 at 18:41:46; then Rudger's Saturn linked to both
- **Verdict:** doesn't
- **Raw data:** capture not posted; branch testkit 1e62331 (SBTEST_UDP_PORT)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7596281560) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7596292394) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7596823669) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7596958614)

### 2026-12-03: Do three helpers behind one household connection link to a friend's helper?

- **Ran on:** Real Saturn via DreamPi + emulator + MiSTer, same public address
- **Result:** First call of the real Saturn: CONNECT 14400 but Aether sent no HELLO; second call worked. The matchmaker keeps one entry per address and the DreamPi's port was remapped to 49546, so no link formed ('no link in 30 s' x3) while the emulator and MiSTer were online; linked at once (03:01) after both went offline. Rudger and Farkus saw the MiSTer (named the same as Rudger's Saturn) but not each other.
- **Verdict:** doesn't (cause found: one-address limit)
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-10-29: Can two consoles in Rudger's house link through the public address (hairpin)?

- **Ran on:** Rudger's home router, two helpers on one LAN
- **Result:** Matched through the matchmaker on one LAN, but no data passed: Rudger's router does not hairpin (recalled 2026-12-22).
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7952617593)
