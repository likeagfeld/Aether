// Aether Card Manager, GPL-3.0-or-later.
// An opened card and the edits staged on it: nothing here touches the card until Save changes (CardSave).
using System.Text;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Core.Card;

/// <summary>One disc in LIBRARY.IDX with its staged edits. Path stays the scanned one until the card is opened again.</summary>
public sealed class GameRow
{
    public required string Path;
    public required string OriginalPath;
    /// <summary>The database key the scan found; "" when none. Callers use Key.</summary>
    public string ScanKey = "";
    public int Disc = 1, DiscTotal = 1, AreaFlags = 0, FolderId = 0;
    public bool HasBox;
    /// <summary>True when the card itself has a cover for this game. Covers this program could add do not count: the menu
    /// does not show them yet.</summary>
    public bool HasArt;
    /// <summary>True when the game has its folder to itself: one image and no subfolder.</summary>
    public bool OwnFolder;
    public SystemId? Sid;
    public string GameIdIni = "";
    /// <summary>A rename of this disc only. The title of the game's entry, for all its discs, is UserEditRecord.Title.</summary>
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
    /// <summary>The database key the player chose for this disc; "" when none. Kept by path in USEREDIT.INI, since an
    /// unmatched game has no key.</summary>
    public string MatchOverride = "";
    public string OriginalMatchOverride = "";

    public string Folder => Path.LastIndexOf('/') is int i and >= 0 ? Path[..i] : "";
    public string FileName => Path.LastIndexOf('/') is int i and >= 0 ? Path[(i + 1)..] : Path;

    public bool Dirty => !IsNew && !Removed && (TitleOverride != OriginalTitleOverride || Favorite != OriginalFavorite
                         || Loader != OriginalLoader || PendingCover != null || RestoreCoverStaged || MatchOverride != OriginalMatchOverride);

    /// <summary>The key to look the game up by: the player's choice, else the scan's.</summary>
    public string Key => MatchOverride != "" ? MatchOverride : ScanKey;

    /// <summary>The name the menu shows, by the same rule as menu/src/title.c: a rename, the player's own title, the game's
    /// own folder, then the file name. The database's title is never used by itself. `userEdits` holds the edits not saved
    /// yet.</summary>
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

    /// <summary>"no cover", "header problem" (the disc's header cannot be read), or null.</summary>
    public string? Problem => !HasArt && PendingCover == null ? "no cover" : Sid == null ? "header problem" : null;
}

