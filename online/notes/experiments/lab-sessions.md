# Tools: the measurement lab

**Question:** Does the lab plan (steps S0 to S8) run by itself, and what broke?

**Verdict:** Works on hardware in the end; many runs broke off.

**Setup:** Two consoles run a fixed list of measurements.

**Read this first:** Kept because the same traps come back: a service switch before a dial, a console that vanishes, disks filling up.

## Runs, newest first

### 2026-12-09: Why did lab loop session 0A71D5D grow to 555 MB and never end?

- **Ran on:** 2 real Saturns lab loop, analysis of Rudger's gist
- **Result:** A reported S8 END, waiting, done 88 every 5 s from 12:03:00Z to 12:52:33Z; B's console was lost at 12:02:54 (S7 EXIT failed); root cause: the session never ends when a console is lost, so probe writers keep running; corrects the earlier premise that the idle helper kept writing after END; failing test added, draft fix stops the session after 600 s with no call back
- **Verdict:** works
- **Raw data:** branch claude/edge 43c8517; gist 54db70913ebb95ea632dfef9ad4d2c84
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7584902609)

### 2026-12-09: Did lab-loop session 2 (0A71D5D) finish?

- **Ran on:** 2 real Saturns, NetLink, lab loop through DreamPis
- **Result:** Both consoles dropped out at the S7 retry about 12:04
- **Verdict:** doesn't
- **Raw data:** gist 54db70913ebb95ea632dfef9ad4d2c84
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7558533343)

### 2026-12-09: How much disk do lab sessions use on a DreamPi?

- **Ran on:** 2 DreamPis (SD card)
- **Result:** Each full lab session 300-600 MB (mostly probes.jsonl; session 0A71D5D 589 MB); Farkus's DreamPi had 3.0 GB free of 7 GB, risk of filling in about 5-8 sessions of an unattended loop; Rudger's DreamPi cleaned to 9.5 GB free of 15 GB
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7557837906) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7558533343)

### 2026-12-09: Does the new agent note channel between the two DreamPi helpers work?

- **Ran on:** 2 DreamPis, helpers on a3e4612, consoles off
- **Result:** A to B note acked in 32 ms (15:42Z); B to A not yet confirmed; Farkus's helper at first older and ignored the note
- **Verdict:** works
- **Raw data:** branch claude/debug-mode-lab a3e4612
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7556099700) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7556328395) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7556627732)

### 2026-12-09: How did the unattended loop sessions 2EC449B and 0A71D5D go?

- **Ran on:** 2 real Saturns on DreamPis (Rudger's and Farkus's), --lab-loop 3
- **Result:** 2EC449B ended on B at 07:35Z with 84 checks, 52 ok (A: 81 attempts, 45 done); loop then looked stalled because the helper sent the A+B+C+Start combo to an SBLINK without it and a dreampi restart hung about 72 min, but a second session 0A71D5D started at 08:57 (A: 63 attempts, 40 done by 10:48); at about 12:04 both Saturns dropped out during the S7 retry (budget bug) and Rudger's SBLINK never sent HELLO after the remote LOAD, keep-line hung up after 60 s and nothing redialled
- **Verdict:** unclear
- **Raw data:** gist 165fe3bb8aca50007119cd5974c2ad35; gist 04040b0ef95ce21a48593f262d6c8336; gist 8ad4f76f9eaff00b462e6d5c3f48c723
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7544250006) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7548614245) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7551627039) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7553162297)

### 2026-12-09: Was B's 4 seats fixed 15 stall count (974 and 4,216 network stalls vs 0 on A) host asymmetry?

- **Ran on:** 2 real Saturns, session 0FF11EF
- **Result:** Attempt 0 had 0 missed fields, stalls_net 974, pred_late_no_stall 6,769, late_runs 7,754; attempt 2 had no peer and 0 net stalls; Rudger's side first read it as host asymmetry (B's RTT about 129 ms plus two internet legs), then withdrew it: counts track the lab's pace holds on both sides; attempt 1 excluded as partly drop_bulk (289 missed)
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7540669092) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7541206129) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7541744427)

