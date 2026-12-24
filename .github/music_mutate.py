"""Mutation check for the menu music: each change below removes one guard; the music tests must then fail.
Usage: python mutate.py <repo> [index ...]   (writes nothing but the mutated file, which it puts back)"""
import subprocess, sys
from pathlib import Path
REPO = Path(sys.argv[1])
M_ = "manager/VibeMenuCardManager.Core/Music/"
DL, CARD, CACHE, MAN, MODEL, TXT = M_ + "MusicDownload.cs", M_ + "MusicCard.cs", M_ + "MusicCache.cs", M_ + "MusicManifest.cs", M_ + "MusicModel.cs", M_ + "MusicText.cs"
TARGETS = M_ + "Music.targets"
PIPE = "manager/VibeMenuCardManager.Core/Card/CardPipeline.cs"
UI = "manager/VibeMenuCardManager.UI/MainWindow.Music.cs"
MAIN = "manager/VibeMenuCardManager.UI/MainWindow.cs"
SET = "manager/VibeMenuCardManager.UI/SettingsWindow.cs"
PS1 = "manager/release/package.ps1"
PY = "manager/release/music_manifest.py"
M = [
 ("download: the SHA-256 is not checked", DL, "if (got == f.Sha256) break;", "if (got.Length > 0) break;"),
 ("download: a stale part's failed check is final (no clean retry)", DL, "if (!earlier || again) throw new MusicException(MusicText.Damaged);", "if (got.Length > 0) throw new MusicException(MusicText.Damaged);"),
 ("download: a damaged part is kept for the next try", DL, "            Install.Installer.TryDelete(part);\n", ""),
 ("download: room on this PC is not checked", DL, "havePc < pc)", "havePc < 0)"),
 ("download: room on the card is not checked before the download", DL, "haveCard < onCard)", "haveCard < 0)"),
 ("download: the cached file is fetched again", DL, "        if (cache.Find(f) is string have) { progress?.Report((f.Size, f.Size)); return have; }\n", ""),
 ("download: a PC write failure is called a connection failure", DL, '"could not be written"', '"could not be writtenX"'),
 ("download: the part already here is not counted in the room needed", DL, "m.File.Size - cache.PartBytes(m.File)", "m.File.Size"),
 ("cache: a file of the right size is trusted without its hash", CACHE, "if (HashAsync(p, default).GetAwaiter().GetResult() == f.Sha256) { File.WriteAllText", "if (p.Length > 0) { File.WriteAllText"),
 ("cache: a wrong file is left in the cache", CACHE, "            File.Delete(p);\n            File.Delete(MarkOf(f));\n", ""),
 ("cache: the mark is trusted though the file changed", CACHE, "File.ReadAllText(MarkOf(f)) == Stamp(p)) return p;", "File.ReadAllText(MarkOf(f)).Length > 0) return p;"),
 ("cache: a copy found elsewhere is taken without its hash", CACHE, "if (got != f.Sha256) { File.Delete(tmp); return false; }", "if (got.Length == 0) { File.Delete(tmp); return false; }"),
 ("cache: the cache is under the hash, not one shared name", CACHE, "Path.Combine(Root, f.Sha256, f.Name)", "Path.Combine(Root, f.Name)"),
 ("card: the path is not aether/MUSIC/BGM.MUS", CARD, 'Path.Combine(card, "aether", "MUSIC", MusicManifest.FileName)', 'Path.Combine(card, "aether", "Music", "bgm.mus")'),
 ("card: the staged copy's SHA-256 is not checked", CARD, "if (got != f.Sha256) { Drop();", "if (got.Length == 0) { Drop();"),
 ("card: a cancel leaves the half file on the card", CARD, "            Drop();\n            throw new MusicException(MusicText.CardCancelled);", "            throw new MusicException(MusicText.CardCancelled);"),
 ("card: a write failure leaves the half file on the card", CARD, "            Drop();\n            throw new MusicException(MusicText.NotAdded(e.Message), e);", "            throw new MusicException(MusicText.NotAdded(e.Message), e);"),
 ("card: Cancel is not honoured during the copy", CARD, "if (Cancel.IsCancellationRequested) throw new OperationCanceledException(Cancel);", ""),
 ("card: room is not checked before the copy", CARD, "have < need) throw", "have < 0) throw"),
 ("card: the old file is not put back when the rename fails", CARD, "try { Rename(held, final); }", "try { }"),
 ("card: a card without Aether is written to", CARD, "        if (!Directory.Exists(vm)) throw new MusicException(MusicText.NoAether);\n", ""),
 ("card: the card is not re-resolved before a rename", CARD, "        BeforeRename?.Invoke(a, b);\n        Verify();\n", "        BeforeRename?.Invoke(a, b);\n"),
 ("card: the copy is written under its final name", CARD, "tmp = final + Installer.StageSuffix;", "tmp = final;"),
 ("card: the card's copy is known by its size alone", CARD, "            if (MusicCache.HashAsync(p, default).GetAwaiter().GetResult() != f.Sha256) return false;\n", ""),
 ("prepare: the music is copied again though the card has it", CARD, " || Has(card, m.File, cache)) return src;", ") return src;"),
 ("prepare: a card too full for the music is refused whole", CARD, 'StringComparison.Ordinal)) ? src : with;', 'StringComparison.Ordinal)) ? with : with;'),
 ("prepare: the card's own free space is not asked (Mac, Linux)", CARD, "Math.Min(freeBytes, own) : freeBytes;", "freeBytes : freeBytes;"),
 ("prepare: the release folder's own music is replaced", CARD, "if (src.Music != null || MusicManifest.Current is not { } m) return src;", "if (MusicManifest.Current is not { } m) return src;"),
 ("prepare: the cached music is not handed to the installer", PIPE, "        src = Music.MusicCard.ForInstall(src, card, (freeSpace ?? FreeSpace)(card));", "        //"),
 ("manifest: an empty file list is a pin", MAN, "if (files.GetArrayLength() == 0) { o.Add(", "if (files.GetArrayLength() < 0) { o.Add("),
 ("manifest: any sha256 text is taken", MAN, 'h.ValueKind != JsonValueKind.String || !Hex64().IsMatch(h.GetString()!)) o.Add', 'h.ValueKind != JsonValueKind.String) o.Add'),
 ("manifest: no size is taken", MAN, "|| !s.TryGetInt64(out long size) || size <= 0) o.Add", "|| !s.TryGetInt64(out long size) || size < -1) o.Add"),
 ("manifest: any base_url is taken", MAN, "u.ValueKind != JsonValueKind.String || !ReleaseUrl().IsMatch(u.GetString()!))", "u.ValueKind != JsonValueKind.String)"),
 ("manifest: another card path is taken", MAN, "c.ValueKind != JsonValueKind.String || c.GetString() != CardPath) o.Add", "c.ValueKind != JsonValueKind.String) o.Add"),
 ("build: a packaged build takes an empty manifest", TARGETS, """<Error Condition="'$(_AmNames)' == '0'\"""", """<Error Condition="'$(_AmNames)' == '-1'\""""),
 ("build: a packaged build takes an unpinned manifest", TARGETS, "Or '$(_AmShas)' != '1' ", ""),
 ("package: the pin is not asked for", PS1, '$Identity += "-p:AetherMusicPin=required"', '$Identity += "-p:AetherMusicPinX=required"'),
 ("tool: check takes an empty list", PY, '    if not files:\n        return out + ["no file is listed', '    if files is None:\n        return out + ["no file is listed'),
 ("model: Pause ends the download as a cancel", MODEL, "if (_cancel || !_pause) { wait = Task.FromResult(false); }", "if (_cancel || _pause) { wait = Task.FromResult(false); }"),
 ("model: room is not checked before the download", MODEL, "MusicDownload.SpaceProblem(Manifest, Cache, card, free) is string room)", "MusicDownload.SpaceProblem(Manifest, Cache, card, free) is string room && room.Length == 0)"),
 ("model: a copy on the card or left by an older version is not taken", MODEL, "            if (await TakeAsync(card).ConfigureAwait(false) is string taken) return taken;\n", ""),
 ("model: Cancel is ignored", MODEL, "            _cancel = true;\n            _run?.Cancel();\n", "            _cancel = true;\n"),
 ("text: the offer's words", TXT, '$"Add the menu music ({m.SizeText}, one time)"', '$"Download menu music ({m.SizeText})"'),
 ("UI: a refusal is not remembered (asked at every card)", UI, "if (!accepted) { cache.Wanted = false; return null; }", "if (!accepted) { return null; }"),
 ("UI: Not now is not honoured at the next card", UI, "if (cache.Wanted == false) return null;", "if (cache.Wanted == null && path != null) return null;"),
 ("UI: a failed download is not tried again by itself", UI, "else { cache.Wanted = true; why = model.Problem; }", "else { cache.Wanted = false; why = model.Problem; }"),
 ("UI: the card note is not shown", UI, 'Status.Text += " " + MusicText.Without(why);', 'Status.Text += "";'),
 ("UI: the preparation has no music step", MAIN, "        using var music = await MenuMusicStep(root);", "        //"),
 ("window: Not now counts as a yes", "manager/VibeMenuCardManager.UI/MusicRow.cs", "bool accepted = !offer;", "bool accepted = offer || !offer;"),
 ("UI: Menu settings has no music row", SET, "        if (MainWindow.MusicSettingsRow() is { } music) Row(", "        if (MainWindow.MusicSettingsRow() is { } music && music.Tag is string) Row("),
]
args = sys.argv[2:]
part = None
if "--part" in args:                               # --part k/n: every n-th entry from the k-th (a run split over jobs)
    k, n = args[args.index("--part") + 1].split("/"); part = (int(k), int(n)); args = [a for a in args if a != "--part" and "/" not in a]
