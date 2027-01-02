#!/usr/bin/env python3
"""join.py -- sbhelper.py from the files in parts/, one after the other. Edit those, then run this and commit both:
the updater on every DreamPi and computer fetches sbhelper.py alone.

  python3 join.py           writes sbhelper.py
  python3 join.py --check   says whether it is what parts/ gives (exit 1: no)
  python3 join.py --back    the other way: edits made in sbhelper.py go into parts/ (after a merge)
"""

import difflib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PARTS = os.path.join(HERE, "parts")
JOINED = os.path.join(HERE, "sbhelper.py")

# in this order: a name is used at the top level of a file only after the file that has it
ORDER = """
intro
wire_saturn wire_peers
settings_links settings_games settings_lobby settings_lockstep settings_rooms room_games wire_rooms
frames line_diag saturn_line text_addresses stun matchmaker peers strangers household game_lists player_view partner classic_relay known_peers presence finder first_contact introductions lobby links
lockstep_wire lockstep_relay console_pace lockstep_feed edge_seats edge_session lag_probe edge_paths leaving host_delay per_player own_turn state_checks live_seats session_log shared_save session_file session_start saturn_boot remote_pad host_bundles seat_pads lockstep
game_facts disc_versions room player_news who_plays room_seating start_loading host_start our_start live_ports room_messages room_screen room_upkeep game_settings rooms
small_tools disc_images games_here link_test notes saves
our_games disc_launch saturn_loads menu_trip save_requests room_requests saturn_hello helper
web_access web_companion web_server web_page
debug_remote live_status keep_bytes saturn_call server main
""".split()


def path(name):
    return os.path.join(PARTS, name + ".py")


def read(file):
    with open(file, encoding="utf-8", newline="") as f:
        return f.read()


def write(file, text):
    with open(file, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def problems():
    """Files in parts/ that ORDER doesn't have, and the other way round."""
    there = {f[:-3] for f in os.listdir(PARTS) if f.endswith(".py")}
    return ["parts/%s.py is not in join.py's ORDER" % n for n in sorted(there - set(ORDER))] + \
           ["parts/%s.py is missing" % n for n in ORDER if n not in there]


def joined():
    return "".join(read(path(n)) for n in ORDER)


def back():
    """The parts with sbhelper.py's edits in them. Lines added between two parts go to the first of them."""
    old, new = joined().splitlines(True), read(JOINED).splitlines(True)
    owner = [n for n in ORDER for _ in read(path(n)).splitlines(True)]
    lines = {n: [] for n in ORDER}
    for op, a, b, c, d in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if op == "equal":
            for n, line in zip(owner[a:b], old[a:b]):
                lines[n].append(line)
        elif op != "delete":
            lines[owner[a - 1 if op == "insert" and a else a]].extend(new[c:d])
    return {n: "".join(text) for n, text in lines.items()}


def main(argv):
    wrong = problems()
    if wrong or argv not in ([], ["--check"], ["--back"]):
        print("\n".join(wrong) or __doc__)
        return 2
    if argv == ["--back"]:
        changed = [(n, text) for n, text in back().items() if text != read(path(n))]
        for n, text in changed:
            write(path(n), text)
            print("parts/%s.py" % n)
        return 0
    text = joined()
    same = os.path.exists(JOINED) and read(JOINED) == text
    if argv == ["--check"]:
        print("sbhelper.py is %s" % ("up to date" if same else "not what parts/ gives: run join.py (or join.py --back)"))
        return 0 if same else 1
    if not same:
        write(JOINED, text)
    print("sbhelper.py: %d lines from %d files%s" % (text.count("\n"), len(ORDER), "" if not same else ", unchanged"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
