# Saturn Bomberman (USA): two to ten players online

Disc: Saturn Bomberman (USA) (1S) MK-81070 V1.003, Redump, Track 01 md5 b0911243c1b96bdab6ecb5a641e81b4b. The online disc is
SBBOMB; its match id is in `tools/mkonline.py`.

**State: plays in step on up to six real Saturns, a MiSTer and emulated consoles** (Runs, below). Everything about the retail
program was read from its code unless a line says otherwise.

## What a session plays

The offline game as if two six-player taps were plugged in: a seat is the same player on every console, up to 10 in a Wide
battle, 8 on a Normal stage, two in Normal Game, one in Master Game. Player 1 works the menus. A seat without a console can be
the computer's. START of anyone skips a movie for all. Players can be changed in the middle of a round.

## Build

```sh
./build.sh                                                            # build/hook.bin
HARNESS=1 ./build.sh                                                  # the rig's
/usr/bin/python3 -I ../../tools/mkonline.py SBBOMB "SRC.cue" OUT      # the disc (mkbomb.py, then mkdisc.py)
/usr/bin/python3 -m unittest test_host && /usr/bin/python3 prove_fail.py
BOMB_CUE="SRC.cue" /usr/bin/python3 -m unittest test_mkbomb test_hook # with the retail disc; test_hook needs the rig's build
```

`harness.py` plays one console's session in the emulator: the retail disc, the rig's hook put in RAM once the kernel is loaded,
the helper's own code for the line, scripted players for the other seats. Without a session the hook plays the retail game.

## The disc

**No retail file is written or moved**, and none of the disc's old network files is ever loaded. `mkbomb.py` adds a new root
behind the last file with our loader, the room program, BOMBIP.BIN (the game's IP with `hook_boot`) and HOOK.BIN; the retail
files keep their numbers. `hook_boot` reads HOOK.BIN, checks it, and changes the kernel in RAM: `bomb_sites.h` lists every word
with its retail value. If anything does not fit, the console goes back to Aether.

### The home

HOOK.BIN lies where the disc's old network library would (0x06002F00-0x06005192): the game keeps nothing of its own there, and
nothing loads that library now. The kernel's 26 calls into it go to a table that answers as the library does without a modem.
On the emulator nothing wrote there in 650,000 fields of the retail game: battles, bosses, the ending and the attract mode. Places
that looked free but are not: low RAM at 0x002F7000 and 0x060F7000 (both are written at a game over).

The host's save is at 0x06002EB0, the room program's two words at 0x06005FF8.

## The game and the hook

- **One step an input task** (0x06007014), 60 a second in play; ten bombers on a Wide stage slow the game itself to 46 to 50.
  Loads have none.
- **Waiting happens in the vblank-out's pad read, with every interrupt masked**: the game stands still and loses no time.
  A vblank-in held up by that would move the ground's scroll in mid-picture, so `wait_run` hides the request from it and gives
  it back at the next vblank-out.
- **The pads**: the game sees 12 connectors, seats 1 to 6 on port 1, 7 to 10 on port 2. A press shorter than a step still counts.
- **The clocks** (0x06006034, 0x06006038) count steps in a session: many timers and the task switcher go by them. A field in a
  load or a slow frame does not count.
- **Random numbers**: 55 longs at 0x060BF4F8, always from the same start. Left alone.
- **The game keeps MACL across calls**, and the hook works in the vblank: built with `-mhitachi`. Without it twelve pads crashed
  the game.
- The title waits for START, and a START pressed while the logo flies in counts. No attract mode in a session.
- A+B+C+START is the game's own reset; in a session it leaves instead.

### Waits for the drive

- **Music and streams** (0x06009F02): each console plays on and says in its pad when its own is ready; the wait ends at the step
  when all have said so. A watching console that is not ready then holds that one step.
- **Three questions once a step** (`ask`): the end of a stream at the boss of world 5 stage 9 (0x0608C018) and between the last boss's
  two forms (0x06090068), and the end of the track after the staff roll (0x0606492C). The answer is "busy" until all are done. A
  pause gives the question up on every console at once.
- The title's look at the drive (0x06051FBC) is answered at once.

### Movies

- They never wait: a step is taken when the shared pads are in, and a missing message is asked for every half second. After it
  all consoles wait until everybody's movie is over.
- **What a movie leaves in memory is cleared** (`movie_clear`: 0x002F0000-0x002F318F, 0x060C341C-0x060E8C9B). The game makes objects
  there without clearing them, and with a slow drive the last boss split on what was left.

## Saves and unlocks

- `BOMBERSS_01` (Normal Game, 12 bytes: three slots of world and stage), `_02` (Master), `_03` on (Battle). The online disc uses
  `BOMBERSO_`, so the retail saves are never touched.
- A session shares `BOMBERSO_01` only: every console plays the host's, and only his console writes back. The others are neither
  found nor kept in a session.
- Without a save the slots stand at stages 3-1, 4-1 and 5-1. Nothing else is locked.

## Runs

- Six real Saturns across the country, 2026-12-16: 16 minutes, about 50 to 60 frames a second, no split.
- Two real Saturns, two emulated consoles and a MiSTer over the internet, 2026-12-24: three games for four, no split.
- Ten seats with a MiSTer, an emulated console and eight modelled ones, 2026-11-24: two whole matches, 68,000 steps, no split, with
  players trading seats. On modelled modem lines ten busy pads need about 300 bytes a second into each Saturn.
- Two emulated consoles, one with a slower drive, 2026-12-25: worlds 2 to 5, the last bosses and the credits, equal.
- Two emulated consoles in the movies, 2026-12-22, with lost messages and a slow drive: always left at one step.

## Open

- Ten real Saturns.
- The bosses' and the staff roll's questions on real Saturns.
- The results screen asks the drive directly (0x06056830): it only decides when its music starts.
- A console whose call drops in a movie sees it to its end, then goes back.
