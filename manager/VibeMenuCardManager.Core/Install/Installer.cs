// Aether Card Manager, GPL-3.0-or-later.
// Installs the menu on a card in one piece: copies everything under other names, then renames, and undoes all of it on a failure.
namespace VibeMenuCardManager.Core.Install;

/// <param name="Cheats">The release's cheats; merged with the card's own.</param>
/// <param name="Mode">Where the menu's image goes.</param>
/// <param name="RestoreOtherMenu">Puts the player's other menu back at /autoboot.iso when that is free.</param>
/// <param name="MenuBin">The official menu.bin; written only when the card has none.</param>
public sealed record InstallSources(string Iso, string Launcher, string DataDir, string VrTiles, string? LoadBg = null,
                                    string? Music = null, IReadOnlyDictionary<string, string>? Themes = null, string? Cheats = null,
                                    Card.MenuMode Mode = Card.MenuMode.Main, bool RestoreOtherMenu = false,
                                    string? MenuBin = null, string? MenuBinSha256 = null);

/// <param name="Warnings">What was left over; the install itself worked.</param>
/// <param name="Image">Where the menu's image went.</param>
/// <param name="Restored">The backup put back as /autoboot.iso, or null.</param>
/// <param name="MenuBinPresent">The card had a menu.bin, which was not touched.</param>
public sealed record InstallReport(List<string> Backups, List<string> Copied, bool MenuBinPresent, bool OldOpenMenuFolder, int Renames,
                                   List<string> Warnings, Formats.CheatMergeReport? Cheats = null, string? Image = null, string? Restored = null,
                                   bool MenuBinWritten = false);

public sealed class InstallException(string message, Exception? inner = null) : Exception(message, inner);

public sealed class Installer
{
    public static readonly string[] DataFiles = ["GAMES.DB", "ART.PAK", "LIBRARY.IDX"];
    // must be the same as OM_TRIP_MARK in menu/app/sd.h
    public const string TripMark = "AETHER.TRP";

    public static readonly string[] ThemeFiles = ["THEME.INI", "BG.BIN"];

    /// <summary>The image's place on the card in a mode.</summary>
    public static string ImagePath(Card.MenuMode mode) => mode == Card.MenuMode.OtherMenu ? Card.MenuImage.Alt : Card.MenuImage.Main;
    public const string StageSuffix = ".omsat-new", HoldSuffix = ".omsat-old";

    /// <summary>Tests: called before every rename and copy, and after the last rename, to make each of them fail.</summary>
    internal Action<string, string>? BeforeRename;
    internal Action<string>? BeforeCopy;
    internal Action? AfterCommit;
    internal Action? BeforeCleanup;

    /// <param name="confirmedIdentity">The drive the player confirmed. It is checked before every copy and rename; on
    /// another one nothing more is touched, not even to undo.</param>
    public static InstallReport Install(string target, InstallSources src, string? stamp = null, string? confirmedIdentity = null,
                                        Card.ProgressMeter? meter = null, CancellationToken cancel = default) =>
        new Installer { ConfirmedIdentity = confirmedIdentity, Meter = meter, Cancel = cancel }.Run(target, src, stamp);

    /// <summary>Reports the progress. Cancel only works while files are copied; the renames always run to the end or are
    /// undone.</summary>
    public Card.ProgressMeter? Meter { get; init; }
    public CancellationToken Cancel { get; init; }

    /// <summary>Every file an install writes, with its source.</summary>
    static List<(string Final, string Source)> Files(InstallSources src, string target)
    {
        var files = new List<(string, string)> { (ImagePath(src.Mode), src.Iso) };
        if (src.MenuBin != null && !File.Exists(Path.Combine(target, "menu.bin"))) files.Add(("menu.bin", src.MenuBin));
        foreach (var n in DataFiles) files.Add(("aether/" + n, Path.Combine(src.DataDir, n)));
        files.Add(("aether/LAUNCHER.BIN", src.Launcher));
        files.Add(("aether/VRTILES.BIN", src.VrTiles));
        if (src.LoadBg != null) files.Add(("aether/LOADBG.BIN", src.LoadBg));
        if (src.Cheats != null) files.Add(("aether/" + Formats.CheatPak.Name, src.Cheats));
        if (src.Music != null) files.Add(("aether/MUSIC/BGM.MUS", src.Music));
        foreach (var (name, dir) in src.Themes ?? new Dictionary<string, string>())
            foreach (var f in ThemeFiles)
                if (File.Exists(Path.Combine(dir, f))) files.Add(($"aether/THEMES/{name}/{f}", Path.Combine(dir, f)));
        return files;
    }

