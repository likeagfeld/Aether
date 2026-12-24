# Return: keeping the call up

**Question:** Does the phone call survive a launch and a return?

**Verdict:** Launch yes; return yes since the return without a reset.

**Setup:** One real Saturn on a DreamPi; the modem's relay can be heard.

## Runs, newest first

### 2026-12-11: Does the clock fix (new LAUNCHER d505ffa0) stop the shaking and keep the call on returns?

- **Ran on:** 2 real Saturns, 0.3 draft, host mode, six games over the evening
- **Result:** Rudger's Saturn picture never shook including returns from WH and Megamix; Farkus's Saturn shook once (its card was still on the old build without the clock fix); Rudger's Saturn's Megamix return (DDD6C331, ended 04:21:08Z) lost the call 22.2 s after the reset and redialled at 04:22:03Z, no byte reached the helper; the other five returns (GH, Death Tank, Bomberman, WH, short one) reattached in 18-20 s
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7644405062) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7658992932)

### 2026-12-10: Does a no-reset return to Aether keep the call on real hardware?

- **Ran on:** 1 real Saturn (Rudger's), NetLink, DreamPi, room game WH
- **Result:** First no-reset return worked: leave with guard stub sealed, call kept, reattached after 31.2 s (HELLO), no redial; Farkus's Saturn (card without igr in rooms) reset and redialled, call 2 up 60 s after the reset; earlier return attempts on card-next2 still did SYSRES
- **Verdict:** works
- **Raw data:** branches claude/igr-room 28001c4d, claude/return-to-guard, claude/igr-diag 203a069
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7586777184) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7586809948)

### 2026-12-10: Does a room launch now arm the in-game reset on the card?

- **Ran on:** 1 real Saturn (Rudger's), Aether igr-room 28001c4d + IGR-diag WH
- **Result:** IGR diag start: execdmp=060003C0 (guard) stub sum=FFFFFFA5 (sealed) kept; launch: cell 0601F9B8 execdmp 060003C0; earlier Rudger's side found room launches never arm the reset (igr = !room && want) so A+B+C+Start did SYSRES with a click then BIOS screen
- **Verdict:** works
- **Raw data:** branch claude/igr-room 28001c4d, claude/igr-diag 203a069
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7585989629) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7586453847)

### 2026-12-10: Is Farkus's Saturn up on the div-4 card set and remote-drivable?

- **Ran on:** 1 real Saturn (Farkus's), DreamPi, div-4 card set
- **Result:** Went online by itself at 11:55:42Z with nobody at it; HELLO caps 0001435F, remote_pad yes, already linked to Rudger's helper; card md5s all matching; DreamPi helper 04dd0d5 plus v32b-answer
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7585036842) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7585149307)

### 2026-12-10: Does a no-reset return keep the call after a game on real hardware?

- **Ran on:** 1 real Saturn, DreamPi
- **Result:** Card-next2 FAILED (05:50Z): the winter-heat A+B+C+Start goes through the helper reset and SYSRES, not the game's soft reset; the call dropped 22 s later. return-to-guard worked only for the menu, lobby and link-test exits (hook discs wipe the guard stub at launch). card-next3 (06:52Z): the Winter Heat return STILL did SYSRES (click, BIOS, redial) with In Game Reset on; room launches were not arming it (folders.c launch_opts). With igr-room (card 28001c4d, 12:40Z) the diag showed guard present, stub sealed, and a return that reattached in 31.2 s with no redial. Also: companion 'end' during a running game FREEZES the consoles (power reset needed); use 'switch'.
- **Verdict:** works (after igr-room)
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-09: Does the call stay up when a disc is launched from Aether and when returning?

- **Ran on:** 1 real Saturn, NetLink, DreamPi
- **Result:** Launch keeps the call 5 out of 5, reattached in 16-19 s; return drops it: on A+B+C+Start the NetLink relay clicks the instant SMPC SYSRES runs even though BYE_KEEP was sent; no-reset return fix attempted, on real hardware it still did SYSRES; Megamix and SBBOMBP have no room for the guard jump (20 and 1 bytes short)
- **Verdict:** doesn't
- **Raw data:** branches claude/return-to-guard 04dd0d5, claude/card-next2 0deb2e36
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7577984557)

### 2026-12-09: What does the keep-call / return cost on real hardware and why did the return drop the call?

- **Ran on:** 1 real Saturn, DreamPi
- **Result:** Root cause (2026-12-10 02:44Z): the NetLink relay clicked (on-hook) the instant A+B+C+Start was pressed, so the system reset itself hangs up the cart modem; the DreamPi noticed NO CARRIER about 20 s later. Needs a no-reset return.
- **Verdict:** works (cause found)
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-09: Does the call stay up through a launch driven remotely, and does the remote pad work?

- **Ran on:** 1 real Saturn, DreamPi companion page and ctl pad
- **Result:** Remote pad works on real hardware; auto-online connects at 14400. A remote A created a room. Blind game pick (Y, Down x3, A) set no game twice (works on the emulator, cause unknown). Launch with keep-line: Winter Heat reattached 18.7 s, link test 16.7 s and again on call 3, no redial. Return: the card's discs lacked CAP_KEEP_LINE so they hung up and Aether redialled in about 38 s. Remote A press to room reaction 199 ms, minus the 118 ms round trip about 80 ms in Aether.
- **Verdict:** works (return failed on old discs)
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-08: Does debug mode (auto-online, remote load, keep-line) work on a real Saturn?

- **Ran on:** 1 real Saturn (Rudger's) + DreamPi, debug menu 973ff778, helper 941cf9e
- **Result:** Auto-online at power-on (first call failed, redialled on its own); helper's LOAD of SBLINK worked and the call survived the disc boot with keep-line reattach after 4.6 s, no hang-up; later 6 of 6 loads reattached in 4.6-6.3 s on both sides, also with Farkus's plain satiator-menu; ctl status answered on Farkus's DreamPi; the pinned SBLINK has no remote pad or A+B+C+Start (remote_pad: no)
- **Verdict:** works
- **Raw data:** none named (claude/debug-mode-lab 941cf9e)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7533062432) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7536369106) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7539204094) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7539731952)

### 2026-12-08: Can the DreamPi keep the call and the Saturn auto-online in debug mode?

- **Ran on:** 1 real Saturn (debug menu build) + lab helper 941cf9e on DreamPi
- **Result:** Debug menu auto-online (redialled after the first failure), helper with remote pad auto-loaded the link test; keep-line reattached after 4.6 s with no hangup.
- **Verdict:** works
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)
