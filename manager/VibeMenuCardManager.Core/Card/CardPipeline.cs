// Aether Card Manager, GPL-3.0-or-later.
// "Build a card" end to end (design spec §11 M4: an empty SD card becomes a working card): CardBuilder reads
// the card and builds LIBRARY.IDX, GAMES.DB and ART.PAK into a staging folder (never on the card), then the Installer
// puts /autoboot.iso and /aether/ on the card through its stage/commit/undo transaction, never touching /menu.bin
// and backing up the old /autoboot.iso first -- both pinned to the volume the user confirmed (CardWriteGuard).
//
// The release folder (what an Aether release ships, laid out as tools/m3_release.sh's build/release plus the DB):
//   autoboot.iso  LAUNCHER.BIN  VRTILES.BIN  GAMES.DB  jp_titles.json      required
//   LOADBG.BIN  BGM.MUS  THEMES/<name>/THEME.INI (+ BG.BIN)               optional
//   compat/loader_compat.json, compat/controller_compat.json, compat/save_tools.json   the GAMES.DB compat rows
using System.Text.Json;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Install;

namespace VibeMenuCardManager.Core.Card;

public sealed record PipelineOptions(string Release, string? CoversZip = null, string? ArtCache = null, bool Download = false,
                                     IReadOnlyDictionary<string, string>? FolderArt = null, IReadOnlyDictionary<string, string>? ArtPrefer = null,
                                     bool Compat = true, string? FontPath = null, string? CoverPack = null,
                                     Online.OnlineGames? OnlineGames = null, Func<byte[]?>? Diagnostics = null,
                                     MenuMode? Mode = null, bool RestoreOtherMenu = false, string? MenuBin = null,
                                     string? MenuBinSha256 = null);

/// <param name="Mode">where Aether's image goes (MenuImage): null keeps the card's mode (Main on a card without Aether).</param>
/// <param name="RestoreOtherMenu">with OtherMenu: put the user's other menu back as /autoboot.iso (InstallSources).</param>
/// <param name="MenuBin">the verified official menu.bin (Install.OfficialMenu), written only when the card has none.</param>
/// <param name="Migrations">what each CardMigrations step of an in-place upgrade did (empty on a fresh card).</param>
/// <param name="Folder">the Aether rename's move of a pre-rename /vibemenu to /aether (Moved false: nothing to move).</param>
/// <param name="Online">the lines written to /aether/ONLINE.IDX (OnlineIndex; empty: no online discs, no file).</param>
public sealed record PipelineReport(BuildResult Build, InstallReport Install, IReadOnlyList<string>? Migrations = null,
                                    FolderMigrationReport? Folder = null, IReadOnlyList<string>? Online = null);

public static class CardPipeline
{
    public static readonly string[] ReleaseRequired = ["autoboot.iso", "LAUNCHER.BIN", "VRTILES.BIN", "GAMES.DB", "jp_titles.json"];

    /// <summary>The release folder's missing required files (empty = complete).</summary>
    public static List<string> CheckRelease(string release, bool compat)
    {
        var o = ReleaseRequired.Where(f => !File.Exists(Path.Combine(release, f))).ToList();
        if (compat && !File.Exists(Path.Combine(release, "compat", "loader_compat.json"))) o.Add("compat/loader_compat.json");
        return o;
    }

    public static BuildOptions BuildOptionsFor(PipelineOptions p)
    {
        string R(string f) => Path.Combine(p.Release, f);
        var jp = JsonDocument.Parse(File.ReadAllText(R("jp_titles.json"))).RootElement.EnumerateObject()
                             .ToDictionary(x => x.Name, x => x.Value.GetString() ?? "");
        string? Opt(string f) => File.Exists(R(f)) ? R(f) : null;
        return new BuildOptions(File.ReadAllBytes(R("GAMES.DB")), jp, p.CoversZip, p.FontPath,
            p.ArtCache != null ? new RemoteArt(p.ArtCache, p.Download) : null, p.FolderArt, p.ArtPrefer, p.Compat,
            Opt("compat/loader_compat.json"), Opt("compat/controller_compat.json"), Opt("compat/save_tools.json"),
            OnlineGames: p.OnlineGames);
    }

    public enum MenuPairState { NotInstalled, Current, Mismatched }

