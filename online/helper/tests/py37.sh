#!/bin/sh
# The helper's suites under Python 3.7 (a DreamPi's python3) in a python:3.7 container (not -slim: test_active's
# consoles are C, built with its cc).
# usage: helper/tests/py37.sh [unittest module ...]   (default: test_sbhelper test_games test_links test_lobby test_e2e test_lockstep test_rooms test_web test_room_rules test_status test_switch test_leave test_notes test_agent_notes test_aether_compat test_disc_ids test_roster test_lite test_linktest test_aether_feed test_room_trust test_hostile_peer test_edge_trust test_edge test_edge_end test_edge_diag test_edge_checks test_delay_live test_per_player test_peer_bounds test_watch_host test_active test_room_versions test_room_list test_lobby_people test_edge_pass test_chores test_loop_late test_edge_leave test_edge_via test_edge_own test_edge_watch test_handover test_live_status test_room_seats test_saves test_dte test_stuck_start test_late_return test_older_disc test_room_lost test_menu_home test_cannot_load test_game_settings test_at_breaks test_fixed_number test_shared_games test_player_games test_cartridge test_analog_delay)
set -eu
REPO=$(cd "$(dirname "$0")/../.." && pwd)
MODS=${*:-test_sbhelper test_games test_links test_lobby test_e2e test_lockstep test_rooms test_web test_room_rules test_status test_switch test_leave test_notes test_agent_notes test_aether_compat test_disc_ids test_roster test_lite test_linktest test_aether_feed test_room_trust test_hostile_peer test_edge_trust test_edge test_edge_end test_edge_diag test_edge_checks test_delay_live test_per_player test_peer_bounds test_watch_host test_active test_room_versions test_room_list test_lobby_people test_edge_pass test_chores test_loop_late test_edge_leave test_edge_via test_edge_own test_edge_watch test_handover test_live_status test_room_seats test_saves test_dte test_stuck_start test_late_return test_older_disc test_room_lost test_menu_home test_cannot_load test_game_settings test_at_breaks test_fixed_number test_shared_games test_player_games test_cartridge test_analog_delay}
# the repo root is mounted: test_aether_feed imports mkaether.py, mkdisc.py and mkcue.py from it
# the container has no git: test_room_versions' AO helper comes from here, or its OldHelper tests are skipped
AO=$(sed -n 's/^AO = "\(.*\)"$/\1/p' "$REPO/helper/tests/test_room_versions.py")
OLD=$(mktemp -d)
trap 'rm -rf "$OLD"' EXIT
git -C "$REPO" show "$AO:online/helper/sbhelper.py" > "$OLD/ao.py" 2>/dev/null || rm -f "$OLD/ao.py"
docker run --rm -v "$REPO:/src:ro" -v "$OLD:/old:ro" python:3.7 sh -c \
    "python -V && cc --version | head -1 && mkdir -p /tmp/r && cp -r /src/. /tmp/r/ && cd /tmp/r/helper/tests && \
     if [ -f /old/ao.py ]; then export SB_AO_HELPER=/old/ao.py; fi && \
     SB_REPO=/tmp/r PYTHONDONTWRITEBYTECODE=1 python -m unittest $MODS"