    /// <summary>What stops an install, in words for the player: too little room (old and new files are there together for a
    /// while), or a file in use. Empty means go.</summary>
    public static List<string> PreCheck(string target, InstallSources src, long freeBytes)
    {
        var problems = new List<string>();
        long needed = 0;
        foreach (var (_, source) in Files(src, target)) if (File.Exists(source)) needed += new FileInfo(source).Length;
        long required = needed + Math.Max(1_000_000, needed / 20);
        if (freeBytes < required)
            problems.Add($"Not enough free space: this needs about {required / 1_048_576 + 1} MB on the card and {freeBytes / 1_048_576} MB is free. " +
                         "Make room on the card (move a few games off it to the PC), then try again.");
        // a card with the menu's old folder: its files are still there until the move
        bool oldFolder = !Directory.Exists(Path.Combine(target, Core.Card.CardPaths.Folder)) && Directory.Exists(Path.Combine(target, Core.Card.CardPaths.OldFolder));
        foreach (var (f, _) in Files(src, target))
        {
            string rel = oldFolder && f.StartsWith(Core.Card.CardPaths.Folder + "/", StringComparison.Ordinal) ? Core.Card.CardPaths.OldFolder + f[Core.Card.CardPaths.Folder.Length..] : f;
            string path = Path.Combine(target, rel.Replace('/', Path.DirectorySeparatorChar));
            if (!File.Exists(path)) continue;
            try { using (File.Open(path, FileMode.Open, FileAccess.Read, FileShare.None)) { } }
            catch (UnauthorizedAccessException) { problems.Add($"/{rel} cannot be opened (permissions): check the card is not write-protected, then try again."); }
            catch (IOException) { problems.Add($"/{rel} is open in another program: close it (an emulator, a file preview, a sync or backup tool), then try again."); }
        }
        return problems;
    }

    public string? ConfirmedIdentity { get; init; }
    /// <summary>Deletes one of our temporary files, also a read-only one. Returns the error, or null when it is gone.</summary>
    internal static string? TryDelete(string path)
    {
        for (int attempt = 0; ; attempt++)
        {
            try { File.Delete(path); return null; }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            {
                if (attempt > 0 || !File.Exists(path)) return e.Message;
                try { File.SetAttributes(path, File.GetAttributes(path) & ~FileAttributes.ReadOnly); }
                catch (Exception e2) when (e2 is IOException or UnauthorizedAccessException) { return e2.Message; }
            }
        }
    }

    public InstallReport Run(string target, InstallSources src, string? stamp = null) => new InstallRun(this, target, src, stamp).Run();
}

/// <summary>The header of LAUNCHER.BIN, as in menu/src/handoff.h and tools/omsat/lnchhdr.py.</summary>
public static class LauncherHeader
{
    public const int Hdr = 0x1000, MaxBody = 0x7F000;

    public static (uint BodySize, uint BodyCrc) Parse(byte[] file)
    {
        if (file.Length < Hdr || !file.AsSpan(0, 8).SequenceEqual("OMSATLNC"u8)) throw new FormatException("magic");
        if (Be.Get32(file, 24) != Formats.CommonHeader.Crc32(file.AsSpan(0, 24))) throw new FormatException("header CRC");
        if (Be.Get32(file, 8) != 1 || Be.Get32(file, 12) != 0x00200000) throw new FormatException("version/load");
        uint size = Be.Get32(file, 16);
        if (size == 0 || size > MaxBody || file.Length != Hdr + size) throw new FormatException("size");
        return (size, Be.Get32(file, 20));
    }
}
