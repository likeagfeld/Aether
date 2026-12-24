// Aether Card Manager, GPL-3.0-or-later.
// The Card Manager's staged-edit model for an already-built Aether card: every edit (rename, favorite, loader,
// cover, match override, metadata, disc sets) changes only this in-memory session until Apply() runs as one
// transaction. Game and folder file management (adding, removing, creating folders) stays in Explorer -- same as
// Satiator Rings -- with one exception: the disc-set editor's "Organize on card" moves a set's own images into one
// folder (DiscSetOrganizer: renames on the card, journaled, never a copy, never a delete, undone on any failure), and
// the online buckets (OnlineBuckets): games moved into and out of /Classic Online and /AetherOnlineGames the same way,
// and disc images from the PC copied into them (never over an existing name, undone on any failure).
// OpenCard()/Refresh rescans the card so anything the user added or removed in Explorer shows up here. Apply() runs
// those moves first, then writes BOX.TGA/FOLDER.PNG/FAVS.TXT/PERGAME.INI/USEREDIT.INI, then rebuilds GAMES.DB/
// LIBRARY.IDX/ART.PAK (CardRebuilder) from the card as it now stands, so the menu picks up both the staged edits and
// anything added in Explorer.
using System.Text;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.Core.Card;

/// <summary>One LIBRARY.IDX entry (one disc of one game), with its staged edits. `Path` is the SD path as scanned; it
/// is not updated in-session (a disc-set organize moves images only at Save changes, which then reopens the card).</summary>
public sealed class GameRow
{
    public required string Path;
    public required string OriginalPath;
    /// <summary>The key CardScanner's own matcher found (possibly "" = unmatched); never written back. `Key`
    /// (below) is what callers read -- MatchOverride, when staged, wins over this.</summary>
    public string ScanKey = "";
    public int Disc = 1, DiscTotal = 1, AreaFlags = 0, FolderId = 0;
    public bool HasBox;
    /// <summary>A cover renders for this game from some source already on the card -- ART.PAK or BOX.TGA (SPEC §5.6
    /// cover lookup order, steps 1-3); set once at Load(). Build-time-only fallbacks (a covers zip, retrohead,
    /// libretro, the bundled cover pack) are a UI preview convenience and do not count: they are not what the menu
    /// will show without a further staged change.</summary>
    public bool HasArt;
    /// <summary>True when this image is a single-game folder's one image (CardScanner's IsGameDir: no subfolder,
    /// exactly one image after the cue dedupe) -- its own directory is not its LIBRARY.IDX folder row. Used by
    /// DisplayTitle (2026-11-23, Satiator Rings' model, mirrors menu/src/title.c om_entry_name).</summary>
    public bool OwnFolder;
    public SystemId? Sid;
    public string GameIdIni = "";
    public string TitleOverride = "";
    public string OriginalTitleOverride = "";
    public bool Favorite;
    public bool OriginalFavorite;
    public string Loader = "auto";
    public string OriginalLoader = "auto";
    public RgbaImage? PendingCover;
    public bool RestoreCoverStaged;
    public bool Removed;
    public bool IsNew;
    /// <summary>"Match to game..." (M-art-pack): a GAMES.DB key the user chose for this disc, overriding whatever
    /// CardScanner's own matcher found (or found nothing, for an unrecognized game, a translation or homebrew). ""
    /// = no override. Persisted in USEREDIT.INI's [MATCH] section (Formats.MatchOverrides), keyed by SD path since
    /// an unmatched game has no GAMES.DB key to key it by otherwise.</summary>
    public string MatchOverride = "";
    public string OriginalMatchOverride = "";

    public string Folder => Path.LastIndexOf('/') is int i and >= 0 ? Path[..i] : "";
    public string FileName => Path.LastIndexOf('/') is int i and >= 0 ? Path[(i + 1)..] : Path;

    public bool Dirty => !IsNew && !Removed && (TitleOverride != OriginalTitleOverride || Favorite != OriginalFavorite
                         || Loader != OriginalLoader || PendingCover != null || RestoreCoverStaged || MatchOverride != OriginalMatchOverride);

    /// <summary>The key used for GAMES.DB/LIBRARY.IDX/ART.PAK lookups and rebuilds: the staged match override when
    /// one is set, else whatever CardScanner's matcher found.</summary>
    public string Key => MatchOverride != "" ? MatchOverride : ScanKey;

    /// <summary>Display name rule (2026-11-23, Satiator Rings' model, mirrors menu/src/title.c om_entry_name): an
    /// explicit override wins -- an inline/batch rename or "Rename to DB title" (TitleOverride, LIBRARY.IDX, per
    /// entry); else GAMES.DB's own title_en, but only when its 0x35 bit0 says it is the user's own title (set by
    /// UserEdits.Apply, re-applied onto GAMES.DB at every Save changes); else, for a single-game folder's one image
    /// (OwnFolder), that folder's own name; else the image's exact file name, extension included. Never automatic
    /// from a non-user GAMES.DB title or the disc's own System ID title. `userEdits` -- the live, not-yet-saved
    /// session edits (USEREDIT.INI) -- is checked before `db`'s own bit0, so an edit shows immediately, before a
    /// save bakes it into GAMES.DB; optional (null: as if none were set) for callers that have no CardLoad at hand.</summary>
    public string DisplayTitle(IReadOnlyDictionary<string, GameRecord> db, IReadOnlyDictionary<string, Formats.UserEditRecord>? userEdits = null)
    {
        if (TitleOverride != "") return TitleOverride;
        if (userEdits != null && Key != "" && userEdits.TryGetValue(Key, out var ue) && ue.Title != "") return ue.Title;
        if (Key != "" && db.TryGetValue(Key, out var rec) && rec.IsUserTitle && rec.TitleEn != "") return rec.TitleEn;
        if (OwnFolder)
        {
            string dir = Folder;
            int i = dir.LastIndexOf('/');
            return i >= 0 ? dir[(i + 1)..] : dir;
        }
        return FileName;
    }

    public string Code => Sid != null && Sid.Product.Trim() != "" ? Sid.Product.Trim() : Key;

    public string RegionText => Sid != null ? Sid.Area.Trim() : AreaFlags != 0 ? RegionFromFlags(AreaFlags) : "";
    static string RegionFromFlags(int flags)
    {
        var s = new StringBuilder();
        foreach (var (c, bit) in new[] { ('J', 1), ('T', 2), ('U', 4), ('E', 8), ('B', 16) }) if ((flags & bit) != 0) s.Append(c);
        return s.ToString();
    }

    public string DiscText => DiscTotal > 1 ? $"{Disc}/{DiscTotal}" : "1/1";

    /// <summary>"no cover" (nothing in ART.PAK or BOX.TGA, no staged cover) or "header problem" (the image's System ID
    /// did not parse).</summary>
    public string? Problem => !HasArt && PendingCover == null ? "no cover" : Sid == null ? "header problem" : null;
}

/// <summary>A LIBRARY.IDX folder, with its staged folder-art edit (coordinator fix round, "custom artwork for
/// folders"): a game folder's FOLDER.PNG/.JPG/.TGA (SPEC §5.2 Folder art; CardBuilder.FolderArtNames), keyed in
/// ART.PAK by ArtPak.FolderArtKey(Path), disc 0, hero only.</summary>
public sealed class FolderRow
{
    public required string Path;
    public int Parent;
    public bool IsNew;
    /// <summary>A staged "write this as FOLDER.PNG" (replacing any existing FOLDER.*).</summary>
    public Art.RgbaImage? PendingCover;
    /// <summary>A staged "delete the folder's FOLDER.* file" (distinct from a game's Restore cover, which only
    /// discards the staged change: the user asked for Remove folder art to really remove it).</summary>
    public bool RemoveArtStaged;

