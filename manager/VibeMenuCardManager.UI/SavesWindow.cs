// Aether Card Manager, GPL-3.0-or-later.
// Saves on the card (read only) and the Kai/Rings import. SavesWindow lists /aether/SAVES by game -- named by the
// build's matcher, else by the saves' own record names -- with each slot's generations, the current one marked, and
// its alternates and cart-only saves (Core.Saves.SaveBrowser). There is deliberately no copy, move or slot action:
// choosing between save sets stays explicit and manual. ImportWindow is the console's Settings > Import picker on the
// PC: every game with Kai or Rings saves (Core.Saves.ImportScan), ticked; Import takes a PC backup, asks the usual
// card-write confirmation, then runs the console's own import rules (Core.Saves.SaveImporter: add-only, never over a
// .BUP, IMPORT.TXT) with progress and Cancel between files, and shows the console's result counts.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.UI;

public sealed class SavesWindow : Window
{
    readonly MainWindow _owner;
    readonly CardLoad _load;
    public readonly ListBox Folders = new();
    public readonly StackPanel Detail = new() { Spacing = 6 };
    public readonly Button ImportButton = new() { Content = "Import from Kai / Rings…", Classes = { "primary" } };
    public readonly TextBlock Summary = new() { TextWrapping = TextWrapping.Wrap };
    public List<SaveFolder> Shown { get; private set; } = [];

