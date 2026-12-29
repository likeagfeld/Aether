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
        string H(string sd) => Path.Combine(root, sd.TrimStart('/').Replace('/', Path.DirectorySeparatorChar));
        foreach (var row in load.Rows.Where(r => !r.Removed && r.PendingCover != null))
            yield return H((row.Folder == "" ? "" : row.Folder + "/") + "BOX.TGA");
        foreach (var folder in load.Folders.Where(f => f.PendingCover != null || f.RemoveArtStaged))
            yield return H(folder.Path);
        yield return H("aether/FAVS.TXT");
        yield return H("aether/PERGAME.INI");
        yield return H("aether/USEREDIT.INI");
        yield return H("aether/GAMES.DB");
        yield return H("aether/LIBRARY.IDX");
        yield return H("aether/ART.PAK");
        if (CardEditSession.ChangedCheatKeys(load).Count > 0) yield return H("aether/CHEATS.PAK");
    }

    /// <summary>What stops the save, in words for the player; empty means it can go on.</summary>
    public static List<string> Run(string root, CardLoad load, RebuildResult? rebuild, long freeBytes)
    {
        var problems = new List<string>();
        long needed = EstimateBytesNeeded(load, rebuild);

        // Every planned move is checked, and every file it carries: one that is open anywhere stops a rename. If anything
        // fails here, nothing is moved.
        bool organizing = CardEditSession.Moves(load);
        // the record of an unfinished lobby update names the disc's folder, so that folder must not move
        if (organizing && load.SkipLobby && (load.PendingRoomUpdate ?? Online.RoomUpdates.Pending(root)) is string unfinishedIn)
            problems.Add(Online.RoomUpdateText.NoMoves(Online.RoomUpdateText.Name(unfinishedIn)));
        if (organizing && load.PendingRecovery != null)
            problems.Add("an earlier organize was cut off: save once (it puts those files back) before organizing again");
        else if (organizing && DiscSetOrganizer.ReadJournal(root) != null)
            problems.Add("an earlier organize was not finished: reopen the card and save once (it puts those files back) before organizing again");
        else if (organizing)
            foreach (var plan in CardEditSession.MovePlans(root, load))
            {
                problems.AddRange(plan.Errors.Select(e => $"move {plan.SetName}: {e}"));
                needed += plan.Steps.Count(st => st.Kind == "mkdir") * DirBytes;
                foreach (var f in DiscSetOrganizer.HostFilesMoved(root, plan))
                {
                    // Read access is enough to notice another program, and a rename needs no more: a read-only file can move.
                    try { using (File.Open(f, FileMode.Open, FileAccess.Read, FileShare.None)) { } }
                    catch (UnauthorizedAccessException) { problems.Add($"{f}: access denied (read-only or permissions), so it cannot be moved"); }
                    catch (IOException) { problems.Add($"{f} is open in another program, so it cannot be moved: close it, then save again"); }
                }
            }
        if (CardEditSession.ChangedCheatKeys(load).Count > 0 &&
            load.PendingRestoreRawFiles.Any(f => f.CardPath.Equals("/aether/CHEATS.PAK", StringComparison.OrdinalIgnoreCase)))
            problems.Add("a restore of the cheats and cheat edits are both waiting: undo one of them (Ctrl+Z), save, then do the other");
        if (load.PendingThemes.Count > 0)
        {
            string tdir = Path.Combine(root, "aether", "THEMES");
            int have = Directory.Exists(tdir) ? Directory.GetDirectories(tdir).Count(d => !Path.GetFileName(d).StartsWith('.')) : 0;
            if (have + load.PendingThemes.Count > Art.ThemeMaker.MaxCardThemes)
                problems.Add($"the menu lists {Art.ThemeMaker.MaxCardThemes} themes from the card and it has {have}: remove one from /aether/THEMES first, " +
                             "or the new theme would not show");
        }
        foreach (var th in load.PendingThemes)
        {
            needed += th.BgBin.Length + th.ThemeIni.Length + DirBytes;
            if (Directory.Exists(Path.Combine(root, "aether", "THEMES", th.Name)))
                problems.Add($"a theme called {th.Name} is already on the card: give the new one another name (Ctrl+Z, then make it again)");
        }
        // the staged copies: every file is still there, and nothing has its new name yet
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
        foreach (var d in load.PendingOnlineDiscs)
        {
            needed += d.Bytes + DirBytes;
            if (!File.Exists(d.Track1Temp)) problems.Add($"the made {d.Game.Title} disc is gone from this PC's work folder: make it again (Ctrl+Z, then Make disc)");
            foreach (var (t, _) in d.Others)
                if (!File.Exists(t.File)) problems.Add($"{t.File} (from {Path.GetFileName(d.Source)}) is not on this PC any more");
            string dest = Path.Combine(root, d.To.Replace('/', Path.DirectorySeparatorChar));
            bool update = d.Replaces != null && string.Equals(d.Replaces.Trim('/'), d.To.Trim('/'), StringComparison.OrdinalIgnoreCase);
            if ((Directory.Exists(dest) && !update) || File.Exists(dest))      // an update replaces its own disc
                problems.Add($"/{d.To} already exists on the card: nothing is written over it");
        }
        if (load.PendingAdds.Select(a => a.To).Distinct(StringComparer.OrdinalIgnoreCase).Count() < load.PendingAdds.Count)
            problems.Add("two added games would land in the same folder");
        foreach (var set in load.DiscSets.Where(s => s.Cover != null && !s.Split))
            needed += Art.TgaEncoder.Encode(set.Cover!).LongLength * set.Members.Count + Art.CoverEncoder.EncodePng(set.Cover!).LongLength;
        long margin = Math.Max(1_000_000, needed / 20);     // 5% to spare, at least 1 MB
        long required = needed + margin;
        if (freeBytes < required)
            problems.Add($"not enough free space: this save needs about {required / 1_048_576} MB, {freeBytes / 1_048_576} MB free on the card. " +
                         "Make room on the card (move a few games off it to the PC), then save again");

        foreach (var path in TargetPaths(root, load).Distinct(StringComparer.OrdinalIgnoreCase))
        {
            bool isDir = Directory.Exists(path);
            bool isFile = !isDir && File.Exists(path);
            if (!isDir && !isFile) continue;
            try
            {
                var attr = File.GetAttributes(path);
                if ((attr & FileAttributes.ReadOnly) != 0) { problems.Add($"{path} is read-only: clear its Read-only box in its Properties, then save again"); continue; }
                if (isFile)
                    using (File.Open(path, FileMode.Open, FileAccess.ReadWrite, FileShare.Read)) { }
            }
            catch (UnauthorizedAccessException) { problems.Add($"{path}: access denied (read-only or permissions): check the card is not write-protected, then save again"); }
            catch (IOException) { problems.Add($"{path} is open in another program: close it (an emulator, a file preview, a sync or backup tool), then save again"); }
        }
        return problems;
    }
}
