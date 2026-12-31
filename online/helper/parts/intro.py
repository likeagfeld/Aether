#!/usr/bin/env python3
"""
sbhelper: the switchboard's helper (notes/design.md). Listens where the dial code's transparent
route points, speaks the Saturn's control channel, and holds UDP links to peer helpers.
While its Saturn is online it is in the lobby: it looks once in the matchmaker room, and every helper it links with
is introduced to the rest (a mesh); one member, the door, waits there so the next newcomer finds it. A player asks
another to play; once accepted, either picks a game both have, both systems load it and the switchboard on that disc
starts it without a menu step. A launched game that redials reaches this helper and rejoins the same relay.

Environment (the daemon's launch contract): SBHELPER_HOST, SBHELPER_PORT, SBHELPER_PLAYER_FILE,
SBHELPER_NETLINK (directory holding netlink.py, for the matchmaker calls), SBHELPER_UDP_PORT, SBHELPER_UDP_HOST,
SBHELPER_LAN_ADDR (where LAN announces go; rigs and tests use 127.0.0.1 to stay off the real LAN),
SBHELPER_STATE_FILE (identity and recent peers; default beside the player file), SBHELPER_GAMES (games folders,
colon-separated; default: the `online` folders in the Saturn games locations found on this host),
SBHELPER_WEB_PORT / SBHELPER_WEB_HOST (the browser companion page; 0: none).
Python 3.5+, stdlib only (netlink.py brings its own imports).
"""

from __future__ import annotations

import argparse
import collections
import errno
import hashlib
import hmac
import ipaddress
import itertools
import json
import math
import logging
import os
import queue
import random
import re
import select
import selectors
import signal
import socket
import struct
import sys
import threading
import time
import types
import unicodedata
import zlib

TYPE_CHECKING = False
if TYPE_CHECKING:                   # for the checker alone (check_names.py)
    from typing import Any, Dict