/// <summary>A folder in LIBRARY.IDX, with its staged art.</summary>
public sealed class FolderRow
{
    public required string Path;
    public int Parent;
    public bool IsNew;
    /// <summary>The picture to write as FOLDER.PNG, in place of any FOLDER.* there.</summary>
    public Art.RgbaImage? PendingCover;
    /// <summary>Delete the folder's FOLDER.* file; not the same as dropping a staged picture.</summary>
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
    /// <summary>ART.PAK, parsed once; null when it is missing or damaged.</summary>
    public Formats.ArtPakData? ArtData;
    public List<GameRow> Rows = [];
    public List<FolderRow> Folders = [];
    public string FavsText = "";
    /// <summary>The games in RECENT.TXT, the latest first. Only the menu writes this file.</summary>
    public List<string> RecentPaths = [];
    public string PerGameText = "";
    /// <summary>The player's own entries by database key; the second is as the card was opened, for comparing.</summary>
    public Dictionary<string, Formats.UserEditRecord> UserEdits = new();
    public Dictionary<string, Formats.UserEditRecord> OriginalUserEdits = new();
    public uint Fingerprint;
    /// <summary>The files a .cue names that are not in its folder, by the .cue's path.</summary>
    public Dictionary<string, List<string>> CueMissing = new();
    /// <summary>Why the card has no games to show: it must be prepared first. Null otherwise.</summary>
    public string? Problem;
    /// <summary>The backup a staged restore came from. Needed because a restore can change files that no row shows.</summary>
    public string? PendingRestoreFrom;
    /// <summary>A restore's files that have no edit of their own here (cheats and saves), written as they are.</summary>
    public List<(string CardPath, byte[] Data)> PendingRestoreRawFiles = [];
    /// <summary>The number of cheats that are on, by database key; empty when the card has none or they cannot be read.</summary>
    public Dictionary<string, int> CheatsOn = [];
    /// <summary>The card's CHEATS.PAK as it was read; null when it has none. When it cannot be parsed the editor must not
    /// write, or it would replace the player's cheats.</summary>
    public byte[]? CheatPakBytes;
    public Dictionary<string, Formats.CheatRecord>? CheatRecords = [];
    public string? CheatError;
    /// <summary>The staged cheats by database key; a game left with none loses its record.</summary>
    public Dictionary<string, Formats.CheatRecord> CheatEdits = [];
    /// <summary>SETTINGS.INI as it was read, "" when it is missing.</summary>
    public string SettingsText = "";
    public Formats.MenuSettings Settings = new();
    public Formats.MenuSettings? SettingsEdit;
    /// <summary>The staged launch options by game id. The loader is on GameRow.</summary>
    public Dictionary<string, Formats.PerGameEntry> PerGameEdits = [];
    /// <summary>The staged themes; each goes into a new folder, never over an existing one.</summary>
    public List<StagedTheme> PendingThemes = [];
    /// <summary>The images LIBRARY.IDX listed when the card was opened; null when it is missing or unreadable.</summary>
    public Dictionary<string, (int DiscTotal, string Key)>? LibraryPaths;
    /// <summary>The player's own disc sets; the text is the card's section as it was read, for comparing.</summary>
    public List<DiscSetEdit> DiscSets = [];
    public string OriginalDiscSetsText = "";
    /// <summary>The steps of a save that was cut off while it moved games; the next save puts them back before anything
    /// else. Null when there are none.</summary>
    public List<MoveStep>? PendingRecovery;
    /// <summary>The staged moves into, out of and between the online folders, in order.</summary>
    public List<BucketMove> BucketMoves = [];
    /// <summary>The staged renames of online discs; they run after the moves above.</summary>
    public List<Online.OnlineRenameItem> OnlineRenames = [];
    /// <summary>Images on this PC, staged to be copied to the card.</summary>
    public List<PendingAdd> PendingAdds = [];
    /// <summary>Online discs already patched on this PC, staged to be written to the card.</summary>
    public List<Online.PendingOnlineDisc> PendingOnlineDiscs = [];
    /// <summary>The online folders whose FOLDER.PNG is an older one of ours; a save replaces it. The player's own art is
    /// never in here.</summary>
    public List<OnlineKind> StaleBucketArt = [];
    /// <summary>Online discs copied in by hand, which ONLINE.IDX does not list yet; the next save lists them.</summary>
    public List<string> UnlistedOnlineDiscs = [];
    /// <summary>The folder of a disc whose lobby update was cut off; the next save finishes it first. Null when there is
    /// none.</summary>
    public string? PendingRoomUpdate;
    /// <summary>The discs whose lobby can be updated. UpdateLobby is the tick box; a save updates them after everything
    /// else.</summary>
    public List<Online.RoomUpdate> LobbyUpdates = [];
    public bool UpdateLobby = true;
    /// <summary>The player chose to skip lobby updates for this run of the program, also one that is not finished.</summary>
    public bool SkipLobby;
    /// <summary>The discs a lobby update was refused for; not tried again.</summary>
    public HashSet<string> LobbyRefused = new(StringComparer.Ordinal);
    /// <summary>The folder of online discs has no FOLDER.PNG yet; the next save adds it.</summary>
    public bool OnlineArtMissing;
}

public sealed record StagedTheme(string Name, byte[] ThemeIni, byte[] BgBin);

public sealed class ApplyReport
{
    public readonly List<string> Steps = [];
    public readonly List<string> Stranded = [];
    /// <summary>What the lobby updates did; null when none were asked for.</summary>
    public Online.RoomRun? Lobby;
}

/// <summary>A save was cancelled, or its drive changed, and what it had written was undone.</summary>
public sealed class ApplyStoppedException(string message, Exception inner) : IOException(message, inner)
{
    /// <summary>What to tell the player when the card stopped responding in a lobby update; null for every other stop.</summary>
    public string? LobbyStop { get; init; }
}
