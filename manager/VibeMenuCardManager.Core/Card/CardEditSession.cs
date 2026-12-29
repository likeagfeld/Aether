// Aether Card Manager, GPL-3.0-or-later.
// Opening a card, and what its staged edits come to: which files change, what moves. CardSave writes them.
using System.Text;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.Core.Card;

public static class CardEditSession
{
    /// <summary>Makes sure `folders` has a row for every folder in `path`. CardScanner leaves out folders that hold a
    /// single game; the window still shows them, so these rows are for it alone and never reach LIBRARY.IDX.</summary>
    static int EnsureFolder(List<FolderRow> folders, Dictionary<string, int> indexByPath, string path)
    {
        if (indexByPath.TryGetValue(path, out var idx)) return idx;
        string parent = path.LastIndexOf('/') is int i and >= 0 ? path[..i] : "";
        int parentIdx = EnsureFolder(folders, indexByPath, parent);
        folders.Add(new FolderRow { Path = path, Parent = parentIdx });
        return indexByPath[path] = folders.Count - 1;
    }

    public static CardLoad Load(string root, uint date)
    {
        string gdbPath = Path.Combine(root, "aether", "GAMES.DB");
        switch (CardFolderMigration.Detect(root))
        {   // a card with the old /vibemenu folder: nothing can be edited until Update card has moved it
            case CardFolderState.Old:
                return new CardLoad { Root = root, Problem = $"{root} was set up before the Aether rename: its menu folder is /vibemenu. " +
                                                             "Click Update card: it backs the folder up to this PC, checks the copy, and renames it to /aether." };
            case CardFolderState.Both:
                return new CardLoad { Root = root, Problem = CardFolderMigration.BothMessage(root) };
        }
        if (!File.Exists(gdbPath))
            return new CardLoad { Root = root, Problem = $"{root} is not set up for Aether yet. Click Prepare SD Card for Aether to set it up, then open it here." };

        var gdb = File.ReadAllBytes(gdbPath);
        GamesDbData db;
        try { db = GamesDb.Read(gdb); }
        catch (Formats.FormatException e) { return new CardLoad { Root = root, Problem = global::VibeMenuCardManager.Core.About.AppLog.Say($"{root}: Aether's game list on this card is damaged. Update the card to rebuild it.", $"{root}: /aether/GAMES.DB is corrupt ({e.Message}).") }; }

        var res = CardScanner.Scan(new FsSource(root), db.Records.Select(r => r.Key), db.Aliases, date);

        LibraryIndexData? lib = null;
        string libPath = Path.Combine(root, "aether", "LIBRARY.IDX");
        if (File.Exists(libPath)) { try { lib = LibraryIndex.Read(File.ReadAllBytes(libPath)); } catch (Formats.FormatException) { } }
        // A save was cut off while it moved games: the images are at their new paths, but the menu's files still name the
        // old ones. Look each row up by the path the recovery puts it back to.
        var journal = DiscSetOrganizer.ReadJournal(root);
        var recovery = journal != null ? DiscSetOrganizer.Recovery(root, journal) : null;
        string Was(string p) => recovery == null ? p : recovery.Images.TryGetValue(p, out var q) ? q : recovery.Remap(p);
        var overrideByPath = lib?.Entries.Where(e => e.TitleOverride != "").ToDictionary(e => e.Path, e => e.TitleOverride)
                              ?? new Dictionary<string, string>();

        string favsPath = Path.Combine(root, "aether", "FAVS.TXT");
        string favsText = File.Exists(favsPath) ? File.ReadAllText(favsPath, Encoding.ASCII) : "";
        var known = res.Entries.Select(e => Was(e.Path)).ToHashSet();
        var favs = PathList.Parse(favsText, PathList.FavsMax, known).Paths.ToHashSet();

        string recentPath = Path.Combine(root, "aether", "RECENT.TXT");
        string recentText = File.Exists(recentPath) ? File.ReadAllText(recentPath, Encoding.ASCII) : "";
        var recentPaths = PathList.Parse(recentText, PathList.RecentMax, known).Paths;

        string perGamePath = Path.Combine(root, "aether", "PERGAME.INI");
        string perGameText = File.Exists(perGamePath) ? File.ReadAllText(perGamePath, Encoding.ASCII) : "";
        var perGame = PerGameIni.Parse(perGameText).ToDictionary(g => g.Id);

        string artPath = Path.Combine(root, "aether", "ART.PAK");
        byte[]? artPak = File.Exists(artPath) ? File.ReadAllBytes(artPath) : null;
        Formats.ArtPakData? artData = null;
        if (artPak != null) { try { artData = Formats.ArtPak.Read(artPak); } catch (Formats.FormatException) { } }

        string userEditPath = Path.Combine(root, "aether", "USEREDIT.INI");
        string userEditText = File.Exists(userEditPath) ? File.ReadAllText(userEditPath, Encoding.UTF8) : "";   // UTF-8, because a path in it need not be ASCII
        var userEdits = Formats.UserEdits.Parse(userEditText);
        var userEditsLive = userEdits.ToDictionary(kv => kv.Key, kv => kv.Value.Clone());
        var userEditsOriginal = userEdits.ToDictionary(kv => kv.Key, kv => kv.Value.Clone());
        var matchByPath = Formats.MatchOverrides.Parse(userEditText);
        var discSets = Formats.DiscSetOverrides.Parse(userEditText);
        string settingsPath = Path.Combine(root, "aether", "SETTINGS.INI");
        string settingsText = File.Exists(settingsPath) ? Encoding.Latin1.GetString(File.ReadAllBytes(settingsPath)) : "";   // one character for each byte
        var cheatPak = Formats.CheatPak.ReadCardCopy(Path.Combine(root, "aether"));
        Dictionary<string, Formats.CheatRecord>? cheatRecords = [];
        string? cheatError = null;
        if (cheatPak != null)
            try { cheatRecords = Formats.CheatPak.Read(cheatPak); }
            catch (Exception e) when (e is Formats.FormatException or ArgumentException) { cheatRecords = null; cheatError = e.Message; }

        var rows = res.Entries.Select(e =>
        {
            var sid = res.SystemIds.GetValueOrDefault(e.Path);
            string gid = sid != null ? GameId.Ini(sid.ProductField, sid.AreaField) ?? "" : "";
            string loader = gid != "" && perGame.TryGetValue(gid, out var pg) ? pg.Loader : "auto";
            string ov = overrideByPath.GetValueOrDefault(Was(e.Path), "");
            bool fav = favs.Contains(Was(e.Path));
            bool hasArt = e.HasBox || Art.CoverLookup.HasCover(artData, e.Key, e.Disc);
            string match = matchByPath.GetValueOrDefault(Was(e.Path), "");
            return new GameRow
            {
                Path = e.Path, OriginalPath = e.Path, ScanKey = e.Key, Disc = e.Disc, DiscTotal = e.DiscTotal,
                AreaFlags = e.AreaFlags, FolderId = e.FolderId, HasBox = e.HasBox, HasArt = hasArt,
                OwnFolder = res.OwnFolder.GetValueOrDefault(e.Path), Sid = sid, GameIdIni = gid,
                TitleOverride = ov, OriginalTitleOverride = ov, Favorite = fav, OriginalFavorite = fav,
                Loader = loader, OriginalLoader = loader, MatchOverride = match, OriginalMatchOverride = match,
            };
        }).ToList();

        var folders = res.Folders.Select(f => new FolderRow { Path = f.Path, Parent = f.Parent }).ToList();
        var indexByPath = new Dictionary<string, int>();
        for (int i = 0; i < folders.Count; i++) indexByPath[folders[i].Path] = i;
        foreach (var row in rows) EnsureFolder(folders, indexByPath, row.Folder);

        return new CardLoad
        {
            Root = root, GamesDbBytes = gdb, Db = db, ArtPak = artPak, ArtData = artData, Rows = rows, Folders = folders,
            UserEdits = userEditsLive, OriginalUserEdits = userEditsOriginal,
            FavsText = favsText, RecentPaths = recentPaths, PerGameText = perGameText, Fingerprint = res.Fingerprint, CueMissing = res.CueMissing,
            CheatsOn = Formats.CheatPak.OnCounts(cheatPak),
            CheatPakBytes = cheatPak, CheatRecords = cheatRecords, CheatError = cheatError,
            SettingsText = settingsText, Settings = Formats.MenuSettings.Parse(settingsText),
            LibraryPaths = lib?.Entries.GroupBy(e => e.Path, StringComparer.Ordinal).ToDictionary(g => g.Key, g => (g.First().DiscTotal, g.First().Key), StringComparer.Ordinal),
            DiscSets = discSets, OriginalDiscSetsText = Formats.DiscSetOverrides.Write(discSets),
            StaleBucketArt = OnlineBuckets.StaleFolderArt(root),
            BucketMoves = OnlineBuckets.ClassicRename(root),
            UnlistedOnlineDiscs = OnlineIndex.Unlisted(root),
            PendingRoomUpdate = Online.RoomUpdates.Pending(root),
            OnlineArtMissing = OnlineBuckets.FolderArtMissing(root, OnlineKind.AetherOnline),
            PendingRecovery = journal,
        };
    }

