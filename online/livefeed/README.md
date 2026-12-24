# Live board

The "who is playing" board of Aether Online: `aether_feed.py` takes each helper's own report and writes one public
JSON file. Python 3.6+, standard library only. It listens on a loopback address; a web server stands in front.

    python3 aether_feed.py --out /run/aether-feed/now.json --games ../aether/games.json
    python3 -m unittest test_feed_service

The report's fields and the answers are at the top of `aether_feed.py`. `aether-feed.service` is a systemd unit.
Nothing is kept on disk but the JSON file; a player is dropped 90 seconds after the last report.
