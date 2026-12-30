# Testing the save swap on a real Saturn

About 15 minutes, with any two games A and B. The host tests and the emulator can't show how a real Satiator ends a folder's list or how the
console's own library writes, so a change to `pgs*.c`, `sv*.c`, `bram.c` or `src/savegen.c` goes to players only after this.

1. On a PC, copy the card's whole `aether/SAVES` folder. It is the way back if anything looks wrong.
2. Update the card. Start A with Saves Per Game on, make a save, go back with A+B+C+Start. If the start stops with a line like
   `SAVES: ... FAILED rc=-104`, stop the test and send that line: the card ends a folder's list in another way than we expect.
3. Start B, make a save, go back. Start A again: its save is there. Start B again: its save is there.
4. Settings > Saves Per Game off, start A, go back. On again, start A: its own save is loaded. A red line may say that the general saves
   may have a newer one; that is right if you saved in between.
5. A's Launch Options > Manage saves > Card: open the set, choose a save, Copy to the console. On the Console tab delete a save: it is gone.
6. On the Card tab delete a save of B. On the PC, B's folder has at most one new `G` folder more; the older ones are unchanged.
7. Go online with something other than a pad in controller port 2 (mouse, gun, multitap), then use it: it still works.

Write down for each step: worked, or what the screen said (a photo is best). Then look at `aether/SAVES` on the PC once more against the copy.
