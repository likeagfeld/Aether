// Aether Card Manager, GPL-3.0-or-later.
// The main window: the Tools windows: disc info, themes, menu settings, cheats, the reports.
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Platform.Storage;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>"Disc info…": the selected image's IP.BIN, tracks, files and database entry (DiscInfoWindow).</summary>
    public readonly Button DiscInfoButton = new() { Content = "Disc info…" };
    /// <summary>Tests answer the settings window without showing it: null = cancelled or unchanged.</summary>
    public Func<MainWindow, Core.Formats.MenuSettings, Task<Core.Formats.MenuSettings?>>? SettingsPrompt;
    /// <summary>Tests answer the cheat editor without showing it: null = cancelled or nothing changed.</summary>
    public Func<MainWindow, GameRow, CheatRecord, Task<CheatRecord?>>? CheatsPrompt;

    /// <summary>The Aether version on the open card's autoboot.iso, for the bug report; null with no card.</summary>
    /// <summary>What the feedback form fills in from the open card (read-only): its size, file system, label, free
    /// space and game count, and every game with its title, code, region, path, disc set and Launch Options (loader,
    /// saves, cheats with how many are on, In Game Reset) from GAMES.DB, PERGAME.INI, CHEATS.PAK and LIBRARY.IDX.</summary>
    public FeedbackContext FeedbackContextFor()
    {
        if (Load is not { Problem: null } load) return FeedbackContext.None;
        var live = load.Rows.Where(r => !r.Removed).ToList();
        string card = $"{live.Count} games";
        try
        {
            var di = new DriveInfo(Path.GetPathRoot(Path.GetFullPath(load.Root))!);
            static string Gb(long b) => (b / 1024.0 / 1024.0 / 1024.0).ToString("0.0", System.Globalization.CultureInfo.InvariantCulture) + " GB";
            if (di.IsReady)
                card = $"{Gb(di.TotalSize)} {di.DriveFormat}, label \"{di.VolumeLabel}\", {Gb(di.AvailableFreeSpace)} free, {live.Count} games";
        }
        catch (Exception e) when (e is IOException or ArgumentException or UnauthorizedAccessException) { }
        var db = DbByKey();
        var perGame = Core.Formats.PerGameIni.Parse(load.PerGameText).ToDictionary(g => g.Id);
        var games = live.OrderBy(r => r.DisplayTitle(db, load.UserEdits), StringComparer.OrdinalIgnoreCase).Select(r =>
        {
            db.TryGetValue(r.Key, out var rec);
            var pg = perGame.GetValueOrDefault(r.GameIdIni);
            string loader = r.Loader switch { "jhl" => "JHL", "cwx" => "CWX", _ => $"Auto ({(rec?.LoaderHint == 1 ? "JHL" : "CWX")})" };
            int on = r.Key != "" ? load.CheatsOn.GetValueOrDefault(r.Key) : 0;
            string name = r.DisplayTitle(db, load.UserEdits);
            string details = string.Join("\n", new[]
            {
                $"Title: {(rec?.TitleEn is { Length: > 0 } t ? t : name)}",
                $"Product code: {(r.Code != "" ? r.Code : "none")}, region {RegionLabel(r)} ({(r.RegionText != "" ? r.RegionText : "none")}), GAMES.DB key {(r.Key != "" ? r.Key : "none")}",
                $"File: /{r.Path}",
                $"Disc: {r.DiscText}",
                $"Loader: {loader}",
                $"Saves: {pg?.Saves ?? "default"}, slot {pg?.Slot ?? "0"}",
                $"Cheats: {pg?.Cheats ?? "default"}, {on} on",
                $"In Game Reset: {pg?.Igr ?? "default"}",
            });
            return (name, details);
        }).ToList();
        return new FeedbackContext(card, games, Core.Formats.ConsoleSetup.TryLoad(load.Root));
    }

    /// <summary>The Aether build a report names (Core.Card.AetherBuild): the open card's whole build ("Aether 0.1 007dafb
    /// 2026-11-30 (/autoboot.iso)", DIAG.TXT's when the image has none), else the bundled release's. Never assembles a
    /// release (FindBundledOrAssembledRelease can): only an already-there autoboot.iso is read.</summary>
    public string AetherBuildForReport()
    {
        if (Load is { Root: not "" } l) return AetherBuild.ForCard(l.Root, Core.Formats.ConsoleSetup.TryLoad(l.Root));
        string? iso = new[] { ReleaseOverrideForTests, Path.Combine(AppContext.BaseDirectory, "release"),
                              Path.Combine(Path.GetTempPath(), "vmcm-release-assembled") }
            .Where(d => d != null).Select(d => Path.Combine(d!, "autoboot.iso")).FirstOrDefault(File.Exists);
        return AetherBuild.Bundled(iso);
    }

    // ----- Disc info -----

    /// <summary>Tests read the window's data instead of showing it.</summary>
    public Func<MainWindow, Core.Disc.DiscInfoData, Task>? DiscInfoPrompt;

    public async Task ShowDiscInfo()
    {
        if (SelectedGame is not GameRow row || Load is not { Problem: null }) return;
        var info = Core.Disc.DiscInfo.Read(Load.Root, row.Path, Load.Db, row.Key);
        if (DiscInfoPrompt != null) { await DiscInfoPrompt(this, info); return; }
        await new DiscInfoWindow(info, row.DisplayTitle(DbByKey(), Load.UserEdits)).ShowDialog(this);
    }

    // ----- Theme converter -----

    /// <summary>Tests answer the theme window without showing it: null = cancelled.</summary>
    public Func<MainWindow, IReadOnlyCollection<string>, Task<(StagedTheme Theme, bool UseNow)?>>? ThemePrompt;

    /// <summary>"Make a theme from a picture…": the theme staged for /aether/THEMES (ThemeWindow), and when asked made the
    /// menu's theme (SETTINGS.INI theme=), one Ctrl+Z.</summary>
    public async Task MakeTheme()
    {
        if (!await EnsureCardOpen("add a theme to it") || Load is null) return;
        var taken = new HashSet<string>(StringComparer.OrdinalIgnoreCase) { "saturn", "aether", "vibemenu" };
        string dir = Path.Combine(Load.Root, "aether", "THEMES");
        if (Directory.Exists(dir)) foreach (var d in Directory.GetDirectories(dir)) taken.Add(Path.GetFileName(d)!);
        foreach (var t in Load.PendingThemes) taken.Add(t.Name);
        var r = await (ThemePrompt ?? (async (owner, names) =>
        {
            var w = new ThemeWindow(names, PickCoverFile);
            await w.ShowDialog(owner);
            return w.Result;
        }))(this, taken);
        if (r is not { } res) return;
        Stage();
        Load.PendingThemes.Add(res.Theme);
        if (res.UseNow) Load.SettingsEdit = (Load.SettingsEdit ?? Load.Settings) with { Theme = res.Theme.Name };
        UpdateStatusCounts();
        RefreshUndoRedoMenu();
        Status.Text = $"Staged: the theme {res.Theme.Name}" + (res.UseNow ? ", made the menu's theme" : "") + " (written on Save changes).";
    }

    // ----- Menu settings and per-game options -----

    /// <summary>"Menu settings…": SETTINGS.INI with the menu's own keys and values (SettingsWindow), staged.</summary>
    public async Task EditMenuSettings()
    {
        if (!await EnsureCardOpen("change its menu settings") || Load is null) return;
        var start = Load.SettingsEdit ?? Load.Settings;
        var result = await (SettingsPrompt ?? DefaultSettingsDialog)(this, start);
        if (result == null) return;
        Stage();
        Load.SettingsEdit = result;
        UpdateStatusCounts();
        RefreshUndoRedoMenu();
        Status.Text = "Staged: the menu's settings (written on Save changes).";
    }

    async Task<Core.Formats.MenuSettings?> DefaultSettingsDialog(MainWindow owner, Core.Formats.MenuSettings start)
    {
        // the menu's built-ins and every folder of /aether/THEMES it lists (themes.c: up to 31 chars, not '.'-hidden)
        var themes = new List<string> { "saturn", "aether" };
        string dir = Path.Combine(Load!.Root, "aether", "THEMES");
        if (Directory.Exists(dir))
            themes.AddRange(Directory.GetDirectories(dir).Select(d => Path.GetFileName(d)!)
                .Where(n => n.Length is > 0 and <= 31 && n[0] != '.' && !themes.Contains(n, StringComparer.OrdinalIgnoreCase))
                .Order(StringComparer.OrdinalIgnoreCase));
        themes.AddRange(Load.PendingThemes.Select(t => t.Name).Where(n => !themes.Contains(n, StringComparer.OrdinalIgnoreCase)));   // staged, not saved yet
        var w = new SettingsWindow(start, themes, Load.Db.Genres, MenuImage.Mode(Load.Root) == MenuMode.OtherMenu);
        await w.ShowDialog(owner);
        return w.Result;
    }

    // ----- Saves and cheats -----

    /// <summary>A game's "cheats on" count: its staged record when the cheat editor changed it, else the card's.</summary>
    int CheatsOnFor(string key) =>
        Load == null ? 0 : Load.CheatEdits.TryGetValue(key, out var r) ? r.OnCount : Load.CheatsOn.GetValueOrDefault(key);

    public async Task EditCheats()
    {
        if (SelectedGame is not GameRow row || Load == null || row.Key == "") return;
        if (Load.PendingRestoreRawFiles.Any(f => f.CardPath.Equals("/aether/CHEATS.PAK", StringComparison.OrdinalIgnoreCase)))
        {
            Status.Text = "A restore of the card's cheats is staged: save it (or undo it) before editing cheats.";
            return;
        }
        var start = CardEditSession.CheatsOf(Load, row.Key);
        var result = await (CheatsPrompt ?? DefaultCheatsDialog)(this, row, start);
        if (result == null) return;
        Stage();
        Load.CheatEdits[row.Key] = result;
        RefreshGameList();
        ShowDetails(SelectedGame);
        RefreshUndoRedoMenu();
        Status.Text = $"Staged: cheats of {row.DisplayTitle(DbByKey(), Load.UserEdits)} ({result.OnCount} on), written on Save changes.";
    }

    async Task<CheatRecord?> DefaultCheatsDialog(MainWindow owner, GameRow row, CheatRecord start)
    {
        var w = new CheatsWindow(row.DisplayTitle(DbByKey(), Load!.UserEdits), row.Key, start, Load.CheatRecords == null,
                                 Load.CheatError != null ? $"this card's cheats could not be read ({Load.CheatError})" : null);
        await w.ShowDialog(owner);
        return w.Result;
    }

    // =========================== Card report ===========================

    /// <summary>File > Export report: writes DISCLIST.TXT and DISCLIST.XLSX (title, code, region, disc, folder,
    /// cover yes/no, loader) into a folder the user picks. Read-only: nothing is staged, nothing touches the card.</summary>
    public async Task ExportReport()
    {
        if (!await EnsureCardOpen("export its report")) return;
        var picked = await StorageProvider.OpenFolderPickerAsync(new FolderPickerOpenOptions { Title = "Choose where to save the report" });
        if (picked.Count == 0 || picked[0].TryGetLocalPath() is not string dir) return;
        WriteReport(dir);
    }

    /// <summary>The actual write, separated from the folder picker so tests can call it directly.</summary>
    public void WriteReport(string dir)
    {
        if (Load == null || Load.Problem != null) return;
        var rows = Core.Card.DiscListReport.BuildRows(Load);
        string txtPath = Path.Combine(dir, "DISCLIST.TXT");
        string xlsxPath = Path.Combine(dir, "DISCLIST.XLSX");
        try
        {
            File.WriteAllText(txtPath, Core.Card.DiscListReport.WriteTxt(rows), System.Text.Encoding.UTF8);
            File.WriteAllBytes(xlsxPath, Core.Card.DiscListReport.WriteXlsx(rows));
            Status.Text = $"Wrote the report for {rows.Count} game(s): {txtPath} and {xlsxPath}.";
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            Status.Text = $"Could not write the report: {e.Message}";
        }
    }
}
