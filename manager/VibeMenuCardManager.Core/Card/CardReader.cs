// Aether Card Manager, GPL-3.0-or-later.
// Opening a card: reads its games and the menu's files into a CardLoad, a function a file. It writes nothing.
using System.Text;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.Core.Card;

sealed class CardReader(string root, uint date)
{
    readonly CardLoad _load = new() { Root = root };
    readonly string _aetherDir = Path.Combine(root, "aether");

    // what the menu's files say about a game, by its path there (PathInMenuFiles) or by its game id
    MovePlan? _recovery;
    Dictionary<string, string> _titleOverrides = [];
    HashSet<string> _favorites = [];
    Dictionary<string, PerGameEntry> _perGame = [];
    Dictionary<string, string> _matches = [];

    public CardLoad Read()
    {
        if (NotReady() is string problem) return new CardLoad { Root = root, Problem = problem };
        if (ReadGamesDb() is string damage) return new CardLoad { Root = root, Problem = damage };
        var scan = CardScanner.Scan(new FsSource(root), _load.Db.Records.Select(r => r.Key), _load.Db.Aliases, date);
        ReadLibraryIndex();
        ReadFavoritesAndRecent(scan);
        ReadPerGameOptions();
        ReadArtPak();
        ReadPlayerEdits();
        ReadSettings();
        ReadCheats();
        _load.Rows = scan.Entries.Select(e => Row(e, scan)).ToList();
        AddFolders(scan);
        _load.Fingerprint = scan.Fingerprint;
        _load.CueMissing = scan.CueMissing;
        FindOnlineWork();
        return _load;
    }

    /// <summary>Why the card cannot be opened yet, or null.</summary>
    string? NotReady()
    {
        switch (CardFolderMigration.Detect(root))
        {   // a card with the old /vibemenu folder: nothing can be edited until Update card has moved it
            case CardFolderState.Old:
                return $"{root} was set up before the Aether rename: its menu folder is /vibemenu. " +
                       "Click Update card: it backs the folder up to this PC, checks the copy, and renames it to /aether.";
            case CardFolderState.Both:
                return CardFolderMigration.BothMessage(root);
        }
        return File.Exists(MenuFile("GAMES.DB")) ? null : $"{root} is not set up for Aether yet. Click Prepare SD Card for Aether to set it up, then open it here.";
    }

    string MenuFile(string name) => Path.Combine(_aetherDir, name);

    string MenuText(string name, Encoding encoding) => File.Exists(MenuFile(name)) ? File.ReadAllText(MenuFile(name), encoding) : "";

    /// <summary>Returns what is wrong with GAMES.DB, or null.</summary>
    string? ReadGamesDb()
    {
        _load.GamesDbBytes = File.ReadAllBytes(MenuFile("GAMES.DB"));
        try { _load.Db = GamesDb.Read(_load.GamesDbBytes); }
        catch (Formats.FormatException e) { return global::VibeMenuCardManager.Core.About.AppLog.Say($"{root}: Aether's game list on this card is damaged. Update the card to rebuild it.", $"{root}: /aether/GAMES.DB is corrupt ({e.Message})."); }
        return null;
    }

    void ReadLibraryIndex()
    {
        LibraryIndexData? library = null;
        if (File.Exists(MenuFile("LIBRARY.IDX"))) { try { library = LibraryIndex.Read(File.ReadAllBytes(MenuFile("LIBRARY.IDX"))); } catch (Formats.FormatException) { } }
        _load.PendingRecovery = DiscSetOrganizer.ReadJournal(root);
        _recovery = _load.PendingRecovery != null ? DiscSetOrganizer.Recovery(root, _load.PendingRecovery) : null;
        _titleOverrides = library?.Entries.Where(e => e.TitleOverride != "").ToDictionary(e => e.Path, e => e.TitleOverride) ?? [];
        _load.LibraryPaths = library?.Entries.GroupBy(e => e.Path, StringComparer.Ordinal).ToDictionary(g => g.Key, g => (g.First().DiscTotal, g.First().Key), StringComparer.Ordinal);
    }

    /// <summary>The path by which the menu's files name an image. After a save that was cut off while it moved games, that is
    /// the one the recovery puts it back to.</summary>
    string PathInMenuFiles(string path) =>
        _recovery == null ? path : _recovery.Images.TryGetValue(path, out var old) ? old : _recovery.Remap(path);

    void ReadFavoritesAndRecent(ScanResult scan)
    {
        _load.FavsText = MenuText("FAVS.TXT", Encoding.ASCII);
        var known = scan.Entries.Select(e => PathInMenuFiles(e.Path)).ToHashSet();
        _favorites = PathList.Parse(_load.FavsText, PathList.FavsMax, known).Paths.ToHashSet();
        _load.RecentPaths = PathList.Parse(MenuText("RECENT.TXT", Encoding.ASCII), PathList.RecentMax, known).Paths;
    }

    void ReadPerGameOptions()
    {
        _load.PerGameText = MenuText("PERGAME.INI", Encoding.ASCII);
        _perGame = PerGameIni.Parse(_load.PerGameText).ToDictionary(g => g.Id);
    }