    public SavesWindow(MainWindow owner, CardLoad load)
    {
        _owner = owner; _load = load;
        Title = "Saves on the card";
        Width = 1000; Height = 680; MinWidth = 760; MinHeight = 460;
        AppTheme.ApplyToWindow(this);
        AppTheme.ApplyToList(Folders);
        Folders.ItemTemplate = new Avalonia.Controls.Templates.FuncDataTemplate<SaveFolder>((f, _) => f == null ? new TextBlock() : new StackPanel
        {
            Margin = new Thickness(4, 3),
            Children =
            {
                new TextBlock { Text = f.Title, FontWeight = FontWeight.SemiBold, TextTrimming = TextTrimming.CharacterEllipsis },
                new TextBlock { Text = $"{f.Folder} · {f.Files} save file{(f.Files == 1 ? "" : "s")}" + (f.Named ? "" : " · not in the database"),
                                FontSize = 11, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
            },
        });
        Folders.SelectionChanged += (_, _) => ShowFolder(Folders.SelectedItem as SaveFolder);
        ImportButton.Click += async (_, _) =>
        {
            var w = new ImportWindow(_owner, _load);
            await w.ShowDialog(this);
            Reload();
        };
        var top = new DockPanel { Margin = new Thickness(16, 12) };
        DockPanel.SetDock(ImportButton, Dock.Right);
        top.Children.Add(ImportButton);
        top.Children.Add(new StackPanel { Children =
        {
            new TextBlock { Text = "Saves on the card", FontSize = 18, FontWeight = FontWeight.Bold },
            Summary,
        } });
        var grid = new Grid { ColumnDefinitions = new ColumnDefinitions("340,*"), Margin = new Thickness(16, 0, 16, 16), ColumnSpacing = 12 };
        var right = new ScrollViewer { Content = Detail };
        Grid.SetColumn(right, 1);
        grid.Children.Add(Folders); grid.Children.Add(right);
        var root = new DockPanel();
        DockPanel.SetDock(top, Dock.Top);
        root.Children.Add(top);
        root.Children.Add(grid);
        Content = root;
        Reload();
    }

    public void Reload()
    {
        try { Shown = SaveBrowser.Read(new CardFs(_load.Root), _load.Db); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { Shown = []; Summary.Text = $"The saves could not be read: {e.Message}"; return; }
        Folders.ItemsSource = Shown;
        Summary.Text = $"{Shown.Count} game{(Shown.Count == 1 ? "" : "s")} with saves · read only: choosing between save sets stays yours, by hand on the console";
        if (Shown.Count > 0) Folders.SelectedIndex = 0; else ShowFolder(null);
    }

    static TextBlock T(string s, double size = 13, bool bold = false, string? color = null) =>
        new TextBlock { Text = s, FontSize = size, FontWeight = bold ? FontWeight.SemiBold : FontWeight.Normal, TextWrapping = TextWrapping.Wrap }
            .Also(t => { if (color != null) t[!TextBlock.ForegroundProperty] = AppTheme.Dyn(color); });

    static string FileLine(SaveFile f) =>
        $"{f.Name}   {(f.Record != "" ? f.Record : "?")}" + (f.Comment != "" ? $" \"{f.Comment}\"" : "") +
        $"   {f.Size:N0} B" + (f.Date is DateTime d ? $"   {d:yyyy-MM-dd HH:mm}" : "");

    void ShowFolder(SaveFolder? f)
    {
        Detail.Children.Clear();
        if (f == null) { Detail.Children.Add(T("No saves on this card yet.", color: "Muted")); return; }
        Detail.Children.Add(T(f.Title, 17, true));
        Detail.Children.Add(T($"/aether/SAVES/{f.Folder}" + (f.Key != "" ? $" · database: {f.Key}" : ""), 11.5, color: "Muted"));
        foreach (var s in f.Slots)
        {
            Detail.Children.Add(T(s.Slot == 0 ? "Slot 0 (the launch's default)" : $"Slot {s.Slot}", 14, true).Also(t => t.Margin = new Thickness(0, 10, 0, 0)));
            foreach (var set in s.Sets)
            {
                string tag = set.Current ? "current · loads at launch" : !set.Complete ? "incomplete (never loaded)" : "older";
                Detail.Children.Add(T($"{set.Label} — {tag} · {set.Files.Count} file{(set.Files.Count == 1 ? "" : "s")}", bold: set.Current, color: set.Current ? "Acc" : "Muted"));
                foreach (var file in set.Files) Detail.Children.Add(T("    " + FileLine(file), 12));
            }
            if (s.Alternates.Count > 0)
            {
                Detail.Children.Add(T($"Alternates (ALT/, never loaded) · {s.Alternates.Count}", color: "Muted"));
                foreach (var file in s.Alternates) Detail.Children.Add(T("    " + FileLine(file), 12));
            }
            if (s.CartOnly.Count > 0)
            {
                Detail.Children.Add(T($"Cart-only (CART/, over 32 KB) · {s.CartOnly.Count}", color: "Muted"));
                foreach (var file in s.CartOnly) Detail.Children.Add(T("    " + FileLine(file), 12));
            }
        }
    }
}

public sealed class ImportWindow : Window
{
    readonly MainWindow _owner;
    readonly CardLoad _load;
    public sealed record Pick(ImportRow Row, string Name, CheckBox Box);
    public List<Pick> Picks { get; } = [];
    public readonly StackPanel List = new() { Spacing = 2 };
    public readonly Button ImportButton = new() { Content = "Import ticked games", Classes = { "primary" }, IsEnabled = false };
    public readonly Button CancelImportButton = new() { Content = "Cancel import", IsVisible = false };
    public readonly Button CloseButton = new() { Content = "Close" };
    public readonly TextBlock Progress = new() { TextWrapping = TextWrapping.Wrap };
    public readonly StackPanel Result = new() { Spacing = 2 };
    public readonly TextBlock Heading = new() { FontSize = 18, FontWeight = FontWeight.Bold, Text = "Import saves from Kai and Rings" };
    CancellationTokenSource? _cts;

    /// <summary>The console's result labels, in its order (the launcher's old import screen's; the popup's, pop/pgeom.c om_pd_imp_lab, names the fifth "Older copies kept apart").</summary>
    public static readonly string[] Labels = ["Copied from Kai", "Copied from Rings", "Already on the card", "Conflicts (yours kept)",
                                              "Older copies to quarantine", "Skipped (see IMPORT.TXT)", "Cart-only (in CART/)", "Kept as alternates"];

    public static int[] Values(ImportResult r) => [r.Kai, r.Rings, r.Present, r.Conflicts, r.Older, r.Skipped, r.Cart, r.Alternates];

    public ImportWindow(MainWindow owner, CardLoad load)
    {
        _owner = owner; _load = load;
        Title = "Import saves";
        Width = 720; Height = 640; MinWidth = 560; MinHeight = 440;
        AppTheme.ApplyToWindow(this);
        var all = new Button { Content = "Tick all" };
        var none = new Button { Content = "Tick none" };
        all.Click += (_, _) => SetAll(true);
        none.Click += (_, _) => SetAll(false);
        ImportButton.Click += async (_, _) => await RunImport();
        CancelImportButton.Click += (_, _) => _cts?.Cancel();
        CloseButton.Click += (_, _) => { if (_cts == null) Close(); };
        Closing += (_, e) => { if (_cts != null) { e.Cancel = true; _cts.Cancel(); } };
        var head = new StackPanel { Margin = new Thickness(16, 12), Spacing = 4, Children =
        {
            Heading,
            T("From /SAVES/BRAM (Pseudo Saturn Kai) and /satiator-saves (Satiator Rings) into Aether's /aether/SAVES. Add-only, as on " +
              "the console: a save already on the card is never written over or deleted (a different version stays yours, the other " +
              "is kept aside), the originals are never touched, and a game with no saves gets them in slot 0. A PC backup is taken first."),
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Children = { all, none } },
        } };
        var foot = new StackPanel { Margin = new Thickness(16, 8, 16, 12), Spacing = 6, Children =
        {
            Progress, Result,
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right,
                             Children = { CancelImportButton, CloseButton, ImportButton } },
        } };
        var root = new DockPanel();
        DockPanel.SetDock(head, Dock.Top); DockPanel.SetDock(foot, Dock.Bottom);
        root.Children.Add(head); root.Children.Add(foot);
        root.Children.Add(new ScrollViewer { Content = List, Margin = new Thickness(16, 0) });
        Content = root;
        Rescan();
    }