    /// <summary>Says how the card's games differ from LIBRARY.IDX, or null. The console only scans again when the names in
    /// the card's root change, so a game added inside a folder shows up only after a rebuild.</summary>
    public static string? LibraryDrift(CardLoad load)
    {
        var onCard = load.Rows.Select(r => r.Path).ToHashSet(StringComparer.Ordinal);
        if (load.LibraryPaths == null)
        {
            if (onCard.Count == 0) return null;
            int all = Games(load.Rows.Select(r => (r.Path, r.DiscTotal, r.Key)));
            return $"Aether's game list on this card is missing or unreadable: Update card rebuilds it with covers for the {Plural(all, "game")} on the card";
        }
        var lib = load.LibraryPaths;
        int added = Games(load.Rows.Where(r => !lib.ContainsKey(r.Path)).Select(r => (r.Path, r.DiscTotal, r.Key)));
        int removed = Games(lib.Where(kv => !onCard.Contains(kv.Key)).Select(kv => (kv.Key, kv.Value.DiscTotal, kv.Value.Key)));
        if (added == 0 && removed == 0) return null;
        if (removed == 0)
            return $"{Plural(added, "new game")} on the card: Update card adds {(added == 1 ? "it" : "them")} to Aether's list with {(added == 1 ? "its cover" : "their covers")}";
        if (added == 0)
            return $"{Plural(removed, "game")} removed from the card: Update card takes {(removed == 1 ? "it" : "them")} off Aether's list";
        return $"{Plural(added, "new game")} and {Plural(removed, "removed game")} on the card: Update card brings Aether's list up to date, with covers for the new {(added == 1 ? "one" : "ones")}";

        static string Dir(string p) => p.LastIndexOf('/') is int i and >= 0 ? p[..i] : "";
        // the discs of a set count as one game
        static int Games(IEnumerable<(string Path, int DiscTotal, string Key)> images) =>
            images.Select(x => x.DiscTotal > 1 ? "*" + Dir(x.Path) + "*" + x.Key + "*" + x.DiscTotal : x.Path).Distinct(StringComparer.Ordinal).Count();
        static string Plural(int n, string what) => $"{n} {what}{(n == 1 ? "" : "s")}";
    }

