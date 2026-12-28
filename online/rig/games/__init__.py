"""The games the rig knows, a module each; the tables below gather theirs."""

import importlib
import pkgutil

GAMES = {}              # key: the hook's places
SCRIPTS = {}            # this console's buttons by run, the other seats' pads
SCRIPTED_ONLY = {}      # the same, for --scripted alone
LOGIC = {}              # the memory compared, what is left out of it
DYN_NOISE = {}          # what else is left out, by the game's state
HELD_FIX = {}           # what a held step changes, on every console alike

for _found in pkgutil.iter_modules(__path__):
    _module = importlib.import_module("%s.%s" % (__name__, _found.name))
    for _name in ("GAMES", "SCRIPTS", "SCRIPTED_ONLY", "LOGIC", "DYN_NOISE", "HELD_FIX"):
        globals()[_name].update(getattr(_module, _name, {}))