    public string Name => Path.LastIndexOf('/') is int i and >= 0 ? Path[(i + 1)..] : Path;
    public bool Dirty => !IsNew && (PendingCover != null || RemoveArtStaged);
}

public sealed class CardLoad
{
    public required string Root;
    public byte[] GamesDbBytes = [];
    public GamesDbData Db = new([], [], new Dictionary<string, string>(), 0);
    public byte[]? ArtPak;
    /// <summary>ArtPak parsed once at Load() (null: absent or corrupt), so every row's cover lookup and thumbnail is a
    /// table lookup, not a re-parse.</summary>
    public Formats.ArtPakData? ArtData;
    public List<GameRow> Rows = [];
    public List<FolderRow> Folders = [];
    public string FavsText = "";
    /// <summary>/aether/RECENT.TXT (Formats.PathList, same shape as FAVS.TXT): read-only here -- the menu is the
    /// only writer -- most-recently-played first, for the Card Manager's own "Recently played" view.</summary>
    public List<string> RecentPaths = [];
    public string PerGameText = "";
    /// <summary>Metadata edits (USEREDIT.INI), keyed by GAMES.DB key; UserEdits is live (the details panel edits
    /// here), OriginalUserEdits is the Load()-time snapshot, for the dirty check and the confirmation.</summary>
    public Dictionary<string, Formats.UserEditRecord> UserEdits = new();
    public Dictionary<string, Formats.UserEditRecord> OriginalUserEdits = new();
    public uint Fingerprint;
    /// <summary>Problems view: a .cue's FILE line names a file not present anywhere in its own folder, keyed by the
    /// cue's SD path (CardScanner.Scan's CueMissing).</summary>
    public Dictionary<string, List<string>> CueMissing = new();
    /// <summary>Set when the card has no /aether/GAMES.DB: the window stays read-only (no games to show) until the
    /// card is prepared (Prepare SD Card for Aether).</summary>
    public string? Problem;
    /// <summary>PC backup/restore: the snapshot name a restore was staged from (Backup.CardRestore.Stage), for
    /// Describe()/HasChanges() -- most of a restore merges into the fields above, which already have their own
    /// dirty checks, but this covers a PERGAME.INI-text-only restore that touches no single row's Loader.</summary>
    public string? PendingRestoreFrom;
    /// <summary>PC backup/restore: raw tracked writes a restore staged for files with no staged-edit field of their
    /// own (CHEATS.PAK, the /aether/SAVES tree) -- Apply() writes each one verbatim.</summary>
    public List<(string CardPath, byte[] Data)> PendingRestoreRawFiles = [];
    /// <summary>/aether/CHEATS.PAK (or its .NEW, SPEC §5.15's recovery rule), read-only here: each GAMES.DB key's
    /// count of cheats switched on, for the "N cheats on" pill. Empty when the card has none or it does not read.</summary>
    public Dictionary<string, int> CheatsOn = [];
    /// <summary>The card's CHEATS.PAK as Load() read it (null: none), its records (null: it does not read -- the
    /// cheat editor is then read only, so a user's file is never replaced by a blank, as on the console) and why.</summary>
    public byte[]? CheatPakBytes;
    public Dictionary<string, Formats.CheatRecord>? CheatRecords = [];
    public string? CheatError;
    /// <summary>The cheat editor's staged records, by GAMES.DB key (a record with no cheats left loses its row).</summary>
    public Dictionary<string, Formats.CheatRecord> CheatEdits = [];
    /// <summary>/aether/SETTINGS.INI as Load() read it ("" when absent), the menu settings it gives, and the Settings
    /// window's staged settings (null: unchanged). Written with the menu's own merge at Save changes.</summary>
    public string SettingsText = "";
    public Formats.MenuSettings Settings = new();
    public Formats.MenuSettings? SettingsEdit;
    /// <summary>The per-game options staged in the inspector (saves, cheats, in-game reset, slot), by game id; the
    /// loader stays on GameRow. Merged into PERGAME.INI at Save changes, every other key kept.</summary>
    public Dictionary<string, Formats.PerGameEntry> PerGameEdits = [];
    /// <summary>Themes made with the theme converter, written into /aether/THEMES/&lt;Name&gt;/ at Save changes (a new
    /// folder only: an existing theme is never written over).</summary>
    public List<StagedTheme> PendingThemes = [];
    /// <summary>Every image path the card's own /aether/LIBRARY.IDX lists, with its disc count and GAMES.DB key, as
    /// read at Load() (null: the file is missing or does not read). CardEditSession.LibraryDrift compares it with the
    /// fresh scan in Rows.</summary>
    public Dictionary<string, (int DiscTotal, string Key)>? LibraryPaths;
    /// <summary>The user's disc sets (USEREDIT.INI [DISCSETS], the disc-set editor), live; OriginalDiscSetsText is the
    /// section as Load() read it, for the dirty check (DiscSetOverrides.Write is canonical).</summary>
    public List<DiscSetEdit> DiscSets = [];
    public string OriginalDiscSetsText = "";
    /// <summary>/aether/DISCSET.JNL's steps when an organize was cut part-way (null: none): the next Save changes puts
    /// them back (DiscSetOrganizer.Recovery) before anything else.</summary>
    public List<MoveStep>? PendingRecovery;
    /// <summary>The online buckets (OnlineBuckets): staged moves into, out of and between the bucket folders, written
    /// by Save changes as one more MovePlan beside the disc-set organize, in order.</summary>
    public List<BucketMove> BucketMoves = [];
    /// <summary>Aether Online discs staged to be renamed to their names (OnlineRename), written by Save changes as one
    /// more MovePlan after the online buckets'.</summary>
    public List<Online.OnlineRenameItem> OnlineRenames = [];
    /// <summary>The online buckets: disc images from the PC staged to be copied onto the card at Save changes.</summary>
    public List<PendingAdd> PendingAdds = [];
    /// <summary>Aether Online discs made from the user's images ("Make Aether Online discs"), patched already and
    /// written into AetherOnlineGames/&lt;game&gt;/ at Save changes (ONLINE.IDX then lists them).</summary>
    public List<Online.PendingOnlineDisc> PendingOnlineDiscs = [];
    /// <summary>Online buckets whose FOLDER.PNG is an earlier one the Card Manager wrote (OnlineBuckets.OldFolderArt),
    /// found at Load(): Save changes writes the current art over it. A FOLDER.PNG the user made is never in here.</summary>
    public List<OnlineKind> StaleBucketArt = [];
    /// <summary>Online discs in AetherOnlineGames that ONLINE.IDX does not list (copied in by hand), found at Load():
    /// Save changes lists them (it writes ONLINE.IDX every time). Nothing is written at Load().</summary>
    public List<string> UnlistedOnlineDiscs = [];
    /// <summary>The card folder of an online disc whose room update was cut off (RoomUpdates.Pending): Save changes
    /// finishes it before anything is listed. Nothing is written at Load().</summary>
    public string? PendingRoomUpdate;
    /// <summary>The card's online discs that can take their game's newest lobby in place (RoomUpdates.Find; set by
    /// whoever holds the games list, nothing is written at Load()), and the tick box "Update the lobby on N discs",
    /// on by default: Save changes then updates them, after everything else is saved.</summary>
    public List<Online.RoomUpdate> LobbyUpdates = [];
    public bool UpdateLobby = true;
    /// <summary>"Skip lobby updates", chosen after the card stopped responding in one: until the Card Manager is closed no
    /// lobby is updated and an update that did not finish is left as it is (it is finished in a later session).</summary>
    public bool SkipLobby;
    /// <summary>Card folders of discs a lobby update was refused for (changed since they were made): not counted and
    /// not tried again.</summary>
    public HashSet<string> LobbyRefused = new(StringComparer.Ordinal);
    /// <summary>AetherOnlineGames holds discs but has no folder logo (filled by hand): Save changes adds FOLDER.PNG.</summary>
    public bool OnlineArtMissing;
}

