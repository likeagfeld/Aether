// Aether Card Manager, GPL-3.0-or-later.
// "Aether Online Lite: make a disc for another drive or burning": its own tool, apart from "Make Aether Online discs"
// (which puts discs on an Aether card). For a burned CD-R on a modded Saturn, a Rhea/Phoebe, MODE, Fenrir or a Satiator on
// another menu: the Lite disc is its own online client (its game's rooms, A+B+C+Start reboots it back into the room).
//   Left, LITE GAMES: the feed games that play from a plain disc (OnlineLite: the feed's "lite", else its fallback),
//   "Check for new games" (the feed again) and "Check for updates in a folder…".
//   Right, the picked game: cover, title, chips, the dump it is made from, then 1 "Choose your disc image…" (checked as
//   the card's Make window checks it: vanilla Redump or TOSEC only), "One .bin file" for drives that need a single file,
//   and 2 "Make disc": the feed's patch applied in a work folder and Track 01 checked against the feed's target, then
//   ALWAYS a folder picker for where to save it (any writable path, a network share too; never a remembered folder); a
//   folder that already has the disc asks Replace / Choose another folder / Cancel; the copy is checked file by file
//   (OnlinePatcher.CopyDisc) and the finished card shows the final path. Nothing here touches an Aether card.
//   Updates: the discs in a folder the user picks (OnlineLiteUpdates.Find), each "Update available: <version> -
//   <changes>" (the card's words) with Update, which asks for the vanilla image and swaps the remade disc in, checked.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Templates;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using Avalonia.Platform.Storage;
using VibeMenuCardManager.Core.Online;

namespace VibeMenuCardManager.UI;

public enum LiteConflict { Replace, Another, Cancel }

/// <summary>What the Lite window does through the main window (the feed, the patch, the work folder).</summary>
public sealed class LiteDeps
{
    public required OnlineGames List { get; init; }
    public required Func<OnlineGame, Bitmap?> Art { get; init; }
    public required Func<OnlineGame, string> Name { get; init; }
    public required Func<OnlineGame, string, Task<(OnlineSourceFound? Found, string Message)>> Check { get; init; }
    /// <summary>The disc made and checked in a work folder (throws OnlinePatchException).</summary>
    public required Func<OnlineSourceFound, bool, Task<OnlineFolderDisc>> Prepare { get; init; }
    /// <summary>The made disc copied into a folder, every file checked (replace: over a disc of its name there).</summary>
    public required Func<OnlineFolderDisc, string, bool, Task<OnlineFolderDisc>> Copy { get; init; }
    /// <summary>The made disc's work folder removed.</summary>
    public required Action<OnlineFolderDisc> Discard { get; init; }
    public required Func<string, Task<List<LiteDisc>>> FindUpdates { get; init; }
    public required Func<LiteDisc, OnlineSourceFound, Task<OnlineFolderDisc>> Update { get; init; }
    public Func<Task<OnlineGames?>>? Refresh { get; init; }
    public Bitmap? Logo { get; init; }
    public Bitmap? Tile { get; init; }
}

public sealed class LiteWindow : Window
{
    public const string WindowTitle = "Aether Online Lite: make a disc for another drive or burning";
    readonly LiteDeps _d;
    readonly Dictionary<OnlineGame, Bitmap?> _covers = [];