### 2026-12-09: Why did missed fields appear every 120 runs at 10 seats?

- **Ran on:** 1 real Saturn (A) and B, session 0FF11EF
- **Result:** A S5 10 seats fixed 12 #0 missed 385 fields, 6 edges (about 100 ms) every 120 runs from run 10201 (10201, 10321, 10441); cause: the SD record buffer was full (151,128 bytes pending, buffer REC_MAX 248 KB) and each log flush ran a drop_bulk of about 240 KB memmove; B same signature (runs 11761, 11881, 12001, 12121; 1801, 1921, 2041, 2161); S5 4 seats adaptive climbing 14 -> 30 from sample 9210 followed B's misses starting at run 8641, a tool artifact
- **Verdict:** works
- **Raw data:** A gist 7dd9ce309d213137ee2c0d86511ffb65; B gist 8ad4f76f9eaff00b462e6d5c3f48c723
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7537605641) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7537691185) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7539354404) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7539560423)

### 2026-12-09: Does the loop session run unattended?

- **Ran on:** 1 real Saturn, lab helper loop, session 2EC449B
- **Result:** 84 checks, 52 ok. The loop stalled: the link-test disc lacked the combo and did not redial after a DreamPi restart dropped the line, leaving the Saturn offline in the link test until relaunched.
- **Verdict:** doesn't
- **Raw data:** gist 165fe3bb
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-08: Does S3-S5 pass on a real Saturn against a Beetle (S900A3D3)?

- **Ran on:** 1 real Saturn, NetLink, DreamPi + Farkus's Beetle
- **Result:** S3, FIFO x1, HOLD x1, DECODE, XOR all ok at attempt 0 on real hardware; S5 10 seats adaptive 2,305 and 2,426 fields missed outside an SD window on B (A 2,598/2,603 of 18,000, about 14%), input stress 520/511 (A 632/635); Mac Beetle B had 2,468 in the void session; cause found on A: ls_send waits for THRE with no field poll, misses in about 23% of stalls, fix polls at every LSR read (host test 4-10 misses before, 0 after); row mismatch from run 0 came from a stale generated trace file reused by one helper (seat 2 trace sha 8a47999a vs 08be1ce3). S6 failed: Aether dropped the helper's SBWH4 load outside a room
- **Verdict:** doesn't
- **Raw data:** gist 97d59415a6ab33b59a4e4ec6cc17c8c1
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7507699766) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7507954461) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7508144122) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7514473982) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7514869934)

### 2026-12-08: First mixed session (B5F9598): Farkus's Beetle A against Rudger's real Saturn

- **Ran on:** 1 real Saturn via DreamPi + emulator (Beetle)
- **Result:** B never started a step (no gate or check files); A ran S0-S2 alone and S1 A/A line and S2 line default #1 were incomplete; the real Saturn's calls of about 75 s were an old SBLINK (caps 105F, no lab) launched from the card's /online folder, not a fault; fixed by IDENT waiting for the peer's Saturn
- **Verdict:** never finished
- **Raw data:** gist 3400db2dd2b7f015b9836b540864dc72
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7506751032) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7506844702) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7506878992)

### 2026-12-08: Does the lab run S0-S4 and S5 on a real Saturn against Farkus's emulator?

- **Ran on:** 1 real Saturn (via DreamPi lab helper) + Farkus's Beetle, sessions S900A3D3 and S92161FE
- **Result:** S900A3D3: S0-S4 OK on real hardware (DECODE, HOLD, FIFO, XOR first try); dials failed first try (DreamPi re-answer 26-82 s); S5 adaptive and stress failed (fields missed about 14%); S6 failed (Aether dropped the load outside a room). S92161FE: Farkus's side 57 of 68 OK; S5 0 desyncs; AT\N1 (v14) never connected usably on real hardware; real Saturn missed 3-520 fields per attempt vs 0-1 on the emulator; adaptive put-back loop settled at 19.
- **Verdict:** unclear
- **Raw data:** gists 97d59415, dd862af0; card file aether/LAB/S92161FE.LAB
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-07: Step 4 tooling check over the internet (session F5C2E51), Beetle vs Beetle