public sealed record StagedTheme(string Name, byte[] ThemeIni, byte[] BgBin);

public sealed class ApplyReport
{
    public readonly List<string> Steps = [];
    public readonly List<string> Stranded = [];
    /// <summary>What the lobby updates did (the tick box at Save changes); null when none were asked for.</summary>
    public Online.RoomRun? Lobby;
}

/// <summary>A card operation was stopped (cancelled, or the confirmed volume changed under it) after some staged
/// edits had already been applied and then rolled back.</summary>
public sealed class ApplyStoppedException(string message, Exception inner) : IOException(message, inner)
{
    /// <summary>The card stopped responding in a lobby update: the line for the player, who is then asked to try again
    /// or to skip lobby updates. Null for every other stop.</summary>
    public string? LobbyStop { get; init; }
}

public static class CardEditSession
{
    /// <summary>Ensures `folders` has a FolderRow for every segment of `path` (root "" always exists at index 0),
    /// creating any missing ancestor first. CardScanner gives a tree node to every real directory EXCEPT one that
    /// holds a single game (or a matching multi-disc set) directly -- it folds that into its parent for LIBRARY.IDX
    /// purposes (SPEC v1 clarification 7; unchanged, not a contract this touches). The Card Manager's own tree
    /// ("mirror the card's real folders") still needs a node for that folder too, so this synthesizes the
    /// ones CardScanner omitted -- UI-only, never written back to LIBRARY.IDX.</summary>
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
        {   // the Aether rename: a card set up before it -- nothing is edited until Update card has moved its folder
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
        // an organize cut off part-way: images sit at their new paths, while FAVS.TXT, USEREDIT.INI and LIBRARY.IDX
        // still name the old ones -- each row is looked up by the path the recovery puts it back to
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
        string userEditText = File.Exists(userEditPath) ? File.ReadAllText(userEditPath, Encoding.UTF8) : "";   // UTF-8: a [MATCH]/[DISCSETS] path may not be ASCII
        var userEdits = Formats.UserEdits.Parse(userEditText);
        var userEditsLive = userEdits.ToDictionary(kv => kv.Key, kv => kv.Value.Clone());
        var userEditsOriginal = userEdits.ToDictionary(kv => kv.Key, kv => kv.Value.Clone());
        var matchByPath = Formats.MatchOverrides.Parse(userEditText);
        var discSets = Formats.DiscSetOverrides.Parse(userEditText);
        string settingsPath = Path.Combine(root, "aether", "SETTINGS.INI");
        string settingsText = File.Exists(settingsPath) ? Encoding.Latin1.GetString(File.ReadAllBytes(settingsPath)) : "";   // one char per byte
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

    /// <summary>Games copied onto (or deleted from, or moved on) the card in Explorer after Aether's game list was
    /// built: the fresh scan's image paths against LIBRARY.IDX's. The console only rescans when the card root's
    /// names change, so a game added inside an existing folder would never show there until the list is rebuilt.
    /// Paths compare exactly (ordinal): CardBuilder writes the scanner's own paths, so a rebuilt card matches. A
    /// multi-disc set counts as one game. Null when the list matches, or when the card has no games and no list.</summary>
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
        // one per single-disc image; a multi-disc set's images (same folder, key and DiscTotal > 1) count once
        static int Games(IEnumerable<(string Path, int DiscTotal, string Key)> images) =>
            images.Select(x => x.DiscTotal > 1 ? "*" + Dir(x.Path) + "*" + x.Key + "*" + x.DiscTotal : x.Path).Distinct(StringComparer.Ordinal).Count();
        static string Plural(int n, string what) => $"{n} {what}{(n == 1 ? "" : "s")}";
    }

    /// <summary>Games on Aether's list (LIBRARY.IDX) that have no ART.PAK cover row though a rebuild would give them one
    /// (`coverable`: a BOX.TGA beside it, or the cover pack's): the menu now writes LIBRARY.IDX itself after a card change
    /// (418efad), so a game it indexed is no "new game" to LibraryDrift, yet has no cover until the next rebuild. A
    /// multi-disc set counts once. `menuIndexed`: LIBRARY.IDX is newer than ART.PAK (the menu rewrote the list since).</summary>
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

    /// <summary>Every GAMES.DB key whose UserEdits record differs from the Load()-time snapshot (added, changed or
    /// cleared back to empty).</summary>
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

    /// <summary>Every live row's path -> staged match-override key (CardScanner's ForcedKeys), for the rebuild and
    /// for writing USEREDIT.INI's [MATCH] section.</summary>
    public static Dictionary<string, string> MatchOverrides(CardLoad load) =>
        load.Rows.Where(r => !r.Removed && r.MatchOverride != "").ToDictionary(r => r.Path, r => r.MatchOverride);

    /// <summary>Every change Save changes will make, for the confirmation (CardWriteGuard adds the drive details).</summary>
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
        if (load.PendingRoomUpdate is string cutOff)       // with lobby updates skipped the save puts that disc back: it is a write into it, and is named
            o.Add(load.SkipLobby ? Online.RoomUpdateText.PlanPutBack(Online.RoomUpdateText.Name(cutOff)) : Online.RoomUpdateText.Plan(Online.RoomUpdateText.Name(cutOff)));
        if (LobbyToUpdate(load) > 0)       // which games, by name: the player agrees to a write into each of them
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

    /// <summary>How many discs this save updates the lobby on: the ones found, while the box is ticked.</summary>
    public static int LobbyToUpdate(CardLoad load) => load.UpdateLobby && !load.SkipLobby ? load.LobbyUpdates.Count(u => !load.LobbyRefused.Contains(u.Folder)) : 0;

    public static bool SettingsChanged(CardLoad load) => load.SettingsEdit != null && !load.SettingsEdit.SameAs(load.Settings);

    /// <summary>A game's per-game options as the inspector shows them: staged, else PERGAME.INI's, else the defaults.</summary>
    public static PerGameEntry PerGameOf(CardLoad load, string id) =>
        load.PerGameEdits.GetValueOrDefault(id) ?? PerGameIni.Get(load.PerGameText, id) ?? new PerGameEntry { Id = id };

    public static List<string> ChangedPerGame(CardLoad load) =>
        [.. load.PerGameEdits.Where(kv =>
        {
            var was = PerGameIni.Get(load.PerGameText, kv.Key) ?? new PerGameEntry { Id = kv.Key };
            return (kv.Value.Saves, kv.Value.Slot, kv.Value.Cheats, kv.Value.Igr) != (was.Saves, was.Slot, was.Cheats, was.Igr);
        }).Select(kv => kv.Key)];

