# Game: Guardian Heroes

**Question:** Why did it not start in step on real Saturns? Does a late drive stop its story?

**Verdict:** Found: one console never entered the session. A late drive stops the old hook in stage ST021; the fix holds on the emulator.

**Setup:** Two real Saturns; for the drive, two emulated consoles in step (`rig/twocon.py`).

## Runs, newest first

### 2026-12-24: Does a drive that reports the end of a read late stop the story (stage ST021)?

- **Ran on:** Emulator, two consoles, release hook against the fix (`claude/gh-background-read` ede2f93a); one console's drive reports each end 1, 2 or 3 fields late (console 1) or 2 fields late (console 2)
- **Result:** Old hook: stands still for good at step 3802, at the second of four reads in a row, in all four runs. New hook: all four reads done, memory equal to step 5005 in all four. Without a late report the old hook passes too. Whether real drives report that late is not known
- **Verdict:** works (emulator)
- **Raw data:** `~/sblab/drive-waits-2026-12-24` on Rudger's Mac: `gh-all.txt`, folders out-g-old*, out-g-new*
- **Source:** none on GitHub yet

### 2026-12-13: What happens when a Guardian Heroes session starts without a second player's disc?

- **Ran on:** 1 real Saturn (Rudger's Saturn), real hardware
- **Result:** A GH session that started without P2 (P2's disc missing) reset Rudger's Saturn about 30 s later; a missing seat should play on as an idle pad
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7689125760)

### 2026-12-11: Why did Guardian Heroes stay at run 0 for Rudger's Saturn in the 2-console test?

- **Ran on:** 2 real Saturns, host log at Farkus's Saturn
- **Result:** Host log 17:33:39: seat 2 (Rudger's Saturn) no pad for its first run in 90 s at frame 0, plays on as idle pad; GH's unskipped intro runs at least 126 s (Mednafen) and its hook starts runs only at the title; so the host's 90 s first-run no-show rule, not the 30 s watchdog (logs only) and not the disc mismatch; corrects the 30 s watchdog lead; branch gives GH a 180 s grace
- **Verdict:** works
- **Raw data:** branch gh-no-show-grace 4d55523
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7632278734) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7632321859) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7635142411)

### 2026-12-11: Does Guardian Heroes enter lockstep on real Saturns?

- **Ran on:** 2 real Saturns, host mode, GH 23089C27, build 41a28b2b (from mkdisc --zero-unread)
- **Result:** Rudger's Saturn's hook never entered lockstep: reattached in 15.6 s, seat 2, delay 6, GO at 17:32:09; at 17:32:40 game sent no run in 30 s after GO, disc loads again; run stayed 0 (60 packets, 460 B up); host stopped everyone at frame 2384; users saw Farkus's Saturn black screen while Rudger's Saturn played the opening movie; GH never ran on hardware with any build; leading lead: 30 s no-run watchdog fires mid-opening-movie (hook starts runs only after the movie)
- **Verdict:** doesn't
- **Raw data:** Rudger's Saturn helper log (not posted)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7629531270) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7629770522)