    /// <summary>Games on the list without a cover in ART.PAK that a rebuild would give one (`coverable`). The menu itself
    /// puts games on the list, without covers. MenuIndexed: the list is newer than ART.PAK.</summary>
    public static (int Games, bool MenuIndexed) UncoveredListed(CardLoad load, Func<GameRow, bool> coverable)
    {
        if (load.LibraryPaths == null || load.Problem != null) return (0, false);
        var lib = load.LibraryPaths;
        int n = load.Rows.Where(r => !r.Removed && r.Key != "" && lib.ContainsKey(r.Path)
                                     && !Art.CoverLookup.HasCover(load.ArtData, r.Key, r.Disc) && coverable(r))
                         .Select(r => r.DiscTotal > 1 ? "*" + r.Folder + "*" + r.Key : r.Path).Distinct(StringComparer.Ordinal).Count();
        bool newer = false;
        try
        {
            var idx = new FileInfo(Path.Combine(load.Root, "aether", "LIBRARY.IDX"));
            var art = new FileInfo(Path.Combine(load.Root, "aether", "ART.PAK"));
            newer = idx.Exists && (!art.Exists || idx.LastWriteTimeUtc > art.LastWriteTimeUtc);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        return (n, newer);
    }

    /// <summary>The keys whose entries by the player changed since the card was opened.</summary>
    static List<string> ChangedUserEditKeys(CardLoad load)
    {
        var keys = new HashSet<string>(load.UserEdits.Keys);
        keys.UnionWith(load.OriginalUserEdits.Keys);
        var o = new List<string>();
        foreach (var k in keys)
        {
            var now = load.UserEdits.GetValueOrDefault(k) ?? new Formats.UserEditRecord();
            var was = load.OriginalUserEdits.GetValueOrDefault(k) ?? new Formats.UserEditRecord();
            if (!now.SameAs(was)) o.Add(k);
        }
        return o;
    }

    /// <summary>The database key the player chose for each path, for the rebuild and USEREDIT.INI's [MATCH].</summary>
    public static Dictionary<string, string> MatchOverrides(CardLoad load) =>
        load.Rows.Where(r => !r.Removed && r.MatchOverride != "").ToDictionary(r => r.Path, r => r.MatchOverride);

    /// <summary>Everything Save changes will do, for the player to confirm.</summary>
    public static List<string> Describe(CardLoad load)
    {
        var o = new List<string>();
        int renamed = load.Rows.Count(r => !r.Removed && r.TitleOverride != r.OriginalTitleOverride);
        if (renamed > 0) o.Add($"{renamed} title override(s)");
        int favd = load.Rows.Count(r => !r.Removed && r.Favorite != r.OriginalFavorite);
        if (favd > 0) o.Add($"{favd} favorite change(s)");
        int loaderd = load.Rows.Count(r => !r.Removed && r.Loader != r.OriginalLoader);
        if (loaderd > 0) o.Add($"{loaderd} loader choice(s)");
        int covers = load.Rows.Count(r => !r.Removed && (r.PendingCover != null || r.RestoreCoverStaged));
        if (covers > 0) o.Add($"{covers} cover change(s) in BOX.TGA");
        int folderArt = load.Folders.Count(f => f.Dirty);
        if (folderArt > 0) o.Add($"{folderArt} folder art change(s) (FOLDER.PNG written or removed)");
        int matched = load.Rows.Count(r => !r.Removed && r.MatchOverride != r.OriginalMatchOverride);
        if (matched > 0) o.Add($"{matched} game match change(s)");
        int meta = ChangedUserEditKeys(load).Count;
        if (meta > 0) o.Add($"{meta} game detail edit(s) (title/genre/year/region/players)");
        if (load.PendingRecovery != null)
            o.Add($"finish an organize that was cut off: move {load.PendingRecovery.Count(s => s.Kind == "move")} item(s) back where they were");
        var organize = load.DiscSets.Where(s => s.Organize && !s.Split).ToList();
        if (organize.Count > 0)
            o.Add($"organize {organize.Count} disc set(s) into one folder each ({string.Join(", ", organize.Select(s => s.FolderName))}): " +
                  "files are MOVED on the card, not copied, nothing is deleted; a PC backup of your saves and settings is taken first");
        int setCovers = load.DiscSets.Count(s => s.Cover != null);
        if (setCovers > 0) o.Add($"{setCovers} disc set cover(s) (BOX.TGA in each disc's folder)");
        if (DiscSetsChanged(load)) o.Add("disc set changes (for swapping discs with the lid)");
        if (ChangedCheatKeys(load).Count is int ck and > 0) o.Add($"cheat changes for {ck} game(s)");
        if (SettingsChanged(load)) o.Add("the menu's settings");
        if (load.PendingThemes.Count > 0) o.Add($"{load.PendingThemes.Count} new theme(s) in /aether/THEMES ({string.Join(", ", load.PendingThemes.Select(t => t.Name))})");
        if (ChangedPerGame(load).Count is int pg and > 0) o.Add($"per-game options for {pg} game(s)");
        if (load.BucketMoves.Count > 0)
            o.Add($"move {load.BucketMoves.Count} game(s) or folder(s) for the online buckets ({OnlineBuckets.ClassicFolder}, Aether Online): " +
                  "files are MOVED on the card, not copied, nothing is deleted, your saves stay where they are; a PC backup of your saves and settings is taken first");
        var renames = OnlineRenamesToRun(load);
        if (renames.Count > 0)
            o.Add($"rename {renames.Count} Aether Online game(s) to their names ({string.Join(", ", renames.Take(5).Select(r => "/" + r.OldFolder + " -> /" + r.NewFolder))}" +
                  (renames.Count > 5 ? ", ..." : "") + "): files are MOVED on the card, not copied, nothing is deleted (the old .cue is kept as .cue.bak), " +
                  "each file checked after the move, your saves stay where they are; a PC backup of your saves and settings is taken first");
        if (load.PendingAdds.Count > 0)
            o.Add($"copy {load.PendingAdds.Count} disc image(s) from this PC onto the card ({load.PendingAdds.Sum(a => a.Bytes) / 1_048_576} MB): " +
                  string.Join(", ", load.PendingAdds.Take(5).Select(a => "/" + a.To)) + (load.PendingAdds.Count > 5 ? ", ..." : ""));
        if (load.StaleBucketArt.Count > 0)
            o.Add($"update the folder logo (FOLDER.PNG) of {string.Join(", ", load.StaleBucketArt.Select(b => "/" + OnlineBuckets.RootOf(b)))} " +
                  "to the current one (an earlier Card Manager's; a logo you made yourself is never replaced)");
        if (load.PendingRoomUpdate is string cutOff)       // when lobby updates are skipped, the save puts this disc back: a write the player must be told about
            o.Add(load.SkipLobby ? Online.RoomUpdateText.PlanPutBack(Online.RoomUpdateText.Name(cutOff)) : Online.RoomUpdateText.Plan(Online.RoomUpdateText.Name(cutOff)));
        if (LobbyToUpdate(load) > 0)       // by name: the player agrees to a write into each of these discs
            o.Add(Online.RoomUpdateText.PlanLobby([.. load.LobbyUpdates.Where(u => !load.LobbyRefused.Contains(u.Folder)).Select(u => u.Title)]));
        if (load.UnlistedOnlineDiscs.Count > 0)
            o.Add($"add {load.UnlistedOnlineDiscs.Count} online disc(s) copied in by hand to the menu's Online list ({string.Join(", ", load.UnlistedOnlineDiscs.Take(5).Select(f => "/" + f))})");
        if (load.OnlineArtMissing)
            o.Add($"add the folder logo (FOLDER.PNG) to /{OnlineBuckets.AetherFolder}");
        if (load.PendingOnlineDiscs.Count > 0)
            o.Add($"write {load.PendingOnlineDiscs.Count} Aether Online disc(s) ({string.Join(", ", load.PendingOnlineDiscs.Select(d => "/" + d.To))}, " +
                  $"{load.PendingOnlineDiscs.Sum(d => d.Bytes) / 1_048_576} MB), made from your own images (they are only read), and add them to the menu's Online list");
        if (load.PendingRestoreFrom is string snap) o.Add($"restoring the PC backup from {snap}" +
            (load.PendingRestoreRawFiles.Count > 0 ? $" ({load.PendingRestoreRawFiles.Count} file(s) written as they were: cheats and saves)" : ""));
        o.Add("then rebuild Aether's game list and covers so the menu sees the changes");
        return o;
    }

    public static bool HasChanges(CardLoad load) =>
        load.Rows.Any(r => r.Dirty) || load.Folders.Any(f => f.Dirty) || ChangedUserEditKeys(load).Count > 0 ||
        load.PendingRestoreFrom != null || DiscSetsDirty(load) || ChangedCheatKeys(load).Count > 0 || SettingsChanged(load) ||
        ChangedPerGame(load).Count > 0 || load.PendingThemes.Count > 0 || load.BucketMoves.Count > 0 || load.OnlineRenames.Count > 0 || load.PendingAdds.Count > 0 || load.PendingOnlineDiscs.Count > 0 || load.StaleBucketArt.Count > 0
        || load.UnlistedOnlineDiscs.Count > 0 || load.OnlineArtMissing || (load.PendingRoomUpdate != null && !load.SkipLobby) || LobbyToUpdate(load) > 0;

    /// <summary>The number of discs whose lobby this save updates.</summary>
    public static int LobbyToUpdate(CardLoad load) => load.UpdateLobby && !load.SkipLobby ? load.LobbyUpdates.Count(u => !load.LobbyRefused.Contains(u.Folder)) : 0;

    public static bool SettingsChanged(CardLoad load) => load.SettingsEdit != null && !load.SettingsEdit.SameAs(load.Settings);

    /// <summary>A game's launch options: staged, else the card's, else the defaults.</summary>
    public static PerGameEntry PerGameOf(CardLoad load, string id) =>
        load.PerGameEdits.GetValueOrDefault(id) ?? PerGameIni.Get(load.PerGameText, id) ?? new PerGameEntry { Id = id };

    public static List<string> ChangedPerGame(CardLoad load) =>
        [.. load.PerGameEdits.Where(kv =>
        {
            var was = PerGameIni.Get(load.PerGameText, kv.Key) ?? new PerGameEntry { Id = kv.Key };
            return (kv.Value.Saves, kv.Value.Slot, kv.Value.Cheats, kv.Value.Igr) != (was.Saves, was.Slot, was.Cheats, was.Igr);
        }).Select(kv => kv.Key)];

    /// <summary>The games whose staged cheats differ from the card's.</summary>
    public static List<string> ChangedCheatKeys(CardLoad load) =>
        [.. load.CheatEdits.Where(kv => !SameCheats(kv.Value, load.CheatRecords?.GetValueOrDefault(kv.Key))).Select(kv => kv.Key)];

    static bool SameCheats(Formats.CheatRecord a, Formats.CheatRecord? b) =>
        b == null ? a.Cheats.Count == 0 : Formats.CheatPak.EncodeRecord(a).AsSpan().SequenceEqual(Formats.CheatPak.EncodeRecord(b));

    /// <summary>A game's cheats: staged, else the card's, else none.</summary>
    public static Formats.CheatRecord CheatsOf(CardLoad load, string key) =>
        load.CheatEdits.GetValueOrDefault(key) ?? load.CheatRecords?.GetValueOrDefault(key) ?? Formats.CheatEditor.Empty();

    public static bool DiscSetsChanged(CardLoad load) => Formats.DiscSetOverrides.Write(load.DiscSets) != load.OriginalDiscSetsText;

    /// <summary>True when a disc set changed, or when moves that were cut off must be put back.</summary>
    public static bool DiscSetsDirty(CardLoad load) =>
        DiscSetsChanged(load) || load.DiscSets.Any(s => s.HasStagedWork) || load.PendingRecovery != null;

    /// <summary>The moves of the disc sets, each checked against the card and against the others.</summary>
    public static List<MovePlan> OrganizePlans(string root, CardLoad load)
    {
        var taken = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var o = new List<MovePlan>();
        foreach (var set in load.DiscSets.Where(s => s.Organize && !s.Split))
        {
            var p = DiscSetOrganizer.Plan(root, set, taken);
            foreach (var st in p.Steps) taken.Add(st.To);
            o.Add(p);
        }
        return o;
    }

    /// <summary>Every plan of moves in this save: the disc sets first, then the online folders.</summary>
    public static List<MovePlan> MovePlans(string root, CardLoad load)
    {
        var o = OrganizePlans(root, load);
        if (load.BucketMoves.Count > 0)
        {
            var taken = new HashSet<string>(o.SelectMany(p => p.Steps).Select(st => st.To), StringComparer.OrdinalIgnoreCase);
            o.Add(OnlineBuckets.Plan(root, load.BucketMoves, taken));
        }
        if (OnlineRenamesToRun(load) is { Count: > 0 } renames)
            o.Add(Online.OnlineRename.Moves(root, renames,
                                           new HashSet<string>(o.SelectMany(p => p.Steps).Select(st => st.To), StringComparer.OrdinalIgnoreCase)));
        return o;
    }

    /// <summary>True when this save moves games on the card.</summary>
    public static bool Moves(CardLoad load) => load.DiscSets.Any(s => s.Organize && !s.Split) || load.BucketMoves.Count > 0 || OnlineRenamesToRun(load).Count > 0;

    /// <summary>The staged renames of online discs, without the games that also get an update: the update names its disc
    /// itself.</summary>
    public static List<Online.OnlineRenameItem> OnlineRenamesToRun(CardLoad load) =>
        [.. load.OnlineRenames.Where(r => !load.PendingOnlineDiscs.Any(d => d.Replaces != null &&
                                          string.Equals(d.Replaces.Trim('/'), r.OldFolder, StringComparison.OrdinalIgnoreCase)))];

    /// <param name="meter">Every reported step can be cancelled; a cancel undoes all that this save wrote.</param>
    public static ApplyReport Apply(Saves.CardFs fs, CardLoad load, uint date, Action<string>? progress, CancellationToken token,
                                    Art.CoverPackData? coverPack = null, ProgressMeter? meter = null, Online.OnlineGames? onlineGames = null,
                                    Func<byte[]?>? diagnostics = null, Func<Online.RoomProgram, byte[]?>? roomFile = null) =>
        new CardSave(fs, load, date, progress, token, coverPack, meter, onlineGames, diagnostics, roomFile).Run();
}