    /// <summary>The cheat editor's games whose staged record differs from the card's.</summary>
    public static List<string> ChangedCheatKeys(CardLoad load) =>
        [.. load.CheatEdits.Where(kv => !SameCheats(kv.Value, load.CheatRecords?.GetValueOrDefault(kv.Key))).Select(kv => kv.Key)];

    static bool SameCheats(Formats.CheatRecord a, Formats.CheatRecord? b) =>
        b == null ? a.Cheats.Count == 0 : Formats.CheatPak.EncodeRecord(a).AsSpan().SequenceEqual(Formats.CheatPak.EncodeRecord(b));

    /// <summary>A game's cheats as the editor shows them: the staged record, else the card's, else none.</summary>
    public static Formats.CheatRecord CheatsOf(CardLoad load, string key) =>
        load.CheatEdits.GetValueOrDefault(key) ?? load.CheatRecords?.GetValueOrDefault(key) ?? Formats.CheatEditor.Empty();

    public static bool DiscSetsChanged(CardLoad load) => Formats.DiscSetOverrides.Write(load.DiscSets) != load.OriginalDiscSetsText;

    /// <summary>A disc-set change, a staged organize or set cover, or an interrupted organize to put back.</summary>
    public static bool DiscSetsDirty(CardLoad load) =>
        DiscSetsChanged(load) || load.DiscSets.Any(s => s.HasStagedWork) || load.PendingRecovery != null;

    /// <summary>The organize plans this save runs, each checked against the card and against the others' destinations.</summary>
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

    /// <summary>Every plan of moves this save runs: the disc-set organizes, then the online buckets' moves (one plan),
    /// each checked against the card and against the others' destinations.</summary>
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

    /// <summary>True when this save moves anything on the card (a disc-set organize or the online buckets).</summary>
    public static bool Moves(CardLoad load) => load.DiscSets.Any(s => s.Organize && !s.Split) || load.BucketMoves.Count > 0 || OnlineRenamesToRun(load).Count > 0;

    /// <summary>The staged online renames Save changes runs: a game with an update staged too is left to the update,
    /// which writes its disc under its name itself (its old folder set aside, BOX.TGA kept).</summary>
    public static List<Online.OnlineRenameItem> OnlineRenamesToRun(CardLoad load) =>
        [.. load.OnlineRenames.Where(r => !load.PendingOnlineDiscs.Any(d => d.Replaces != null &&
                                          string.Equals(d.Replaces.Trim('/'), r.OldFolder, StringComparison.OrdinalIgnoreCase)))];

