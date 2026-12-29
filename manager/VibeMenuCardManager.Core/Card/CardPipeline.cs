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
        var missing = ReleaseRequired.Where(f => !File.Exists(Path.Combine(release, f))).ToList();
        if (compat && !File.Exists(Path.Combine(release, "compat", "loader_compat.json"))) missing.Add("compat/loader_compat.json");
        return missing;
    }

    public static BuildOptions BuildOptionsFor(PipelineOptions options)
    {
        string ReleaseFile(string f) => Path.Combine(options.Release, f);
        var japaneseTitles = JsonDocument.Parse(File.ReadAllText(ReleaseFile("jp_titles.json"))).RootElement.EnumerateObject()
                             .ToDictionary(x => x.Name, x => x.Value.GetString() ?? "");
        string? Optional(string f) => File.Exists(ReleaseFile(f)) ? ReleaseFile(f) : null;
        return new BuildOptions(File.ReadAllBytes(ReleaseFile("GAMES.DB")), japaneseTitles, options.CoversZip, options.FontPath,
            options.ArtCache != null ? new RemoteArt(options.ArtCache, options.Download) : null, options.FolderArt, options.ArtPrefer, options.Compat,
            Optional("compat/loader_compat.json"), Optional("compat/controller_compat.json"), Optional("compat/save_tools.json"),
            OnlineGames: options.OnlineGames);
    }

    public enum MenuPairState { NotInstalled, Current, Mismatched }

    /// <summary>Whether the card's menu and LAUNCHER.BIN are exactly this release's, and why not. The two must come from
    /// one build: they refuse each other otherwise.</summary>
    public static (MenuPairState State, string? Reason) MenuPair(string card, string release)
    {
        if (MenuImage.Active(card) is not string active) return (MenuPairState.NotInstalled, null);
        string image = Path.Combine(card, active.Replace('/', Path.DirectorySeparatorChar)), launcher = Path.Combine(card, "aether", "LAUNCHER.BIN");
        static string Sha(string p) => Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(p)));
        if (!File.Exists(launcher)) return (MenuPairState.Mismatched, "the card's Aether files are incomplete");
        bool imageSame = Sha(image) == Sha(Path.Combine(release, "autoboot.iso"));
        bool launcherSame = Sha(launcher) == Sha(Path.Combine(release, "LAUNCHER.BIN"));
        if (imageSame && launcherSame) return DataAge(card, release) is string old ? (MenuPairState.Mismatched, old) : (MenuPairState.Current, null);
        return (MenuPairState.Mismatched, imageSame ? "the card's Aether files do not match each other"
                                          : launcherSame ? "the card's Aether files do not match each other"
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
                                     CancellationToken cancel = default, Func<string, long>? freeSpace = null) =>
        new CardPipelineRun(card, p, date, confirmedIdentity, stamp, migrations, meter, cancel, freeSpace ?? FreeSpace).Run();

    /// <summary>The card's free space; long.MaxValue when unknown, so that it never blocks.</summary>
    public static long FreeSpace(string card)
    {
        try { return new DriveInfo(Path.GetPathRoot(Path.GetFullPath(card)) is { Length: > 0 } r ? r : card).AvailableFreeSpace; }
        catch (Exception e) when (e is IOException or ArgumentException or UnauthorizedAccessException) { return long.MaxValue; }
    }
}
