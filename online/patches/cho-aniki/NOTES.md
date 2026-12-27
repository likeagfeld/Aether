# Cho Aniki (Japan): two players online

Disc: Chou Aniki - Kyuukyoku... Otoko no Gyakushuu (Japan) T-2503G V1.000, Redump, Track 01 md5
4cfc765d24e06db5872f599c05d7d7bd, 21 audio tracks. The online disc is SBCHO; its match id is in `tools/mkonline.py`.

**State: plays in step on real Saturns and on emulated consoles** (Runs, below). Everything
about the retail program was read from its code unless a line says otherwise.

## What a session plays

The game's own co-op: line 2 of the title menu ("アツく、2人で!"), Idaten on pad 1 (the host, who works the menus) and Benten on
pad 2. A player without lives is asked whether to join again. The playable prologue has one character, Botei. START of either
player skips a movie for both.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's (rig/twocon.py cho)
/usr/bin/python3 -I mkcho.py "SRC.cue" OUT [--plain]                  # --plain: the retail layout, for one console
/usr/bin/python3 -m unittest test_cho && /usr/bin/python3 prove_fail.py
CHO_CUE="SRC.cue" CHO_DISC="BUILT.cue" /usr/bin/python3 -m unittest test_cho      # with the retail and the built disc
```

## The disc

Every retail sector of Track 01 stays, and every retail file is unchanged; the retail root becomes the folder CHOANIKI/
(`patches/common/disclayout.py`), its 64 files are listed in the new root too. The game opens files by name and plays its music
by track number. CHOIP.BIN is the game's IP grown from 0x1190 to 0x2000 bytes with the hook behind it.

## Hook home and memory

- 0KRNL.BIN, the program, is at 0x06010000, its stack below it. On an emulator the stack went down to 0x0600FD00.
- The hook is in the IP's tail at 0x06003200 and nearly fills it; there was no room for `LS_LSR_GONE`. Its variables are at
  0x0600A000. The game copies the pads to 0x0600BF00.
- 0x06003200-0x0600FC00 stayed untouched through the title, the prologue, stage 1, its boss, a game over and a continue
  (emulator).

## The game and the hook

- **One step a pad decode** (0x06013B18), which every scene calls once a frame. `hook_boot` changes the program in RAM, only in
  a session and only if every word is the retail one.
- **Movies are a program of their own** (0x0604FBEC). It never waits for the line: `hook_movie_pad` steps at most once a field,
  when the shared pads are in. When a console's movie ends it says so and steps on until all have, so everybody leaves at one
  step.
- Movie 5 is the "press START" screen after the prologue: without a START the game goes back to the title.
- No attract movie in a session: the title's idle count (0x060557B0) stays 0.
- **The check** sees the mode and both players' score and position, not enemies or shots. Those show once they touch a player.
- The game's random numbers were not found; no clock is read as far as seen.
- A+B+C+START leaves from the vblank, in play and in movies. In a load it counts when the next scene reads the pads.

### The pad

The record is the vblank-out's copy of port 1 at 0x0600BF40. The game's word has the pad's own layout, active high:
`R L D U St A C B | R X Y Z L 0 0 0`; 5 means no pad.

## Saves and unlocks

None: the game has no save, and nothing is locked.

## Runs

- Two emulated consoles, one with a slower drive, 2026-12-23: 3,301 steps with stage 1 played by both, memory equal at every
  step. Another run lost messages on purpose in the prologue's movies: every movie ended at one step on both.
- Two real Saturns over the internet, 2026-12-23: started in Adaptive and in Per player, in step, left and came back.
- Two real Saturns, 2026-12-14, an old disc: it started but stood still for over a minute, twice. The movies were the reason,
  and they work differently since.

## Open

- Long play on real Saturns. Not played at all in a session: a boss, stages 2 to 6, a continue, the ending.
- Two loops run without a pad decode (0x06010A78, 0x06010D76); they are taken to last equally long on every console.