    public readonly ListBox Games = new();
    public readonly Button ChooseButton = new() { Content = "Choose your disc image…", Classes = { "primary" }, HorizontalAlignment = HorizontalAlignment.Stretch, HorizontalContentAlignment = HorizontalAlignment.Center };
    public readonly Button MakeButton = new() { Content = "Make disc", Classes = { "primary" }, HorizontalAlignment = HorizontalAlignment.Stretch, HorizontalContentAlignment = HorizontalAlignment.Center, IsVisible = false };
    public readonly CheckBox SingleBinBox = new() { Content = "One .bin file (for drives that need a single file, such as some Fenrir setups)" };
    public readonly Button CheckNewButton = new() { Content = "Check for new games", HorizontalAlignment = HorizontalAlignment.Left };
    public readonly Button UpdatesButton = new() { Content = "Check for updates in a folder…", HorizontalAlignment = HorizontalAlignment.Left };
    public readonly TextBlock CheckNewText = new() { TextWrapping = TextWrapping.Wrap, FontSize = 11.5 };
    public readonly TextBlock ResultTitle = new() { TextWrapping = TextWrapping.Wrap, FontWeight = FontWeight.SemiBold };
    public readonly TextBlock Result = new() { TextWrapping = TextWrapping.Wrap };
    /// <summary>The updates found in a folder (Check for updates in a folder…), one row each.</summary>
    public readonly StackPanel UpdateRows = new() { Spacing = 8 };
    public readonly TextBlock UpdatesTitle = new() { TextWrapping = TextWrapping.Wrap, FontWeight = FontWeight.SemiBold, FontSize = 15 };
    readonly Border _resultCard = new() { CornerRadius = new CornerRadius(10), Padding = new Thickness(12), BorderThickness = new Thickness(1), IsVisible = false };
    readonly TextBlock _resultIcon = new() { FontSize = 18, FontWeight = FontWeight.Bold, Width = 24, VerticalAlignment = VerticalAlignment.Top };
    readonly Image _cover = new() { Width = 120, Height = 170, Stretch = Stretch.Uniform };
    readonly TextBlock _title = new() { FontSize = 18, FontWeight = FontWeight.Bold, TextWrapping = TextWrapping.Wrap };
    readonly WrapPanel _chips = new();
    readonly TextBlock _dump = new() { TextWrapping = TextWrapping.Wrap };
    readonly StackPanel _detail = new() { Spacing = 12 };
    readonly StackPanel _updates = new() { Spacing = 12, IsVisible = false };
    readonly TextBlock _empty = new() { Text = "Pick a game", HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 80, 0, 0), Opacity = 0.6 };

    /// <summary>Tests: the save folder picker (null: the system's; null result: cancelled).</summary>
    public Func<Task<string?>>? PickSaveFolder;
    /// <summary>Tests: the answer when the folder already has the disc (its path).</summary>
    public Func<string, Task<LiteConflict>>? AskConflict;
    /// <summary>Tests: the folder picker of Check for updates in a folder.</summary>
    public Func<Task<string?>>? PickUpdatesFolder;
    /// <summary>Tests: the disc image picker (Choose, and an update's image).</summary>
    public Func<OnlineGame, Task<string?>>? PickImage;

    public OnlineSourceFound? Matched { get; private set; }
    public bool Done { get; private set; }
    /// <summary>Where the last disc was saved (its folder).</summary>
    public string? SavedFolder { get; private set; }
    public IReadOnlyList<LiteDisc> UpdateDiscs { get; private set; } = [];
    public OnlineGame? Game => Games.SelectedItem as OnlineGame;

    public LiteWindow(LiteDeps deps)
    {
        _d = deps;
        Title = WindowTitle;
        Width = 960; Height = 680; MinWidth = 820; MinHeight = 560;
        AppTheme.ApplyToWindow(this);
        AppTheme.ApplyToList(Games);
        Games.ItemsSource = deps.List.Games.OrderBy(g => g.Patches.Count == 0).ToList();
        Games.ItemTemplate = new FuncDataTemplate<OnlineGame>((g, _) => g == null ? new Panel() : Row(g), supportsRecycling: false);   /* a recycled row is built once with no item */
        Games.SelectionChanged += (_, _) => OnPicked();
        ChooseButton.Click += async (_, _) => await Choose();
        MakeButton.Click += async (_, _) => await Make();
        CheckNewButton.Click += async (_, _) => await CheckForNewGames();
        UpdatesButton.Click += async (_, _) => await CheckUpdates();
        CheckNewButton.IsVisible = deps.Refresh != null;
        MakeButton.Padding = ChooseButton.Padding = new Thickness(14, 9);
        MakeButton.FontWeight = FontWeight.Bold;
        _resultCard.Bind(Border.BorderBrushProperty, "Line");
        Content = Layout();
        OnPicked();
    }

    static TextBlock Caps(string t) => new() { Text = t, FontSize = 11, FontWeight = FontWeight.Bold, LetterSpacing = 1, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") };

    static Border Card(Control child) => new()
    {
        CornerRadius = new CornerRadius(10), Padding = new Thickness(12), BorderThickness = new Thickness(1), [!Border.BorderBrushProperty] = AppTheme.Dyn("Line"), Child = child,
    };

    static Border Chip(string text, string fg = "Text") => new()
    {
        [!Border.BackgroundProperty] = AppTheme.Dyn("PillBg"), CornerRadius = new CornerRadius(10), Padding = new Thickness(8, 2), Margin = new Thickness(0, 0, 5, 5),
        Child = new TextBlock { Text = text, FontSize = 11, FontWeight = FontWeight.SemiBold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn(fg) },
    };

    Control Layout()
    {
        var head = new DockPanel { Margin = new Thickness(20, 16, 20, 12) };
        if (_d.Logo != null) head.Children.Add(new Image { Source = _d.Logo, Width = 44, Height = 26.5, VerticalAlignment = VerticalAlignment.Center,
                                                           Margin = new Thickness(0, 0, 14, 0) }.Also(i => DockPanel.SetDock(i, Dock.Left)));
        head.Children.Add(new StackPanel { VerticalAlignment = VerticalAlignment.Center, Spacing = 2, Children =
        {
            new TextBlock { Text = WindowTitle, FontSize = 18, FontWeight = FontWeight.Bold, TextWrapping = TextWrapping.Wrap },
            new TextBlock { Text = "For a burned CD-R on a modded Saturn, a Rhea or Phoebe, a MODE, a Fenrir or a Satiator on another menu. " +
                                   "The disc dials in by itself and shows its game's rooms, shared with Aether players. Your image is never changed.",
                            TextWrapping = TextWrapping.Wrap, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
            new TextBlock { Text = "No games are included or downloaded. Use your own legally obtained disc images.", FontSize = 11.5,
                            TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 4, 0, 0), [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
        } });

        var left = new DockPanel();
        var gamesHead = Caps("LITE GAMES").Also(c => c.Margin = new Thickness(14, 12, 14, 4));
        DockPanel.SetDock(gamesHead, Dock.Top);
        left.Children.Add(gamesHead);
        CheckNewText.Bind(TextBlock.ForegroundProperty, "Muted");
        var tools = new StackPanel { Spacing = 4, Margin = new Thickness(14, 6, 14, 10), Children = { CheckNewButton, UpdatesButton, CheckNewText } };
        DockPanel.SetDock(tools, Dock.Bottom);
        left.Children.Add(tools);
        left.Children.Add(new ScrollViewer { Content = Games, HorizontalScrollBarVisibility = Avalonia.Controls.Primitives.ScrollBarVisibility.Disabled });

        var holder = new Border { Width = 120, Height = 170, CornerRadius = new CornerRadius(6), ClipToBounds = true, Child = _cover };
        holder.Bind(Border.BackgroundProperty, "PillBg");
        var top = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 14, Children =
            { holder, new StackPanel { Spacing = 6, VerticalAlignment = VerticalAlignment.Center, Width = 230, Children = { _title, _chips } } } };
        _resultCard.Child = new DockPanel { Children = { _resultIcon.Also(i => DockPanel.SetDock(i, Dock.Left)),
                                                         new StackPanel { Spacing = 3, Children = { ResultTitle, Result } } } };
        _detail.Children.Add(top);
        _detail.Children.Add(Card(new StackPanel { Spacing = 4, Children = { Caps("YOUR DUMP"), _dump } }));
        _detail.Children.Add(new StackPanel { Spacing = 10, Children = { ChooseButton, _resultCard, SingleBinBox, MakeButton } });
        _updates.Children.Add(UpdatesTitle);
        _updates.Children.Add(UpdateRows);
        var right = new ScrollViewer
        {
            HorizontalScrollBarVisibility = Avalonia.Controls.Primitives.ScrollBarVisibility.Disabled,
            Content = new Grid { Margin = new Thickness(16), Children = { _detail, _updates, _empty } },
        };
        var body = new Grid { ColumnDefinitions = new ColumnDefinitions("*,400"), Margin = new Thickness(14, 0, 14, 0) };
        var rightPane = new Border { Classes = { "pane" }, Margin = new Thickness(5, 0, 0, 0), Child = right };
        Grid.SetColumn(rightPane, 1);
        body.Children.Add(new Border { Classes = { "pane" }, Margin = new Thickness(0, 0, 5, 0), Child = left });
        body.Children.Add(rightPane);

        var close = new Button { Content = "Close", IsCancel = true };
        close.Click += (_, _) => Close();
        var foot = new DockPanel { Margin = new Thickness(20, 12) };
        DockPanel.SetDock(close, Dock.Right);
        foot.Children.Add(close);
        foot.Children.Add(new TextBlock { VerticalAlignment = VerticalAlignment.Center, TextWrapping = TextWrapping.Wrap, FontSize = 12,
                                          Text = "Make disc asks where to save it every time. You still need a NetLink and your DreamPi or PC tunnel.",
                                          [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") });
        var root = new DockPanel();
        DockPanel.SetDock(head, Dock.Top); DockPanel.SetDock(foot, Dock.Bottom);
        root.Children.Add(head); root.Children.Add(foot); root.Children.Add(body);
        return root;
    }

    static string Players(OnlineGame g) => g.MinPlayers == g.Seats ? $"{g.Seats} players" : $"{g.MinPlayers}–{g.Seats} players";

    static string RegionOf(OnlineGame g) => g.Base.FirstOrDefault()?.Region.ToUpperInvariant() switch { "U" => "USA", "J" => "Japan", "E" => "Europe", var r => r ?? "" };

    Bitmap? CoverOf(OnlineGame g) => _covers.TryGetValue(g, out var b) ? b : _covers[g] = _d.Art(g);

    Control Row(OnlineGame g)
    {
        Control thumb = (CoverOf(g) ?? _d.Tile) is Bitmap bmp ? new Image { Source = bmp, Width = 34, Height = 48, Stretch = Stretch.Uniform }
                                                             : new Border { Width = 34, Height = 48, CornerRadius = new CornerRadius(4), [!Border.BackgroundProperty] = AppTheme.Dyn("PillBg") };
        string region = RegionOf(g);
        return new StackPanel { Orientation = Orientation.Horizontal, Spacing = 12, Margin = new Thickness(6, 5), Children =
        {
            thumb,
            new StackPanel { Spacing = 2, VerticalAlignment = VerticalAlignment.Center, Children =
            {
                new TextBlock { Text = _d.Name(g), FontWeight = FontWeight.SemiBold },
                new TextBlock { Text = Players(g) + (region != "" ? $" · {region} release" : ""), FontSize = 12, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
            } },
        } };
    }

    void ShowResult(string icon, string iconColor, string title, string text)
    {
        _resultCard.IsVisible = true;
        _resultIcon.Text = icon;
        _resultIcon.Bind(TextBlock.ForegroundProperty, iconColor);
        ResultTitle.Text = title;
        Result.Text = text;
        Result.IsVisible = text != "";
        Result.Bind(TextBlock.ForegroundProperty, "Muted");
    }

    void OnPicked()
    {
        Matched = null;
        Done = false;
        _resultCard.IsVisible = false;
        MakeButton.IsVisible = false;
        _updates.IsVisible = false;
        bool on = Game != null;
        _detail.IsVisible = on;
        _empty.IsVisible = !on;
        if (Game is not { } g) return;
        _title.Text = _d.Name(g);
        _cover.Source = CoverOf(g) ?? _d.Tile;
        _chips.Children.Clear();
        if (RegionOf(g) is { Length: > 0 } region) _chips.Children.Add(Chip(region));
        if (g.Base.FirstOrDefault()?.Product is string p) _chips.Children.Add(Chip(p));
        _chips.Children.Add(Chip(Players(g)));
        if (g.Hardware is not null) { var (pt, warn) = OnlinePlayed.Chip(g); _chips.Children.Add(Chip(pt, warn ? "Warn" : "Text")); }
        var b = g.Base.FirstOrDefault();
        _dump.Text = b?.Redump is string r
            ? $"{r}\nfrom Redump" + (b.Tosec is string t ? $", or the TOSEC {t}" : "") + ". Other dumps of this disc will not work."
            : MakeOnlineWindow.Expected(g) is { Length: > 0 } e ? e : "Not listed yet.";
        ChooseButton.Content = "Choose your disc image…";
        ChooseButton.Classes.Set("primary", true);
    }

    /// <summary>Picks a game in the list (tests and screenshots).</summary>
    public void SelectGame(string title) => Games.SelectedItem = (Games.ItemsSource as IEnumerable<OnlineGame>)?.FirstOrDefault(g => g.Title == title);

    async Task<string?> ImageFor(OnlineGame g)
    {
        if (PickImage != null) return await PickImage(g);
        var files = await StorageProvider.OpenFilePickerAsync(new FilePickerOpenOptions
        {
            Title = "Your disc image of " + _d.Name(g), AllowMultiple = false,
            FileTypeFilter = [new FilePickerFileType("Disc images (.cue, .iso, .ccd, .chd)") { Patterns = ["*.cue", "*.iso", "*.ccd", "*.chd"] }],
        });
        return files.Count > 0 ? files[0].TryGetLocalPath() : null;
    }

    async Task<string?> Folder(string title)
    {
        var picked = await StorageProvider.OpenFolderPickerAsync(new FolderPickerOpenOptions { Title = title });
        return picked.Count > 0 ? picked[0].TryGetLocalPath() : null;
    }

    async Task Choose()
    {
        if (Game is { } g && await ImageFor(g) is string p) await CheckImage(p);
    }

    /// <summary>Checks an image against the picked game and shows the answer.</summary>
    public async Task CheckImage(string path)
    {
        if (Game is not { } g) return;
        Done = false;
        Matched = null;
        MakeButton.IsVisible = false;
        ShowResult("…", "Muted", "Checking your image…", "");
        var (found, message) = await _d.Check(g, path);
        Matched = found;
        if (found != null) ShowResult("✓", "Green", $"Your image: {_d.Name(g)}, {RegionOf(g)} release", message + "\n" + path);
        else ShowResult("!", "Warn", "This image won't work", message);
        ChooseButton.Classes.Set("primary", found == null);
        ChooseButton.Content = found != null ? "Choose another image…" : "Choose your disc image…";
        MakeButton.IsVisible = found != null;
    }

    /// <summary>Make disc: the disc made and checked in a work folder, then a folder picker (every time) for where to save it;
    /// a folder that has the disc already asks Replace / Choose another folder / Cancel.</summary>
    public async Task Make()
    {
        if (Matched is not { } f || Game is not { } g) return;
        MakeButton.IsEnabled = ChooseButton.IsEnabled = false;
        ShowResult("…", "Acc2", "Making your disc…", "Applying the patch to a copy of your image and checking it.");
        OnlineFolderDisc made;
        try { made = await _d.Prepare(f, SingleBinBox.IsChecked == true); }
        catch (Exception e) when (e is OnlinePatchException or IOException or UnauthorizedAccessException)
        {
            ShowResult("!", "Warn", "The disc was not made", e.Message);
            MakeButton.IsEnabled = ChooseButton.IsEnabled = true;
            return;
        }
        string name = Path.GetFileName(made.Folder);
        try
        {
            while (true)
            {
                ShowResult("…", "Acc2", "Where should it go?", "Choose the folder to save the disc in: a drive, a USB stick or a network share.");
                string? folder = PickSaveFolder != null ? await PickSaveFolder() : await Folder("Where to save " + name);
                if (folder == null) { ShowResult("!", "Warn", "Not saved", "No folder was chosen, so the disc was not saved. Click Make disc to try again."); return; }
                if (OnlinePatcher.SaveFolderProblem(folder) is string why) { ShowResult("!", "Warn", "Choose another folder", why); continue; }
                bool replace = false;
                if (OnlinePatcher.HasDisc(folder, made))
                {
                    var answer = AskConflict != null ? await AskConflict(Path.Combine(folder, name)) : await ConflictDialog(Path.Combine(folder, name));
                    if (answer == LiteConflict.Another) continue;
                    if (answer == LiteConflict.Cancel) { ShowResult("!", "Warn", "Not saved", $"{Path.Combine(folder, name)} was left as it was."); return; }
                    replace = true;
                }
                ShowResult("…", "Acc2", "Saving your disc…", $"Copying it to {folder} and checking every file.");
                OnlineFolderDisc saved;
                try { saved = await _d.Copy(made, folder, replace); }
                catch (Exception e) when (e is OnlinePatchException or IOException or UnauthorizedAccessException)
                { ShowResult("!", "Warn", "The disc was not saved", e.Message); return; }
                Done = true;
                SavedFolder = saved.Folder;
                ShowResult("✓", "Green", $"{name} is saved",
                           $"{saved.Folder}\nBurn {Path.GetFileName(saved.Cue)} to a CD-R, or copy the folder to your drive. Boot it, connect, and pick a room.");
                return;
            }
        }
        finally
        {
            _d.Discard(made);
            MakeButton.IsEnabled = ChooseButton.IsEnabled = true;
            MakeButton.IsVisible = !Done && Matched != null;
        }
    }

    async Task<LiteConflict> ConflictDialog(string path)
    {
        var answer = LiteConflict.Cancel;
        var w = new Window { Title = "It's already there", Width = 520, SizeToContent = SizeToContent.Height, CanResize = false };
        Button B(string text, LiteConflict a, bool primary = false)
        {
            var b = new Button { Content = text };
            if (primary) b.Classes.Add("primary");
            b.Click += (_, _) => { answer = a; w.Close(); };
            return b;
        }
        w.Content = new StackPanel { Margin = new Thickness(20, 18), Spacing = 16, Children =
        {
            new TextBlock { Text = $"{path} is already there. Replace it with the new disc (the old one is kept until the new one is saved and checked)?",
                            TextWrapping = TextWrapping.Wrap },
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right, Children =
                { B("Cancel", LiteConflict.Cancel), B("Choose another folder…", LiteConflict.Another), B("Replace", LiteConflict.Replace, primary: true) } },
        } };
        AppTheme.ApplyToWindow(w);
        await w.ShowDialog(this);
        return answer;
    }

    /// <summary>"Check for new games": the feed again; the list shown is kept when it cannot be had.</summary>
    public async Task CheckForNewGames()
    {
        if (_d.Refresh == null) return;
        CheckNewButton.IsEnabled = false;
        CheckNewText.Text = "Checking…";
        try
        {
            if (await _d.Refresh() is { } list)
            {
                string? picked = Game?.Title;
                Games.ItemsSource = list.Games.OrderBy(g => g.Patches.Count == 0).ToList();
                if (picked != null) SelectGame(picked);
                CheckNewText.Text = "You have the latest games list.";
            }
            else CheckNewText.Text = "Could not check right now (offline?). The games shown still work.";
        }
        finally { CheckNewButton.IsEnabled = true; }
    }

    async Task CheckUpdates()
    {
        string? folder = PickUpdatesFolder != null ? await PickUpdatesFolder() : await Folder("The folder with your Aether Online Lite discs");
        if (folder != null) await CheckUpdatesIn(folder);
    }

    /// <summary>The Lite discs in `folder`, each with its update (the card's words) or "Up to date", and Update.</summary>
    public async Task CheckUpdatesIn(string folder)
    {
        Games.SelectedItem = null;
        _detail.IsVisible = _empty.IsVisible = false;
        _updates.IsVisible = true;
        UpdateRows.Children.Clear();
        UpdatesTitle.Text = $"Looking in {folder}…";
        List<LiteDisc> discs;
        try { discs = await _d.FindUpdates(folder); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { UpdatesTitle.Text = $"Could not read {folder}: {e.Message}"; return; }
        UpdateDiscs = discs;
        int n = discs.Count(d => d.Update != null);
        UpdatesTitle.Text = discs.Count == 0 ? $"No Aether Online disc is in {folder}."
                          : n == 0 ? $"Your discs in {folder} are up to date."
                          : $"{(n == 1 ? "1 disc has an update" : $"{n} discs have updates")} in {folder}.";
        foreach (var d in discs) UpdateRows.Children.Add(UpdateRow(d));
    }

    Control UpdateRow(LiteDisc d)
    {
        var text = new TextBlock { TextWrapping = TextWrapping.Wrap, Text = d.Update?.Text ?? $"Up to date" };
        text.Bind(TextBlock.ForegroundProperty, d.Update != null ? "Warn" : "Muted");
        var panel = new StackPanel { Spacing = 4, Children =
        {
            new TextBlock { Text = Path.GetFileName(d.Folder), FontWeight = FontWeight.SemiBold, TextWrapping = TextWrapping.Wrap },
            new TextBlock { Text = d.Folder, FontSize = 11.5, TextWrapping = TextWrapping.Wrap, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
            text,
        } };
        if (d.Update != null)
        {
            var b = new Button { Content = "Update", Classes = { "primary" }, HorizontalAlignment = HorizontalAlignment.Left };
            b.Click += async (_, _) => await UpdateDisc(d);
            panel.Children.Add(b);
        }
        return Card(panel).Also(c => c.Tag = d);
    }

    /// <summary>Update: the disc remade from the user's vanilla image (asked for) and swapped in, checked; the row says
    /// how it went. False when it was not updated.</summary>
    public async Task<bool> UpdateDisc(LiteDisc d)
    {
        var row = UpdateRows.Children.OfType<Border>().FirstOrDefault(r => ReferenceEquals(r.Tag, d));
        var line = (row?.Child as StackPanel)?.Children.OfType<TextBlock>().ElementAtOrDefault(2);
        void Say(string s, string color) { if (line != null) { line.Text = s; line.Bind(TextBlock.ForegroundProperty, color); } }
        if (await ImageFor(d.Game) is not string image) return false;
        Say("Checking your image…", "Muted");
        var (found, message) = await _d.Check(d.Game, image);
        if (found == null) { Say("Not updated: " + message, "Warn"); return false; }
        Say("Updating: making the new disc and checking every file…", "Muted");
        try
        {
            var saved = await _d.Update(d, found);
            Say($"Updated: {saved.Folder}", "Green");
            (row?.Child as StackPanel)?.Children.OfType<Button>().ToList().ForEach(b => b.IsVisible = false);
            return true;
        }
        catch (Exception e) when (e is OnlinePatchException or IOException or UnauthorizedAccessException)
        {
            Say("Not updated: " + e.Message, "Warn");
            return false;
        }
    }
}
