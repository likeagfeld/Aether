# Tools: the Card Manager updating itself

**Question:** Does an update survive being cut off?

**Verdict:** Works, except when a power cut empties its lists.

**Setup:** Windows and Linux.

## Runs, newest first

### 2026-12-23: Does the card manager updater survive a power cut that empties its lists?

- **Ran on:** Linux script, stopped with program moved aside, then Recover
- **Result:** Lists intact: finished, changed file kept. All four lists empty: program gone, player's changed file gone, finished reported. keep.txt empty: player's changed file gone. swap.txt cut short: program gone, finished reported. A new file already in place empty: stays empty, finished reported. PowerShell reads as having the same gap, not run.
- **Verdict:** doesn't
- **Raw data:** branch claude/cm-fixes a6e87c7
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7988316413)

### 2026-12-23: Do the Card Manager self-update fixes survive every cut-off and a real Windows run?

- **Ran on:** Windows with real package.ps1 packages (1.19 GB) and local HTTP server; Linux .NET container
- **Result:** Two scripts started together, 3 rounds each, PowerShell and sh: one good update, app started once. Script ended at every step: 19 steps normal, 18-20 with failing move. Windows download cut at 300 MB and resumed with Range: 255/255 listed files with the listed hash, player files intact, exe restarted. 1 unpacking in 5 failed with Access denied on a folder rename (renames now retried). Windows kill run: 31 steps, 30 cut states, all ended as the new version (27 by the exe's start-up check, 3 by the finish file). Linux: 106 update tests, 90 passed, 16 skipped, 0 failed; 9 cut states: 7 finished by the program, 2 by the finish file. Cut between the two moves of a file the program needs: app cannot start (Windows 3 of 31, Linux 2 of 10). Suite on Windows: 1245 total, 1241 passed, 4 skipped, 0 failed, 11.6 min; 36 mutations caught. Windows zip 1,214.0 to 1,186.6 MB without .pdb. Not run: macOS, real GitHub release, real window close, Explorer double-click, power cut.
- **Verdict:** works
- **Raw data:** branch claude/cm-fixes a6e87c7
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7987987366)

### 2026-12-23: Do the card manager's self-update fixes survive failure cases?

- **Ran on:** Docker on Linux (.NET 10), no Windows
- **Result:** 144 update tests run, 137 pass, 6 skipped, 1 fails (version_json test, probably no .git folder). Two updaters started by a second click: 19 of 20 runs left a broken folder (e.g. 5 of 46 files there). A 503 during resume with a 2,000,000-byte part deleted the part while the message said it was kept. sh updater killed after 1, 3, 6, 8, 9, 10 and 11 moves: player's file survived every time, but up to the 6th move the program was gone and after that files were missing. Full disk: stops with No space left, app stays open. PowerShell updater only read, not run.
- **Verdict:** doesn't
- **Raw data:** branch claude/cm-fixes 89bb3ec0
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-7981335971)
