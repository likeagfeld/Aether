#!/usr/bin/env python3
"""The card visit tool: one command per card per trip of the hardware session, each change recorded and reversible.

  python3 hwcard.py look  ROOT [--card main|second|test]
  python3 hwcard.py trip1 ROOT --card C --state DIR [--kit-undo KITDIR]... [--discs SRC] [--lists-saved] [--dry-run]
  python3 hwcard.py trip2 ROOT --card C --state DIR [--dry-run]
  python3 hwcard.py undo  ROOT --card C --state DIR [--dry-run]

ROOT is the card's drive (E:) or, for a rehearsal, a folder copy of a card (then give --rehearse-label TEXT).
look   writes nothing: the label, /aether, DEBUG.INI and its content, kit folders, leftovers, the online disc folders.
trip1  checks the label and that this is an Aether card; says what it found; takes a test kit off with the kit's own
       undo (KITDIR holds its kitcard.py and card/MANIFEST.json) and verifies that it is off; with --discs copies the
       disc folders of SRC into /AetherOnlineGames, each file's md5 read back; writes /aether/DEBUG.INI (the menu then
       goes online by itself at power-on); verifies; the last line is READY or NOT READY. A disc it put on is READY
       only once ONLINE.IDX has been written after it (the session's list step): then run trip1 again.
trip2  takes DEBUG.INI off again (one that was there before trip1 is put back as it was), checks that no kit folder is
       on the card, says whether the card's lists need a Card Manager save; the last line is DONE or NOT DONE.
undo   reverses what trip1 did and nothing else: DEBUG.INI, the discs it put on, the disc folders it moved aside.

Rules held in the code. The label is checked first: main is labelled AETHER, second has no label (and must look like
the second console's card), test is labelled VIBEMENU; a card labelled SAROO and every other label is refused. No disc
is copied while a kit folder (/aether/KIT...) is on the card. Nothing under a save folder (/SAVES, /satiator-saves*,
/aether/SAVES) is opened, listed, copied or deleted. Nothing the tool did not put on the card is deleted: leftovers
are reported. The card's lists are never written: the Card Manager's own save does that. The state file
(DIR/hwcard-C.json, on the PC) is written before each change, so a stopped run can be undone.
Exit 0: READY / DONE; 1: NOT READY / NOT DONE; 2: wrong arguments. Python 3.7+, standard library only."""

import argparse
import hashlib
import importlib.util
import json
import ntpath
import os
import re
import shutil
import sys
import time

CARDS = {"main": "AETHER", "second": "", "test": "VIBEMENU"}       # the volume label each card must have
NEVER = ("SAROO",)                                                  # a card with this label is never written
SECOND_MENU_MD5 = "80651585"            # the unlabelled card must hold this menu.bin and a satiator-rings folder
ONLINE = "AetherOnlineGames"
LISTS = ("LIBRARY.IDX", "GAMES.DB", "ART.PAK", "ONLINE.IDX", "ONLINE.MAN", "ONLINE.MD5", "TERMS.TXT")
SETTINGS = "aether/SETTINGS.INI"
DEBUG = "aether/DEBUG.INI"              # the menu only asks whether the file is there; its content is free
DEBUG_TEXT = b"; the hardware session's card tool wrote this file and takes it off at the end of the session\n"
VISIT = "aether/HWVISIT"                # disc folders moved aside by trip1 wait in VISIT/old/<same name>
KIT = re.compile(r"^KIT\d", re.I)       # a test kit's folder in /aether
SWAP_KIT = "KIT1222V"                   # a one-disc test build: its own swap.py takes it off, before the kit under it
LEFT = re.compile(r"[.-]bak|\.off$|\.lab$|^SWAPBAK$|^LAB$|^sbtest$", re.I)
LAUNCHER_FILE = re.compile(r"^out[1-9]?\.desc$", re.I)   # LAUNCHER.BIN's launch descriptors, written into a
#   game's folder at every launch (out1..out9.desc for a lid swap): the launcher's own, made again at the next
#   launch. One in a source folder is not part of the disc and is not copied; one in a folder that goes off a card
#   goes with it and is named when it does. Any other unknown file is somebody's and stops the tool, as before.
MARGIN = 50 << 20                       # free space kept on the card beyond the discs copied


class Stop(Exception):
    """The run cannot go on; what was done so far is in the state file."""


