# Picture: one-frame flash when a menu page changes

**Question:** Why does a page flash broken for one frame, and does the second drawing list cure it?

**Verdict:** Works: 33 of 113 changes before, 0 after (emulator).

**Setup:** Every picture filmed, the same button presses before and after.

**Read this first:** Not seen on a real Saturn, before or after.

## Runs, newest first

### 2026-12-23: Does the one-frame page-flash fix remove the flash?

- **Ran on:** Emulator, filmed, same button presses
- **Result:** Bomberman's own pages, page changes: 33 of 113 wrong before, 0 of 113 with fix; same page redrawn 3 of 44 before, 0 of 44; pages react about 1/60 s later, no quick press lost; Bomberman started, left and came back; not seen on a real Saturn either before or after
- **Verdict:** works (emulator)
- **Raw data:** claude/page-flash fb3681877; switchboard.bin md5 9c6212346eebefda854fbc07bfd8f064
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8013412331)

### 2026-12-23: Does the double drawing list remove the page flicker?

- **Ran on:** Emulator
- **Result:** 0 of 181 page changes flickered, against 61 before (counts as given in the comment)
- **Verdict:** works
- **Raw data:** branch not named yet
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8006037604)

### 2026-12-23: Do the discs' own lobby and room pages flicker for one frame when the page changes?

- **Ran on:** Emulator, rebuilt Saturn Bomberman disc (1 disc filmed, other 21 share the code)
- **Result:** 33 of 114 page changes flickered (half a page, scrambled text, pale boxes, sometimes a purple triangle for 1/60 s), most into the room page (25 of 30); none on status cards or pop-ups; 3 times when cursor moved in room; cause: drawing list rewritten in place; not known if a real Saturn shows it
- **Verdict:** doesn't (known flicker)
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8004053157)
