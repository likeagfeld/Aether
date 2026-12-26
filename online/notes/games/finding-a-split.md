# Two consoles differ: how to find out why

1. **Is the input equal?** The helper's log compares the messages (digests). If they differ, it's the line or the helper, not the game.
2. **When?** The first differing check, not the loudest. Checks come every fourth step, and one in 64 differences is missed.
3. **Make it happen on the emulator.** `rig/twocon.py GAME disc out --hold` compares the game's memory at every step and writes both memories at the first difference. Change one thing at a time on one side:

| Option | Imitates | Finds |
| --- | --- | --- |
| `--cd-delay 0:400` | a slower drive | [drive-waits](drive-waits.md) |
| `--jitter 0:0.4` | a poor line | [own-clock](own-clock.md), [late-frame](late-frame.md) |
| `--cache 0:MODE` | slower pictures | [second-processor](second-processor.md) |
| `--skew 0:90` | one console later at the title | differences before the first shared step |
| `--line`, `--lose` | a modem line, a lost message | loads and movies |
| `--press` | somebody joins, pauses, skips | menus |

4. **Name the writer** of the first differing byte (`--watch-write`), then read that code. Don't add the byte to the list of harmless differences until its writer and every reader are known.
   A game may store a local variable it never set: it holds what the last interrupt left on the stack, so two consoles differ there once in a while (Puzzle Fighter at step 14,438). Harmless only if nobody reads it.
5. **Show that the test can fail:** the old hook must split where the new one doesn't.

**What we compare:** each game's check word is listed in its notes. Weak spots: WarCraft II sends no check to the helper, Cho Aniki's sees only the players, Fighters Megamix' is blind in menus. A split there can go unseen.

Write the run into the [experiment log](../experiments/README.md), also when nothing came out.