def md5_file(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def tree_sizes(top):
    """{file below top, '/' separated: size}."""
    out = {}
    for folder, _dirs, files in os.walk(top):
        for name in files:
            p = os.path.join(folder, name)
            out[os.path.relpath(p, top).replace(os.sep, "/")] = os.path.getsize(p)
    return out


def tree_md5(top):
    return {rel: md5_file(os.path.join(top, rel)) for rel in sorted(tree_sizes(top))}


def disc_sizes(top):
    """tree_sizes of a source disc folder without the files that are not part of the disc."""
    return {rel: n for rel, n in tree_sizes(top).items() if not LAUNCHER_FILE.match(rel)}


def disc_md5(top):
    return {rel: md5_file(os.path.join(top, rel)) for rel in sorted(disc_sizes(top))}


def launcher_files(card, folder):
    """The launcher's descriptors in a disc folder on the card, by name."""
    return sorted(rel for rel in card.sizes(folder) if LAUNCHER_FILE.match(rel))


def own_sizes(card, folder):
    """A disc folder's files on the card without the launcher's descriptors."""
    return {rel: n for rel, n in card.sizes(folder).items() if not LAUNCHER_FILE.match(rel)}


def own_md5(card, folder):
    return {rel: card.md5("%s/%s" % (folder, rel)) for rel in sorted(own_sizes(card, folder))}


def plain(name):
    """A name from a journal, a state file or a source folder is one path part, never a way out of its folder."""
    return (isinstance(name, str) and name not in ("", ".", "..") and not re.search(r'[\\/:*?"<>|]', name)
            and name == name.strip() and not name.endswith("."))


def is_save(parts):
    low = [p.lower() for p in parts]
    return bool(low) and (low[0] == "saves" or low[0].startswith("satiator-saves") or low[:2] == ["aether", "saves"])


class Card:
    """Every access to the card goes through here: a path is inside the card and never a save folder; a dry run
    changes nothing."""

    def __init__(self, root, dry=False, say=print):
        self.root, self.dry, self.say = os.path.abspath(root), dry, say

    def path(self, rel=""):
        parts = []
        for part in rel.replace("\\", "/").split("/"):
            if part in ("", "."):
                continue
            if part == "..":
                if not parts:
                    raise Stop("%r leaves the card: refused" % rel)
                parts.pop()
            elif ":" in part:
                raise Stop("%r is not a path on the card: refused" % rel)
            else:
                parts.append(part)
        if is_save(parts):
            raise Stop("%r is a save folder: never touched" % rel)
        return os.path.join(self.root, *parts)

    def is_dir(self, rel):
        return os.path.isdir(self.path(rel))

    def is_file(self, rel):
        return os.path.isfile(self.path(rel))

    def exists(self, rel):
        return os.path.lexists(self.path(rel))

    def names(self, rel=""):
        return sorted(os.listdir(self.path(rel))) if self.is_dir(rel) else []

    def read(self, rel):
        with open(self.path(rel), "rb") as f:
            return f.read()

    def md5(self, rel):
        return md5_file(self.path(rel))

    def sizes(self, rel):
        return tree_sizes(self.path(rel))

    def tree_md5(self, rel):
        return tree_md5(self.path(rel))

    def free(self):
        return shutil.disk_usage(self.root).free

    # the changes: each says what it does, and a dry run only says it

    def _do(self, what):
        self.say(("would: " if self.dry else "") + what)
        return not self.dry

    def write(self, rel, data):
        p = self.path(rel)
        if self._do("write /%s (%d B)" % (rel, len(data))):
            with open(p, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            if self.read(rel) != data:
                raise Stop("/%s does not read back from the card" % rel)

    def remove_file(self, rel):
        p = self.path(rel)
        if self._do("remove /%s" % rel):
            os.remove(p)

    def rename(self, old, new):
        a, b = self.path(old), self.path(new)
        if os.path.lexists(b) and not self.dry:
            raise Stop("/%s is already there: /%s is not moved over it" % (new, old))
        if self._do("move /%s to /%s" % (old, new)):
            os.makedirs(os.path.dirname(b), exist_ok=True)
            os.rename(a, b)

    def copy_in(self, src, rel):
        p = self.path(rel)
        if os.path.lexists(p) and not self.dry:
            raise Stop("/%s is already there: nothing is copied over it" % rel)
        if self._do("copy %s to /%s" % (os.path.basename(src), rel)):
            shutil.copytree(src, p, ignore=lambda d, names: [n for n in names if d == src and LAUNCHER_FILE.match(n)])

    def remove_tree(self, rel):
        p = self.path(rel)
        if self._do("remove the folder /%s" % rel):
            shutil.rmtree(p)

    def remove_empty(self, rel):
        """Remove a folder of ours if nothing is left in it; True when it is gone."""
        if self.is_dir(rel) and not self.names(rel) and self._do("remove the empty folder /%s" % rel):
            os.rmdir(self.path(rel))
        return not self.exists(rel)


class State:
    """What this tool did to one card, in DIR/hwcard-<card>.json on the PC; replaced whole at every save."""

    def __init__(self, folder, which, dry=False):
        self.file, self.dry, self.data = os.path.join(folder, "hwcard-%s.json" % which), dry, None

    def load(self):
        if os.path.isfile(self.file):
            with open(self.file, encoding="utf-8") as f:
                self.data = json.load(f)
            if self.data.get("tool") != "hwcard":
                raise Stop("%s is not this tool's state file" % self.file)
        return self.data

    def save(self):
        if self.dry:
            return
        os.makedirs(os.path.dirname(self.file), exist_ok=True)
        tmp = self.file + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(self.data, f, indent=1, sort_keys=True)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.file)

    def note(self, text):
        self.data.setdefault("log", []).append("%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))


# ---- which card this is

def is_drive(root):
    return bool(re.match(r"^[A-Za-z]:[\\/]?$", root))


def pc_drives(paths, env=os.environ):
    """The drive letters that are this PC's own: Windows' drive and those of the given paths."""
    out = {env.get("SystemDrive", "C:")[:1].upper()}
    for p in paths:
        drive = ntpath.splitdrive(os.path.abspath(p) if sys.platform == "win32" else p)[0]   # Windows letters
        if len(drive) == 2 and drive[1] == ":":
            out.add(drive[0].upper())
    return out


def win_volume(root):
    """(label, serial number) of a drive, as Windows reads them."""
    import ctypes
    name, serial = ctypes.create_unicode_buffer(261), ctypes.c_ulong(0)
    if not ctypes.windll.kernel32.GetVolumeInformationW(root, name, 261, ctypes.byref(serial), None, None, None, 0):
        raise Stop("%s has no readable card" % root)
    return name.value, "%08X" % serial.value


def read_volume(root, rehearse_label, own_paths):
    if is_drive(root):
        if rehearse_label is not None:
            raise Stop("--rehearse-label is for a folder copy; a drive's own label is always read")
        if root[0].upper() in pc_drives(own_paths):
            raise Stop("%s is one of this PC's own drives, not a card" % root)
        if sys.platform != "win32":
            raise Stop("a drive's label can be read on Windows only")
        return win_volume(root[0] + ":\\")
    if rehearse_label is None:
        raise Stop("%s is a folder: give --rehearse-label with the label of the card it is a copy of" % root)
    return rehearse_label, "folder"


def identify(card, which, label):
    """Refuse a card that is not the one named, or that is not an Aether card. The label comes first."""
    if label.upper() in NEVER:
        raise Stop("this card is labelled %s: never written by this tool" % label)
    if label != CARDS[which]:
        raise Stop("the %s card is labelled %r, this one is %r" % (which, CARDS[which], label))
    if which == "second" and not (card.is_dir("satiator-rings") and card.is_file("menu.bin")
                                  and card.md5("menu.bin").startswith(SECOND_MENU_MD5)):
        raise Stop("no label, but not the second console's card (its satiator-rings folder or menu.bin differ)")
    if not (card.is_file("aether/GAMES.DB") and card.is_file("autoboot.iso") and card.is_dir(ONLINE)):
        raise Stop("not an Aether card: /aether/GAMES.DB, /autoboot.iso or /%s is missing" % ONLINE)


# ---- what is on the card (read only)

def kit_folders(card):
    return [n for n in card.names("aether") if KIT.match(n)]


def listed_folders(card):
    """The disc folders ONLINE.IDX names: '<id> <seats> <min> <per console> <folder>/<tab><title>...' a line."""
    out = []
    if card.is_file("aether/ONLINE.IDX"):
        for line in card.read("aether/ONLINE.IDX").decode("utf-8", "replace").splitlines():
            part = line.split("\t")[0].split(" ", 4)
            if len(part) == 5:
                out.append(part[4].strip("/"))
    return out


def disc_folders(card):
    """The folders of /AetherOnlineGames that hold a disc (a .cue), leftovers apart."""
    return [n for n in card.names(ONLINE) if card.is_dir(ONLINE + "/" + n) and not LEFT.search(n)
            and any(f.lower().endswith(".cue") for f in card.names(ONLINE + "/" + n))]


def list_md5s(card):
    return {n: (card.md5("aether/" + n) if card.is_file("aether/" + n) else None) for n in LISTS}


def idx_stamp(card):
    """ONLINE.IDX's md5 and time: both unchanged means nothing wrote the list since."""
    if not card.is_file("aether/ONLINE.IDX"):
        return [None, None]
    return [card.md5("aether/ONLINE.IDX"), os.stat(card.path("aether/ONLINE.IDX")).st_mtime_ns]


def unlisted(card):
    """(disc folders ONLINE.IDX does not name, folders it names that are not on the card)."""
    have = {"%s/%s" % (ONLINE, n) for n in disc_folders(card)}
    listed = set(listed_folders(card))
    low = {x.lower() for x in listed}
    return (sorted(x for x in have if x.lower() not in low),
            sorted(x for x in listed if not card.is_dir(x)))


def survey(card):
    root = card.names("")
    s = {"aether": card.is_dir("aether"), "debug": None, "kits": [], "visit": [], "left": [], "discs": [],
         "saves": [n for n in root if is_save([n])], "lists": {}}
    if not s["aether"]:
        return s
    s["saves"] += ["aether/" + n for n in card.names("aether") if is_save(["aether", n])]     # by name, not opened
    if card.is_file(DEBUG):
        data = card.read(DEBUG)
        s["debug"] = {"size": len(data), "md5": hashlib.md5(data).hexdigest(), "ours": data == DEBUG_TEXT,
                      "text": data[:200].decode("ascii", "replace")}
    s["settings"] = None
    if card.is_file(SETTINGS):          # the menu's settings (not a save): read to show a change, never written
        data = card.read(SETTINGS)
        s["settings"] = {"size": len(data), "md5": hashlib.md5(data).hexdigest(),
                         "text": data[:4000].decode("ascii", "replace")}
    for n in kit_folders(card):
        j = "aether/%s/JOURNAL.json" % n
        s["kits"].append({"name": n, "journal": card.is_file(j)})
    s["visit"] = card.names(VISIT + "/old")
    for where in ("", "aether", ONLINE):
        s["left"] += ["/".join(x for x in (where, n) if x) for n in card.names(where) if LEFT.search(n)]
    listed = {x.lower() for x in listed_folders(card)}
    s["discs"] = [{"name": n, "listed": ("%s/%s" % (ONLINE, n)).lower() in listed} for n in disc_folders(card)]
    s["lists"] = list_md5s(card)
    return s


def report(card, label, s, say):
    which = [k for k, v in CARDS.items() if v == label]
    say("label: %r (%s)" % (label, "never written" if label.upper() in NEVER else
                            "the %s card" % which[0] if which else "no card of the session"))
    say("/aether: %s" % ("there" if s["aether"] else "MISSING"))
    if not s["aether"]:
        return
    d = s["debug"]
    say("DEBUG.INI: %s" % ("none" if d is None else "%s, %d B, md5 %s, content %r" % (
        "this tool's" if d["ours"] else "NOT this tool's", d["size"], d["md5"], d["text"])))
    t = s.get("settings")
    say("SETTINGS.INI: %s" % ("none" if t is None else "%d B, md5 %s, content %r" % (t["size"], t["md5"], t["text"])))
    say("kit folders: %s" % (", ".join("/aether/%s%s" % (k["name"], "" if k["journal"] else " (no journal)")
                                       for k in s["kits"]) or "none"))
    say("disc folders moved aside by this tool: %s" % (", ".join(s["visit"]) or "none"))
    say("leftovers (reported, never removed by this tool): %s" % (", ".join("/" + x for x in s["left"]) or "none"))
    say("online disc folders: %d" % len(s["discs"]))
    for x in s["discs"]:
        say("  %s%s" % (x["name"], "" if x["listed"] else "   (not in ONLINE.IDX)"))
    say("lists: %s" % ", ".join("%s %s" % (n, m[:8] if m else "none") for n, m in sorted(s["lists"].items())))
    say("save folders (not opened): %s" % (", ".join("/" + x for x in s["saves"]) or "none"))


# ---- the test kit: its own undo, then proof that it is off

def load_kit_tool(folder):
    """The kit's own kitcard.py as a module, with its card/MANIFEST.json ({file from the card root: md5})."""
    src, man = os.path.join(folder, "kitcard.py"), os.path.join(folder, "card", "MANIFEST.json")
    if not (os.path.isfile(src) and os.path.isfile(man)):
        raise Stop("%s is not a kit's folder: kitcard.py or card/MANIFEST.json is missing" % folder)
    spec = importlib.util.spec_from_file_location("hwcard_kit_%08x" % (hash(os.path.abspath(folder)) & 0xFFFFFFFF), src)
    tool = importlib.util.module_from_spec(spec)
    keep = sys.dont_write_bytecode
    try:
        spec.loader.exec_module(tool)
    except (Exception, SystemExit) as e:
        raise Stop("the kit's tool in %s does not load: %s" % (folder, e))
    finally:
        sys.dont_write_bytecode = keep
    if not all(hasattr(tool, k) for k in ("BACK", "IDS", "INDEX", "undo")):
        raise Stop("the kit's tool in %s is not the kind this tool knows (BACK, IDS, INDEX, undo)" % folder)
    with open(man, encoding="utf-8") as f:
        return tool, json.load(f)


def kit_snapshot(card, tool, manifest):
    """Read the kit's journal and its backups before its undo removes them. Refuses a journal that names anything
    but the kit's own discs and the card's lists, and a disc folder that is not the kit's file for file."""
    back = "aether/" + tool.BACK
    if not card.is_file(back + "/JOURNAL.json"):
        raise Stop("/%s has no journal: this kit cannot be undone by its tool" % back)
    j = json.loads(card.read(back + "/JOURNAL.json").decode("utf-8"))
    for key in ("added", "moved", "index", "absent"):
        if not isinstance(j.get(key), list):
            raise Stop("the kit's journal has no %r list" % key)
    if not all(plain(n) and n in tool.IDS for n in j["added"]) or not all(plain(n) for n in j["moved"]):
        raise Stop("the kit's journal names a folder that is not one of the kit's discs: nothing undone")
    if not all(n in tool.INDEX for n in j["index"] + j["absent"]):
        raise Stop("the kit's journal names a file that is not one of the card's lists: nothing undone")
    snap = {"name": tool.BACK, "added": j["added"], "moved": j["moved"], "absent": j["absent"], "index": {},
            "old": {}, "kept": {}, "launcher": []}
    for n in j["index"]:
        if not card.is_file("%s/index/%s" % (back, n)):
            raise Stop("the kit's backup of %s is missing from /%s/index" % (n, back))
        snap["index"][n] = card.md5("%s/index/%s" % (back, n))
    for n in j["moved"]:
        if card.is_dir("%s/old/%s" % (back, n)):
            snap["old"][n] = card.sizes("%s/old/%s" % (back, n))
        elif card.is_dir("%s/%s" % (ONLINE, n)):
            snap["kept"][n] = card.sizes("%s/%s" % (ONLINE, n))     # never moved: the kit's undo leaves it alone
    for n in j["added"]:
        folder = "%s/%s" % (ONLINE, n)
        if n in snap["kept"] or not card.is_dir(folder):
            continue
        for rel in sorted(card.sizes(folder)):
            full = "%s/%s" % (folder, rel)
            if full not in manifest and LAUNCHER_FILE.match(rel):
                snap["launcher"].append(full)       # written by the launcher when the kit's disc was started
                continue
            if manifest.get(full) != card.md5(full):
                raise Stop("/%s is not the kit's file: the kit's undo would delete it, so nothing is undone" % full)
    return snap


def kit_problems(card, snap, manifest):
    """What still shows the kit after its undo; empty when the card is as it was before the kit."""
    bad = ["/aether/%s is still on the card" % n for n in kit_folders(card)]
    for n, want in sorted(snap["index"].items()):
        if not card.is_file("aether/" + n) or card.md5("aether/" + n) != want:
            bad.append("/aether/%s is not the copy the kit had set aside" % n)
    bad += ["/aether/%s was not there before the kit and is there now" % n for n in snap["absent"]
            if card.exists("aether/" + n)]
    back = dict(snap["old"], **snap["kept"])
    for n in sorted(set(snap["added"]) | set(snap["moved"])):
        folder = "%s/%s" % (ONLINE, n)
        if n not in back:
            if card.exists(folder):
                bad.append("/%s (a kit disc) is still on the card" % folder)
            continue
        if not card.is_dir(folder) or card.sizes(folder) != back[n]:
            bad.append("/%s is not the folder that was there before the kit" % folder)
            continue
        mine = sorted(k for k in manifest if k.startswith(folder + "/"))
        if mine and all(card.is_file(k) and card.md5(k) == manifest[k] for k in mine):
            bad.append("/%s holds the kit's disc" % folder)
    return bad


def kit_off(card, state, kit_dirs, say):
    """Take every kit off with its own undo and verify; True only when no kit is on the card, proven."""
    kits = kit_folders(card)
    if not kits:
        say("kit: none on the card")
        return True
    if any(k.upper() == SWAP_KIT for k in kits):
        raise Stop("a one-disc test build (/aether/%s) is on the card: run swap.py undo from its folder first"
                   % SWAP_KIT)
    tools = {}
    for folder in kit_dirs:
        tool, manifest = load_kit_tool(folder)
        tools[tool.BACK.upper()] = (tool, manifest)
    for name in sorted(kits, reverse=True):                         # a later kit (KIT...C) before an earlier one
        if name.upper() not in tools:
            raise Stop("the kit /aether/%s is on the card: give --kit-undo with the folder of that kit's tool" % name)
        tool, manifest = tools[name.upper()]
        snap = kit_snapshot(card, tool, manifest)
        say("kit %s: its discs %s; set aside by it and put back: %s; lists put back: %s" % (
            name, ", ".join(snap["added"]) or "none", ", ".join(sorted(snap["old"])) or "none",
            ", ".join(sorted(snap["index"])) or "none"))
        for full in snap["launcher"]:
            say("/%s: the launcher's own file, not the kit's; it goes with the kit's folder" % full)
        if card.dry:
            say("would: run the kit's own undo for /aether/%s, then verify that it is off" % name)
            continue
        state.data.setdefault("kits", {})[name] = dict(snap, undone=False, verified=False)
        state.note("kit %s: its own undo starts" % name)
        state.save()
        from pathlib import Path
        try:
            tool.undo(Path(card.root))
        except SystemExit as e:
            raise Stop("the kit's own undo stopped: %s" % e)
        state.data["kits"][name]["undone"] = True
        bad = kit_problems(card, snap, manifest)
        bad = [b for b in bad if not any(k != name and ("/aether/%s " % k) in b for k in kits)]
        state.data["kits"][name]["verified"] = not bad
        state.note("kit %s: undone, %s" % (name, "verified off" if not bad else "NOT verified: " + "; ".join(bad)))
        state.save()
        if bad:
            raise Stop("the kit %s is not verified off: %s" % (name, "; ".join(bad)))
        say("kit %s: off, verified (lists equal the kit's backups by md5, its discs gone, the old folders back)" % name)
    if card.dry:
        return True
    if kit_folders(card):
        raise Stop("a kit folder is still on the card: %s" % ", ".join(kit_folders(card)))
    return True


# ---- the rebuilt discs: a verified folder copy

def source_discs(src):
    """{disc folder name: its path} of a prepared source folder (the folders themselves, or under its
    AetherOnlineGames), and its optional MANIFEST.json ({'AetherOnlineGames/<name>/<file>': md5})."""
    top = os.path.join(src, ONLINE) if os.path.isdir(os.path.join(src, ONLINE)) else src
    if not os.path.isdir(top):
        raise Stop("%s is not a folder" % src)
    out = {}
    for n in sorted(os.listdir(top)):
        p = os.path.join(top, n)
        if os.path.isdir(p) and any(f.lower().endswith(".cue") for f in os.listdir(p)):
            if not plain(n) or LEFT.search(n):
                raise Stop("the source's folder %r is not a name a disc folder can have" % n)
            if any(f.lower().endswith(".bup") for f in tree_sizes(p)):
                raise Stop("the source's folder %r holds a save file: refused" % n)
            out[n] = p
    if not out:
        raise Stop("%s holds no disc folder (a folder with a .cue)" % src)
    man = None
    for folder in (src, top):
        if os.path.isfile(os.path.join(folder, "MANIFEST.json")):
            with open(os.path.join(folder, "MANIFEST.json"), encoding="utf-8") as f:
                man = json.load(f)
            break
    return out, man


def put_discs(card, state, src, say):
    """Copy each disc folder of src to /AetherOnlineGames, md5 read back. A different folder of the same name is
    moved to VISIT/old first and recorded. Never while a kit folder is on the card."""
    if kit_folders(card) and not card.dry:
        raise Stop("a kit folder is on the card (%s): no disc is copied" % ", ".join(kit_folders(card)))
    discs, man = source_discs(src)
    say("discs: %d in the source%s" % (len(discs), "" if man else " (no MANIFEST.json there: not checked against one)"))
    want, todo, need = {}, [], 0
    say("discs: reading every source file once (minutes for a full set; nothing is written to the card yet)")
    for n, p in discs.items():
        want[n] = disc_md5(p)
        for rel, m in want[n].items():
            if man is not None and man.get("%s/%s/%s" % (ONLINE, n, rel)) != m:
                raise Stop("the source's %s/%s is not the file its MANIFEST.json names: nothing copied" % (n, rel))
        folder = "%s/%s" % (ONLINE, n)
        if card.is_dir(folder) and own_sizes(card, folder) == disc_sizes(p) and own_md5(card, folder) == want[n]:
            say("disc %s: already on the card, the same files" % n)
            continue
        todo.append(n)
        need += sum(disc_sizes(p).values())
    if need and card.free() < need + MARGIN:
        raise Stop("not enough free space on the card: %.1f GB free, %.1f GB to copy" % (card.free() / 1e9, need / 1e9))
    recs = state.data.setdefault("discs", {})
    for n in todo:
        folder, aside, rec = "%s/%s" % (ONLINE, n), "%s/old/%s" % (VISIT, n), recs.get(n)
        if card.exists(folder):
            if ours(card, rec, folder, aside):                      # an earlier copy of this tool: replaced in place
                card.remove_tree(folder)
            elif card.exists(aside):
                raise Stop("/%s differs from the source and /%s already holds an older one: backups are not stacked"
                           % (folder, aside))
            else:
                recs[n] = rec = {"action": "replaced", "done": False, "files": want[n]}
                state.note("disc %s: the card's own folder moves to /%s" % (n, aside))
                state.save()
                card.rename(folder, aside)
        if rec is None:
            recs[n] = rec = {"action": "added", "done": False, "files": want[n]}
        rec.update(done=False, files=want[n])
        state.note("disc %s: copy starts" % n)
        state.save()
        card.copy_in(discs[n], folder)
        if card.dry:
            continue
        if card.tree_md5(folder) != want[n]:
            raise Stop("disc %s does not read back from the card as the source's files" % n)
        rec.update(done=True, idx=idx_stamp(card))
        state.note("disc %s: on the card, md5 read back" % n)
        state.save()
        say("disc %s: on the card, %d files, md5 read back" % (n, len(want[n])))


def ours(card, rec, folder, aside):
    """Is the disc folder on the card this tool's copy (whole, or one a stopped run left half made)?"""
    if rec is None:
        return False
    if not rec["done"]:
        return rec["action"] == "added" or card.exists(aside)       # "replaced" and nothing aside: never moved
    return card.is_dir(folder) and own_md5(card, folder) == rec["files"]


def take_discs_off(card, state, say):
    """Undo: remove the discs this tool put on (only while they are still its files), move the old folders back."""
    bad = []
    recs = state.data.get("discs", {})
    for n in sorted(recs):
        rec, folder, aside = recs[n], "%s/%s" % (ONLINE, n), "%s/old/%s" % (VISIT, n)
        if not plain(n):
            raise Stop("the state file names %r, which is not a disc folder's name: nothing removed" % n)
        never_moved = rec["action"] == "replaced" and not rec["done"] and not card.exists(aside)
        if rec["action"] == "replaced" and rec["done"] and not card.exists(aside):
            bad.append("the folder set aside for %s is gone from /%s/old: this tool's copy is left alone"
                       % (n, VISIT))
            continue
        if card.exists(folder) and not never_moved:
            if not ours(card, rec, folder, aside):
                bad.append("/%s is not what this tool copied any more: left alone" % folder)
                continue
            for rel in launcher_files(card, folder):
                say("/%s/%s: the launcher's own file; it goes with this tool's disc" % (folder, rel))
            card.remove_tree(folder)
        if rec["action"] == "replaced" and card.exists(aside):
            card.rename(aside, folder)
        if not card.dry:
            del recs[n]
            state.note("disc %s: undone" % n)
            state.save()
    if not card.dry:
        card.remove_empty(VISIT + "/old")
        card.remove_empty(VISIT)
        if card.exists(VISIT):
            bad.append("/%s still holds something: kept" % VISIT)
    return bad


# ---- DEBUG.INI

def debug_on(card, state, say):
    cur = card.read(DEBUG) if card.is_file(DEBUG) else None
    if cur is not None and len(cur) > 65536:
        raise Stop("/%s is %d B: not a file this tool sets aside" % (DEBUG, len(cur)))
    rec = state.data.get("debug")
    if rec is None:
        if cur == DEBUG_TEXT:
            raise Stop("this tool's DEBUG.INI is on the card but this state folder has no record of it: wrong --state?")
        rec = state.data["debug"] = {"before": None if cur is None else cur.hex(), "on": False}
        state.note("DEBUG.INI before trip 1: %s" % ("none" if cur is None else "%d B, kept in this file" % len(cur)))
        state.save()
    before = None if rec["before"] is None else bytes.fromhex(rec["before"])
    if cur not in (None, DEBUG_TEXT, before):
        raise Stop("/%s is neither this tool's nor the one found at the first trip 1: left alone" % DEBUG)
    if cur != DEBUG_TEXT:
        card.write(DEBUG, DEBUG_TEXT)
    else:
        say("DEBUG.INI: already this tool's")
    if not card.dry:
        rec["on"] = True
        state.note("DEBUG.INI: on")
        state.save()


def debug_off(card, state, say):
    """Take our DEBUG.INI off; put back the one that was there before trip 1. Returns (problems, warnings)."""
    cur = card.read(DEBUG) if card.is_file(DEBUG) else None
    rec = state.data.get("debug")
    if rec is None:
        if cur is None:
            return [], []
        return ["a DEBUG.INI is on the card that this state has no record of: left alone (wrong --state?)"], []
    before = None if rec["before"] is None else bytes.fromhex(rec["before"])
    if cur is not None and cur != DEBUG_TEXT and cur != before:
        return ["/%s is not the file this tool wrote: left alone" % DEBUG], []
    if before is None:
        if cur is not None:
            card.remove_file(DEBUG)
    elif cur != before:
        card.write(DEBUG, before)
    if card.dry:
        return [], []
    now = card.read(DEBUG) if card.is_file(DEBUG) else None
    if now != before:
        return ["/%s is not %s" % (DEBUG, "gone" if before is None else "the file from before trip 1")], []
    rec["on"] = False
    state.note("DEBUG.INI: %s" % ("off, verified gone" if before is None else "the earlier file is back, verified"))
    state.save()
    if before is None:
        say("DEBUG.INI: off, verified gone")
        return [], []
    return [], ["a DEBUG.INI that was on this card BEFORE the session is back as it was (%d B): this card still goes "
                "online by itself at power-on; removing it is the owner's decision" % len(before)]


# ---- the commands

def open_state(folder, which, label, serial, dry, must_exist):
    state = State(folder, which, dry)
    if state.load() is None:
        if must_exist:
            raise Stop("no state for the %s card in %s: this tool did nothing to it from there" % (which, folder))
        state.data = {"tool": "hwcard", "version": 1, "card": which, "label": label, "serial": serial}
    elif (state.data.get("card"), state.data.get("label"), state.data.get("serial")) != (which, label, serial):
        raise Stop("the state in %s is for another card (label %r, serial %s)" % (
            folder, state.data.get("label"), state.data.get("serial")))
    return state


def trip1(card, state, label, kit_dirs, discs, say, lists_saved=False):
    found = survey(card)
    say("found on the card before anything is written:")
    report(card, label, found, say)
    if "found" not in state.data:
        state.data["found"] = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "debug": found["debug"], "left": found["left"],
                               "settings": found["settings"],
                               "kits": [k["name"] for k in found["kits"]], "lists": found["lists"]}
    if not kit_off(card, state, kit_dirs, say):
        raise Stop("the kit is not verified off")
    if discs:
        put_discs(card, state, discs, say)
    debug_on(card, state, say)
    if card.dry:
        return []
    bad = ["a kit folder is on the card: %s" % n for n in kit_folders(card)]
    if not card.is_file(DEBUG) or card.read(DEBUG) != DEBUG_TEXT:
        bad.append("DEBUG.INI is not on the card as written")
    listed, stamp, missing = {x.lower() for x in listed_folders(card)}, idx_stamp(card), []
    for n, rec in sorted(state.data.get("discs", {}).items()):
        folder = "%s/%s" % (ONLINE, n)
        if not rec["done"] or not card.is_dir(folder) or own_sizes(card, folder).keys() != rec["files"].keys():
            bad.append("disc %s is not whole on the card" % n)
        elif folder.lower() not in listed or (rec.get("idx") == stamp and not lists_saved):
            missing.append(n)       # no line, or a line written before this disc went on (an older disc's id)
    if lists_saved:
        state.note("--lists-saved: the Card Manager's save is taken as done after the discs went on")
    if missing:
        bad.append("%d disc(s) this tool put on are not yet in the card's online list (%s): do the session's list "
                   "step on this card (the disc delivery tool, or a Card Manager that knows these discs; the "
                   "published one may drop them), then run trip1 again" % (len(missing), ", ".join(missing)))
    state.data["lists"] = list_md5s(card)
    state.data["trip1"] = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "ready": not bad}
    state.save()
    say("summary: kit folders %d; DEBUG.INI on; discs put on by this tool %d; state %s" % (
        len(kit_folders(card)), len(state.data.get("discs", {})), state.file))
    return bad


