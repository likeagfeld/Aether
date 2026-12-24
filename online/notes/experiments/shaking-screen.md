# Picture: shaking screen after a return

**Question:** Why does Aether's picture shake after some games?

**Verdict:** Found: the game leaves the other system clock on; fixed.

**Setup:** One real Saturn, then the emulator.

## Runs, newest first

### 2026-12-11: What causes the shaking screen after an IGR return?

- **Ran on:** Emulator (Mednafen states) plus disassembly of SGL init
- **Result:** Root cause: system clock not VDP state: Megamix, WH and DHL run 704-wide on the 352/28 MHz clock (SYS_GETSYSCK = 1, SMPC divisor 0x3D), Bomberman runs 320/26 MHz; nothing on the return path calls CKCHG320 and BIOS warm re-init resets SYS_GETSYSCK at 0x06000324 to 0 without changing the clock so Aether's slInitSystem skips SYS_CHGSYSCK, 320-mode runs on the 28 MHz clock about 7 percent fast and the TV loses sync; corrects the earlier full VDP init idea
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7632278734) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7632321859)

### 2026-12-11: Does the shaking screen reproduce offline with retail Dead or Alive and no call?

- **Ran on:** 1 real Saturn (Rudger's Saturn), retail Dead or Alive, Disconnect picked, no call since 18:47:26Z
- **Result:** Same shaking screen after A+B+C+Start return to Aether; shaking starts on the system-text screen before Aether's menu loads; so no modem, switchboard or hook involved
- **Verdict:** works
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7631180414) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7631309802)

### 2026-12-11: Does the shaking Aether screen reproduce with retail Megamix and no online patch?

- **Ran on:** 1 real Saturn (Rudger's Saturn), retail Fighters Megamix, in-game reset A+B+C+Start
- **Result:** Same shaking screen after returning to Aether; amendment: the call was still up (call 5 kept; Aether reattached at 18:46:04 and rejoined room 97), so not fully offline; game was unpatched so no hook or switchboard image ran; to rule out the reattach, repeat with no call up
- **Verdict:** unclear
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7631091829) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7631125186)

### 2026-12-11: Is Aether's screen OK after returning from Winter Heat and Die Hard Arcade?

- **Ran on:** 2 real Saturns, host mode, delay 7, no-reset return
- **Result:** Winter Heat (B49EAA0D, stop 13380): played, return reattached in 18.0 s but Aether's screen shaking all over; Die Hard Arcade (29913841, stop 11620): played, reattached 17.9 s then same shaking; reset combo, fresh boot or redial cleared it; Bomberman does not do it; so two lockstep games leave a video state Aether does not restore on the IGR return
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7629531270)
