# Live board

The "who is playing" board of Aether Online: `aether_feed.py` takes each helper's own report and writes one public
JSON file. Python 3.6+, standard library only. It listens on a loopback address; a web server stands in front.

    python3 aether_feed.py --out /run/aether-feed/now.json --games ../aether/games.json
    python3 -m unittest test_feed_service

The report's fields and the answers are at the top of `aether_feed.py`. `aether-feed.service` is a systemd unit.
A player is off the board 90 seconds after the last report. With `--state FILE` it keeps a small history (lobby
names, minutes, game ids: who was online in the last 14 days and their last 3 games) and lists it as `recent`.
