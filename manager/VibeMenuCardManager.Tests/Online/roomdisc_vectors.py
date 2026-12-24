"""Made-up discs for the Card Manager's room-update tests, built by the disc tools themselves (online/tools): a disc
with room program A (A), the same disc after `mkdisc.py --room B` (B), and both again without a stamp (N, NB), with
what roomdisc.py says of each.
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
    (out / "big.bin").write_bytes(T.program(400000, 0x43))
    b = t.out / a.name
    n = t.no_stamp(t.make(T.A, name="n"))                 # as an older mkdisc.py built it: no stamp
    shutil.copytree(str(n.parent), str(out / "N"))
    code, said, err = t.room(T.B, n)
    assert code == 0, err
    shutil.copytree(str(t.out), str(out / "NB"))
    info = {}
    for name, cue in (("A", a), ("B", b), ("N", n), ("NB", t.out / n.name)):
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