def say_lists(card, say):
    """Say whether ONLINE.IDX and the disc folders agree; the lists themselves are never written here."""
    new, gone = unlisted(card)
    if new or gone:
        say("a Card Manager 'Save changes' IS NEEDED on this card: %s" % "; ".join(
            x for x in ("not in ONLINE.IDX: " + ", ".join(new) if new else "",
                        "in ONLINE.IDX but not on the card: " + ", ".join(gone) if gone else "") if x))
    else:
        say("a Card Manager save is not needed: ONLINE.IDX names exactly the disc folders on the card")
    return new, gone


def trip2(card, state, say):
    bad, warn = debug_off(card, state, say)
    bad += ["a kit folder is on the card: /aether/%s" % n for n in kit_folders(card)]
    then, now = state.data.get("lists") or {}, list_md5s(card)
    changed = sorted(n for n in LISTS if then.get(n) != now[n])
    say("lists since trip 1: %s" % ("unchanged" if not changed else "changed: " + ", ".join(changed) +
                                    " (LIBRARY.IDX is also kept up by the menu itself)"))
    was, cur = (state.data.get("found") or {}).get("settings"), survey(card)["settings"]
    moved = (was or {}).get("md5") != (cur or {}).get("md5")
    if not moved:
        say("SETTINGS.INI since trip 1: unchanged")
    else:
        a = (was or {}).get("text", "").splitlines()
        b = (cur or {}).get("text", "").splitlines()
        warn.append("SETTINGS.INI CHANGED since trip 1 (left as it is; it is the menu's own file):\n" + "\n".join(
            ["    was: " + x for x in a if x not in b] + ["    now: " + x for x in b if x not in a]))
    new, gone = say_lists(card, say)
    aside = card.names(VISIT + "/old")
    if aside:
        say("still set aside in /%s/old (undo puts them back; removing them is the owner's decision): %s" % (
            VISIT, ", ".join(aside)))
    for w in warn:
        say("WARNING: " + w)
    if not card.dry:
        state.data["trip2"] = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "done": not bad, "lists_changed": changed,
                               "settings_changed": moved, "settings": cur,
                               "save_needed": bool(new or gone)}
        state.save()
    return bad


