# Desync: Winter Heat, 2026-12-03

**Question:** Why did the first Winter Heat between two real Saturns fall out of step?

**Verdict:** Never explained; not seen again since.

**Setup:** Session 7DCCCA07 and replays of it.

## Runs, newest first

### 2026-12-07: Was a real Saturn against a Beetle in Winter Heat in sync?

- **Ran on:** 1 real Saturn vs emulator (Beetle)
- **Result:** About 29,700 frames played, 0 desyncs (reported as already done on Farkus's side)
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7490757310)

### 2026-12-07: Does Winter Heat stay in sync between a real Saturn and a Mac emulator (and the MiSTer)?

- **Ran on:** 1 real Saturn (DreamPi, Aether) vs Mac Beetle; earlier vs MiSTer
- **Result:** Real Saturn vs MiSTer (room via local server): 60 fps, delay 10, digests equal to run 11999, then the MiSTer console went silent at run 12381 loading the first event (black screen on both) - same class as the earlier Die Hard freeze. Real Saturn vs Mac Beetle (#36 build, fixed delay 10): about 29,700 frames over several events, 0 desyncs, 3 exact screen matches (event result 55.14 s +10.14; paused race both timers 41.86 s). Feel about 1 s input lag, put down to the modelled 14.4k line and a loaded Mac (20 vs 30 steps/s), not a fair feel test.
- **Verdict:** works (MiSTer froze once)
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-06: Does the Winter Heat frame-work fix (#36) behave on the emulator?

- **Ran on:** Mac Beetle, one console record/replay
- **Result:** Sanity run froze on Speed Skiing pre-race after about 60 s (turned out to be the driver: P2 START paused the intro, not the fix). PHASE test sweeping the step end across vblank-in: old hook 38 of 4 steps differ, new hook 0/0; first reproduction of the hole. Fixed sanity 1000 s, 6 events, 0 desync. Wipe cycle count: 0 of 637 wipe steps cross vblank-out, worst 55 FRT ticks (1.5% of a field).
- **Verdict:** works
- **Raw data:** none named
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-05: Why did Winter Heat replays differ from the recording?

- **Ran on:** Emulator (Beetle pair), replay analysis
- **Result:** Winter Heat's hook seeds its RNG with the session seed, so each replay was a different game: hashes agreed on 1.2-1.7% of runs (chance for 6 bits); Bomberman control 1,037/1,037 equal; fixed by carrying the seed in the lsrec
- **Verdict:** works
- **Raw data:** none named (helper commit ba4933b)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7433116659)

### 2026-12-05: Does the Winter Heat build with the fixes stay in sync before real play?

- **Ran on:** Mac Beetle + MiSTer, 900 s x3, 5 events each
- **Result:** 0 desyncs; state, FPF and fields never differed; the CD hint differed 67-198 times (hint only). Adaptive with a spike: 60 delay changes (4-18), no split. FIXED mode froze after a 10-15 s measurement (froze at 8 and 14) and could not be set to 10.
- **Verdict:** works (fixed mode broken)
- **Raw data:** /tmp/whsync
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-04: Is Winter Heat's desync caused by the frame counter (FPF), CD-DA end, or loads?

- **Ran on:** Emulator (Beetle pair) replay + disassembly audit
- **Result:** FPF ruled out (branch claude/wh-fpf-lockstep 6b46248): forced FPF skew splits the fields part first but the old check never differs, so 7DCCCA07 is a different cause; CD-DA end and load audits found no mechanism (game never reads CD-DA end, 0 per-tick polls). Bundle replay 13k frames 0 desync.
- **Verdict:** unclear
- **Raw data:** branch claude/wh-fpf-lockstep 6b46248
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-03: Does Winter Heat stay in sync between a real Saturn and Farkus's Saturn?

- **Ran on:** 2 real Saturns, DreamPi helper, internet
- **Result:** First real 2-Saturn Winter Heat (7DCCCA07): DESYNC first at frame 4160 (hashes {0:33,1:29}) right after adaptive input delay 7->10 (frame 3928) and ->11 (3980); inputs and digests otherwise consistent; host leave and reset worked. Later checks: Farkus's side reported 0 rx errors, digests 0-4199 matched, so not a bad bundle. Cause was never found.
- **Verdict:** doesn't (cause unknown)
- **Raw data:** /tmp/wh-7DCCCA07.log (gone)
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)
