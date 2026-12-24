# Game: WarCraft II

**Question:** Can it be built from the retail disc, and does it have a local two-player mode?

**Verdict:** Built; no local mode.

**Setup:** PC and emulator.

## Runs, newest first

### 2026-12-21: Does WarCraft II have a local multiplayer mode that lockstep could use?

- **Ran on:** Emulator (Beetle), retail disc
- **Result:** Retail main menu has New Game/Load/Password/Options; the Link Play dialog is compiled in with 0 references and the only net provider is a null stub. Forcing 2 players gives "Defeat!" after one tick. So lockstep has nothing to step. Three Dirty Dwarves and Keriotosse judged feasible on their retail modes.
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7920434444)

### 2026-12-13: Does the WarCraft II feed patch reproduce the target disc?

- **Ran on:** PC (independent BPS reader)
- **Result:** Patch applied to vanilla Track 1 (634edb36) gives exactly 869d69db635b253580f64d6cd9ae5cc8; all three BPS checksums verify; Track 2 identical; patch 446,279 B; tests test_manifest 18, test_aether_feed 22, test_mkonline 18, test_room_rules 57, test_wc2 14/14
- **Verdict:** works
- **Raw data:** branch warcraft-feed ee0c4cd
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7684827836)

### 2026-12-13: Does WarCraft II run on the vanilla Redump image (rebuild of the user's RC2 and boot check)?

- **Ran on:** PC build and emulator (Mednafen, offline)
- **Result:** RC2 rebuilt from the user's patcher ba6dc0b against Redump Track 1 (634edb36...) gives 5c03a0c3 byte for byte, Track 2 and cue too; match id 0B92CDD7; disc boots through the Redump IP and LOADER to the Online screen; clock 352-wide at 20, 45, 90 and 110 s (loading, intro, title) so the return needs the clock reset; language screen up by 60 s, under LS_NO_SHOW_S; tests test_wc2 14/14, prove_fail 28/28; not measured: a match, CD state at a real return, both consoles returning on every exit
- **Verdict:** unclear
- **Raw data:** branch warcraft-retail 01e72ff
- **Source:** [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7674877080) [switchboard #20](https://github.com/R11/switchboard/issues/20#issuecomment-7676064556)
