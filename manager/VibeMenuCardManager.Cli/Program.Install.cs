// Aether Card Manager (vmcm), GPL-3.0-or-later.
// vmcm install puts Aether on a card from the files it is given.
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Install;

namespace VibeMenuCardManager.Cli;

public static partial class Program
{
    /// <summary>Tests: another official menu, and HTTP without the network.</summary>
    internal static (OfficialMenu Pin, HttpMessageHandler Http)? OfficialMenuForTests;

    /// <param name="Files">The files and folders given by name: iso, launcher, data, vrtiles, loadbg, music, mode.</param>
    /// <param name="Mode">Null keeps the card's.</param>
    sealed record InstallArgs(Dictionary<string, string> Files, Dictionary<string, string> Themes, MenuMode? Mode,
                              bool AllowFixed, bool RestoreOtherMenu, bool OfficialMenu)
    {
        /// <summary>Null when the arguments are wrong, with the reason printed.</summary>
        public static InstallArgs? Parse(string[] a, TextWriter err)
        {
            var files = new Dictionary<string, string>();
            var themes = new Dictionary<string, string>();
            bool allowFixed = false, restoreOther = false, officialMenu = false;
            for (int i = 2; i < a.Length; i++)
            {
                if (a[i] == "--allow-fixed") { allowFixed = true; continue; }
                if (a[i] == "--restore-other-menu") { restoreOther = true; continue; }
                if (a[i] == "--official-menu") { officialMenu = true; continue; }
                if (i + 1 >= a.Length || !a[i].StartsWith("--", StringComparison.Ordinal)) { err.Write(Usage); return null; }
                if (a[i] == "--theme")
                {
                    int eq = a[i + 1].IndexOf('=');
                    if (eq <= 0) { err.WriteLine($"--theme {a[i + 1]}: give NAME=DIR"); return null; }
                    themes[a[i + 1][..eq]] = a[i + 1][(eq + 1)..];
                }
                else files[a[i][2..]] = a[i + 1];
                i++;
            }
            foreach (var k in new[] { "iso", "launcher", "data", "vrtiles" })
                if (!files.ContainsKey(k)) { err.WriteLine($"install: --{k} is required"); return null; }
            MenuMode? mode = null;
            if (files.TryGetValue("mode", out var ms))
            {
                if (ms == "main") mode = MenuMode.Main;
                else if (ms == "other-menu") mode = MenuMode.OtherMenu;
                else { err.WriteLine($"install: --mode {ms}: give main or other-menu"); return null; }
            }
            return new InstallArgs(files, themes, mode, allowFixed, restoreOther, officialMenu);
        }
    }

    static int InstallVerb(string[] a, TextWriter o, TextWriter err, IReadOnlyList<string>? systemVolumes)
    {
        if (InstallArgs.Parse(a, err) is not { } args) return 2;
        if (Guard(a[1], args.AllowFixed, systemVolumes, err, out int guardCode) is not CardTarget target) return guardCode;
        if (!CheckGamesDb(Path.Combine(args.Files["data"], "GAMES.DB"), err)) return 1;
        // the official menu, only when asked for and missing: downloaded and checked before anything is written
        var pin = OfficialMenuForTests?.Pin ?? OfficialMenu.Pinned;
        string? menuBin = null;
        if (args.OfficialMenu && pin.Kind(target.Root) == MenuBinKind.Missing)
        {
            menuBin = DownloadOfficialMenu(pin, err);
            if (menuBin == null) return 1;
        }
        try
        {
            var report = Installer.Install(a[1], new InstallSources(args.Files["iso"], args.Files["launcher"], args.Files["data"], args.Files["vrtiles"],
                args.Files.GetValueOrDefault("loadbg"), args.Files.GetValueOrDefault("music"), args.Themes,
                Mode: args.Mode ?? MenuImage.Mode(target.Root) ?? MenuMode.Main, RestoreOtherMenu: args.RestoreOtherMenu,
                MenuBin: menuBin, MenuBinSha256: pin.BinSha256), null, target.Volume.Identity);
            PrintInstall(report, o, err);
            return 0;
        }
        catch (InstallException e) { err.WriteLine(e.Message); return 1; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { err.WriteLine($"install failed: {e.Message}"); return 1; }
        finally
        {
            if (menuBin != null) try { File.Delete(menuBin); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        }
    }

    /// <summary>Only a GAMES.DB that a card build filled will do: the raw one would start every disc with CWX, and this
    /// command copies --data as it is. False when it will not, with the reason printed.</summary>
    static bool CheckGamesDb(string gamesDb, TextWriter err)
    {
        if (!File.Exists(gamesDb)) return true;     // the install says that it is missing
        bool filled;
        try { filled = Compat.Filled(File.ReadAllBytes(gamesDb)); }
        catch (Exception e) when (e is Core.Formats.FormatException or ArgumentException or IndexOutOfRangeException)
        { err.WriteLine($"GAMES.DB does not read ({e.Message}): build it for this card with omsat.cardbuild"); return false; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { err.WriteLine($"install failed: {e.Message}"); return false; }
        if (!filled) { err.WriteLine("GAMES.DB has no loader rules: build it for this card with omsat.cardbuild"); return false; }
        if (GamesDb.FileVersion(File.ReadAllBytes(gamesDb)) != GamesDb.Version)   // the menu reads no other version
        { err.WriteLine("GAMES.DB is format version 1, which the menu refuses: build it for this card with omsat.cardbuild"); return false; }
        return true;
    }

    /// <summary>The path of the downloaded and checked menu.bin on this PC; null when that failed, with the reason
    /// printed.</summary>
    static string? DownloadOfficialMenu(OfficialMenu pin, TextWriter err)
    {
        try
        {
            using var http = OfficialMenuForTests is { } f ? new HttpClient(f.Http, disposeHandler: false) : new HttpClient();
            byte[] bin = pin.FetchAsync(http).GetAwaiter().GetResult();
            string file = Path.Combine(Path.GetTempPath(), "aether-menu-" + Guid.NewGuid().ToString("N") + ".bin");
            File.WriteAllBytes(file, bin);
            return file;
        }
        catch (Exception e) when (e is OfficialMenuException or IOException or UnauthorizedAccessException)
        { err.WriteLine($"the official Satiator menu could not be downloaded ({e.Message}): nothing was written"); return null; }
    }

    static void PrintInstall(InstallReport report, TextWriter o, TextWriter err)
    {
        if (report.OldOpenMenuFolder)
            o.WriteLine("note: an old /openmenu/ folder exists on this card -- it is no longer used (Aether now reads /aether/) and was left untouched.");
        foreach (var b in report.Backups) o.WriteLine("backed up: " + b);
        foreach (var w in report.Warnings) err.WriteLine("warning: " + w);
        o.WriteLine("installed: " + string.Join(", ", report.Copied));
        o.WriteLine(report.Image == MenuImage.Alt ? $"image: /{MenuImage.Alt} (Aether starts from your other menu)" : $"image: /{MenuImage.Main} (Aether is your main menu)");
        if (report.Restored != null) o.WriteLine($"restored: your other menu is back at power-on (from {report.Restored})");
        o.WriteLine(report.MenuBinWritten ? "menu.bin: added the official Satiator menu"
                    : report.MenuBinPresent ? "menu.bin: present, unchanged" : "menu.bin: not on this card (--official-menu adds the official one)");
    }
}
