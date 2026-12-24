# Helper: misbehaving players

**Question:** Can a hostile or broken helper harm a room?

**Verdict:** The cases tried are harmless on the current helper.

**Setup:** Emulators and helper tests.

## Runs, newest first

### 2026-12-21: Do the security-hardening changes keep rooms, saves and the helper intact against hostile peers?

- **Ran on:** Mac emulator, MiSTer, second emulator as watcher; no real Saturn or DreamPi
- **Result:** Hostile cases a-d harmless on the branch. Swap and watcher seating checked in Bomberman (watcher at the title menu, not in a battle). Saves tested on one emulated console only; before the fix a guest's backup memory was written with a 5,328-byte GAREGGA_ON. 994 helper tests pass, 5 skipped. The DreamPi install change has not run on a DreamPi at all.
- **Verdict:** works
- **Raw data:** branch claude/security-hardening (6b4529950)
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7911871343)