    /// <param name="meter">detailed progress: the moves, the covers and settings, the rebuild. Every step can be
    /// cancelled: a cancel undoes whatever this save had written.</param>
    public static ApplyReport Apply(Saves.CardFs fs, CardLoad load, uint date, Action<string>? progress, CancellationToken token,
                                    Art.CoverPackData? coverPack = null, ProgressMeter? meter = null, Online.OnlineGames? onlineGames = null,
                                    Func<byte[]?>? diagnostics = null, Func<Online.RoomProgram, byte[]?>? roomFile = null)
    {
        var report = new ApplyReport();
        var undo = new List<Action>();
        var replacedAside = new List<string>();     // updated online discs' old folders, deleted once the save is done
        // a room update that was cut off is finished before anything else: until it is, its disc reads as no online
        // disc and would be un-listed (it cannot be undone, and need not be: it only completes that disc)
        fs.Verify();
        string? unfinishedGame = (load.PendingRoomUpdate ?? Online.RoomUpdates.Pending(fs.Root)) is string unfinishedIn ? Online.RoomUpdateText.Name(unfinishedIn) : null;
        if (load.SkipLobby)
        {
            // "Skip lobby updates": the disc of an update that did not finish is put back to the old one; on a card that
            // still does not take the writes it is left as it is, with what is kept for it (PreSaveChecks refuses a
            // save that would move games meanwhile), for a later save or session
            if (File.Exists(fs.Host(Online.RoomUpdates.JournalSdPath)))
            {
                // "as it was" is said only of a disc that was put back and read back; a file that was cut while it was
                // written (no disc was touched) is cleared without a line
                var back = Online.RoomUpdates.TryPutBack(fs, why => About.AppLog.Write("lobby update: " + why));
                if (back != Online.RoomUpdates.PutBackResult.Failed) load.PendingRoomUpdate = null;
                if (back == Online.RoomUpdates.PutBackResult.Done) report.Steps.Add(Online.RoomUpdateText.PutBack(unfinishedGame));
                else if (back == Online.RoomUpdates.PutBackResult.Failed) report.Steps.Add(Online.RoomUpdateText.StillUnfinished(unfinishedGame));
            }
        }
        else
            try { if (Online.RoomUpdates.ResumePending(fs) is string resumed) report.Steps.Add(resumed); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException && e is not CardChangedException)
            {
                // the disc could not be finished (the card does not take or give back what is written): it is put back
                // to the old one, and nothing else is written; when it cannot be put back either, the journal stays
                // for the next try. The player is asked to try again or to skip lobby updates
                bool back = Online.RoomUpdates.PutBackPending(fs, why => About.AppLog.Write("lobby update: " + why), written: true);
                if (back) load.PendingRoomUpdate = null;
                string said = back ? Online.RoomUpdateText.CardStopped : Online.RoomUpdateText.CutOffFailed;
                throw new ApplyStoppedException(About.AppLog.Say($"Save changes stopped: {said}", $"Save changes stopped: {said} ({e.Message})"), e)
                { LobbyStop = Online.RoomUpdateText.StoppedLine(0, back ? null : unfinishedGame ?? "") };
            }
        var plans = new List<MovePlan>();
        bool journalOurs = false;
        // a plan's own record of where an image goes wins (a renamed disc's .cue: its old file is set aside as .cue.bak)
        string Map(string p) { foreach (var pl in plans) p = pl.Images.TryGetValue(p, out var q) ? q : pl.Remap(p); return Updated(p); }
        // an updated online disc takes the place of the one it replaces: its title, favourite and place in Recently played
        string Updated(string p)
        {
            foreach (var d in load.PendingOnlineDiscs)
                if (d.Replaces?.Trim('/') is { Length: > 0 } was && p.StartsWith(was, StringComparison.OrdinalIgnoreCase))
                {
                    if (p.Length == was.Length) return d.To;
                    if (p[was.Length] == '/' && p.IndexOf('/', was.Length + 1) < 0 && p.EndsWith(".cue", StringComparison.OrdinalIgnoreCase))
                        return d.To + "/" + Path.GetFileName(d.To) + ".cue";
                }
            return p;
        }
        try
        {
            // Disc sets first: an interrupted organize put back, or this save's organizes, each a plan of renames on
            // the card. The journal reaches the card before the first move and goes after the last write, so a cut
            // anywhere in between leaves it for the next save to undo (DiscSetOrganizer.Recovery).
            var organize = load.DiscSets.Where(s => s.Organize && !s.Split).ToList();
            if (load.PendingRecovery != null)
            {
                if (Moves(load)) throw new IOException("an earlier organize was cut off: save once to put it back, then organize again");
                var rec = DiscSetOrganizer.Recovery(fs.Root, load.PendingRecovery);
                plans.Add(rec);
                meter?.Step("Putting back an interrupted organize", rec.Moves);
                DiscSetOrganizer.Execute(fs, rec, undo, progress, token, meter);
                report.Steps.Add($"PUT BACK: {rec.Moves} item(s) an interrupted organize had moved");
            }
            else if (Moves(load))
            {
                // a journal this session did not read (an earlier save that could not undo every move): never
                // replaced, it is the only record of those moves -- reopen the card to put them back first
                if (DiscSetOrganizer.ReadJournal(fs.Root) != null)
                    throw new IOException($"an earlier organize was not finished: reopen the card and save once to put it back");
                var todo = MovePlans(fs.Root, load);
                if (todo.FirstOrDefault(p => !p.Ok) is MovePlan bad)
                    throw new IOException($"move {bad.SetName}: {string.Join("; ", bad.Errors)}");
                // files a plan's moves put in place (a renamed disc's new .cue, as .cue.tmp), then each file such a
                // plan moves read (size, md5) for the check after the moves; all before the journal
                foreach (var (path, data) in todo.SelectMany(p => p.PreWrites))
                {
                    token.ThrowIfCancellationRequested();
                    fs.Verify();
                    string host = fs.Host("/" + path);
                    undo.Add(() => { try { File.Delete(host); } catch (IOException) { } });
                    fs.WriteReplace("/" + path, data);
                }
                var verify = todo.Where(p => p.VerifyMd5 && p.Steps.Count > 0).Select(p => Online.OnlineRename.Snapshot(fs.Root, p)).ToList();
                if (todo.Any(p => p.Steps.Count > 0))
                {
                    token.ThrowIfCancellationRequested();
                    fs.Verify();
                    fs.WriteReplace("/" + DiscSetOrganizer.Journal, Encoding.UTF8.GetBytes(DiscSetOrganizer.JournalText(todo)));
                    journalOurs = true;
                }
                meter?.Step("Moving files on the card", todo.Sum(p => p.Moves));
                foreach (var plan in todo)
                {
                    plans.Add(plan);
                    DiscSetOrganizer.Execute(fs, plan, undo, progress, token, meter);
                    report.Steps.Add(plan.SetFolder != "" ? $"ORGANIZED: {plan.SetName} in /{plan.SetFolder} ({plan.Moves} move(s))"
                                                          : $"MOVED: {plan.SetName} ({plan.Moves} move(s))");
                }
                foreach (var snap in verify)
                {
                    token.ThrowIfCancellationRequested();
                    Online.OnlineRename.Verify(fs.Root, snap);
                }
                if (verify.Count > 0) report.Steps.Add($"VERIFIED: {verify.Sum(v => v.Count)} moved file(s)");
                // the set's new folder is its row in the menu: with no art of its own and no set cover chosen, it takes
                // a copy of its first disc's BOX.TGA as FOLDER.TGA (a small file; the discs keep their own covers)
                foreach (var plan in todo.Where(p => p.Steps.Count > 0 && p.SetFolder != ""))
                {
                    var set = organize.FirstOrDefault(s => s.Name == plan.SetName);
                    if (set == null || set.Cover != null) continue;
                    string dir = fs.Host("/" + plan.SetFolder);
                    if (Directory.EnumerateFiles(dir).Any(f => CardBuilder.FolderArtNames.Contains(Path.GetFileName(f).ToUpperInvariant()))) continue;
                    var lead = set.Members.Where(m => m.Disc >= 1).OrderBy(m => m.Disc).ThenBy(m => m.Alt).FirstOrDefault();
                    if (lead == null) continue;
                    string img = Map(lead.Path);
                    string box = fs.Host("/" + (img.LastIndexOf('/') is int i and >= 0 ? img[..i] + "/" : "") + "BOX.TGA");
                    string dest = Path.Combine(dir, "FOLDER.TGA");
                    if (!File.Exists(box) || File.Exists(dest)) continue;
                    fs.Verify();
                    File.WriteAllBytes(dest, File.ReadAllBytes(box));
                    undo.Add(() => { try { File.Delete(dest); } catch (IOException) { } });
                    report.Steps.Add($"FOLDER ART: /{plan.SetFolder} (its first disc's cover)");
                }
            }

            // the online buckets' adds: disc images copied from the PC into new folders (never over an existing name),
            // each copied file and made folder undone on a failure or a cancel
            if (load.PendingAdds.Count > 0)
            {
                meter?.Step("Copying disc images onto the card", load.PendingAdds.Count);
                foreach (var add in load.PendingAdds)
                {
                    token.ThrowIfCancellationRequested();
                    fs.Verify();
                    if (!fs.Absent("/" + add.To)) throw new IOException($"/{add.To} already exists on the card: nothing is copied onto it");
                    var made = new List<string>();
                    for (string d = add.To; d != "" && fs.Absent("/" + d); d = d.LastIndexOf('/') is int i and >= 0 ? d[..i] : "") made.Insert(0, d);
                    foreach (var d in made)
                    {
                        fs.MkDir("/" + d);
                        string host = fs.Host("/" + d);
                        undo.Add(() => { try { if (!Directory.EnumerateFileSystemEntries(host).Any()) Directory.Delete(host); } catch (IOException) { } });
                    }
                    foreach (var f in OnlineBuckets.AddFiles(add.Source))
                    {
                        token.ThrowIfCancellationRequested();
                        fs.Verify();
                        string dest = Path.Combine(fs.Host("/" + add.To), Path.GetFileName(f));
                        undo.Add(() => { try { File.Delete(dest); } catch (IOException) { } });
                        CopyFile(f, dest, token);
                    }
                    report.Steps.Add($"ADDED: /{add.To}");
                    progress?.Invoke($"ADDED: /{add.To}");
                    meter?.Done(add.To);
                }
            }
            // Aether Online discs made from the user's images: each into its new folder, undone on any failure
            if (load.PendingOnlineDiscs.Count > 0)
            {
                meter?.Step("Writing Aether Online discs", load.PendingOnlineDiscs.Count);
                foreach (var d in load.PendingOnlineDiscs)
                {
                    token.ThrowIfCancellationRequested();
                    var written = new List<string>();
                    undo.Add(() => Online.OnlinePatcher.Unwrite(written));
                    if (Online.OnlinePatcher.WriteDisc(fs, d, written, token, n => { report.Steps.Add($"NOTE: {n}"); progress?.Invoke($"NOTE: {n}"); }) is string aside)
                    {   // an update: the old disc comes back if the save is undone, and goes once the save is done
                        string old = fs.Host("/" + d.Replaces);
                        undo.Add(() => { Online.OnlinePatcher.Unwrite(written); try { Online.OnlinePatcher.PutBack(aside, old); } catch (IOException) { } });
                        replacedAside.Add(aside);
                    }
                    report.Steps.Add($"ONLINE DISC: /{d.To}");
                    progress?.Invoke($"ONLINE DISC: /{d.To}");
                    meter?.Done(d.To);
                }
            }
            // a bucket folder this save filled gets its folder art when it has none yet (made now, or made by hand)
            foreach (var bucket in new[] { OnlineKind.Classic, OnlineKind.AetherOnline, OnlineKind.Homebrew })
            {
                string top = OnlineBuckets.RootOf(bucket);
                bool touched = load.BucketMoves.Any(m => OnlineBuckets.BucketOf(m.To) == bucket || string.Equals(m.To, top, StringComparison.OrdinalIgnoreCase)) || load.PendingAdds.Any(a => OnlineBuckets.BucketOf(a.To) == bucket)
                               || (bucket == OnlineKind.AetherOnline && (load.PendingOnlineDiscs.Count > 0 || load.OnlineArtMissing));
                string dir = fs.Host("/" + top);
                if (!Directory.Exists(dir)) continue;
                if (load.StaleBucketArt.Contains(bucket))
                {
                    // ours, out of date (checked again now: never over a logo the user put there since)
                    if (!OnlineBuckets.StaleFolderArt(fs.Root).Contains(bucket)) continue;
                    fs.Verify();
                    string png = Directory.EnumerateFiles(dir).First(f => string.Equals(Path.GetFileName(f), "FOLDER.PNG", StringComparison.OrdinalIgnoreCase));
                    byte[] prev = File.ReadAllBytes(png);
                    File.WriteAllBytes(png, OnlineBuckets.FolderArt(bucket));
                    undo.Add(() => { try { File.WriteAllBytes(png, prev); } catch (IOException) { } });
                    report.Steps.Add($"FOLDER ART: /{top} (updated)");
                    continue;
                }
                if (!touched) continue;
                if (Directory.EnumerateFiles(dir).Any(f => CardBuilder.FolderArtNames.Contains(Path.GetFileName(f).ToUpperInvariant()))) continue;
                fs.Verify();
                string dest = Path.Combine(dir, "FOLDER.PNG");
                File.WriteAllBytes(dest, OnlineBuckets.FolderArt(bucket));
                undo.Add(() => { try { File.Delete(dest); } catch (IOException) { } });
                report.Steps.Add($"FOLDER ART: /{top}");
            }

            meter?.Step("Writing covers and settings");
            // A set's one cover: BOX.TGA in each of its discs' own folders (where they are after the moves), and the
            // organized set folder's FOLDER.PNG (its row in the menu). A disc sharing its folder is skipped, as a
            // single game's cover is (the UI offers a set cover only when every disc has its own folder).
            foreach (var set in load.DiscSets.Where(s => s.Cover != null && !s.Split))
            {
                token.ThrowIfCancellationRequested();
                foreach (var m in set.Members)
                {
                    string img = Map(m.Path);
                    if (!File.Exists(fs.Host("/" + img)) || !DiscSetOrganizer.OwnFolder(fs.Root, img)) { report.Steps.Add($"SET COVER skipped: {img} shares its folder"); continue; }
                    fs.Verify();
                    string dest = fs.Host("/" + (img.LastIndexOf('/') is int i and >= 0 ? img[..i] + "/" : "") + "BOX.TGA");
                    byte[]? prev = File.Exists(dest) ? File.ReadAllBytes(dest) : null;
                    File.WriteAllBytes(dest, TgaEncoder.Encode(set.Cover!));
                    undo.Add(() => { try { if (prev != null) File.WriteAllBytes(dest, prev); else File.Delete(dest); } catch (IOException) { } });
                }
                if (plans.FirstOrDefault(p => p.SetName == set.Name && p.SetFolder != "") is MovePlan sp)
                    WriteFolderArt(fs, sp.SetFolder, set.Cover!, undo);
                report.Steps.Add($"SET COVER: {set.Name}");
                progress?.Invoke($"SET COVER: {set.Name}");
            }

            // Final review I1: never for a loose game (shares its folder with other things, or sits at the card
            // root, so BOX.TGA there belongs to that folder, not to this one game). The UI already gates this at
            // the button (MainWindow.ChooseCover/MissingCoverCandidates); this is the last line of defense against
            // ever overwriting a shared or root cover from here. Map: the folder after this save's moves.
            foreach (var row in load.Rows.Where(r => !r.Removed && r.OwnFolder && (r.PendingCover != null || r.RestoreCoverStaged)))
            {
                token.ThrowIfCancellationRequested();
                fs.Verify();
                string folder = Map(row.Folder);
                string box = (folder == "" ? "" : folder + "/") + "BOX.TGA";
                string dest = fs.Host("/" + box);
                bool existed = File.Exists(dest);
                byte[]? prev = existed ? File.ReadAllBytes(dest) : null;
                if (row.PendingCover != null)
                {
                    File.WriteAllBytes(dest, TgaEncoder.Encode(row.PendingCover));
                    undo.Add(() => { try { if (prev != null) File.WriteAllBytes(dest, prev); else File.Delete(dest); } catch (IOException) { } });
                    row.HasBox = true;
                }
                // RestoreCoverStaged with no PendingCover: nothing on disk to undo (the on-disk BOX.TGA, if any, was
                // never touched -- "Restore cover" only discards this session's pending change).
                report.Steps.Add($"COVER: {row.Path}");
                progress?.Invoke($"COVER: {row.Path}");
            }
            foreach (var folder in load.Folders.Where(f => f.PendingCover != null || f.RemoveArtStaged))
            {
                token.ThrowIfCancellationRequested();
                fs.Verify();
                string dir = fs.Host("/" + Map(folder.Path));
                var existing = Directory.Exists(dir)
                    ? Directory.EnumerateFiles(dir).Where(p => CardBuilder.FolderArtNames.Contains(Path.GetFileName(p).ToUpperInvariant())).ToList()
                    : [];
                var backups = existing.Select(p => (Path: p, Bytes: File.ReadAllBytes(p))).ToList();
                foreach (var p in existing) File.Delete(p);
                string? written = null;
                if (folder.PendingCover != null)
                {
                    Directory.CreateDirectory(dir);
                    written = Path.Combine(dir, "FOLDER.PNG");
                    File.WriteAllBytes(written, CoverEncoder.EncodePng(folder.PendingCover));
                }
                string? capturedWritten = written;
                undo.Add(() =>
                {
                    try
                    {
                        if (capturedWritten != null && File.Exists(capturedWritten)) File.Delete(capturedWritten);
                        foreach (var (p, b) in backups) File.WriteAllBytes(p, b);
                    }
                    catch (IOException) { }
                });
                report.Steps.Add($"FOLDER ART: {folder.Path}");
                progress?.Invoke($"FOLDER ART: {folder.Path}");
            }

            void WriteTracked(string sdPath, byte[] data)
            {
                meter?.Item(sdPath.TrimStart('/'));
                string host = fs.Host(sdPath);
                byte[]? prev = File.Exists(host) ? File.ReadAllBytes(host) : null;
                fs.WriteReplace(sdPath, data);
                undo.Add(() => { try { if (prev != null) File.WriteAllBytes(host, prev); else File.Delete(host); } catch (IOException) { } });
            }

            // PC backup restore: raw tracked writes for files with no staged-edit field of their
            // own (CHEATS.PAK, /aether/SAVES/*) -- "/menu.bin" is refused even if it somehow got in here, belt and
            // braces alongside Backup.CardRestore's own refusal to ever queue it.
            foreach (var (cardPath, data) in load.PendingRestoreRawFiles)
            {
                if (cardPath.Equals("/menu.bin", StringComparison.OrdinalIgnoreCase)) continue;
                token.ThrowIfCancellationRequested();
                fs.Verify();
                string? dir = cardPath.LastIndexOf('/') is int i and > 0 ? cardPath[..i] : null;
                if (dir != null) fs.MkDir(dir);        // a restored save's folder may not exist yet (a fresh card)
                WriteTracked(cardPath, data);
                report.Steps.Add($"RESTORED: {cardPath}");
                progress?.Invoke($"RESTORED: {cardPath}");
            }

            // the cheat editor: the whole CHEATS.PAK rewritten with the edited games' records (the PC writer's layout,
            // its build date kept), only when one changed -- as the console's editor saves
            if (ChangedCheatKeys(load).Count > 0)
            {
                if (load.CheatRecords == null) throw new IOException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the card's cheats could not be read, so they cannot be changed", $"/aether/CHEATS.PAK does not read ({load.CheatError}): its cheats are read only"));
                if (load.PendingRestoreRawFiles.Any(f => f.CardPath.Equals("/aether/CHEATS.PAK", StringComparison.OrdinalIgnoreCase)))
                    throw new IOException("a restore of the cheats is waiting: save it first, then edit the cheats");
                token.ThrowIfCancellationRequested();
                fs.Verify();
                // the console's own editor may have saved since the card was opened: never write over its edits
                var now = Formats.CheatPak.ReadCardCopy(Path.Combine(fs.Root, "aether"));
                if (!(now ?? []).AsSpan().SequenceEqual(load.CheatPakBytes ?? []))
                    throw new IOException("the cheats changed on the card since it was opened (the console's cheat editor?): refresh the card, then edit the cheats again");
                var recs = new Dictionary<string, Formats.CheatRecord>(load.CheatRecords);
                foreach (var (k, r) in load.CheatEdits) recs[k] = r;
                uint pakDate = load.CheatPakBytes != null ? Formats.CommonHeader.Unpack(load.CheatPakBytes).BuildDate : Formats.CheatPak.PakDate;
                WriteTracked("/aether/CHEATS.PAK", Formats.CheatPak.Write(recs, pakDate));
                report.Steps.Add("cheats");
            }

            token.ThrowIfCancellationRequested();
            fs.Verify();
            var favPaths = load.Rows.Where(r => !r.Removed && r.Favorite).Select(r => Map(r.Path)).Distinct();
            WriteTracked("/aether/FAVS.TXT", PathList.Write(favPaths, PathList.FavsMax));
            report.Steps.Add("favorites");
            // moved games stay in Recently played (the menu's own file: only the moved lines change)
            if (load.RecentPaths.Any(p => Map(p) != p))
            {
                WriteTracked("/aether/RECENT.TXT", PathList.Write(load.RecentPaths.Select(Map), PathList.RecentMax));
                report.Steps.Add("recently played");
            }

            // a change keeps the section's other keys (the menu's title, saves, slot, cheats, in-game reset choices)
            string perGame = load.PerGameText;
            foreach (var row in load.Rows.Where(r => !r.Removed && r.GameIdIni != "" && r.Loader != r.OriginalLoader))
            {
                var g = PerGameIni.Get(perGame, row.GameIdIni) ?? new PerGameEntry { Id = row.GameIdIni };
                g.Loader = row.Loader;
                perGame = PerGameIni.Put(perGame, g);
            }
            foreach (var id in ChangedPerGame(load))
            {
                var e = load.PerGameEdits[id];
                var g = PerGameIni.Get(perGame, id) ?? new PerGameEntry { Id = id };
                (g.Saves, g.Slot, g.Cheats, g.Igr) = (e.Saves, e.Slot, e.Cheats, e.Igr);
                perGame = PerGameIni.Put(perGame, g);
            }
            if (Encoding.ASCII.GetByteCount(perGame) > PerGameIni.MaxBytes)
                throw new IOException(global::VibeMenuCardManager.Core.About.AppLog.Say($"too many games have their own settings for the card to hold: nothing was written for the loader changes", $"PERGAME.INI would be over {PerGameIni.MaxBytes} B: nothing was written for the loader changes"));
            WriteTracked("/aether/PERGAME.INI", Encoding.ASCII.GetBytes(perGame));
            report.Steps.Add("per-game options");

            foreach (var th in load.PendingThemes)
            {
                token.ThrowIfCancellationRequested();
                fs.Verify();
                string dir = "/aether/THEMES/" + th.Name;
                if (!fs.Absent(dir)) throw new IOException($"a theme called {th.Name} is already on the card: give the new one another name");
                fs.MkDir(dir);
                undo.Add(() => { try { if (!Directory.EnumerateFileSystemEntries(fs.Host(dir)).Any()) Directory.Delete(fs.Host(dir)); } catch (IOException) { } });
                WriteTracked(dir + "/BG.BIN", th.BgBin);
                WriteTracked(dir + "/THEME.INI", th.ThemeIni);
                report.Steps.Add($"THEME: {th.Name}");
            }

            if (SettingsChanged(load))
            {
                token.ThrowIfCancellationRequested();
                fs.Verify();
                // the menu's own merge, over the file as it is now on the card (the console may have saved since)
                string now = File.Exists(fs.Host("/aether/SETTINGS.INI")) ? Encoding.Latin1.GetString(File.ReadAllBytes(fs.Host("/aether/SETTINGS.INI"))) : "";
                if (now != load.SettingsText && !Formats.MenuSettings.Parse(now).SameAs(load.Settings))
                    throw new IOException("the menu's settings changed on the card since it was opened: refresh the card, then change them again");
                string merged;
                try { merged = load.SettingsEdit!.Merge(now); }
                catch (Formats.FormatException e) { throw new IOException(e.Message, e); }
                WriteTracked("/aether/SETTINGS.INI", Encoding.Latin1.GetBytes(merged));
                report.Steps.Add("settings");
            }

            token.ThrowIfCancellationRequested();
            fs.Verify();
            // two rows can be one disc on a card cut part-way through a rename (its old and new .cue): one line each
            var matchOverrides = MatchOverrides(load).GroupBy(kv => Map(kv.Key)).ToDictionary(g => g.Key, g => g.First().Value);
            var discSets = Formats.DiscSetOverrides.Remap(load.DiscSets, Map);
            string userEditText = Formats.UserEdits.Write(load.UserEdits) + Formats.MatchOverrides.Write(matchOverrides) +
                                  Formats.DiscSetOverrides.Write(discSets);
            if (Encoding.UTF8.GetByteCount(userEditText) > Formats.UserEdits.CombinedMaxBytes)
                throw new IOException(global::VibeMenuCardManager.Core.About.AppLog.Say($"too many game edits for the card to hold: nothing was written for the game detail, match and disc set changes", $"USEREDIT.INI would be over {Formats.UserEdits.CombinedMaxBytes} B: nothing was written for the metadata/match/disc set changes"));
            WriteTracked("/aether/USEREDIT.INI", Encoding.UTF8.GetBytes(userEditText));
            report.Steps.Add("game edits");

            token.ThrowIfCancellationRequested();
            fs.Verify();
            meter?.Step("Rebuilding Aether's game list and covers", 0);
            var overrides = load.Rows.Where(r => !r.Removed).GroupBy(r => Map(r.Path))
                                .ToDictionary(g => g.Key, g => g.Select(r => r.TitleOverride).FirstOrDefault(o => o != "") ?? "");
            var rb = CardRebuilder.Run(load.Root, date, load.GamesDbBytes, load.ArtPak, overrides, load.UserEdits, matchOverrides, coverPack,
                                       discSets.Count > 0 ? discSets : null);
            WriteTracked("/aether/GAMES.DB", rb.GamesDb);
            token.ThrowIfCancellationRequested();
            WriteTracked("/aether/LIBRARY.IDX", rb.LibraryIdx);
            token.ThrowIfCancellationRequested();
            WriteTracked("/aether/ART.PAK", rb.ArtPak);
            report.Steps.Add("game list and covers rebuilt");

            // the Aether Online Diagnostics Tool on every card (DiagnosticsDisc), before the index that lists it
            token.ThrowIfCancellationRequested();
            report.Steps.AddRange(Online.DiagnosticsDisc.Ensure(fs, (diagnostics ?? Online.DiagnosticsDisc.Current)(), WriteTracked));

            // the menu's Online rooms list (OnlineIndex), as a card build writes it: none when no online discs
            token.ThrowIfCancellationRequested();
            fs.Verify();
            if (OnlineIndex.Build(fs.Root, onlineGames) is byte[] online)
            {
                WriteTracked(OnlineIndex.SdPath, online);
                report.Steps.Add("online games list");
            }
            else if (!fs.Absent(OnlineIndex.SdPath))
            {
                string host = fs.Host(OnlineIndex.SdPath);
                byte[] prev = File.ReadAllBytes(host);
                fs.Delete(OnlineIndex.SdPath);
                undo.Add(() => { try { File.WriteAllBytes(host, prev); } catch (IOException) { } });
                report.Steps.Add("online games list removed (no online games)");
            }
            // the same discs' manifest for switchboard's lab mode (OnlineManifest): a refusal removes an older one
            // (never a manifest of discs no longer there; one that still describes the card is kept, R11 #20 item 9) and is reported, never failing the save
            byte[]? man = null;
            string? manRefused = null;
            // ONLINE.MD5 keeps the md5s already read, so only new or changed Track 01s are read; it is kept whatever the
            // save does (each md5 is checked against its file's size and time), and a failure to write it fails nothing
            var md5s = OnlineManifest.LoadCache(fs);
            try { man = OnlineManifest.Build(fs.Root, DateTime.UtcNow, cache: md5s, rooms: onlineGames?.RoomGames, bodies: Online.BodyMd5s.Kept()); }
            catch (OnlineManifestException e) { manRefused = e.Message; }
            // refused, or no disc this build's games list knows (a rebuild's ids are new): an older file that still
            // describes the card is kept (OnlineManifest.Write, onlineman.py the same). Looked at before ONLINE.MD5 is
            // written, so the md5s this reads are kept for the next save
            bool keep = man == null && !fs.Absent(OnlineManifest.SdPath) &&
                        OnlineManifest.Describes(fs.Root, fs.ReadAll(OnlineManifest.SdPath), md5s);
            try { OnlineManifest.SaveCache(fs, md5s); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            { About.AppLog.Write($"Save changes: {OnlineManifest.CacheName} not written: {e.Message}"); }
            if (man != null)
            {
                // unchanged but for its time: left as it is
                if (!OnlineManifest.Same(fs.Absent(OnlineManifest.SdPath) ? null : fs.ReadAll(OnlineManifest.SdPath), man))
                {
                    WriteTracked(OnlineManifest.SdPath, man);
                    About.AppLog.Write("Save changes: " + OnlineManifest.Name + " written");
                }
            }
            else
            {
                if (!keep && !fs.Absent(OnlineManifest.SdPath))
                {
                    string host = fs.Host(OnlineManifest.SdPath);
                    byte[] prev = File.ReadAllBytes(host);
                    fs.Delete(OnlineManifest.SdPath);
                    undo.Add(() => { try { File.WriteAllBytes(host, prev); } catch (IOException) { } });
                    if (manRefused == null) About.AppLog.Write("Save changes: " + OnlineManifest.Name + " removed (no switchboard discs)");
                }
                if (manRefused != null) About.AppLog.Write($"Save changes: {OnlineManifest.Name} not written: {manRefused}");
            }

            // the moves are final: the journal goes last (a failure to remove it undoes the whole save, never leaving
            // a journal that would move a finished organize back)
            if (journalOurs || load.PendingRecovery != null) File.Delete(fs.Host("/" + DiscSetOrganizer.Journal));
            foreach (var aside in replacedAside)        // the save is done: an update's old disc goes (else the next write clears it)
                try { Directory.Delete(aside, recursive: true); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
            // the tick box "Update the lobby on N discs", last: everything above is saved and stays saved whatever
            // happens here (nothing of it is undone or cancelled from this point); each disc on its own, the discs as
            // the card has them now, and the card's online lists written again after them
            if (LobbyToUpdate(load) > 0 && onlineGames != null && roomFile != null)
            {
                meter?.Step("Updating the lobby on the card's online discs", 0, canCancel: false);
                report.Lobby = Online.RoomUpdates.RunWithSave(fs, onlineGames, roomFile, (game, i, n) =>
                {
                    string line = Online.RoomUpdateText.Progress(game, i, n);
                    progress?.Invoke(line);
                    meter?.Item(line);
                }, load.LobbyRefused);
                report.Steps.AddRange(Online.RoomUpdates.Lines(report.Lobby));
                foreach (string rawLine in report.Lobby.Log) About.AppLog.Write("lobby update: " + rawLine);       // the raw errors: the log only
            }
            return report;
        }
        catch (OperationCanceledException)
        {
            Rollback(undo, report);
            DropJournal(fs, journalOurs, report);
            throw;
        }
        catch (Exception e)
        {
            Rollback(undo, report);
            DropJournal(fs, journalOurs, report);
            throw new ApplyStoppedException($"Save changes stopped ({e.Message}); every staged edit before the rebuild was undone." +
                (report.Stranded.Count > 0 ? $" Could NOT undo: {string.Join("; ", report.Stranded)}" : ""), e);
        }
    }

    /// <summary>A copy that checks the token between blocks and flushes to the device before it returns; its size is
    /// checked against the source's.</summary>
    static void CopyFile(string from, string to, CancellationToken token)
    {
        using (var src = new FileStream(from, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20))
        using (var dst = new FileStream(to, FileMode.CreateNew, FileAccess.Write, FileShare.None, 1 << 20, FileOptions.WriteThrough))
        {
            var buf = new byte[1 << 20];
            int n;
            while ((n = src.Read(buf, 0, buf.Length)) > 0)
            {
                token.ThrowIfCancellationRequested();
                dst.Write(buf, 0, n);
            }
            dst.Flush(flushToDisk: true);
        }
        if (new FileInfo(to).Length != new FileInfo(from).Length) throw new IOException($"the copy of {from} is short");
    }

    /// <summary>This save's journal goes once every move is back; it stays (for the next save) when one could not be.</summary>
    static void DropJournal(Saves.CardFs fs, bool ours, ApplyReport report)
    {
        if (!ours || report.Stranded.Count > 0) return;
        try { File.Delete(fs.Host("/" + DiscSetOrganizer.Journal)); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { report.Stranded.Add($"the note of the unfinished organize could not be removed ({e.Message})"); }
    }

    /// <summary>FOLDER.PNG for `folder`, any FOLDER.* there backed up and removed first; undone on a failure.</summary>
    static void WriteFolderArt(Saves.CardFs fs, string folder, Art.RgbaImage img, List<Action> undo)
    {
        fs.Verify();
        string dir = fs.Host("/" + folder);
        var existing = Directory.EnumerateFiles(dir).Where(p => CardBuilder.FolderArtNames.Contains(Path.GetFileName(p).ToUpperInvariant())).ToList();
        var backups = existing.Select(p => (Path: p, Bytes: File.ReadAllBytes(p))).ToList();
        foreach (var p in existing) File.Delete(p);
        string written = Path.Combine(dir, "FOLDER.PNG");
        File.WriteAllBytes(written, CoverEncoder.EncodePng(img));
        undo.Add(() =>
        {
            try { if (File.Exists(written)) File.Delete(written); foreach (var (p, b) in backups) File.WriteAllBytes(p, b); }
            catch (IOException) { }
        });
    }

    static void Rollback(List<Action> undo, ApplyReport report)
    {
        for (int i = undo.Count - 1; i >= 0; i--)
            try { undo[i](); } catch (Exception e) { report.Stranded.Add(e.Message); }
    }
}
