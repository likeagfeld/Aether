# Experiment log

What we have tried for Aether Online, on both sides, and what came out. Failures and garbage count as results.

1. **Look here before you propose a test.**
2. **Add your run the same day**, also when it failed or was broken off.
3. **Name the raw data:** the file, session or comment that holds the numbers. If nothing was kept, write that.

What each game does and which known problems it has is in [the games overview](../games/README.md).

Each type of test has one file: the setup, then every run, newest first. A new run of the same test goes into that file, and its date and verdict here are changed with it. A new type of test gets a new file and a new line.

"Rudger" is R11's player name. "Emulator" and "rig" mean one or two emulated consoles on a computer; they do not prove anything about a real modem or a real disc drive. In a run's verdict, "works" can also mean that the question was answered. This log starts on 2026-12-01 and was collected on 2026-12-24 from R11/switchboard #20, #15 here, `online/notes` and R11's own notes.

## The modem and the DreamPi

| Test | Question | Verdict | Last run |
| --- | --- | --- | --- |
| [Compression off](modem-compression.md) | Does turning only compression off (error correction on) shorten the round trip? | A little on a line test (130 to 122 ms); never tried in a game | 2026-12-09 |
| [Error correction off](modem-error-correction.md) | Is the call faster and still usable without error correction? | Doesn't: garbage or lost packets; closed, don't repeat | 2026-12-22 |
| [Serial speed between Saturn and modem](modem-serial-speed.md) | Does a faster serial port between the Saturn and its modem shorten the round trip? | Works on a NetLink (84 ms instead of 95-121); unusable on the Japanese Saturn modem; each console at its own speed works on the emulator | 2026-12-25 |
| [Line speed and kind of line](modem-line-speed.md) | Is V.32bis better than V.34, and is 28800, 9600, 2400 or direct mode worth it? | V.32bis answer helps a little and is on; all others closed | 2026-12-22 |
| [How long a round trip takes](modem-round-trip.md) | How long does one modem leg take, and where does the time go? | About 100-125 ms a leg, nearly all of it in the modems | 2026-12-24 |
| [What happens when the Saturn reads too slowly](modem-full-buffer.md) | Does the modem drop or hold bytes when the Saturn's 16-byte buffer is full, and does reading twice a field help? | A real NetLink holds them; reading twice helps where there is room | 2026-12-09 |
| [Reading the NetLink's firmware](modem-firmware.md) | Where does the NetLink spend its time, and could a setting shorten it? | Unclear: reading only, nothing sent to a modem | 2026-12-24 |
| [The tunnel's queue](dreampi-tunnel-queue.md) | How much does the DreamPi's own tunnel program add to a round trip? | 11-33 ms on Python 2.7 on a PC; one short game each way on a real DreamPi: 3 steps less delay with the fix, not proven | 2027-01-01 |
| [Dialling again](dial-and-redial.md) | How long do a dial, a redial and a dropped call take to come back? | About 26-60 s when nothing goes wrong; slow cases explained in part | 2026-12-22 |

## Input delay and staying smooth

| Test | Question | Verdict | Last run |
| --- | --- | --- | --- |
| [Adaptive, Fixed, At breaks, Per player](delay-methods.md) | Which way of choosing the input delay is smoothest? | Adaptive is the safe one; Per player equal or better in some runs, unsettled | 2027-01-02 |
| [Per player in real games](per-player-delay.md) | How does Per player behave with 2 to 4 consoles, and is it ready to be the default? | Smooth with 2, and with 4 in one short game since the fixes, but more short waits than Adaptive on real Saturns; a rerun decides; leaving with 4 not tried again | 2026-12-25 |
| [Per player in the simulator](per-player-simulation.md) | Does deciding each player's input at their own helper cut the pauses for up to 10 players? | Works in simulation; never proven with 10 real consoles | 2026-12-10 |
| [How much to ask for](delay-rule.md) | How should the helper size the delay, and how fast may it come down? | Today's rule stays; a smaller margin only adds waits | 2026-12-26 |
| [Counted in time instead of game steps](delay-as-time.md) | Do games that run at 15-30 steps a second feel quicker when the delay is counted in time? | Works: about half the added delay early in Burning Rangers | 2026-12-22 |
| [The player whose turn it is (Winter Heat)](winter-heat-own-turn.md) | Can the console whose turn it is play without waiting for the line? | Works on the emulator (277 to 44 ms); not yet judged on hardware here | 2026-12-23 |
| [What a patched game adds to a press](press-to-reaction.md) | How many frames lie between a press and the game's reaction, offline and online? | Retail plus the session's delay; one extra frame found and removed | 2026-12-22 |
| [A fixed delay for Winter Heat](winter-heat-fixed-delay.md) | Which fixed delay does Winter Heat need between two real Saturns? | Settled: no fixed delay any more, it follows the room | 2026-12-10 |

## Staying in step

| Test | Question | Verdict | Last run |
| --- | --- | --- | --- |
| [Plays for the helper's clean-up](helper-cleanup-plays.md) | Does the tidied helper play like the one before it? | Yes so far: the connection part plays like before in Winter Heat and Saturn Bomberman | 2026-12-30 |
| [Winter Heat, 2026-12-03](winter-heat-desync.md) | Why did the first Winter Heat between two real Saturns fall out of step? | Never explained; not seen again since | 2026-12-07 |
| [Replaying recorded input](recorded-replays.md) | Does the same recorded input give the same game twice? | Works; the differences were a random seed and a drive hint | 2026-12-23 |
| [The first games in step](first-lockstep-runs.md) | Do consoles, emulators and a MiSTer play one game in step? | Works | 2026-12-17 |
| [Blast Chamber](desync-blast-chamber.md) | Why do two consoles differ with equal input? | Likely a missing shared save with unequal backup memories; no longer possible that way in the release; whole matches in step on the emulator | 2026-12-24 |
| [Radiant Silvergun](desync-radiant-silvergun.md) | Does a slower CD drive on one console split the game? | Yes; fixed on the emulator, not tried on hardware | 2026-12-24 |
| [A slower disc drive on one side](slower-drive.md) | Do two consoles stay equal when one reads its disc more slowly? | Saturn Bomberman's release doesn't: two late bosses and the credits split; the fix holds on the emulator. Fifteen other games do as far as played (emulator); DoDonPachi's check gave a false alarm, fixed on a branch | 2026-12-25 |
| [Virtua Fighter 2, Fire Pro S, Street Fighter Alpha and others](desync-other-games.md) | What split these games, and does the fix hold? | Fixed on the emulator; Street Fighter Alpha's was only the first check | 2026-12-24 |
| [A second processor that runs late](late-second-processor.md) | Do Megamix, Vipers and Virtua Fighter 2 split when one console's second processor is a little slower? | Yes; all three fixed on the emulator | 2026-12-24 |
| [Lost packets and calls during loads and movies](lost-call-and-loads.md) | What happens when a packet or the call is lost while a game loads or plays a movie? | Works after fixes, on the emulator | 2026-12-23 |

## Finding each other, rooms, calls

| Test | Question | Verdict | Last run |
| --- | --- | --- | --- |
| [Two helpers finding each other](linking-and-matchmaker.md) | Do helpers find each other through the matchmaker, in one house and across the internet? | Works; two in one house need the newer helper | 2026-12-23 |
| [Everyone ends up in one group](lobby-merging.md) | Do up to 21 helpers always end up in one lobby? | Works; a rare late link remains | 2026-12-24 |
| [Leaving, dropping and coming back](leaving-and-rooms.md) | How long do the others wait when somebody leaves or drops, and does the leaver get back to the room? | 2-3 s now instead of 8-16 s; Per player still stood still longer | 2026-12-23 |
| [Connection tags and the ping limit](room-ping-limit.md) | Does a room show how each player is connected, and does the host's ping limit keep a too distant player out of the seats? | Works in the emulator with the menu; not tried on hardware | 2026-12-26 |
| [A host who only watches](watching-host.md) | What happens when the host watches and every player leaves? | The helper hung; fixed, tested in the helper only | 2026-12-23 |

## Starting a game and coming back

| Test | Question | Verdict | Last run |
| --- | --- | --- | --- |
| [How long a start takes](launch-time.md) | How long from choosing a game to its first step, and what costs the time? | 33 s down to about 17 s on a MiSTer; the cover read was the cause | 2026-12-22 |
| [Starts that end in the BIOS CD player](launch-failures.md) | Why do some discs drop to the CD player after GO? | Found: the CD answer was read too early; new read works | 2026-12-23 |
| [All 22 games start, run and return](launch-check-22.md) | Does every finished disc start from a room, stay in step, and come back? | Works: 22 of 22 on the emulator, 62 of 67 starts on hardware | 2026-12-25 |
| [Coming back to Aether after a game](return-to-aether.md) | Does leaving a game bring the console back, and how fast? | Works, about 10-18 s; early hangs explained in part | 2026-12-26 |
| [Keeping the call up](keep-the-call.md) | Does the phone call survive a launch and a return? | Launch yes; return yes since the return without a reset | 2026-12-11 |
| [The Reset button](reset-button.md) | Does the console's Reset button still work after a direct start? | Froze; fixed on the emulator, where it now also leads back to the room; not tried on hardware | 2026-12-24 |
| [A new room program in a made disc](room-program-update.md) | Does a made disc work after only its room program is replaced? | Works on the emulator; not tried on hardware | 2026-12-26 |
| [The start sound on hardware](launch-sound.md) | Is the start sound missing on real Saturns? | Unclear | 2026-12-21 |

## Games

| Test | Question | Verdict | Last run |
| --- | --- | --- | --- |
| [Saturn Bomberman](game-bomberman.md) | What was tried with this game alone? | Works; six real players in step; full speed over the real WiFi adapter with a good signal | 2026-12-31 |
| [Burning Rangers](game-burning-rangers.md) | What was tried with this game alone? | Works; the freeze of 2026-12-21 never reproduced | 2026-12-23 |
| [Blast Chamber](game-blast-chamber.md) | Does it start with a 3D pad in analog mode? | Fixed on the emulator | 2026-12-24 |
| [The Legend of Oasis](game-legend-of-oasis.md) | What was tried with this game alone? | Works; the "hang" of 2026-12-18 was players stopping | 2026-12-22 |
| [Cho Aniki](game-cho-aniki.md) | Does two-player co-op work online? | Works after a fix; one hardware run stalled 80 s | 2026-12-14 |
| [Guardian Heroes](game-guardian-heroes.md) | Why did it not start in step on real Saturns? Does a late drive stop its story? | Found: one console never entered the session. A late drive stops the old hook in stage ST021; fixed on the emulator | 2026-12-24 |
| [Keriotosse](game-keriotosse.md) | Does it work from the retail disc, and why were its level pictures garbled? | Works; pictures fixed on the emulator, not yet seen on hardware | 2026-12-23 |
| [WarCraft II](game-warcraft-2.md) | Can it be built from the retail disc, and does it have a local two-player mode? | Built; no local mode | 2026-12-21 |
| [Decathlete](game-decathlete.md) | Do two consoles stay in step through a whole Decathlon with our own networking? | Works on the emulator, all ten events, from a room and back | 2027-01-02 |
| [Sega Rally Plus](game-sega-rally.md) | Does the NetLink Edition's race for two consoles run with our own networking, each player with a full screen? Also against the computer's cars, and as the arcade race? | Works on the emulator: whole races in a room, players swapped mid-race; up to four people, in rooms of two, three and four; both extras too | 2027-01-02 |
| [Daytona USA C.C.E.](game-daytona.md) | Do two consoles stay in step through a race, each player with a full screen? | Works on the emulator: a whole race in a room, players swapped mid-race | 2026-12-25 |
| [Virtual-On](game-virtual-on.md) | Do two consoles stay in step through matches, each player with a full screen? | Works on the emulator: matches in a room, players swapped mid-fight | 2026-12-25 |
| [Puzzle Bobble 3](game-puzzle-bobble-3.md) | Do two consoles stay in step through versus matches? | Works on the emulator: matches in a room, players swapped | 2026-12-30 |
| [Virtua Fighter Remix](game-virtua-fighter-remix.md) | Do two consoles stay in step through the whole game? | Works on the emulator: arcade and versus in a room, players swapped mid-fight | 2026-12-30 |
| [Puyo Puyo Sun](game-puyo-puyo-sun.md) | Do two consoles stay in step through the whole game? | Works on the emulator: versus in a room, players swapped | 2026-12-30 |
| [Sega Worldwide Soccer 98](game-worldwide-soccer-98.md) | Do two consoles stay in step through a match? Up to four players? | Works on the emulator: matches for two, three and four, players swapped in play | 2026-12-26 |
| [Shadows of the Tusk](game-shadows-of-the-tusk.md) | Can two consoles play its duels, and a watcher take over in one? | Works on the emulator: a duel in a room, players swapped in play | 2026-12-30 |
| [Duke Nukem 3D](game-duke-nukem-3d.md) | Can DukeMatch and co-op be played without the web page and mouse? | Works on the emulator: co-op in a room, players swapped in play | 2027-01-02 |
| [Sonic R](game-sonic-r.md) | Can it be played online with a full screen each: the race for two, the Grand Prix with up to five people? | Works on the emulator: races in a room of three to the end and on, players swapped in play | 2026-12-26 |
| [NiGHTS into Dreams](game-nights.md) | Can two people play NiGHTS against Reala, each with a full screen? | Works on the emulator: whole matches, the stick, a room of three with a player swapped in play | 2026-12-26 |
| [Manx TT SuperBike](game-manx-tt.md) | Can two people race online, each with a full screen? | Works on the emulator: a whole race and the next one, a room of three with a player swapped in play | 2026-12-26 |
| [Street Racer Extra](game-street-racer.md) | Can up to eight people race online, each with a full screen? | Works on the emulator: whole races for two and eight, a room of three with seats traded in play | 2027-01-02 |
| [Virtua Racing](game-virtua-racing.md) | Can two people race online, each with a full screen? | Works on the emulator: whole races, a room of three with a player swapped in play. One console stopped once in OPTIONS, not explained | 2027-01-02 |
| [Super Puzzle Fighter II Turbo](game-puzzle-fighter.md) | Can two people play each other online? | Works on the emulator: a whole match, a room of three with a player swapped in play | 2027-01-02 |
| [Sexy Parodius](game-sexy-parodius.md) | Can two people play it together online? | Works on the emulator: all stages and the ending, a room of three with a player swapped in play | 2027-01-02 |
| [Salamander Deluxe Pack Plus](game-salamander.md) | Can two people play its three games together online? | Works on the emulator: all three games, a room of three with a player swapped in play in each | 2027-01-02 |
| [Batsugun](game-batsugun.md) | Can two people play it together online? | Works on the emulator: a whole game, a room of three with a player swapped in play. December's hang is gone | 2027-01-02 |
| [Elevator Action Returns](game-elevator-action.md) | Can two people play it together online? | Works on the emulator: a game for two, the start of all six missions, a room of three with a player swapped in play | 2027-01-02 |
| [X-Men vs. Street Fighter](game-xmen-vs-street-fighter.md) | Can two people play it together online, with the 4 MB RAM cartridge beside the modem? | Works on the emulator: versus and arcade, a room of three with a player swapped in a fight, a cut line; and between a MiSTer and an emulated console | 2027-01-02 |
| [NBA Jam TE](game-nba-jam.md) | Do two to four consoles stay in step in the game's own MULTI PLAY mode? | Works on the emulator; the patch is old and was never merged | 2026-11-29 |
| [Which games could be added](game-new-patches.md) | Which other games run online on the bench? | Most do; Batsugun never got past its first screen | 2026-12-13 |
| [Skipping the opening movie together](boot-movies.md) | Does one player's Start skip the opening for everybody at the same step? | Works on the emulator | 2026-12-23 |
| [The host's save shared with the room](shared-saves.md) | Does sending the save work, and how long does it take? | Works; large saves are slow (Virtua Fighter 2 about 50-70 s to GO); packed saves work on the emulator | 2026-12-24 |
| [Swapping players while a game runs](swap-players.md) | Does changing who is player 1 from the host's page take effect at once? | Doesn't in Virtua Fighter 2 and Oasis; works in Sega Rally | 2026-12-26 |
| [Room for our code in each disc](room-in-the-discs.md) | How many bytes are left in each game's patch? | Tight in Blast Chamber, Cho Aniki, Guardian Heroes, Megamix, Oasis | 2026-12-23 |

## Pictures and pages

| Test | Question | Verdict | Last run |
| --- | --- | --- | --- |
| [Shaking screen after a return](shaking-screen.md) | Why does Aether's picture shake after some games? | Found: the game leaves the other system clock on; fixed | 2026-12-11 |
| [One-frame flash when a menu page changes](page-flash.md) | Why does a page flash broken for one frame, and does the second drawing list cure it? | Works: 33 of 113 changes before, 0 after (emulator) | 2026-12-23 |
| [Playfield jumps in Per player](jumping-playfield.md) | Why do bars and jumps appear in Bomberman, Fire Pro S and Oasis, and are they cured? | Fixed on the emulator, not tried on hardware | 2026-12-24 |
| [Backdrop and figures apart](backdrop-apart.md) | Do backdrop and figures come apart while a console waits for the other one? | Winter Heat's events: fixed on the emulator; Decathlete, Duke Nukem 3D: no; Virtua Fighter 2: by one step, left | 2027-01-02 |
| [The lobby disc in Aether's look](standalone-lobby-disc.md) | Does the disc without a game work on its own? | Works in the emulator player | 2026-12-23 |

## Real play

| Test | Question | Verdict | Last run |
| --- | --- | --- | --- |
| [Evenings on real Saturns](real-play.md) | What happened when people really played? | Works; six Saturns across the country, 16 minutes in step | 2026-12-24 |

## Helper, tools, emulators

| Test | Question | Verdict | Last run |
| --- | --- | --- | --- |
| [Load on small processors](helper-processor-load.md) | Is a DreamPi or a MiSTer fast enough to host? | A Pi 2 is near its limit with four; in simulation single long pauses cause the waits, not the load; the lighter helper was only measured on a MiSTer | 2026-12-25 |
| [Updating and restarting on a DreamPi](helper-on-dreampi.md) | Does the service update, restart and check for calls without cutting one? | Works in containers; not with a call up on a DreamPi | 2026-12-23 |
| [Misbehaving players](hostile-peers.md) | Can a hostile or broken helper harm a room? | The cases tried are harmless on the current helper | 2026-12-21 |
| [The measurement lab](lab-sessions.md) | Does the lab plan (steps S0 to S8) run by itself, and what broke? | Works on hardware in the end; many runs broke off | 2026-12-09 |
| [What the emulator can and cannot show](emulator-as-test-bench.md) | Can two emulators run on one computer, and how fast is the player on a PC? | One at a time for timing; the PC player works; a console reset wrongly kept the call until 2026-12-24 | 2026-12-24 |
| [The SD card and the menu](sd-card.md) | What happens when the card is slow, silent or loses power? | Works with the newer menu; one hang unexplained | 2026-12-24 |
| [The Card Manager updating itself](card-manager-update.md) | Does an update survive being cut off? | Works, except when a power cut empties its lists | 2026-12-23 |
| [Building the discs](disc-builds.md) | Do two builds give the same bytes, and can a finished disc be updated in place? | Works | 2026-12-23 |
| [Tests that fail now and then](flaky-tests.md) | Which test failures are the test's own fault? | Several found and fixed; some never reproduced | 2026-12-23 |
