// Aether Card Manager, GPL-3.0-or-later.
// An opened card and the edits staged on it: nothing here touches the card until Save changes (CardSave).
using System.Text;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;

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