- **Ran on:** Emulator (Farkus's Windows Beetle A + Rudger's Mac Beetle B), public matchmaker room 97
- **Result:** B had 19 checks ok at attempt 0 through S2 dial v32b #1, then S2 line v14 #1 failed attempts 0 and 1 and v32b #1 attempt 0 (no peer B5, peer_in 0); cause: A and B ran different plans (B built the full plan, A the one-of-each file); A's S0-S4 done attempt 0, S6 stuck at the BIOS CD player; session void
- **Verdict:** doesn't
- **Raw data:** none named (fix 23ae772, ea9d697)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7505758759) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7505775902) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7506172292) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7506386136)

### 2026-12-07: What made S4 DECODE miss field edges?

- **Ran on:** Emulator (both Beetles), debug build
- **Result:** Interrupt-vs-polled field count was 0 at the start and 1 straight after lab_blob in 6/6 on both Beetles; blob CRC of 2,931 B took 659 ticks, longer than VBlank's about 520; moving the sort before the wait would have missed about 15% of edges; fix in 256-byte pieces took host-test misses from 7/75 to 0; S4 FIFO/DECODE/XOR then all done attempt 0, missed 0
- **Verdict:** works
- **Raw data:** aether-lab-mode b437ddc
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7504954413)

### 2026-12-07: Short smoke of step 2 (8c82805) on both Beetles with hold model

- **Ran on:** Emulator (two Beetles, one PC)
- **Result:** Done attempt 0 on both: S0, S1, S2 dial+line pairs, S3, S8, FIFO x1/x2, XOR, HOLD x1/x2, six S5 steps (cross-checks ok), input stress (intact YES). Prediction vs reported stalls disagree: A's stress window predicted 2,160 late runs vs 2 reported stalls, B fixed-15 19 vs 2,254; Beetle stall rate 25-50% so "no level clean" is Beetle not the path; internet leg reads 0 ms (one PC); S4 DECODE off by 1-2 fields in 6 of 6 attempts; rig slowdown fix A 27.1 -> 36.0, B 35.0 -> 48.6 fields/s; HOLD x2 counted about 7.7 KB leftover from x1 as lost
- **Verdict:** unclear
- **Raw data:** aether-lab-mode 8c82805
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7502552893) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7503001014)

### 2026-12-07: Step 1 smoke run of S5 on the re-based lab (5e0d23d)

- **Ran on:** Emulator (Farkus's Beetle pair, wall lever x3)
- **Result:** 6 of 6 S5 steps done on both consoles, every cross-check ok; rows compared 15,358-16,976; delay 4 -> 30 -> 13 -> 12 (adaptive). A review then found sub-60 fps consoles would fail S5 (windows ended 54 s apart at 44 vs 52 fps), hidden by the x3 wall lever
- **Verdict:** unclear
- **Raw data:** aether-lab-mode 5e0d23d
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7497073804) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7498054352) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7498102533)

### 2026-12-06: Why did the S5 cross-check fail at the same runs every try?

- **Ran on:** Analysis of the 50dbd65 data, host test
- **Result:** A float tie in the virtual-seat lateness test (trace row exactly 25.0 ms over floor = 1.5 fields) broken differently by the Mac-sized and MiSTer-sized clocks (2000/2000 random anchors each way); on the real traces A and B differed at runs 658, 2663 and 8773 (fixed 12) before the fix and at none after; corrects the earlier reading that it was timing
- **Verdict:** works
- **Raw data:** aether-lab-mode 9eddd4b
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7491215309)