only = args
res = []
for i, (what, f, old, new) in enumerate(M):
    if only and str(i) not in only: continue
    if part and i % part[1] != part[0]: continue
    if old is None: continue                        # filled in below (LATE), once the exact text is read from the file
    p = REPO / f; orig = p.read_bytes(); t = orig.decode("utf-8")
    assert t.count(old) == 1, (i, what, t.count(old))
    p.write_bytes(t.replace(old, new).encode("utf-8"))
    try:
        if f.endswith(".py") or f.endswith(".ps1"):
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_music_manifest.py", "tests/test_package_ps1.py",
                                "--deselect", "tests/test_package_ps1.py::test_an_absolute_OutDir_is_used_as_it_is"], cwd=REPO / "tools", capture_output=True, text=True)
            out = r.stdout + r.stderr
            line = out.strip().splitlines()[-1] if out.strip() else "no output"
            failed = sorted({l.split("::")[-1].split(" ")[0][:70] for l in out.splitlines() if l.startswith("FAILED ")})
            verdict = "CAUGHT" if r.returncode == 1 and failed else "NOT CAUGHT" if r.returncode == 0 else "RUN?"
        else:
            r = subprocess.run(["dotnet", "test", "manager/VibeMenuCardManager.Tests/VibeMenuCardManager.Tests.csproj", "--nologo", "-v", "q", "--filter",
                                "FullyQualifiedName~Tests.Music"], cwd=REPO, capture_output=True, text=True)
            out = r.stdout + r.stderr
            line = next((l.strip() for l in out.splitlines() if "Failed!" in l or "Passed!" in l), "no summary (build error?)")
            failed = sorted({l.split()[1].rsplit(".", 1)[-1][:70] for l in out.splitlines() if l.strip().startswith("Failed ") and "[" in l})
            verdict = "CAUGHT" if "Failed!" in line else "NOT CAUGHT" if "Passed!" in line else "BUILD?"
    finally:
        p.write_bytes(orig)
    res.append(f"{verdict:10} {i:2} {what}\n           {line[:110]}\n           {', '.join(failed)[:400]}")
    print(res[-1], flush=True)
print(f"\n{sum(r.startswith('CAUGHT') for r in res)} caught of {len(res)} run")
sys.exit(0 if all(r.startswith('CAUGHT') for r in res) else 1)
