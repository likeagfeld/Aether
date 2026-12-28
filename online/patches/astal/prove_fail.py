#!/usr/bin/env python3
"""Break ast_gate.h, ast_logic.h, hook.c, mkastal.py or the tables one way at a time and check the named test fails each
time: the host tests (test_astal.py, a cc) and the session on the host (test_session.py, on a mutated rig build).

  /usr/bin/python3 prove_fail.py          (PROVE_ONLY=word[,word] reruns the mutations whose test names hold one)
The session's mutations are built in one run of the toolchain image; without docker, or with PROVE_HOST=1, they are left
out and said so."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SWB = HERE.parent.parent
GAME = "patches/astal/"
IMAGE = os.environ.get("SB_BUILD_IMAGE", "lobby-saturn-build:latest")

# (a word of the test that must fail, file under online/, old text, new text)
HOST = [
    ("opens_at_one_run", GAME + "ast_gate.h", "    g->open = yes && !hold;", "    g->open = yes;"),
    ("opens_at_one_run", GAME + "ast_gate.h", "g->turn + g->yes[g->now - 1] : 0;", "g->turn + 1 : 0;"),
    ("later_question", GAME + "ast_gate.h", "    g->turn = g->turn == 2 ? 0 : g->turn + 1;\n", ""),
    ("wavers", GAME + "ast_gate.h", "    g->yes[q] = (unsigned char)yes;\n", "    g->yes[q] |= (unsigned char)yes;\n"),
    ("one_after_the_other", GAME + "ast_gate.h", "    for (i = 0; !g->now && i < Q_COUNT; i++)", "    for (i = 0; i < Q_COUNT; i++)"),
    ("now_and_then", GAME + "ast_gate.h", "#define GATE_GRACE   64", "#define GATE_GRACE   16"),
    ("frees_the_next", GAME + "ast_gate.h", "            if (g->now == i + 1)\n                gate_next(g);\n", ""),
    ("holds_nobody", GAME + "ast_gate.h", "        } else if (g->quiet[i] < GATE_QUIET) {", "        } else {"),
    ("marker_says_nothing", GAME + "ast_gate.h", "pad[i] < GATE_NOBODY ? pad[i] & GATE_BITS : 0", "pad[i] & GATE_BITS"),
    ("stays_in_step", GAME + "ast_gate.h", "        gate_next(g);\n        return 1;", "        g->now = g->open = 0;\n        return 1;"),
    ("as_the_game_takes_it", GAME + "ast_logic.h", " && data[0] != 0x30", ""),
    ("second_port", GAME + "ast_logic.h", "data += 4, info += 2", "data += 4, info += 1"),
    ("message_of_ours", GAME + "ast_logic.h", "        if ((v & 0x3000) == 0x3000)\n            v &= ~0x3000u;\n", ""),
    ("message_of_ours", GAME + "ast_logic.h", "#define AST_PAD   0xFFF8u", "#define AST_PAD   0xFFFFu"),
    ("always_there", GAME + "ast_logic.h", "pad >= 0xFFFE ? 0 : pad & AST_PAD", "pad & AST_PAD"),
    ("its_own_reset", GAME + "ast_logic.h", "        pad &= ~AST_START;\n", "        ;\n"),
    ("hook_agree", GAME + "mkastal.py", "MAILBOX = 0x06003FF8", "MAILBOX = 0x06003FF0"),
    ("hook_agree", "helper/sbhelper.py", '("ASTAL", 2, K_LOCKSTEP, 2, 6)', '("ASTAL", 2, K_LOCKSTEP, 1, 6)'),
    ("rig_knows", "rig/games/astal.py", "hook_base=0x060F5BB0", "hook_base=0x060F5BB4"),
    ("behind_the_program", GAME + "hook.ld", ". = 0x060F5BB0;", ". = 0x060F5BC0;"),
    ("stock_words_checked", GAME + "hook.c", "{ IDLE_POLL, 0xD007A004 },", ""),
    ("one_it_keeps", GAME + "hook.c", "#define IGR_LONGS 0x152", "#define IGR_LONGS 0x150"),
]
SESSION = [
    ("patches_every_place", "hook.c", "    divert(PAUSE_POLL, (unsigned long)hook_pause);\n", ""),
    ("patches_every_place", "hook.c", "(unsigned long)hook_pad - (PAD_BSRF + 4)", "(unsigned long)hook_pad - PAD_BSRF"),
    ("no_session", "hook.c", "    if (S.seats && !patch_game())", "    if (!patch_game())"),
    ("left_alone", "hook.c", "        if (L(stock[i][0]) != stock[i][1])\n            return 0;\n", ""),
    ("same_ram", "hook.c", "    zero((unsigned long *)0x00200000, (unsigned long *)0x00300000, sp);\n", ""),
    ("same_ram", "hook.c", "    zero(bss_end, (unsigned long *)0x06100000, sp);\n", ""),
    ("both_pads", "hook.c", "        ast_put(G.per + 4, S.seats > 1 ? row[1] : 0);\n", "        ast_put(G.per + 4, G.mine);\n"),
    ("goes_back_to_aether", "hook.c", "#define LS_GUARD_PREP() igr_put()", "#define LS_GUARD_PREP()"),
    ("goes_back_to_aether", "hook.c", "    if (sum != IGR_SEAL)\n        return;\n", "    (void)sum;\n"),
    ("goes_back_to_aether", "hook.c", "    ls_leave_step(look());\n", "    look();\n"),
    ("stages_load", "hook.c", "gate_ask(&G.gate, Q_LOAD, in) : in;", "in : in;"),
    ("a_voice", "hook.c", "gate_ask(&G.gate, Q_VOICE, over) : over;", "over : over;"),
    ("a_voice", "hook.c", "    over = B(v + 17) == 4;", "    over = B(v + 17) >= 3;"),
    ("waits_for_the_scenery_read", "hook.c", "    if (!gate_ask(&G.gate, Q_IDLE, disc_idle()))\n        return 0;\n", "    if (!disc_idle())\n        return 0;\n"),
    ("finished_first", "hook.c", "    while (!disc_idle())                    /* a read begun since this console said it stood still */\n        DISC_TICK();\n", ""),
    ("in_its_own_time", "hook.c", "    if (!G.stopped)\n        G.stopped = ", "    G.stopped = "),
    ("quiet_buffer", "hook.c", " || L(RING_BUSY)", ""),
    ("no_music_and_no_voice", "hook.c", "    if (!L(MUSIC) && !L(VOICE))\n        return 1;\n", ""),
    ("flag_rises", "hook.c", "gate_ask(&G.gate, Q_SCENE, G.scene == 1) : G.scene == 1", "G.scene == 1 : G.scene == 1"),
    ("flag_rises", "hook.c", "        L(SCENE_FLAG) = 0;\n    }\n", "    }\n"),
    ("leaves_in_a_load", "ast_gate.h", "        } else if (g->quiet[i] < GATE_QUIET) {", "        } else {"),
    ("leave_at_one_run", "hook.c", "    } while (!all && S.seats);", "    } while (0);"),
    ("ends_it_for_both", "hook.c", "            if (p < LS_PAD_ABSENT && p & LS_START)\n                G.skip = 1;\n", ""),
    ("same_answer_on_both", "hook.c", "                all = 0;\n                if (p & LS_START)\n                    G.skip = 1;\n", "                all = 0;\n"),
    ("never_waits", "hook.c", "    if (ls_ask(G.now)) {", "    ls_next();\n    if (1) {"),
    ("leave_at_one_run", "hook.c", "        L(PAD_WORDS + i) = 0;\n", "        ;\n"),
    ("reads_no_timer", "hook.c", "    bird_untimed();\n", ""),
    ("reads_no_timer", "hook.c", "            W(a + 2) = 0xE300;\n", ""),
    ("reads_no_timer", "hook.c", "a += 2)", "a += 4)"),
    ("each_once", "hook.c", "    program_watch();\n", "    if (S.run < 8)\n        program_watch();\n"),
    ("reads_no_timer", "hook.c", "    W(PROGRAM + 6) = 0; ", "    ;"),
    ("an_ornament", "hook.c", "        if (L(t + 88) && L(t + 92))  ", "        "),
    ("an_ornament", "hook.c", "            h = (h << 5 | h >> 27) + L(t + 36) + (L(t + 40) << 1);\n", "            ;\n"),
    ("a_leave_in_a_load", "hook.c", "    if (S.seats)\n        ls_leave_field(", "    if (0)\n        ls_leave_field("),
    ("the_field_asks_nothing", "hook.c", "ls_lq == LS_LEAVE_QUIET && look()", "look()"),
    ("no_session_the_field", "hook.c", "    if (S.seats)\n        ls_leave_field(", "    if (1)\n        ls_leave_field("),
    ("call_lost_in_a_movie", "hook.c", "    } else if (++G.low == 2) {", "    } else if (0) {"),
    ("a_pass_later", "hook.c", "    if (W(FADE_AT | UNCACHED) == F.was)\n", ""),
    ("a_pass_later", "hook.c", "    F.was = F.at = ", "    F.was = "),
    ("a_pass_later", "hook.c", "    F.len = W(FADE_LEN | UNCACHED);\n", ""),
    ("a_pass_later", "hook.c", "    F.hold = B(FADE_HOLD | UNCACHED);\n", ""),
    ("opening_movie_left", "hook.c", "    if (S.seats)\n        movie_sweep();\n", ""),
    ("opening_movie_left", "hook.c", "    if (L(GAME_STATE) == 0x00020002)\n", ""),
    ("a_program_is_stock", "hook.c", "    if (S.seats && !patch_game())", "    if (!patch_game())"),
]


def tree(root):
    for c in ("patches", "helper", "rig", "tools", "sb/main.c"):
        s, d = SWB / c, root / "online" / c
        d.parent.mkdir(parents=True, exist_ok=True)
        if s.is_dir():
            shutil.copytree(s, d, ignore=shutil.ignore_patterns("build*", "__pycache__", "results"))
        else:
            shutil.copy(s, d)
    d = root / "menu/launcher"
    d.mkdir(parents=True)
    shutil.copy(SWB.parent / "menu/launcher/igr.h", d)
    return root / "online"


def edit(path, old, new):
    text = path.read_text()
    assert text.count(old) == 1, (path.name, old, text.count(old))
    path.write_text(text.replace(old, new))


def failed(cwd, module, word, **env):
    """The module's tests whose names hold word, run in cwd: True if one fails."""
    r = subprocess.run([sys.executable, "-m", "unittest", "-k", word, module], cwd=cwd, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, universal_newlines=True, env=dict(os.environ, ASTAL_CUE="", **env))
    if r.returncode == 0 and "\nRan 0 tests" in r.stdout:
        raise SystemExit("no %s name holds %r" % (module, word))
    if r.returncode == 0 and word != "test_" and "skipped" in r.stdout:
        raise SystemExit("%s skipped %r" % (module, word))
    return r.returncode != 0


