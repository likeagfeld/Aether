// Aether Card Manager, GPL-3.0-or-later.
// One install of the menu, a function a step. Until the first rename nothing old is touched and Cancel works; after it, the
// renames run to the end or are all undone.
using System.Security.Cryptography;

namespace VibeMenuCardManager.Core.Install;

// The menu and LAUNCHER.BIN always go together: each refuses the other from another build (menu/src/handoff.h).
sealed class InstallRun(Installer installer, string target, InstallSources src, string? stamp)
{
    static readonly byte[] TripText = System.Text.Encoding.ASCII.GetBytes("Aether: the in-game reset leaves the Satiator in this folder when cheats stopped.\r\n");

    readonly string _stamp = stamp ?? DateTime.Now.ToString("yyyyMMdd-HHmmss", System.Globalization.CultureInfo.InvariantCulture);
    readonly string _aetherDir = Path.Combine(target, "aether");
    readonly string _menuBin = Path.Combine(target, "menu.bin");
    readonly string _image = Installer.ImagePath(src.Mode);
    readonly List<KeyValuePair<string, string>> _themes = [.. (src.Themes ?? new Dictionary<string, string>()).OrderBy(t => t.Key, StringComparer.Ordinal)];

    readonly List<NewFile> _files = [];
    readonly List<string> _copies = [];            // the new files on the card, still under their other names
    readonly List<string> _newFolders = [];        // the folders this install made, innermost first
    readonly List<string> _tempFiles = [];         // on the PC
    readonly List<string> _warnings = [];

    // SHA-256 of /menu.bin: as it was, as this install writes it, and of one that somebody put there during the install
    string? _menuBinBefore, _menuBinNew, _menuBinAppeared;
    Formats.CheatMergeReport? _cheats;
    string? _cheatsWarning;

    public InstallReport Run()
    {
        try
        {
            CheckThemes();
            CheckTarget();
            CheckSources();
            CheckLauncher();
            CheckMenuBin();
            MakeFolder(_aetherDir);
            AddMenuFiles();
            AddCheats();
            AddMusic();
            AddThemes();
            CopyUnderOtherNames();
            var plan = new RenamePlan(target, _stamp, _files, src.Mode, src.RestoreOtherMenu, neverSetAside: _menuBin);
            PutInPlace(plan);
            AddCopyWarnings();
            DeleteOldFiles(plan);
            CheckMenuBinAgain();
            MakeSavesFolder();
            MakeResetFolder();
            WarnAboutAutobootElf();
            return Report(plan);
        }
        finally { foreach (var temp in _tempFiles) Installer.TryDelete(temp); }
    }

    void CheckThemes()
    {
        foreach (var (n, d) in src.Themes ?? new Dictionary<string, string>())
            if (n == "" || n.Contains('/') || n.Contains('\\') || n.Length > 31 || !File.Exists(Path.Combine(d, "THEME.INI")))
                throw new InstallException($"theme '{n}': needs a plain name (31 chars at most) and {Path.Combine(d, "THEME.INI")}");
    }

    void CheckTarget()
    {
        if (!Directory.Exists(target)) throw new InstallException($"target {target} is not a directory");
        if (Directory.Exists(Path.Combine(target, Core.Card.CardPaths.OldFolder)))   // never beside the old folder
            throw new InstallException($"{target} still has /{Core.Card.CardPaths.OldFolder}, the menu's folder from before the Aether rename: " +
                                       "build or update the card (vmcm build / Update card), which backs it up and moves it to " +
                                       $"/{Core.Card.CardPaths.Folder} first; nothing was written");
        try { CheckDrive(); }
        catch (Core.Card.CardChangedException e) { throw new InstallException(e.Message, e); }
    }

    void CheckDrive()
    {
        if (installer.ConfirmedIdentity == null) return;
        string now = Core.Card.VolumeResolver.Resolve(target).Identity ?? "unresolvable";
        if (now != installer.ConfirmedIdentity) throw new Core.Card.CardChangedException(target, installer.ConfirmedIdentity, now);
    }

