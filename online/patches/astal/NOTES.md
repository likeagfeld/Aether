# Astal (USA): two players online

Disc: Astal (USA) MK-81019 V1.003 (Redump; the same Track 1 in the (1S), (2S) and (3S) sets, md5
b89c9cc616ea75adb44314bdd74e2121). A0SYS.BIN (the first read, 285,616 bytes at 0x060B0000, md5
ac13d7ce26fa486e5333247dacecd2ea) stays in memory; each stage's program (R11.BIN and 24 more) loads at 0x06002000. Disc
SBASTAL, title ASTAL, two lockstep seats, 2-byte pads, no save (the game calls no backup memory), match id E793BA00 (3B09E3F1 before the lost call's fix)
(mkonline.py NEXT_IDS). In no release and not in the feed yet: `rebuild.py COMMIT OUT --only SBASTAL` builds and checks it.

State: built; host tests pass; every stage and the ending ran on two emulated consoles (Open, below). **No Saturn has run it.**
Below, "read" is from the program alone.

The second player flies the bird, as on one console: any button on pad 2 takes it, and it needs no mode or menu.

## Build

```sh
./build.sh && HARNESS=1 ./build.sh                                    # build/hook.bin, build-harness/ (the rig's)
/usr/bin/python3 -m unittest -v test_astal test_session && /usr/bin/python3 prove_fail.py     # host cc, docker for the last
ASTAL_CUE="SRC.cue" /usr/bin/python3 -m unittest -v test_astal test_session test_hook         # + retail files, Beetle
/usr/bin/python3 -I mkastal.py "SRC.cue" OUTDIR --plain --hook build-harness/hook.bin         # the rig's disc
/usr/bin/python3 -I ../../tools/mkonline.py SBASTAL "SRC.cue" OUTDIR                          # the online disc
RIG=<kit> $RIG/.venv/bin/python ../../rig/twocon.py ast PLAIN.cue OUT --hold --runs 6000      # two consoles
```

`ast_sim.py` runs the rig's build of the hook on the host's SH-2, two consoles through the helper's own relay and feeds.

## The hook

Behind A0SYS.BIN in its file and in memory, 0x060F5BB0-; its data at 0x060F8000, the rig's mailbox at 0x060FE000
(HARNESS). hook_boot stands in for the IP's one jump (IP+0xE48). In a session it checks 18 words, then patches the program
in RAM; without one the program is stock.

- **The step**: the main loop (0x060B0036) reads the pads once a pass (0x060B09C4, bsrf by 0x060B0A3C) after its frame
  wait. hook_pad steps there, with interrupts open, then calls the game's own read, whose library call (0x060B8100)
  gives it the bundle's two pads as digital ones that are always plugged in. The read makes held and pressed itself.
- **Random numbers** (state 0x060F5B08): the game sets AA55AA55 at boot and at every stage's start. Left alone.
- **The second processor** has two jobs beside the program. The main loop starts it on the screen's fade at every pass's
  start (0x060B7C2C) and waits at the pass's end; meanwhile the stages write how far the fade is, its length and its hold
  (0x060D1C38, 36, 4C), and 1-2 reads the first. Waiting at once made 1-2 one sixth slower, so the fade works on its own
  copy of the three, and hook_fade passes them on between two passes: a step shows one pass later. A stage posts its own
  job (0x060B7EC2; R11's is 0x060374F4, which brings in what the camera nears) and waits at the end too (0x060B7A94);
  hook_job waits for that one at once and purges the cache. Measured in 1-1: 5.1% of a field a
  pass more than waiting where the game does.
- **What a movie leaves**: each console's own point in it, in RAM the title does not cover. movie_sweep zeroes it.
- **The check word**: the random state, the run and the x and y (+36, +40) of every task that has hit boxes (+88, +92; list
  0x060C74F4, next +4). An ornament's (0x0602DBD0 in 1-2, in all 25) can come from a stack word nobody set.

## The waits

The game goes on when its own drive or sound chip says so, at a different pass on each console. ast_gate.h asks both: the
pad's three free bits say yes or not yet, and the question opens at the run whose bundle has everybody's yes. That costs
the input delay once, about 8 runs. Questions queue; a partner who left holds one for 2 seconds at most.

| Question | Where | A console says yes when |
| --- | --- | --- |
| a stage's files are in (the picture before it stays up) | 0x060B1478, asked by the main loop | its stream group is done (0x060DBA40 = 0x100) |
| the scenery's first part is in (7 stages, 1-1 too) | the flag 0x060D2ED4 | the loader has set it (its two writes go to the hook's word) |
| the voice has been spoken (15 programs, the title) | 0x060B8E78 | the voice's task is at state 4 |
| the music stands still, so the game may pause | 0x060B8A88 | its own music has stopped: at one quarter of its buffer only, so each stops when it gets there |
| no scenery read under way, a stage may close | 0x060B43B4, all 25 programs | the disc state 0x060DB9D0 is not 2 or 4 |

Blocking loads (GFS_Load, 0x060E83AA) need nothing: no step is taken meanwhile. Later scenery is read without a wait: a
late drive can show a wrong picture for a moment, as on one console. Read, not waited for: 0x060BF5B0 (the lid).

Read over all 25 stage programs: what else reaches the drive, the sound chip or a timer. 0x060B96B8 gives the sound slot it
found free, which depends on the sound chip; the stages keep it in objects, and nothing was seen to test it, but it may
show as a difference in RAM. 0x060DB9D0 and 0x060DBA50 are only printed. 7 programs open their scenery file, 4 read files
at once, which holds the pass. 0x060BDF2C waits for the beam. Only calls and addresses the disassembler could resolve.

## The other stages, by reading

- Eight give the second processor a job of their own for the whole pass, by 0x060B7DFC (before, beside, after): 1-3, 1-4,
  2-1, 2-3, 3-1, 3-3, 5-1, 6-4. The part before copies what the job needs and the part after takes the result, so nothing
  resolved is shared while it runs but the picture library's own words (0x060F5Axx).
- Files read at once in play: 1-4, 6-4, 9-6, 9-7. Scenery from the disc: 1-1, 1-2, 1-3, 2-1, 4-1, 4-2, 5-1. A voice is
  waited for in 1-1, the four x-9s, 4-3, 5-3 and all 9-x.
- 4-3 is the ride: its 0x060025F8 sends Astal into the state with the count to 180.

## Movies

APT.BIN (the opening), BPT.BIN and CPT.BIN run their own loop and call the pad read from their vblank. There hook_per
takes a run a field once its bundle is in, and never waits. Anyone's START ends the movie on every console (the stock
one takes pad 1's only); the movie sees it held from then on. A console whose movie is over steps on with LS_PAD_SYNC;
all leave at the run where everyone's is, with one answer in 0x060DBB88 (skipped or not) and the pad words at zero. A
call that is lost meanwhile (no bundle and no carrier, two fields in a row) gives each player his own movie back at
once.

## The bird (R11's addresses; the same code in all 25 stage programs)

- 0x06052A94 says who flies: 0-4 the computer, 5 the player. Any button of pad 2 (0x060CF594, 596, as the game maps them)
  sends the computer's bird back to Astal; when it holds nothing, the player has it (0x06039970).
- In 1-1 it sits in a cage two thirds of the way in, and flies along once Astal has broken that; from 1-2 on it is there
  from the start. 1-2's words: 0x4D0 further on.
- 0x0603E9EC counts the passes the player gives no button, from 0 at each one; at 1800, 30 seconds, the computer has it
  again and its state starts from the beginning (0x0603EA78). The next button takes it as the first did.
- 0x0600A6C8 counts to 180 instead, in one of Astal's own states (0x0600434A by the task's +104): past it player 1's pad
  stands in for player 2's until a button of pad 2. By that it is a ride where player 2 steers: 4-3.