    static TextBlock T(string s) => new() { Text = s, TextWrapping = TextWrapping.Wrap, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") };

    /// <summary>The game's name for a scan key: the build's matcher over GAMES.DB (a product id, no areas).</summary>
    string NameOf(string key, Core.Match.Matcher m, Dictionary<string, Core.Formats.GameRecord> db) =>
        key == ImportScan.General ? "General saves (Kai's LATEST, no game of their own)"
        : m.Match(key, "").Key is string k && db.TryGetValue(k, out var r) && r.TitleEn != "" ? r.TitleEn : key;

    public void Rescan()
    {
        Picks.Clear();
        List.Children.Clear();
        List<ImportRow> rows;
        try { rows = ImportScan.Scan(new CardFs(_load.Root)); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { Progress.Text = $"The card could not be read: {e.Message}"; rows = []; }
        var m = new Core.Match.Matcher(_load.Db.Records.Select(r => r.Key), _load.Db.Aliases);
        var db = _load.Db.Records.GroupBy(r => r.Key).ToDictionary(g => g.Key, g => g.First());
        foreach (var r in rows)
        {
            string name = NameOf(r.Key, m, db);
            var box = new CheckBox { IsChecked = true, Content = $"{name}   ·   {(name != r.Key ? r.Key + " · " : "")}{r.Count} save file{(r.Count == 1 ? "" : "s")}" };
            box.IsCheckedChanged += (_, _) => Refresh();
            Picks.Add(new Pick(r, name, box));
            List.Children.Add(box);
        }
        if (rows.Count == 0) List.Children.Add(T("No Kai or Rings saves on this card."));
        Refresh();
    }

    public void SetAll(bool on) { foreach (var p in Picks) p.Box.IsChecked = on; Refresh(); }

    void Refresh()
    {
        int n = Picks.Count(p => p.Box.IsChecked == true);
        ImportButton.IsEnabled = n > 0 && _cts == null;
        ImportButton.Content = n > 0 ? $"Import {n} game{(n == 1 ? "" : "s")}" : "Import ticked games";
    }

    public async Task RunImport()
    {
        var picked = Picks.Where(p => p.Box.IsChecked == true).Select(p => p.Row.Key).ToHashSet(StringComparer.Ordinal);
        if (picked.Count == 0) return;
        _cts = new CancellationTokenSource();
        CancelImportButton.IsVisible = true;
        Refresh();
        Result.Children.Clear();
        try
        {
            var o = await _owner.ImportSaves(picked, line => Avalonia.Threading.Dispatcher.UIThread.Post(() => Progress.Text = line), _cts.Token);
            Heading.Text = o.Heading;
            Progress.Text = o.Note ?? "";
            if (o.Result is ImportResult r)
            {
                var v = Values(r);
                for (int i = 0; i < Labels.Length; i++)
                {
                    var g = new Grid { ColumnDefinitions = new ColumnDefinitions("240,60") };
                    var l = new TextBlock { Text = Labels[i], Opacity = v[i] > 0 ? 1 : 0.55 };
                    var c = new TextBlock { Text = v[i].ToString(System.Globalization.CultureInfo.InvariantCulture), TextAlignment = TextAlignment.Right, Opacity = v[i] > 0 ? 1 : 0.55 };
                    Grid.SetColumn(c, 1);
                    g.Children.Add(l); g.Children.Add(c);
                    Result.Children.Add(g);
                }
                if (o.FirstSkipped != null) Result.Children.Add(new TextBlock { Text = "First skipped: " + o.FirstSkipped, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Warn") });
            }
        }
        finally
        {
            _cts.Dispose();
            _cts = null;
            CancelImportButton.IsVisible = false;
            Refresh();
        }
    }
}