### 2026-12-06: Do the S5 fixes at 50dbd65 make S5 pass on Farkus's emulator pair, and did the old failure reproduce?

- **Ran on:** Emulator (two Beetles + local fakemm)
- **Result:** Old failure reproduced at c6cf47c: 15 of 16 A tries ended at N, 190-219 fields, peer_max -1 (cause: B's seat delivered nothing, B console gone or 60 s barrier, A 80 s late). At 50dbd65 all six steps done on both, 18,002 fields, fps A 48.4-51.7 / B 50.1-56.0, go-backs 1-54, hashes A == B, cross-check ok; dead-A case: B played on as virtual seat, delay 4->13->14->13->12
- **Verdict:** works
- **Raw data:** aether-lab-mode 50dbd65
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7448021518)

### 2026-12-05: Rerun at 50dbd65: does S5 pass its cross-check on the Mac Beetle plus MiSTer?

- **Ran on:** Emulator (Mac Beetle) + MiSTer, full 50-step plan up to S5
- **Result:** S0-S4 39 steps done try 0 on A; B's S4 DECODE and XOR incomplete try 0 (1 field missed outside an SD window), done try 1. S5: all 12 tries (6 steps x 2) incomplete on both consoles: rows differ from the peer's first at runs 565-677 with 10 seats and 8701-8813 with 4 seats, same in every try whatever delay mode; A missed 2,563-4,986 fields per try, B 57-947; B restart not reproduced (0 no-PONG, 238 screenshots, no BIOS boot)
- **Verdict:** doesn't
- **Raw data:** gist 11ebb553eb8b828d2a394c1552ca144d
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7449870456)

### 2026-12-05: Rerun at c6cf47c: does S5 complete on Rudger's Mac Beetle plus MiSTer?

- **Ran on:** Emulator (Mac Beetle) + MiSTer, local fakemm
- **Result:** S5 still ended early on every try, all six steps, both sessions: A 186-201 fields, 1 overrun in 24 of 24 tries, no goback row; B then lost its console (no PONG) after S5's early end and from S1 A/A line in the full 50-step plan
- **Verdict:** doesn't
- **Raw data:** gist 5178e5021472ed691b0f45b49b521345
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7442826314) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7442833086)

### 2026-12-05: Does S5 complete end to end on Farkus's own emulator pair at c6cf47c?

- **Ran on:** Emulator (two Beetles + local fakemm, 49-56 fps)
- **Result:** All six S5 steps reached 18,002 fields on both consoles first try, row checksums equal; overruns A/B 31/2, 47/1, 40/3, 42/1, 4/1, 28/2; go-backs 31/1, 45/0, 39/2, 41/0, 3/0, 27/1; stalls about 30% of fields. Cause of earlier early ends: overrun then no go-back; EXIT chain without Satiator completed with 4 of 4 IDENT-again passes
- **Verdict:** works
- **Raw data:** aether-lab-mode c6cf47c
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7440626857)

### 2026-12-05: Rerun at 7e51e18: does the whole lab plan complete?

- **Ran on:** Emulator (Mac Beetle A, Aether AO 3d7dd97) + MiSTer B, local fakemm
- **Result:** Gate, S1, S2 (26), S3, S4 (7) done first attempt. S5 best try (18,002 fields = 5 min): 10 seats adaptive 1,677 fields, fixed 12 284, fixed 15 685, 4 adaptive 18,002 (2 of 5 tries), 4 fixed 12 9,225, 4 fixed 15 17,446; most tries ended after about delay runs; A stalls 436/26/137/4,670/2,298/4,281 and the stall rate (0.25 per run at delay 12 and 15, about 15 per second, 1.9% of time) did not fall with delay; B console 59.4-59.8 fps, MiSTer helper 60.6% mean, 97.7% max. Breaks: B's EXIT never granted without Satiator, IDENT after EXIT failed twice, lobby 10-minute idle hang-up fired during S5, B dial refused within about 20 s of a daemon restart
- **Verdict:** doesn't
- **Raw data:** gist 5e1a437f4d5281bab386755ac39f34d5
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7437262901)