def host(work, only):
    out = []
    clean = tree(work / "clean")
    if failed(clean / GAME, "test_astal", "test_"):
        raise SystemExit("test_astal fails on the unchanged source")
    for word, f, old, new in HOST:
        if only and not any(o in word for o in only):
            continue
        tmp = work / "one"
        online = tree(tmp)
        edit(online / f, old, new)
        out.append((word, f, old, failed(online / GAME, "test_astal", word)))
        shutil.rmtree(tmp)
    return out


def session(work, only):
    plan = [m for m in SESSION if not only or any(o in m[0] for o in only)]
    if not plan:
        return []
    root = work / "builds"
    for k, (_, f, old, new) in enumerate([("", "hook.c", "", "")] + plan):
        d = root / ("m%02d" % k)
        shutil.copytree(HERE, d / "astal", ignore=shutil.ignore_patterns("build*", "__pycache__"))
        shutil.copytree(HERE.parent / "common", d / "common", ignore=shutil.ignore_patterns("tests", "__pycache__"))
        if old:
            edit(d / "astal" / f, old, new)
    subprocess.run(["docker", "run", "--rm", "--platform", "linux/amd64", "-v", "%s:/w" % root, IMAGE, "sh", "-c",
                    "for d in /w/m*/astal; do make -C $d HARNESS=1 >$d/log 2>&1 || echo FAILED $d; done"], check=True)
    elf = lambda k: str(root / ("m%02d" % k) / "astal/build-harness/hook.elf")      # noqa: E731
    if failed(HERE, "test_session", "test_", AST_ELF=elf(0)) and not only:
        raise SystemExit("test_session fails on the unchanged source")
    return [(w, f, old, failed(HERE, "test_session", w, AST_ELF=elf(k + 1))) for k, (w, f, old, _) in enumerate(plan)]


def main():
    only = [w for w in os.environ.get("PROVE_ONLY", "").split(",") if w]
    work = Path(tempfile.mkdtemp(prefix="ast-prove-", dir=os.environ.get("PROVE_DIR")))
    try:
        out = host(work, only)
        if os.environ.get("PROVE_HOST") or not shutil.which("docker"):
            print("the session's %d mutations were not built or run" % len(SESSION))
        else:
            out += session(work, only)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    for word, f, old, caught in out:
        print("%-28s %-72s %s" % (word, (f.split("/")[-1] + ": " + " ".join(old.split()))[:72], "caught" if caught else "SURVIVED"))
    survived = [x for x in out if not x[3]]
    print("%d mutations, %d survived" % (len(out), len(survived)))
    sys.exit(1 if survived else 0)


if __name__ == "__main__":
    main()
