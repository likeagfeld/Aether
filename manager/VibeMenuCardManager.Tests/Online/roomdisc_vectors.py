"""Made-up discs for the Card Manager's room-update tests, built by the disc tools themselves (online/tools): a disc
with room program A (A), the same disc after `mkdisc.py --room B` (B), and both again without a stamp (N, NB), with
what roomdisc.py says of each; S and D: a disc with a save, and with a save's first content (FDP4, FDP5); P and PB: a disc with two
blocks in its game data, one of a kind nobody knows, and it after --room B; Q and QB: the same with a P2A2 block (pieces.bin); bad-*.track: discs whose blocks are not right.
  python -I roomdisc_vectors.py <online/tools> <out folder>"""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import roomdisc  # noqa: E402
import test_roomdisc as T  # noqa: E402

out = Path(sys.argv[2])
t = T.Room("make")
t.setUp()
try:
    a = t.make(T.A, name="a")
    shutil.copytree(str(a.parent), str(out / "A"))
    code, said, err = t.room(T.B, a)
    assert code == 0, err
    shutil.copytree(str(t.out), str(out / "B"))
    (out / "a.bin").write_bytes(T.A)
    (out / "b.bin").write_bytes(T.B)
    (out / "old.bin").write_bytes(T.OLD)
    (out / "big.bin").write_bytes(T.program(400000, 0x43))
    b = t.out / a.name
    n = t.no_stamp(t.make(T.A, name="n"))                 # as an older mkdisc.py built it: no stamp
    shutil.copytree(str(n.parent), str(out / "N"))
    code, said, err = t.room(T.B, n)
    assert code == 0, err
    shutil.copytree(str(t.out), str(out / "NB"))
    nb = t.out / n.name
    s = t.make(T.A, "--save", "SAVENAME_ON:002FC000:40", name="s")
    shutil.copytree(str(s.parent), str(out / "S"))
    (t.tmp / "default.bin").write_bytes(T.mkdisc.bup_dir("SAVENAME_ON", "", b"FDP3 data " * 3) + b"FDP3 data " * 3)
    d = t.make(T.A, "--save", "SAVENAME_ON:002FC000:40", "--save-default", str(t.tmp / "default.bin"), name="d")
    shutil.copytree(str(d.parent), str(out / "D"))
    p = t.blocks(t.make(T.A, name="p"), *T.TWO)
    shutil.copytree(str(p.parent), str(out / "P"))
    code, said, err = t.room(T.B, p)
    assert code == 0, err
    shutil.copytree(str(t.out), str(out / "PB"))
    pb = t.out.name
    q = t.blocks(t.make(T.A, name="q"), T.PIECES)
    shutil.copytree(str(q.parent), str(out / "Q"))
    (out / "pieces.bin").write_bytes(T.PIECES[3])
    code, said, err = t.room(T.B, q)
    assert code == 0, err
    shutil.copytree(str(t.out), str(out / "QB"))
    size = 16 + len(T.FILL)
    for name, blocks, total in (("long", [T.block(b"P2A1", length=size + 4)], None), ("short", [T.block(b"P2A1", length=size - 4)], None),
                                ("none", [T.block(b"P2A1", length=0)], None), ("wrap", [T.block(b"P2A1", length=0xFFFFFFFC)], None),
                                ("sum-long", [T.TWO[0]], size + 4), ("sum-short", [T.TWO[0]], size - 4), ("sum-wrap", [T.TWO[0]], 0xFFFFFFFC),
                                ("sum-odd", [T.TWO[0]], 0xFFFFFFFF), ("bare", [], 0xFFFFFFFF), ("other", [T.TWO[1], T.block(b"P2A1", match_id=T.ID)], None)):
        (out / ("bad-%s.track" % name)).write_bytes(t.track(t.blocks(t.make(T.A, name="x-" + name), *blocks, size=total)).data)
    info = {}
    for name, cue in (("A", a), ("B", b), ("N", n), ("NB", nb), ("S", s), ("D", d), ("P", p), ("PB", t.out.parent / pb / p.name), ("Q", q), ("QB", t.out / q.name)):
        tr = t.track(cue)
        room = roomdisc.read_room(tr)
        stamp = roomdisc.read_stamp(tr)
        info[name] = dict(cue=cue.name, track=tr.path.name, lba=room.lba, area=room.area, rec_sector=room.rec_sector,
                          rec_off=room.rec_off, program=len(room.program), data=len(room.data),
                          room_id="%08X" % roomdisc.room_id(tr), body_md5=roomdisc.body_md5(tr),
                          data_md5=roomdisc.data_md5(tr), build_id=roomdisc.build_id(room.data),
                          stamp=stamp.hex() if stamp else None)
    (out / "info.json").write_text(json.dumps(info, indent=1))
finally:
    t.doCleanups()
