# The helper's source

`../sbhelper.py` is these files one after the other: edit here, run `python3 online/helper/join.py`, commit both. The updater that players have
installed fetches that one file, so it stays one. Edited it directly (or merged a change of it)? `join.py --back` puts the edits into the files here.
They share one namespace and import nothing from each other; `join.py` has their order.

| Files | What |
|---|---|
| `intro` | what the helper is, its environment, the imports |
| `wire_saturn`, `wire_peers`, `wire_rooms` | numbers on the wire: to our Saturn, between helpers, of a room |
| `settings_*` | times and limits |
| `room_games` | **the games**: title, seats, match ids, fixed delay. A new game is a line here |
| `saturn_line`, `saturn_call`, `keep_bytes`, `frames`, `line_diag` | the line to our own Saturn: **only these know what kind it is**; its call, its frames, what it says about its line |
| `server` | the loop: waits for the call, the other helpers and the page, and gives each its turn |
| `helper` | what our Saturn asks and is told |
| `links`, `peers`, `text_addresses` | the other players' helpers: one socket, who is there, what we tell each other |
| `lobby`, `finder`, `matchmaker`, `stun` | meeting them: the one lobby, a search our player asks for, the servers for both |
| `first_contact`, `introductions` | two helpers prove who they are; a peer introduces another |
| `known_peers` | the state file: who we are, whom we were linked to lately |
| `presence` | our own Saturn as the others see it: here, away, idle, loading, coming back |
| `strangers` | addresses we hold no link to: refused, logged, ignored for a while |
| `household` | the other helpers in this house, and which way to them comes first |
| `partner`, `classic_relay` | asking another player to play; a classic NetLink game's bytes between two consoles |
| `game_lists`, `player_view` | which games each player can load; the players as the menu and the page show them |
| `lockstep`, `lockstep_wire`, `lockstep_relay`, `lockstep_feed` | a game that all consoles play in step |
| `console_pace` | how much a console can take and how long its line takes, measured in the game: the same for every kind of line |
| `edge_seats`, `edge_session`, `edge_paths`, `lag_probe` | the delay choice Per player; a measurement of delays |
| `room`, `rooms`, `disc_versions`, `game_facts` | rooms, and which disc a player needs |
| `games_here`, `disc_images`, `saves` | the games on this computer's folders and a MiSTer; a shared save |
| `web_*` | the page for a phone |
| `notes`, `link_test`, `debug_remote`, `live_status` | notes, the Link Test disc, our test rigs' remote pad, who is playing |
| `small_tools`, `main` | the rest; the command line and the start |