    /// <summary>Whether the card's menu and LAUNCHER.BIN are the release's own pair (hand-off block v3+: a menu and a
    /// launcher from different builds refuse each other's block): NotInstalled when the card has no Aether
    /// image (MenuImage.Active: /aether/Aether.iso, else /autoboot.iso); Current when both files are byte-identical to the release's; else Mismatched, with the reason --
    /// Prepare then offers the update, which always installs both together.</summary>
    public static (MenuPairState State, string? Reason) MenuPair(string card, string release)
    {
        if (MenuImage.Active(card) is not string active) return (MenuPairState.NotInstalled, null);
        string iso = Path.Combine(card, active.Replace('/', Path.DirectorySeparatorChar)), lnc = Path.Combine(card, "aether", "LAUNCHER.BIN");
        static string Sha(string p) => Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(p)));
        if (!File.Exists(lnc)) return (MenuPairState.Mismatched, "the card's Aether files are incomplete");
        bool isoSame = Sha(iso) == Sha(Path.Combine(release, "autoboot.iso"));
        bool lncSame = Sha(lnc) == Sha(Path.Combine(release, "LAUNCHER.BIN"));
        if (isoSame && lncSame) return DataAge(card, release) is string old ? (MenuPairState.Mismatched, old) : (MenuPairState.Current, null);
        return (MenuPairState.Mismatched, isoSame ? "the card's Aether files do not match each other"
                                          : lncSame ? "the card's Aether files do not match each other"
                                          : "the card's Aether files differ from this version's");
    }

    /// <summary>Why the card's /aether/GAMES.DB is older than the release's (fewer records, or an older build date) --
    /// the user's card after a matcher or data update kept "Not in database" for games the release knows -- else null.</summary>
    public static string? DataAge(string card, string release)
    {
        try
        {
            var haveBytes = File.ReadAllBytes(Path.Combine(card, "aether", "GAMES.DB"));
            if (GamesDb.FileVersion(haveBytes) != GamesDb.Version)   // SPEC §5.3.1: the menu shows no game info from it
                return "the card's game database is an old format the menu no longer reads";
            var have = GamesDb.Read(haveBytes);
            var ship = GamesDb.Read(File.ReadAllBytes(Path.Combine(release, "GAMES.DB")));
            if (have.Records.Count < ship.Records.Count || have.BuildDate < ship.BuildDate)
                return $"the card's game database ({have.Records.Count} games) is older than this version's ({ship.Records.Count} games)";
            return null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or Formats.FormatException)
        {
            return "the card's game database is missing or damaged";
        }
    }

    /// <summary>Build the card's data, then install it with the menu. confirmedIdentity: the volume the user confirmed
    /// (null only for tests that pass no guard). date: the build date written into the files.
    /// The Aether rename: on a card from before it (/vibemenu alone) everything is built and staged first, then the folder
    /// is backed up and moved to /aether (CardFolderMigration), then the install runs; if anything fails after the move
    /// while the card's menu is still the VibeMenu one, the folder goes back to /vibemenu (on the confirmed card only).
    /// Both folders: refused before anything is written.</summary>
    public static PipelineReport Run(string card, PipelineOptions p, uint date, string? confirmedIdentity, string? stamp = null,
                                     IReadOnlyList<CardMigration>? migrations = null, ProgressMeter? meter = null,
                                     CancellationToken cancel = default, Func<string, long>? freeSpace = null)
    {
        // an in-place upgrade: the version the card had before, for the migration steps run after the install
        string iso = Path.Combine(card, "autoboot.iso");                 // MoveBack's: a pre-rename card's VibeMenu image
        string? now = MenuImage.Active(card) is string a ? Path.Combine(card, a.Replace('/', Path.DirectorySeparatorChar)) : null;
        string? installed = now != null && ReleaseAssembler.BuildOf(now).Build is string b ? Update.AppVersion.Parse(b) : null;
        var mode = p.Mode ?? MenuImage.Mode(card) ?? MenuMode.Main;      // an update keeps the card's mode
        var missing = CheckRelease(p.Release, p.Compat);
        if (missing.Count > 0) throw new InstallException($"the release folder {p.Release} is missing: {string.Join(", ", missing)}");
        // never an old VibeMenu release on a renamed card: its menu reads /vibemenu, which the move takes away
        if (Disc.SystemIdReader.ReadImage(Path.Combine(p.Release, "autoboot.iso")) is not { } rel || !rel.Title.StartsWith("AETHER", StringComparison.Ordinal))
            throw new InstallException($"{Path.Combine(p.Release, "autoboot.iso")} is not an Aether menu image; nothing was written");
        var state = CardFolderMigration.Detect(card);
        if (state == CardFolderState.Both) throw new InstallException(CardFolderMigration.BothMessage(card));
        string folderNow = state == CardFolderState.Old ? CardPaths.OldFolder : CardPaths.Folder;

        // the bundled COVERS.PAK (p.CoverPack, else covers/COVERS.PAK next to the exe when it is there): a matched game
        // with no BOX.TGA and no zip cover gets the pack's, so the menu shows the covers the Card Manager shows
        string? packPath = p.CoverPack ?? (File.Exists(Art.CoverPack.DefaultPath()) ? Art.CoverPack.DefaultPath() : null);
        using var pack = packPath != null ? Art.CoverPack.Open(packPath) : null;
        // the card's own USEREDIT.INI (as omsat.cardbuild applies it): its [MATCH] keys, its metadata edits and its user
        // records survive a Prepare/update the same as a Save changes, never dropped by the release's newer GAMES.DB
        string ue = Path.Combine(card, folderNow, "USEREDIT.INI");
        string ueText = File.Exists(ue) ? File.ReadAllText(ue, System.Text.Encoding.UTF8) : "";
        var edits = UserEdits.Parse(ueText);
        var forced = Formats.MatchOverrides.Parse(ueText);
        var sets = Formats.DiscSetOverrides.Parse(ueText);   // the user's disc sets keep their set bits through an update
        meter?.Step("Reading the card and building Aether's game list and covers", 0, canCancel: true);
        var build = CardBuilder.Build(card, date, BuildOptionsFor(p) with { CoverPack = pack, ForcedKeys = forced.Count > 0 ? forced : null,
                                                                            DiscSets = sets.Count > 0 ? sets : null });
        if (edits.Count > 0)
        {
            var gdb = GamesDb.Read(build.GamesDb);
            var genres = UserEdits.ApplyAll(gdb.Records, gdb.Genres, edits);
            build = build with { GamesDb = GamesDb.Write(gdb.Records, genres, gdb.Aliases, gdb.BuildDate) };
        }
        if (build.Report["check_errors"] is System.Text.Json.Nodes.JsonObject { Count: > 0 } errs)
            throw new InstallException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the new game list failed its checks, nothing was installed", $"the built files failed their checks, nothing was installed: {errs.ToJsonString()}"));
        string stage = Path.Combine(Path.GetTempPath(), "vmcm-build-" + Guid.NewGuid().ToString("N"));
        FolderMigrationReport? folder = null;
        try
        {
            CardBuilder.WriteTo(stage, build);
            string R(string f) => Path.Combine(p.Release, f);
            var themes = Directory.Exists(R("THEMES"))
                ? Directory.GetDirectories(R("THEMES")).Where(d => File.Exists(Path.Combine(d, "THEME.INI"))).ToDictionary(d => Path.GetFileName(d)!, d => d)
                : new Dictionary<string, string>();
            var src = new InstallSources(R("autoboot.iso"), R("LAUNCHER.BIN"), stage, R("VRTILES.BIN"),
                File.Exists(R("LOADBG.BIN")) ? R("LOADBG.BIN") : null, File.Exists(R("BGM.MUS")) ? R("BGM.MUS") : null, themes,
                File.Exists(R("CHEATS.PAK")) ? R("CHEATS.PAK") : null, mode, p.RestoreOtherMenu, p.MenuBin, p.MenuBinSha256);
            // before anything is written: room for it all, and nothing it replaces open elsewhere (what to do, if not)
            meter?.Step("Checking free space and files", 0, canCancel: true);
            src = Music.MusicCard.ForInstall(src, card, (freeSpace ?? FreeSpace)(card));   // the menu music from this PC, when the card lacks it
            var problems = Installer.PreCheck(card, src, (freeSpace ?? FreeSpace)(card));
            if (problems.Count > 0) throw new InstallException("Nothing was written. " + string.Join(" ", problems));
            if (cancel.IsCancellationRequested) throw new InstallException("cancelled: nothing was written");
            string cardName = state == CardFolderState.Old ? Backup.CardBackup.CardFolderName(CardTarget.Inspect(card)) : "";
            folder = CardFolderMigration.Migrate(card, confirmedIdentity, cardName, DateTime.UtcNow);
            InstallReport inst;
            try { inst = Installer.Install(card, src, stamp, confirmedIdentity, meter, cancel); }
            catch (Exception e) when (folder.Moved)
            {
                string back = e.Message.Contains("rollback incomplete", StringComparison.Ordinal)
                    ? $"/{CardPaths.Folder} left in place (the stranded files above are named there)" : MoveBack(card, iso, confirmedIdentity);
                throw new InstallException($"{e.Message}; {back}; the PC backup of /{CardPaths.OldFolder} is " +
                                           $"{folder.BackupDir}. Run Update card again", e);
            }
            // the card's online/ discs for the menu's Online rooms (OnlineIndex): written once the install is in, and
            // never undoing it -- a failure here is a warning, and the next build writes the file again
            try { Online.DiagnosticsDisc.Ensure(new Saves.CardFs(card, confirmedIdentity), (p.Diagnostics ?? Online.DiagnosticsDisc.Current)()); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException or CardChangedException)
            { inst.Warnings.Add($"{Online.DiagnosticsDisc.Name} was not written ({e.Message}): the next build puts it on the card"); }
            List<string> online = [];
            try { online = OnlineIndex.Write(card, confirmedIdentity, p.OnlineGames); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException or CardChangedException)
            { inst.Warnings.Add($"the Online games list was not written ({e.Message}): the menu's Online rooms list no games until the next update"); }
            // the same discs' manifest for switchboard's lab mode (OnlineManifest); a refusal is a warning too
            try { OnlineManifest.Write(card, confirmedIdentity, rooms: p.OnlineGames?.RoomGames, bodies: Online.BodyMd5s.Kept()); }
            catch (Exception e) when (e is OnlineManifestException or IOException or UnauthorizedAccessException or CardChangedException)
            { About.AppLog.Write($"Card build: {OnlineManifest.SdPath} was not written: {e.Message}"); }
            string target = ReleaseAssembler.BuildOf(R("autoboot.iso")).Build is string nb ? Update.AppVersion.Parse(nb) ?? About.Credits.Version : About.Credits.Version;
            return new PipelineReport(build, inst, CardMigrations.Run(card, installed, target, migrations), folder, online);
        }
        finally
        {
            try { Directory.Delete(stage, recursive: true); } catch (IOException) { } catch (UnauthorizedAccessException) { }
        }
    }

    /// <summary>The card volume's free space; long.MaxValue when it cannot be read (the check never blocks on that).</summary>
    public static long FreeSpace(string card)
    {
        try { return new DriveInfo(Path.GetPathRoot(Path.GetFullPath(card)) is { Length: > 0 } r ? r : card).AvailableFreeSpace; }
        catch (Exception e) when (e is IOException or ArgumentException or UnauthorizedAccessException) { return long.MaxValue; }
    }

    /// <summary>After a move and a failed install: /aether goes back to /vibemenu only while the card still boots the
    /// VibeMenu menu (the install changed no menu file: Installer's own undo, or it never started) and only on the volume
    /// the user confirmed. Otherwise it stays, and the message says so.</summary>
    static string MoveBack(string card, string iso, string? confirmedIdentity)
    {
        try { CardFolderMigration.VerifyVolume(card, confirmedIdentity); }
        catch (CardChangedException e) { return $"/{CardPaths.Folder} NOT moved back: {e.Message}"; }
        if (!(File.Exists(iso) && Disc.SystemIdReader.ReadImage(iso) is { } t && t.Title.StartsWith("VIBEMENU", StringComparison.Ordinal)))
            return $"/{CardPaths.Folder} left in place (the card no longer starts the older menu)";
        if (CardFolderMigration.Detect(card) != CardFolderState.New) return global::VibeMenuCardManager.Core.About.AppLog.Say($"/{CardPaths.Folder} not moved back", $"/{CardPaths.Folder} not moved back (state now {CardFolderMigration.Detect(card)})");
        try
        {
            Directory.Move(Path.Combine(card, CardPaths.Folder), Path.Combine(card, CardPaths.OldFolder));
            return $"/{CardPaths.Folder} moved back to /{CardPaths.OldFolder}";
        }
        catch (Exception m) when (m is IOException or UnauthorizedAccessException)
        {
            return $"/{CardPaths.Folder} could NOT be moved back to /{CardPaths.OldFolder} ({m.Message})";
        }
    }
}