- It counts passes, draws no random number and never asks if a pad is plugged in, so a seat that is empty, idle or gone is
  the same: the computer flies.
- **The computer's bird read the clock.** Its search for a way (0x0603F644) does one step a pass, and put it off when this
  console's timer said the pass was nearly over (the step's cost, 0x06052120, against 3000 of about 3500 ticks): two
  consoles could fly it differently. In a session a program's first call goes through hook_enter, which makes the time
  it reads there 0. The longest step is 7,640 instructions (counted on the host over 1,500 maps), some 3% of a pass.

## Leaving

A+B+C+Start leaves (lsnet's); the game never sees all four, as its own reset (0x060B0A04, 0x060DBBA8) would go off on one
console. The stage programs load over Aether's return code at 0x06002800, so hook_boot keeps a copy and ls_sysres puts it
back right before the guard, if the copy still sums to its seal. While steps run they watch the pad; a load or a wait takes
none, and after 20 such fields hook_vbl does, in place of the game's vblank-out handler (0x060B6C5C, a jump). **A stage's start masks interrupts
(some 80 fields in 1-1)**: a hold shorter than the rest of that is not seen, a longer one leaves when it is over.

## What the comparison leaves out (rig/lsharness.py AST_NOISE)

By reading who uses it: field and timer counts (0x060CF578, 0x060CF5E4), the colours on their way to the screen
(0x060CFC32-0x060D0C31: the program and the fade write there side by side), the peripheral library, GFS and stream work
and the sound queue (0x060D7A00-0x060DBB60), the scenery loader's own state and buffer (0x060D26A8, 0x060D2E28,
0x060DBD70-0x060DC6B8, a ring of 320 sectors from 0x00240000), the transfer queue (0x060DE9DC), the CD library's copies
of the drive's flags and last status (0x060DFB50-0x060DFB5F, read by 0x060BF570-0x060C0764 only), the tables of a tilted floor (0x060F45F8-0x060F52C7: made by the second
processor, whose division another job can interrupt; they only go to the picture), the frame wait
(0x060F59AC, 0x060F5AEC), the records of the four tasks that follow the drive, ended tasks' records (a new task clears
its own), the sound slot some tasks keep to stop their sound (AST_SLOTS, 1-1 and 1-2 only), and each program's own count
of the bird's time (0x060530BC in 1-1, a debug picture's; the title's, 0x060406BC, and the ending's,
0x0603E950, stay behind shorter programs). While a load waits for its question, also the RAM it goes to;
all of that is compared once the stage runs.