    void ReadArtPak()
    {
        if (!File.Exists(MenuFile("ART.PAK"))) return;
        _load.ArtPak = File.ReadAllBytes(MenuFile("ART.PAK"));
        try { _load.ArtData = Formats.ArtPak.Read(_load.ArtPak); } catch (Formats.FormatException) { }
    }

    void ReadPlayerEdits()
    {
        string text = MenuText("USEREDIT.INI", Encoding.UTF8);   // UTF-8, because a path in it need not be ASCII
        var edits = Formats.UserEdits.Parse(text);
        _load.UserEdits = edits.ToDictionary(kv => kv.Key, kv => kv.Value.Clone());
        _load.OriginalUserEdits = edits.ToDictionary(kv => kv.Key, kv => kv.Value.Clone());
        _matches = Formats.MatchOverrides.Parse(text);
        _load.DiscSets = Formats.DiscSetOverrides.Parse(text);
        _load.OriginalDiscSetsText = Formats.DiscSetOverrides.Write(_load.DiscSets);
    }

    void ReadSettings()
    {
        _load.SettingsText = File.Exists(MenuFile("SETTINGS.INI")) ? Encoding.Latin1.GetString(File.ReadAllBytes(MenuFile("SETTINGS.INI"))) : "";   // one character for each byte
        _load.Settings = Formats.MenuSettings.Parse(_load.SettingsText);
    }

    void ReadCheats()
    {
        _load.CheatPakBytes = Formats.CheatPak.ReadCardCopy(_aetherDir);
        _load.CheatsOn = Formats.CheatPak.OnCounts(_load.CheatPakBytes);
        if (_load.CheatPakBytes == null) return;
        try { _load.CheatRecords = Formats.CheatPak.Read(_load.CheatPakBytes); }
        catch (Exception e) when (e is Formats.FormatException or ArgumentException) { _load.CheatRecords = null; _load.CheatError = e.Message; }
    }

    GameRow Row(LibEntry entry, ScanResult scan)
    {
        var header = scan.SystemIds.GetValueOrDefault(entry.Path);
        string gameId = header != null ? GameId.Ini(header.ProductField, header.AreaField) ?? "" : "";
        string loader = gameId != "" && _perGame.TryGetValue(gameId, out var options) ? options.Loader : "auto";
        string path = PathInMenuFiles(entry.Path);
        string title = _titleOverrides.GetValueOrDefault(path, "");
        bool favorite = _favorites.Contains(path);
        string match = _matches.GetValueOrDefault(path, "");
        return new GameRow
        {
            Path = entry.Path, OriginalPath = entry.Path, ScanKey = entry.Key, Disc = entry.Disc, DiscTotal = entry.DiscTotal,
            AreaFlags = entry.AreaFlags, FolderId = entry.FolderId, HasBox = entry.HasBox,
            HasArt = entry.HasBox || Art.CoverLookup.HasCover(_load.ArtData, entry.Key, entry.Disc),
            OwnFolder = scan.OwnFolder.GetValueOrDefault(entry.Path), Sid = header, GameIdIni = gameId,
            TitleOverride = title, OriginalTitleOverride = title, Favorite = favorite, OriginalFavorite = favorite,
            Loader = loader, OriginalLoader = loader, MatchOverride = match, OriginalMatchOverride = match,
        };
    }

    void AddFolders(ScanResult scan)
    {
        _load.Folders = scan.Folders.Select(f => new FolderRow { Path = f.Path, Parent = f.Parent }).ToList();
        var indexByPath = new Dictionary<string, int>();
        for (int i = 0; i < _load.Folders.Count; i++) indexByPath[_load.Folders[i].Path] = i;
        foreach (var row in _load.Rows) EnsureFolder(_load.Folders, indexByPath, row.Folder);
    }

    /// <summary>Makes sure `folders` has a row for every folder in `path`. CardScanner leaves out folders that hold a
    /// single game; the window still shows them, so these rows are for it alone and never reach LIBRARY.IDX.</summary>
    static int EnsureFolder(List<FolderRow> folders, Dictionary<string, int> indexByPath, string path)
    {
        if (indexByPath.TryGetValue(path, out var known)) return known;
        string parentPath = path.LastIndexOf('/') is int i and >= 0 ? path[..i] : "";
        int parent = EnsureFolder(folders, indexByPath, parentPath);
        folders.Add(new FolderRow { Path = path, Parent = parent });
        return indexByPath[path] = folders.Count - 1;
    }

    /// <summary>What the next save does by itself for the online folders and discs.</summary>
    void FindOnlineWork()
    {
        _load.StaleBucketArt = OnlineBuckets.StaleFolderArt(root);
        _load.BucketMoves = OnlineBuckets.ClassicRename(root);
        _load.UnlistedOnlineDiscs = OnlineIndex.Unlisted(root);
        _load.PendingRoomUpdate = Online.RoomUpdates.Pending(root);
        _load.OnlineArtMissing = OnlineBuckets.FolderArtMissing(root, OnlineKind.AetherOnline);
    }
}
