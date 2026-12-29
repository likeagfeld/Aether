// Aether Card Manager, GPL-3.0-or-later.
// Checks before a save writes anything: is there room for all of it, and can every file be written.
namespace VibeMenuCardManager.Core.Card;

public static class PreSaveChecks
{
    /// <summary>What a new folder may take on the card.</summary>
    public const long DirBytes = 256 * 1024;

    /// <summary>A careful estimate of the bytes the save adds. `rebuild` is a trial run, which gives the real sizes of the
    /// lists.</summary>
    public static long EstimateBytesNeeded(CardLoad load, RebuildResult? rebuild)
    {
        long needed = 0;
        foreach (var row in load.Rows.Where(r => !r.Removed && r.PendingCover != null))
            needed += Art.TgaEncoder.Encode(row.PendingCover!).LongLength;
        foreach (var folder in load.Folders.Where(f => f.PendingCover != null))
            needed += Art.CoverEncoder.EncodePng(folder.PendingCover!).LongLength;
        if (rebuild != null) needed += rebuild.GamesDb.LongLength + rebuild.LibraryIdx.LongLength + rebuild.ArtPak.LongLength;
        return needed;
    }

    /// <summary>The files the save will replace; one that does not exist yet cannot be in use.</summary>
    public static IEnumerable<string> TargetPaths(string root, CardLoad load)
    {
        string Host(string cardPath) => Path.Combine(root, cardPath.TrimStart('/').Replace('/', Path.DirectorySeparatorChar));
        foreach (var row in load.Rows.Where(r => !r.Removed && r.PendingCover != null))
            yield return Host((row.Folder == "" ? "" : row.Folder + "/") + "BOX.TGA");
        foreach (var folder in load.Folders.Where(f => f.PendingCover != null || f.RemoveArtStaged))
            yield return Host(folder.Path);
        yield return Host("aether/FAVS.TXT");
        yield return Host("aether/PERGAME.INI");
        yield return Host("aether/USEREDIT.INI");
        yield return Host("aether/GAMES.DB");
        yield return Host("aether/LIBRARY.IDX");
        yield return Host("aether/ART.PAK");
        if (CardEditSession.ChangedCheatKeys(load).Count > 0) yield return Host("aether/CHEATS.PAK");
    }

    /// <summary>What stops the save, in words for the player; empty means it can go on.</summary>
    public static List<string> Run(string root, CardLoad load, RebuildResult? rebuild, long freeBytes)
    {
        var problems = new List<string>();
        long needed = EstimateBytesNeeded(load, rebuild);
        needed += CheckMoves(root, load, problems);
        CheckCheats(load, problems);
        needed += CheckThemes(root, load, problems);
        needed += CheckAddedGames(root, load, problems);
        needed += CheckOnlineDiscs(root, load, problems);
        if (load.PendingAdds.Select(a => a.To).Distinct(StringComparer.OrdinalIgnoreCase).Count() < load.PendingAdds.Count)
            problems.Add("two added games would land in the same folder");
        foreach (var set in load.DiscSets.Where(s => s.Cover != null && !s.Split))
            needed += Art.TgaEncoder.Encode(set.Cover!).LongLength * set.Members.Count + Art.CoverEncoder.EncodePng(set.Cover!).LongLength;
        CheckFreeSpace(needed, freeBytes, problems);
        CheckTargets(root, load, problems);
        return problems;
    }

    // Each check adds what it finds to `problems`; one that returns a number returns the bytes its part needs on the card.

    /// <summary>Checks every planned move and every file it carries: one that is open anywhere stops a rename. If anything
    /// fails here, nothing is moved.</summary>
    static long CheckMoves(string root, CardLoad load, List<string> problems)
    {
        if (!CardEditSession.Moves(load)) return 0;
        // the record of an unfinished lobby update names the disc's folder, so that folder must not move
        if (load.SkipLobby && (load.PendingRoomUpdate ?? Online.RoomUpdates.Pending(root)) is string unfinishedIn)
            problems.Add(Online.RoomUpdateText.NoMoves(Online.RoomUpdateText.Name(unfinishedIn)));
        if (load.PendingRecovery != null)
        {
            problems.Add("an earlier organize was cut off: save once (it puts those files back) before organizing again");
            return 0;
        }
        if (DiscSetOrganizer.ReadJournal(root) != null)
        {
            problems.Add("an earlier organize was not finished: reopen the card and save once (it puts those files back) before organizing again");
            return 0;
        }
        long needed = 0;
        foreach (var plan in CardEditSession.MovePlans(root, load))
        {
            problems.AddRange(plan.Errors.Select(e => $"move {plan.SetName}: {e}"));
            needed += plan.Steps.Count(st => st.Kind == "mkdir") * DirBytes;
            foreach (var file in DiscSetOrganizer.HostFilesMoved(root, plan)) CheckCanMove(file, problems);
        }
        return needed;
    }

    static void CheckCanMove(string f, List<string> problems)
    {
        // Read access is enough to notice another program, and a rename needs no more: a read-only file can move.
        try { using (File.Open(f, FileMode.Open, FileAccess.Read, FileShare.None)) { } }
        catch (UnauthorizedAccessException) { problems.Add($"{f}: access denied (read-only or permissions), so it cannot be moved"); }
        catch (IOException) { problems.Add($"{f} is open in another program, so it cannot be moved: close it, then save again"); }
    }

