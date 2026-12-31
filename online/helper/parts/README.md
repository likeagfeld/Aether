# The helper's source

`../sbhelper.py` is these files one after the other: edit here, run `python3 online/helper/join.py`, commit both. The updater that players have
installed fetches that one file, so it stays one. Edited it directly (or merged a change of it)? `join.py --back` puts the edits into the files here.
They share one namespace and import nothing from each other; `join.py` has their order.

Four objects hold the rest: `Links` (the other helpers; `L` in the code), `Rooms` (`L.rooms`), `Lockstep` (`L.ls`, the game in step) and `Helper` (our
Saturn's requests). Their parts are reached by their file's name, as `ls.host_delay`, `rooms.our_start`, `L.presence`; where that would be long, by a
shorter one: `L.lists` (`game_lists`), `L.view` (`player_view`), `L.known` (`known_peers`), `L.relay` (`classic_relay`), `L.contact` (`first_contact`),
`L.intros` (`introductions`), `L.news` (`player_news`), `L.line` (`saturn_line`), `rooms.seating`, `rooms.messages`, `rooms.screen`, `rooms.upkeep` (`room_*`),
`ls.bundles` (`host_bundles`), `ls.boot` (`saturn_boot`), and of the `Helper`: `launch`, `loads`, `saves`, `hello`. What `Links` asks of the `Helper`
(`on_want`, `on_game_over`, `leave_to_room`, `games_source`, ...) is described in `Links.__init__` and set in `Helper.__init__`.

| Files | What |
|---|---|
| `intro` | what the helper is, its environment, the imports |
| `wire_saturn`, `wire_peers`, `wire_rooms` | numbers on the wire: to our Saturn, between helpers, of a room |
| `settings_*` | times and limits |
| `room_games` | **the games**. A new one: its line in `ROOM_GAMES` (title, seats, how it links, bytes of a pad, delay), its match ids in `ROOM_GAME_IDS`; `ROOM_PROGRAMS` is written by `online/tools/mkrooms.py` |
| `saturn_line`, `saturn_call`, `keep_bytes`, `frames`, `line_diag` | the line to our own Saturn: **only these know what kind it is**; its call, its frames, what it says about its line |
| `server` | the loop: waits for the call, the other helpers and the page, and gives each its turn |
| `helper`, `saturn_hello`, `room_requests`, `save_requests` | what our Saturn asks and is told: one method per request, `Helper._answers` is the table |
| `our_games` | the games our Saturn can load: its own list, else the online folders |
| `disc_launch`, `saturn_loads` | who loads a disc: this helper (a MiSTer), or our Saturn itself (a Satiator) |
| `links`, `peers`, `text_addresses` | the other players' helpers: one socket, who is there, what we tell each other |
| `lobby`, `finder`, `matchmaker`, `stun` | meeting them: the one lobby, a search our player asks for, the servers for both |
| `first_contact`, `introductions` | two helpers prove who they are; a peer introduces another |
| `known_peers` | the state file: who we are, whom we were linked to lately |
| `presence` | our own Saturn as the others see it: here, away, idle, loading, coming back (`lobby` acts on it: out after ten idle minutes) |
| `strangers` | addresses we hold no link to: refused, logged, ignored for a while |
| `household` | the other helpers in this house, and which way to them comes first |
| `partner`, `classic_relay` | asking another player to play; a classic NetLink game's bytes between two consoles |
| `game_lists`, `player_view` | which games each player can load; the players as the menu and the page show them, their ping (`ping_ms`, `with_conn`) |
| `lockstep`, `lockstep_wire`, `lockstep_relay`, `lockstep_feed` | a game that all consoles play in step |
| `session_start`, `session_file`, `saturn_boot` | how such a game starts: from a room, from a test's file; our Saturn from START to its first run |
| `host_bundles`, `seat_pads`, `shared_save` | the pads: the host's side, a seat's side; the save all start from |
| `host_delay` | the input delay of such a game: Adaptive, Fixed, At breaks |
| `own_turn` | only one player competes: that one's pad is played at once (Winter Heat, Decathlete) |
| `live_seats` | which console's pad each port plays, changed while the game runs |
| `leaving` | a player leaves, is lost or never plays; the room stops the game |
| `state_checks`, `session_log` | are the consoles in step; what the log says of a game, a console gone silent |
| `console_pace` | how much a console can take and how long its line takes, measured in the game: the same for every kind of line |
| `per_player`, `edge_seats`, `edge_session`, `edge_paths` | the delay choice Per player ("edge" in the code): every helper sends its pads to every other |
| `lag_probe`, `remote_pad` | our test rigs': a measurement of delays, buttons pressed from outside |
| `player_news` | **telling our player something**: `L.news.tell(text, short)`; a room's host tells the whole room with `rooms.say` |
| `room`, `rooms` | a room; the rooms we know, and what our player does with them (`create`, `join`, `set_game`, ...) |
| `who_plays`, `disc_versions`, `game_facts` | who in the room can play its game and the words for who can't; **why a member takes no seat**: `RoomVersions.gate` with its words `line` and `own_line` in `disc_versions`, its codes `G_*` in `wire_rooms` |
| `room_seating`, `live_ports` | who sits where; the seats changed while the game plays |
| `host_start`, `start_loading` | the host's side of a start: countdown, everybody's disc loading, the game, its end |
| `our_start` | our own console's part in its room's game |
| `room_messages`, `room_upkeep` | a room between helpers; what every pass does, a new host when the old one is gone |
| `room_screen` | the rooms as the Saturn and the page show them |
| `games_here`, `disc_images`, `saves` | the games on this computer's folders and a MiSTer; a shared save |
| `web_*` | the page for a phone |
| `notes`, `link_test`, `debug_remote`, `live_status` | the notes players write each other, the Link Test disc, our test rigs' commands, who is playing |
| `small_tools`, `main` | the rest; the command line and the start |

## Adding a kind of connection

A new device (as a DreamPi's modem, a MiSTer, an emulator, a WiFi adapter) needs, besides the line itself in `saturn_line` and `saturn_call`:

1. `wire_peers`: its number (`CONN_*`, under 8) and its name for `--connection` (`CONN_NAMES`). Without `--connection`, `SaturnLine.kind` tells it by what its modem says.
2. The other side of the wire: `SB_CONN_*` in `online/sbc.h` and `online/sb/sbc.h`.
3. Its tag beside the ping: `k_conn` in `online/sb/aether/screen.c` and in `menu/views/onsignal.c` (the two tables begin differently). The page shows no kind.
4. If a reset of the console leaves its line up, as a MiSTer's: `line.survives_reset`, set in `Helper.__init__`. What tells a modem from a MiSTer: `line_diag`.

Everything else asks `L.line` for its speed and round trip; `console_pace` measures what it can take.

## Adding a part

Its file goes into `join.py`'s `ORDER` and into the table above, its object into the `__init__` of the one it belongs to. What it does every pass is called from
`Links._look_round`, `RoomUpkeep.tick`, `Lockstep.tick` or `Helper.tick`. A part of `Lockstep` with a state per game has a `reset()` and stands in
`Lockstep.per_session`; a part of `Helper` whose state ends with a new program on our Saturn has a `new_program()`, called by `SaturnHello`.

These read the parts from outside and follow a rename: `lab_*.py`, `online/rig` (`sbdiag`, `lsharness`, `twocon`, `hostile_peer`), the tests under `online/patches`.

## Types

Only where the parts meet, as comments, so any Python the helper runs on still takes them: what a part belongs to (`self.L = links  # type: Links`), and an
object that begins as `None` or `{}` and that others use (`self.ls = None  # type: Lockstep`). From these the checker works out what it can of the rest; a
new part needs the one line in its `__init__`. `python3 online/helper/check_names.py` (it wants `pip install mypy`; GitHub runs it) then finds a name that
is gone, in the helper and in the tools that reach into it. It doesn't find all: a room or a peer handed to a function as `r` or `p` has no type there,
nor has `self.sb` in the lab files. After a rename, search the old name as well.

## Tests

`cd online/helper/tests && python3 -m unittest test_lobby` runs one file. The names follow the features, not the files here: `test_lobby`, `test_rooms`,
`test_lockstep`, `test_per_player` and `test_edge_*`, `test_leave`, `test_web`. `test_parts` fails while `sbhelper.py` isn't joined anew. A rule that must
not break gets a line in `prove_fail.py`, which breaks it on purpose and expects a test to fail; `test_prove_list` says when such a line no longer fits the code.