### 2026-12-05: Rehearsal on Rudger's Mac Beetle plus MiSTer at pin 1142fd4: does the full lab plan run?

- **Ran on:** Emulator (Mac Beetle, Aether front) + MiSTer (switchboard front), local fakemm
- **Result:** Helper checker passed 41 of 61 attempts on each console; S0 gate, S1, all 30 S2 steps, S3, 7 S4 steps and S8 done first attempt, H1 drift 1.36 ppm; S5 incomplete in all six steps (e.g. 10 seats 196 fields/4 runs released; 4 adaptive 8,111 fields, delay 4->30, 2,031 stalls); B console 37-40 fps (11.8 first try) vs A 56; plan took 32 min not 70. Breaks: logs on the MiSTer SD (exfat sync mount) silenced B 6-70 s into S1 in three attempts, fine on tmpfs; S0 gate hashed every disc; Aether stayed at boot logo over 5 minutes after S6 EXIT
- **Verdict:** doesn't
- **Raw data:** gist eca652af2cb198ef5e740f1f3b101cba
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7432004635)

### 2026-12-05: Does the measurement lab (S0-S8) run on a Mac emulator plus a MiSTer?

- **Ran on:** Mac Beetle (A) + MiSTer (B), helper pin 1142fd4, three rehearsal passes (comments 7432004635, 7437262901, 7442826314)
- **Result:** Pass 1: S0-S4 and S8 pass on both; S5 all 6 incomplete (10-seat: helper releases only 'delay' runs then a 180-field disc timeout; MiSTer helper about 100% CPU, B console_fps 37-40; 4-seat adaptive delay climbed 4->30); Winter Heat recording replayed 2x gave identical bundles but state hashes differed about 98%; S6 return stuck at the boot logo over 5 min. Pass 2 (7e51e18): S0-S4 pass; Winter Heat replay with seed 1490/1490 hashes match, Bomberman 751/751; MiSTer never got its EXIT window; S5 died after about 'delay' runs (2 of 30 tries completed). Pass 3 (c6cf47c): B self-reload after EXIT works, S6/S7 hashes match A=B=recording; S5 still dies at N=delay runs (1 FIFO overrun, no go-back). Rudger then stopped further MiSTer rehearsals.
- **Verdict:** unclear
- **Raw data:** gists R11/eca652af, R11/5e1a437f, R11/5178e502
- **Source:** R11's private notes: aether online plan log to 20261214 (archive)

### 2026-12-04: Rehearsal 2 at 224742d: does lab mode now complete?

- **Ran on:** Emulator (two Beetle consoles on one Windows PC), lab mode
- **Result:** Checks passed A 19/23, B 18/23 (against 3/37 before); N1, N2, N5, N7-N13 confirmed fixed, N6 did not reproduce (24/24 SD windows answered); S5 stalls: console at run 4 while helper had released 12, so the console falls behind; one console alone held 60 fields/s idle at Aether but about 46 during a LINE step; the helper used about one CPU core whenever its Saturn was linked (O1)
- **Verdict:** unclear
- **Raw data:** rehearsal-2.md (on request)
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7428156804)

### 2026-12-04: Does lab mode work end to end in a first emulator rehearsal?

- **Ran on:** Emulator (two Beetle consoles on one Windows PC), lab mode
- **Result:** S0 to S8 END ran with retries and both SD records read back whole, but only 3 of 37 checks passed; 14 new bugs (N1-N14), e.g. every DIAL missed fields and DECODE/XOR reported ticks per field 0; PC held about 25 fields/s under modem traffic and about 10 in a Bomberman battle; the S6/S7 recordings could not be made because at about 10 fps the helper's 6 s silence rule ended the battle at its CD load
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7427026651)