    static void CheckCheats(CardLoad load, List<string> problems)
    {
        if (CardEditSession.ChangedCheatKeys(load).Count > 0 &&
            load.PendingRestoreRawFiles.Any(f => f.CardPath.Equals("/aether/CHEATS.PAK", StringComparison.OrdinalIgnoreCase)))
            problems.Add("a restore of the cheats and cheat edits are both waiting: undo one of them (Ctrl+Z), save, then do the other");
    }

    static long CheckThemes(string root, CardLoad load, List<string> problems)
    {
        if (load.PendingThemes.Count == 0) return 0;
        string themesDir = Path.Combine(root, "aether", "THEMES");
        int have = Directory.Exists(themesDir) ? Directory.GetDirectories(themesDir).Count(d => !Path.GetFileName(d).StartsWith('.')) : 0;
        if (have + load.PendingThemes.Count > Art.ThemeMaker.MaxCardThemes)
            problems.Add($"the menu lists {Art.ThemeMaker.MaxCardThemes} themes from the card and it has {have}: remove one from /aether/THEMES first, " +
                         "or the new theme would not show");
        long needed = 0;
        foreach (var theme in load.PendingThemes)
        {
            needed += theme.BgBin.Length + theme.ThemeIni.Length + DirBytes;
            if (Directory.Exists(Path.Combine(themesDir, theme.Name)))
                problems.Add($"a theme called {theme.Name} is already on the card: give the new one another name (Ctrl+Z, then make it again)");
        }
        return needed;
    }

    /// <summary>The staged copies: every file is still there, and nothing has its new name yet.</summary>
    static long CheckAddedGames(string root, CardLoad load, List<string> problems)
    {
        long needed = 0;
        foreach (var add in load.PendingAdds)
        {
            var missing = new List<string>();
            var files = OnlineBuckets.AddFiles(add.Source, missing);
            if (!File.Exists(add.Source) || missing.Count > 0)
                problems.Add($"{add.Source}: {(missing.Count > 0 ? string.Join(", ", missing) + " not found beside it" : "not found on this PC any more")}");
            else needed += files.Sum(f => new FileInfo(f).Length) + DirBytes;
            string dest = Path.Combine(root, add.To.Replace('/', Path.DirectorySeparatorChar));
            if (File.Exists(dest) || Directory.Exists(dest)) problems.Add($"/{add.To} already exists on the card: nothing is copied onto it (Ctrl+Z, then add it again)");
        }
        return needed;
    }

    static long CheckOnlineDiscs(string root, CardLoad load, List<string> problems)
    {
        long needed = 0;
        foreach (var disc in load.PendingOnlineDiscs)
        {
            needed += disc.Bytes + DirBytes;
            if (!File.Exists(disc.Track1Temp)) problems.Add($"the made {disc.Game.Title} disc is gone from this PC's work folder: make it again (Ctrl+Z, then Make disc)");
            foreach (var (track, _) in disc.Others)
                if (!File.Exists(track.File)) problems.Add($"{track.File} (from {Path.GetFileName(disc.Source)}) is not on this PC any more");
            string dest = Path.Combine(root, disc.To.Replace('/', Path.DirectorySeparatorChar));
            bool update = disc.Replaces != null && string.Equals(disc.Replaces.Trim('/'), disc.To.Trim('/'), StringComparison.OrdinalIgnoreCase);
            if ((Directory.Exists(dest) && !update) || File.Exists(dest))      // an update replaces its own disc
                problems.Add($"/{disc.To} already exists on the card: nothing is written over it");
        }
        return needed;
    }

    static void CheckFreeSpace(long needed, long freeBytes, List<string> problems)
    {
        long margin = Math.Max(1_000_000, needed / 20);     // 5% to spare, at least 1 MB
        long required = needed + margin;
        if (freeBytes < required)
            problems.Add($"not enough free space: this save needs about {required / 1_048_576} MB, {freeBytes / 1_048_576} MB free on the card. " +
                         "Make room on the card (move a few games off it to the PC), then save again");
    }

    /// <summary>Checks that every file the save replaces can be written.</summary>
    static void CheckTargets(string root, CardLoad load, List<string> problems)
    {
        foreach (var path in TargetPaths(root, load).Distinct(StringComparer.OrdinalIgnoreCase))
        {
            bool isDir = Directory.Exists(path);
            bool isFile = !isDir && File.Exists(path);
            if (!isDir && !isFile) continue;
            try
            {
                var attributes = File.GetAttributes(path);
                if ((attributes & FileAttributes.ReadOnly) != 0) { problems.Add($"{path} is read-only: clear its Read-only box in its Properties, then save again"); continue; }
                if (isFile)
                    using (File.Open(path, FileMode.Open, FileAccess.ReadWrite, FileShare.Read)) { }
            }
            catch (UnauthorizedAccessException) { problems.Add($"{path}: access denied (read-only or permissions): check the card is not write-protected, then save again"); }
            catch (IOException) { problems.Add($"{path} is open in another program: close it (an emulator, a file preview, a sync or backup tool), then save again"); }
        }
    }
}