def undo(card, state, say):
    bad, warn = debug_off(card, state, say)
    bad += take_discs_off(card, state, say)
    if state.data.get("kits"):
        say("not reversed: the test kit's undo (%s); only the kit's own install puts it back" % ", ".join(
            sorted(state.data["kits"])))
    say_lists(card, say)
    for w in warn:
        say("WARNING: " + w)
    if not card.dry:
        state.data["undo"] = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "done": not bad}
        state.save()
    return bad


def run(argv=None, volume=None, say=print):
    """The command line; volume(root) -> (label, serial) replaces the drive's own in tests. Returns the exit code."""
    ap = argparse.ArgumentParser(description="the hardware session's card visit: look, trip1, trip2, undo")
    ap.add_argument("do", choices=("look", "trip1", "trip2", "undo"))
    ap.add_argument("root", help="the card's drive (E:) or a folder copy of a card")
    ap.add_argument("--card", choices=sorted(CARDS), help="which card this must be (by its label)")
    ap.add_argument("--state", help="the folder on the PC that holds this tool's record of the card")
    ap.add_argument("--kit-undo", action="append", default=[], metavar="KITDIR",
                    help="trip1: a test kit's folder (kitcard.py, card/MANIFEST.json); its own undo is used")
    ap.add_argument("--discs", metavar="SRC", help="trip1: a prepared folder of disc folders to put on the card")
    ap.add_argument("--lists-saved", action="store_true", help="trip1: the Card Manager's save was done after the "
                    "discs went on, though ONLINE.IDX reads as before (a disc must still have its line)")
    ap.add_argument("--dry-run", action="store_true", help="say what would be done; change nothing")
    ap.add_argument("--rehearse-label", metavar="TEXT", help="for a folder copy only: the label of the card it copies")
    a = ap.parse_args(argv)
    if a.do != "look" and not (a.card and a.state):
        ap.error("%s needs --card and --state" % a.do)
    if a.do != "trip1" and (a.kit_undo or a.discs or a.lists_saved):
        ap.error("--kit-undo, --discs and --lists-saved belong to trip1")
    good, fail = {"trip1": ("READY", "NOT READY"), "look": ("", "STOPPED")}.get(a.do, ("DONE", "NOT DONE"))
    try:
        root = a.root if not is_drive(a.root) else a.root[0].upper() + ":\\"
        if not os.path.isdir(root):
            raise Stop("%s is not there" % a.root)
        if volume is not None:
            label, serial = volume(root)
        else:
            label, serial = read_volume(root, a.rehearse_label, [a.state or ".", os.path.abspath(__file__)])
        card = Card(root, a.dry_run or a.do == "look", say)
        if a.do == "look":
            report(card, label, survey(card), say)
            return 0
        identify(card, a.card, label)
        state = open_state(a.state, a.card, label, serial, a.dry_run, a.do != "trip1")
        if a.do == "trip1":
            bad = trip1(card, state, label, a.kit_undo, a.discs, say, a.lists_saved)
        else:
            bad = (trip2 if a.do == "trip2" else undo)(card, state, say)
    except Stop as e:
        say("%s: %s" % (fail, e))
        return 1
    if a.dry_run:
        say("DRY RUN: nothing was changed" + ("; NOT checked: " + "; ".join(bad) if bad else ""))
        return 0
    if bad:
        say("%s: %s" % (fail, "; ".join(bad)))
        return 1
    say(good)
    return 0


if __name__ == "__main__":
    sys.exit(run())
