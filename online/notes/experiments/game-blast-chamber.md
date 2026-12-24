# Game: Blast Chamber

**Question:** Does it start with a 3D pad in analog mode?

**Verdict:** Fixed on the emulator.

**Setup:** See also [desync-blast-chamber](desync-blast-chamber.md).

## Runs, newest first

### 2026-12-24: Does the Blast Chamber fix for a 3D pad in analog mode work?

- **Ran on:** Emulator (Beetle, rig build, plain layout), one console and two consoles
- **Result:** Old hook never arms with the analog pad; new arms at field 752 and plays 1,203 runs; digital pad same result before and after; two consoles with digital pads 2,601 runs, 649 checks, 0 desyncs; leave not shown: every session including the old hook's ends "NOT LEFT"; offline old and new discs give the same four sampled frames with a digital pad, and the retail refusal screen with an analog one; 52 mutations caught; not run on a Saturn, release layout, or analog pad on two consoles
- **Verdict:** works (emulator), leave unproven
- **Raw data:** claude/fix-blast-chamber 20987357
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8024931653) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8025643212)

### 2026-12-23: What happened to Blast Chamber with a 3D pad in analog mode?

- **Ran on:** 1 real Saturn console among 2, 3D pad in analog mode
- **Result:** Console sat on "reconnect controller to port 1" and never sent a run; "release stalled at frame 6 waiting on seat 1" for 62 s; host ended it; console's helper wrote "its hook cannot reset it"; retail game may do the same, to be checked against retail disc
- **Verdict:** doesn't
- **Raw data:** none named
- **Source:** [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8012185295) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8013827294) [Aether #15](https://github.com/likeagfeld/Aether/issues/15#issuecomment-8013976499)