## Open

- The free memory: no program names an address in 0x060F5BB0-0x060FFFFF, and a pattern there stayed whole in 1-1; the
  other stages have not been run with one.
- Run on the emulator, not on a Saturn: some 3,000 runs of each stage, begun by the game's own stage choice with full
  health; 1-1 was also played
  to its own end: the cage, the bird along, the end, the load and 3,200 runs of 1-2 without a break, one drive 400 ms
  late, equal throughout (14,000 runs). The last
  stage was played to its end (the boss's health, 0x0604AF75 in R64.BIN, set to 0 on both at one run): the ending, the
  whole staff roll, THE END, the title and a new game after it, one drive 400 ms late, equal throughout (36,500 runs). With nobody pressing, the title, the story
  and the movies between them stay equal (16,000 runs).
- The language and stereo settings come from each console's own system memory (0x060CF580, 0x060DBBD4): sound only, by
  reading.

## A lost call

The console goes back to its room screens by itself (LS_DROP_RESETS): without a session the other player's pad is nobody's and A+B+C+Start is no longer watched.
Tried 2026-12-26 with the fix (id E793BA00, rig/swaproom.py --cut) in a stage, paused: in the room program within 10 s, the others play on.

## Diagnostics that are off

- Freeze reporter (ls_stuck): off. Not for lack of room (4376 bytes are left): the call was never put into this hook's vblank. A console that
  stops shows in the helper's log only ("our Saturn silent", with its last step).
- First-split recorder: none on the disc. The helper compares each console's check word and logs the first step that differs;
  where a split comes from is then looked for with rig/twocon.py.
- Failed-allocation audit: none. What the game does when its memory runs out was not looked at; no run has shown it.