    void CheckSources()
    {
        foreach (var p in new[] { src.Iso, src.Launcher, src.VrTiles, src.LoadBg, src.Music, src.Cheats, src.MenuBin }.OfType<string>())
            if (!File.Exists(p)) throw new InstallException($"missing {p}");
        var missing = Installer.DataFiles.Where(n => !File.Exists(Path.Combine(src.DataDir, n))).ToList();
        if (missing.Count > 0) throw new InstallException($"missing data file(s): {string.Join(", ", missing)}");
    }

    void CheckLauncher()
    {
        var launcher = File.ReadAllBytes(src.Launcher);
        try { LauncherHeader.Parse(launcher); }
        catch (FormatException e) { throw new InstallException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the Card Manager's own Aether files are damaged: reinstall the Card Manager", $"LAUNCHER.BIN rejected: {e.Message}")); }
    }

    // An existing /menu.bin is only read. A missing one is added like every other file, so that an undo takes it away again.
    void CheckMenuBin()
    {
        _menuBinBefore = Sha(_menuBin);
        if (src.MenuBin == null || _menuBinBefore != null) return;
        _menuBinNew = Sha(src.MenuBin);
        if (_menuBinNew != (src.MenuBinSha256 ?? OfficialMenu.Pinned.BinSha256))
            throw new InstallException("the downloaded menu.bin is not the official Satiator menu; nothing was written");
    }

    static string? Sha(string path) => File.Exists(path) ? Convert.ToHexStringLower(SHA256.HashData(File.ReadAllBytes(path))) : null;

    void MakeFolder(string dir)
    {
        if (!Directory.Exists(dir)) _newFolders.Insert(0, dir);
        Directory.CreateDirectory(dir);
    }

    void AddMenuFiles()
    {
        _files.Add(new(_image, Path.Combine(target, _image.Replace('/', Path.DirectorySeparatorChar)), src.Iso));
        if (_menuBinNew != null) _files.Add(new("menu.bin", _menuBin, src.MenuBin!));
        foreach (var n in Installer.DataFiles) _files.Add(new($"aether/{n}", Path.Combine(_aetherDir, n), Path.Combine(src.DataDir, n)));
        _files.Add(new("aether/LAUNCHER.BIN", Path.Combine(_aetherDir, "LAUNCHER.BIN"), src.Launcher));
        _files.Add(new("aether/VRTILES.BIN", Path.Combine(_aetherDir, "VRTILES.BIN"), src.VrTiles));
        if (src.LoadBg != null) _files.Add(new("aether/LOADBG.BIN", Path.Combine(_aetherDir, "LOADBG.BIN"), src.LoadBg));
    }

    /// <summary>Merges, never overwrites. When any of the card's cheats cannot be read, its file is kept under a free name.</summary>
    void AddCheats()
    {
        if (src.Cheats == null) return;
        byte[]? old = Formats.CheatPak.ReadCardCopy(_aetherDir);
        byte[] merged;
        try { (merged, _cheats) = Formats.CheatPak.Merge(old, File.ReadAllBytes(src.Cheats)); }
        catch (Formats.FormatException e) { throw new InstallException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the cheat list could not be built: reinstall the Card Manager", $"CHEATS.PAK rejected: {e.Message}")); }
        _files.Add(new($"aether/{Formats.CheatPak.Name}", Path.Combine(_aetherDir, Formats.CheatPak.Name), TempFile(merged)));
        if (old == null || (_cheats.OldError == null && _cheats.Unreadable.Count == 0)) return;
        string bak = Formats.CheatPak.BakNameFor(_aetherDir);
        _files.Add(new($"aether/{bak}", Path.Combine(_aetherDir, bak), TempFile(old)));
        _cheatsWarning = _cheats.OldError != null
            ? global::VibeMenuCardManager.Core.About.AppLog.Say($"the cheats on the card could not be read: the standard cheats were installed and the card's copy kept as {bak}", $"CHEATS.PAK: the card's copy did not read ({_cheats.OldError}): the shipped cheats were installed and the card's copy kept as {bak}")
            : $"the cheats of {string.Join(", ", _cheats.Unreadable)} on the card did not read: the shipped ones were " +
              $"installed for them, every other game's choices were kept, and the card's copy was kept as {bak}";
    }

    string TempFile(byte[] data)
    {
        string path = Path.GetTempFileName();
        _tempFiles.Add(path);
        File.WriteAllBytes(path, data);
        return path;
    }

    void AddMusic()
    {
        if (src.Music == null) return;
        string dir = Path.Combine(_aetherDir, "MUSIC");
        MakeFolder(dir);
        _files.Add(new("aether/MUSIC/BGM.MUS", Path.Combine(dir, "BGM.MUS"), src.Music));
    }

    void AddThemes()
    {
        if (_themes.Count == 0) return;
        string themesDir = Path.Combine(_aetherDir, "THEMES");
        MakeFolder(themesDir);
        foreach (var (name, source) in _themes)
        {
            string dir = Path.Combine(themesDir, name);
            MakeFolder(dir);
            foreach (var f in Installer.ThemeFiles)
                if (File.Exists(Path.Combine(source, f))) _files.Add(new($"aether/THEMES/{name}/{f}", Path.Combine(dir, f), Path.Combine(source, f)));
        }
    }

    void CopyUnderOtherNames()
    {
        installer.Meter?.Step("Copying Aether to the card", _files.Count, canCancel: true);
        foreach (var file in _files)
        {
            StopIfCancelled();
            installer.Meter?.Item(file.Label);
            CopyOne(file);
            installer.Meter?.Done(file.Label);
        }
        StopIfCancelled();                                       // still before the first rename
    }

    void CopyOne(NewFile file)
    {
        try
        {
            installer.BeforeCopy?.Invoke(file.Label);
            CheckDrive();
            CopyDurable(file.Source, file.Copy);
        }
        catch (Core.Card.CardChangedException e)
        {
            // the folder leads to another card now: touch nothing there, not even to clean up
            throw new InstallException($"the update stopped: {e.Message}; leftover {Installer.StageSuffix} files " +
                                       "may remain on the card (they are harmless); nothing there was replaced", e);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            _copies.Add(file.Copy);
            RemoveCopies();
            throw new InstallException(global::VibeMenuCardManager.Core.About.AppLog.Say($"could not copy Aether to the card ({e.Message}); nothing on the card was replaced", $"install failed while staging: {file.Label}: {e.Message}"), e);
        }
        _copies.Add(file.Copy);
    }

    static void CopyDurable(string from, string to)
    {
        using var source = File.OpenRead(from);
        using var copy = new FileStream(to, FileMode.Create, FileAccess.Write, FileShare.None, 1 << 16, FileOptions.WriteThrough);
        source.CopyTo(copy);
        copy.Flush(flushToDisk: true);
    }

    void StopIfCancelled()
    {
        if (!installer.Cancel.IsCancellationRequested) return;
        RemoveCopies();
        throw new InstallException("cancelled before anything on the card was replaced; the copies made so far were removed");
    }

    /// <summary>Deletes what this install put on the card, for when nothing was replaced.</summary>
    void RemoveCopies()
    {
        foreach (var copy in _copies) Installer.TryDelete(copy);
        foreach (var dir in _newFolders)
            try { Directory.Delete(dir); } catch (IOException) { } catch (UnauthorizedAccessException) { }
    }

    void PutInPlace(RenamePlan plan)
    {
        var done = new List<(string From, string To)>();
        installer.Meter?.Step("Putting the new files in place", plan.Renames.Count, canCancel: false);
        try
        {
            foreach (var (from, to) in plan.Renames)
            {
                if (to == _menuBin && File.Exists(_menuBin))     // somebody put one there in the meantime: it stays, and ours is not used
                {
                    _menuBinAppeared = Sha(_menuBin);
                    _menuBinNew = null;
                    continue;
                }
                Rename(from, to);
                done.Add((from, to));
                installer.Meter?.Done(Path.GetFileName(to));
            }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { throw UndoRenames(done, e); }
    }

    void Rename(string from, string to)
    {
        installer.BeforeRename?.Invoke(from, to);
        CheckDrive();
        if (Directory.Exists(from)) Directory.Move(from, to);
        else File.Move(from, to, overwrite: false);
    }

    /// <summary>Undoes every rename, newest first, each on its own. Returns the error to throw.</summary>
    InstallException UndoRenames(List<(string From, string To)> done, Exception commitErr)
    {
        var failures = new List<(string Src, string Dst, Exception Err)>();
        for (int i = done.Count - 1; i >= 0; i--)
            try { Rename(done[i].To, done[i].From); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { failures.Add((done[i].From, done[i].To, e)); }
        if (failures.Count == 0)
        {
            RemoveCopies();
            return new InstallException($"install failed, card restored: {commitErr.Message}", commitErr);
        }
        string stranded = string.Join("; ", failures.Select(f => $"{f.Dst} should be renamed back to {f.Src} ({f.Err.Message})"));
        string manual = string.Join("; ", failures.Select(f => $"mv \"{f.Dst}\" \"{f.Src}\""));
        return new InstallException($"install failed AND rollback incomplete: {commitErr.Message}. Stranded: {stranded}. Manual fix: {manual}", commitErr);
    }

    void AddCopyWarnings()
    {
        if (_cheatsWarning != null) _warnings.Add(_cheatsWarning);
        if (_menuBinAppeared == null) return;
        Installer.TryDelete(_menuBin + Installer.StageSuffix);   // ours, never used
        _warnings.Add("a /menu.bin was put on the card during the install: it was left as it is, and the official Satiator menu was not added");
    }

    void DeleteOldFiles(RenamePlan plan)
    {
        installer.BeforeCleanup?.Invoke();
        foreach (var o in plan.SetAside)                         // one that cannot be deleted is only a warning
            if (Installer.TryDelete(o) is string err) _warnings.Add($"could not delete {o} (the old copy, set aside): {err}; delete it by hand");
        installer.AfterCommit?.Invoke();
    }

    /// <summary>It must be unchanged, or exactly the one this install wrote.</summary>
    void CheckMenuBinAgain()
    {
        if (Sha(_menuBin) != (_menuBinNew ?? _menuBinAppeared ?? _menuBinBefore)) throw new InstallException("menu.bin changed during install -- this must never happen");
    }

    void MakeSavesFolder()
    {
        try { Directory.CreateDirectory(Path.Combine(_aetherDir, "SAVES")); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        { _warnings.Add($"could not make the saves folder ({e.Message}); the menu makes it when it needs it"); }
    }

    /// <summary>The marker by which the menu notices that the in-game reset came back after cheats; one that is there stays.</summary>
    void MakeResetFolder()
    {
        try
        {
            string trip = Path.Combine(_aetherDir, "trip");
            Directory.CreateDirectory(trip);
            if (!File.Exists(Path.Combine(trip, Installer.TripMark))) File.WriteAllBytes(Path.Combine(trip, Installer.TripMark), TripText);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        { _warnings.Add(global::VibeMenuCardManager.Core.About.AppLog.Say($"a small helper file could not be written ({e.Message}); the menu makes it at its next start", $"could not make /aether/trip/{Installer.TripMark}: {e.Message}; the menu makes it at its next start")); }
    }

    void WarnAboutAutobootElf()
    {
        if (Directory.EnumerateFiles(target).Any(f => string.Equals(Path.GetFileName(f), "autoboot.elf", StringComparison.OrdinalIgnoreCase)))
            _warnings.Add("/autoboot.elf is on the card: the Satiator menu may start it before /autoboot.iso (unverified); it was left as it is");
    }

    InstallReport Report(RenamePlan plan)
    {
        var copied = Installer.DataFiles.Concat(["LAUNCHER.BIN", "VRTILES.BIN"]).ToList();
        if (src.LoadBg != null) copied.Add("LOADBG.BIN");
        if (src.Cheats != null) copied.Add(Formats.CheatPak.Name);
        if (src.Music != null) copied.Add("MUSIC/BGM.MUS");
        foreach (var (name, source) in _themes)
            foreach (var f in Installer.ThemeFiles) if (File.Exists(Path.Combine(source, f))) copied.Add($"THEMES/{name}/{f}");
        copied.Add(src.Mode == Card.MenuMode.OtherMenu ? Path.GetFileName(_image) : _image);
        plan.Backups.Sort(StringComparer.Ordinal);
        if (_menuBinNew != null) copied.Add("menu.bin");
        return new InstallReport(plan.Backups, copied, MenuBinPresent: _menuBinBefore != null || _menuBinAppeared != null,
                                 OldOpenMenuFolder: Directory.Exists(Path.Combine(target, "openmenu")), plan.Renames.Count, _warnings, _cheats, _image,
                                 plan.Restored, MenuBinWritten: _menuBinNew != null);
    }
}
