// Aether Card Manager, GPL-3.0-or-later.
// Prepares a card from start to end: builds its files on this PC, then installs them with the menu (CardBuilder, Installer).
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

/// <param name="Mode">How Aether starts; null keeps the card's way.</param>
/// <param name="RestoreOtherMenu">Puts the player's other menu back as /autoboot.iso.</param>
/// <param name="MenuBin">The checked official menu.bin, written only when the card has none.</param>
/// <param name="Migrations">What the steps of an update did (CardMigrations).</param>
/// <param name="Folder">The move of the old /vibemenu folder.</param>
/// <param name="Online">The lines written to ONLINE.IDX.</param>
public sealed record PipelineReport(BuildResult Build, InstallReport Install, IReadOnlyList<string>? Migrations = null,
                                    FolderMigrationReport? Folder = null, IReadOnlyList<string>? Online = null);

public static class CardPipeline
{
    public static readonly string[] ReleaseRequired = ["autoboot.iso", "LAUNCHER.BIN", "VRTILES.BIN", "GAMES.DB", "jp_titles.json"];

    /// <summary>The required files the release folder lacks.</summary>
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

    /// <summary>Whether the card's menu and LAUNCHER.BIN are exactly this release's, and why not. The two must come from
    /// one build: they refuse each other otherwise.</summary>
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

    /// <summary>Why the card's GAMES.DB is older than the release's, or null.</summary>
    public static string? DataAge(string card, string release)
    {
        try
        {
            var haveBytes = File.ReadAllBytes(Path.Combine(card, "aether", "GAMES.DB"));
            if (GamesDb.FileVersion(haveBytes) != GamesDb.Version)   // the menu shows no game info from another version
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

    /// <summary>Builds the card's files, then installs them. `confirmedIdentity` is the drive the player confirmed; only
    /// tests pass null. An old /vibemenu folder is moved after the build and before the install, and moved back when the
    /// install fails.</summary>
    public static PipelineReport Run(string card, PipelineOptions p, uint date, string? confirmedIdentity, string? stamp = null,
                                     IReadOnlyList<CardMigration>? migrations = null, ProgressMeter? meter = null,
                                     CancellationToken cancel = default, Func<string, long>? freeSpace = null)
    {
        // the version before the update, for the steps after the install
        string iso = Path.Combine(card, "autoboot.iso");                 // MoveBack looks at this one
        string? now = MenuImage.Active(card) is string a ? Path.Combine(card, a.Replace('/', Path.DirectorySeparatorChar)) : null;
        string? installed = now != null && ReleaseAssembler.BuildOf(now).Build is string b ? Update.AppVersion.Parse(b) : null;
        var mode = p.Mode ?? MenuImage.Mode(card) ?? MenuMode.Main;      // an update keeps the card's way of starting
        var missing = CheckRelease(p.Release, p.Compat);
        if (missing.Count > 0) throw new InstallException($"the release folder {p.Release} is missing: {string.Join(", ", missing)}");
        // an old release's menu reads /vibemenu, which this moves away
        if (Disc.SystemIdReader.ReadImage(Path.Combine(p.Release, "autoboot.iso")) is not { } rel || !rel.Title.StartsWith("AETHER", StringComparison.Ordinal))
            throw new InstallException($"{Path.Combine(p.Release, "autoboot.iso")} is not an Aether menu image; nothing was written");
        var state = CardFolderMigration.Detect(card);
        if (state == CardFolderState.Both) throw new InstallException(CardFolderMigration.BothMessage(card));
        string folderNow = state == CardFolderState.Old ? CardPaths.OldFolder : CardPaths.Folder;

        // the pack gives a matched game without a cover the same one the window shows
        string? packPath = p.CoverPack ?? (File.Exists(Art.CoverPack.DefaultPath()) ? Art.CoverPack.DefaultPath() : null);
        using var pack = packPath != null ? Art.CoverPack.Open(packPath) : null;
        // the player's own entries go into the release's newer GAMES.DB, or they would be lost
        string ue = Path.Combine(card, folderNow, "USEREDIT.INI");
        string ueText = File.Exists(ue) ? File.ReadAllText(ue, System.Text.Encoding.UTF8) : "";
        var edits = UserEdits.Parse(ueText);
        var forced = Formats.MatchOverrides.Parse(ueText);
        var sets = Formats.DiscSetOverrides.Parse(ueText);   // the player's disc sets survive the update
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
            // before any write: is there room, and is nothing in use elsewhere
            meter?.Step("Checking free space and files", 0, canCancel: true);
            src = Music.MusicCard.ForInstall(src, card, (freeSpace ?? FreeSpace)(card));   // the menu music from this PC, when the card has none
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
            // After the install and never undoing it: a failure here is only a warning, and the next build writes the file again.
            try { Online.DiagnosticsDisc.Ensure(new Saves.CardFs(card, confirmedIdentity), (p.Diagnostics ?? Online.DiagnosticsDisc.Current)()); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException or CardChangedException)
            { inst.Warnings.Add($"{Online.DiagnosticsDisc.Name} was not written ({e.Message}): the next build puts it on the card"); }
            List<string> online = [];
            try { online = OnlineIndex.Write(card, confirmedIdentity, p.OnlineGames); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException or CardChangedException)
            { inst.Warnings.Add($"the Online games list was not written ({e.Message}): the menu's Online rooms list no games until the next update"); }
            // the same for the manifest that lab mode reads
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

    /// <summary>The card's free space; long.MaxValue when unknown, so that it never blocks.</summary>
    public static long FreeSpace(string card)
    {
        try { return new DriveInfo(Path.GetPathRoot(Path.GetFullPath(card)) is { Length: > 0 } r ? r : card).AvailableFreeSpace; }
        catch (Exception e) when (e is IOException or ArgumentException or UnauthorizedAccessException) { return long.MaxValue; }
    }

    /// <summary>Moves /aether back after a failed install, but only while the card still starts the old menu and only on
    /// the confirmed drive; else the message says that it stays.</summary>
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
