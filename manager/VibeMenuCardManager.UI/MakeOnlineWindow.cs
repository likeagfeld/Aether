// Aether Card Manager, GPL-3.0-or-later.
// "Make Aether Online discs": pick a game, choose an image, and stage the patched disc for the open card (OnlinePatcher).
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Templates;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using Avalonia.Platform.Storage;
using VibeMenuCardManager.Core.Online;

namespace VibeMenuCardManager.UI;

public sealed class MakeOnlineWindow : Window
{
    readonly Func<OnlineGame, Bitmap?> _art;
    readonly Func<OnlineGame, string> _name;
    readonly Func<OnlineGame, string, Task<(OnlineSourceFound? Found, string Message)>> _check;
    readonly Func<OnlineSourceFound, Task<(bool Ok, string Message)>> _make;
    readonly Func<OnlineGame, string, Task<OnlineSurvey>> _find;
    readonly Func<Task<OnlineGames?>>? _refresh;
    readonly Func<bool> _cardOpen;
    readonly Func<Window, Task<string?>>? _openCard;
    readonly Dictionary<OnlineGame, Bitmap?> _covers = [];
    readonly Bitmap? _tile;

    public readonly ListBox Games = new();
    public readonly Button ChooseButton = new() { Content = "Choose your disc image…", HorizontalAlignment = HorizontalAlignment.Stretch, HorizontalContentAlignment = HorizontalAlignment.Center };
    public readonly Button MakeButton = new() { Content = "Make disc", Classes = { "primary" }, HorizontalAlignment = HorizontalAlignment.Stretch, HorizontalContentAlignment = HorizontalAlignment.Center };
    public readonly Button FindButton = new() { Content = "Find it on this PC…", HorizontalAlignment = HorizontalAlignment.Left };
    public readonly Button CheckNewButton = new() { Content = "Check for new games", HorizontalAlignment = HorizontalAlignment.Left };
    public readonly TextBlock CheckNewText = new() { TextWrapping = TextWrapping.Wrap, FontSize = 11.5, VerticalAlignment = VerticalAlignment.Center };
    public readonly TextBlock Result = new() { TextWrapping = TextWrapping.Wrap };
    public readonly TextBlock ResultTitle = new() { TextWrapping = TextWrapping.Wrap, FontWeight = FontWeight.SemiBold };
    public readonly TextBlock ImageText = new() { TextWrapping = TextWrapping.Wrap, FontSize = 11.5 };
    public const string NoCardMessage = "No card open. Open your Aether card to add discs to it";
    /// <summary>The banner at the top while no card is open.</summary>
    public readonly Border NoCardBanner = new() { CornerRadius = new CornerRadius(10), Padding = new Thickness(14, 10), BorderThickness = new Thickness(1), Margin = new Thickness(14, 0, 14, 10) };
    public readonly TextBlock NoCardText = new() { Text = NoCardMessage, TextWrapping = TextWrapping.Wrap, FontWeight = FontWeight.SemiBold, VerticalAlignment = VerticalAlignment.Center };
    public readonly TextBlock NoCardHint = new() { TextWrapping = TextWrapping.Wrap, FontSize = 11.5, VerticalAlignment = VerticalAlignment.Center,
                                                  Text = "A disc is made only onto your Aether card: open it to carry on." };
    public readonly Button OpenCardButton = new() { Content = "Open card…", Classes = { "primary" }, VerticalAlignment = VerticalAlignment.Center };
    readonly TextBlock _footText = new() { VerticalAlignment = VerticalAlignment.Center, TextWrapping = TextWrapping.Wrap, FontSize = 12 };
    readonly Border _resultCard = new() { CornerRadius = new CornerRadius(10), Padding = new Thickness(12), BorderThickness = new Thickness(1), IsVisible = false };
    readonly TextBlock _resultIcon = new() { FontSize = 18, FontWeight = FontWeight.Bold, Width = 24, VerticalAlignment = VerticalAlignment.Top };
    readonly Image _cover = new() { Width = 120, Height = 170, Stretch = Stretch.Uniform };
    readonly Border _coverHolder = new() { Width = 120, Height = 170, CornerRadius = new CornerRadius(6), ClipToBounds = true };
    readonly TextBlock _title = new() { FontSize = 18, FontWeight = FontWeight.Bold, TextWrapping = TextWrapping.Wrap };
    /// <summary>"Update available: &lt;version&gt; - &lt;changes&gt;", when the card's disc is not the list's newest.</summary>
    public readonly TextBlock UpdateText = new() { TextWrapping = TextWrapping.Wrap, FontWeight = FontWeight.SemiBold, IsVisible = false };
    readonly Func<OnlineGame, string?> _updateOf, _remembered;
    readonly WrapPanel _chips = new();
    readonly TextBlock _dump = new() { TextWrapping = TextWrapping.Wrap };
    readonly StackPanel _steps = new() { Spacing = 10 };
    readonly StackPanel _detail = new() { Spacing = 12 };
    readonly TextBlock _empty = new() { Text = "Pick a game", HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(0, 80, 0, 0), Opacity = 0.6 };

    public OnlineSourceFound? Matched { get; private set; }
    /// <summary>True once the picked game's disc has been made in this window.</summary>
    public bool Done { get; private set; }
    public OnlineGame? Game => Games.SelectedItem as OnlineGame;

    public MakeOnlineWindow(OnlineGames list, Func<OnlineGame, Bitmap?> art,
                            Func<OnlineGame, string, Task<(OnlineSourceFound? Found, string Message)>> check,
                            Func<OnlineSourceFound, Task<(bool Ok, string Message)>> make,
                            Func<OnlineGame, string, Task<OnlineSurvey>> find,
                            Bitmap? logo = null, Bitmap? tile = null, Func<OnlineGame, string>? name = null,
                            Func<Task<OnlineGames?>>? refresh = null,
                            Func<bool>? cardOpen = null, Func<Window, Task<string?>>? openCard = null,
                            Func<OnlineGame, string?>? updateOf = null, Func<OnlineGame, string?>? remembered = null)
    {
        _updateOf = updateOf ?? (_ => null); _remembered = remembered ?? (_ => null);
        _art = art; _check = check; _make = make; _find = find; _tile = tile; _refresh = refresh;
        _cardOpen = cardOpen ?? (() => true); _openCard = openCard;
        _name = name ?? (g => Pretty(g.Title));
        Title = "Make Aether Online discs";
        Width = 960; Height = 680; MinWidth = 820; MinHeight = 560;
        AppTheme.ApplyToWindow(this);
        AppTheme.ApplyToList(Games);
        ShowList(list);
        Games.ItemTemplate = new FuncDataTemplate<OnlineGame>((g, _) => g == null ? new Panel() : Row(g), supportsRecycling: false);   /* a recycled row is first built without an item */
        Games.SelectionChanged += (_, _) => OnPicked();
        ChooseButton.Click += async (_, _) => await Choose();
        MakeButton.Click += async (_, _) => await Make();
        FindButton.Click += async (_, _) => await FindIn();
        CheckNewButton.Click += async (_, _) => await CheckForNewGames();
        OpenCardButton.Click += async (_, _) => await OpenCard();
        OpenCardButton.IsVisible = openCard != null;
        NoCardBanner.Bind(Border.BorderBrushProperty, "Warn");
        NoCardBanner.Bind(Border.BackgroundProperty, "PillBg");
        NoCardHint.Bind(TextBlock.ForegroundProperty, "Muted");
        _footText.Bind(TextBlock.ForegroundProperty, "Muted");
        CheckNewButton.IsVisible = refresh != null;
        FindButton.Background = Brushes.Transparent;
        FindButton.BorderThickness = new Thickness(0);
        FindButton.Padding = new Thickness(0, 2);
        FindButton.Bind(Button.ForegroundProperty, "Acc2");
        ChooseButton.Padding = MakeButton.Padding = new Thickness(14, 9);
        MakeButton.FontWeight = FontWeight.Bold;
        _coverHolder.Bind(Border.BackgroundProperty, "PillBg");
        _resultCard.Bind(Border.BorderBrushProperty, "Line");
        Content = Layout(logo);
        OnPicked();
    }

    public bool CardOpen => _cardOpen();

    /// <summary>Shows whether a card is open; the picked game and its checked image stay.</summary>
    public void RefreshCardState()
    {
        bool card = CardOpen;
        NoCardBanner.IsVisible = !card;
        _footText.Text = card ? "A disc you make goes into Aether Online on the card when you click Save changes."
                              : "Open your Aether card: a disc is made only onto it.";
        bool ready = Matched != null && !Done;
        MakeButton.IsVisible = MakeButton.IsEnabled = card && ready;
    }

    /// <summary>Opens a card from the banner. When that fails, the banner says why.</summary>
    public async Task OpenCard()
    {
        if (_openCard == null) return;
        OpenCardButton.IsEnabled = false;
        try
        {
            string? why = await _openCard(this);
            NoCardText.Text = why is { Length: > 0 } ? why : NoCardMessage;
        }
        finally { OpenCardButton.IsEnabled = true; }
        RefreshCardState();
    }

    Control Layout(Bitmap? logo)
    {
        var head = new DockPanel { Margin = new Thickness(20, 16, 20, 12) };
        if (logo != null) head.Children.Add(new Image { Source = logo, Width = 44, Height = 26.5, VerticalAlignment = VerticalAlignment.Center,
                                                        Margin = new Thickness(0, 0, 14, 0) }.Also(i => DockPanel.SetDock(i, Dock.Left)));
        head.Children.Add(new StackPanel { VerticalAlignment = VerticalAlignment.Center, Spacing = 2, Children =
        {
            new TextBlock { Text = "Make Aether Online discs", FontSize = 18, FontWeight = FontWeight.Bold },
            new TextBlock { Text = "Pick a game, choose your own disc image of it, and make its online disc. The patches come with Aether; your image is never changed.",
                            TextWrapping = TextWrapping.Wrap, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
            new TextBlock { Text = "No games are included or downloaded. Use your own legally obtained disc images.", FontSize = 11.5,
                            TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 4, 0, 0), [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
        } });

        var left = new DockPanel();
        var gamesHead = new TextBlock { Text = "GAMES", FontSize = 10.5, FontWeight = FontWeight.Bold, LetterSpacing = 1.2, Margin = new Thickness(14, 12, 14, 4),
                                        [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") };
        DockPanel.SetDock(gamesHead, Dock.Top);
        left.Children.Add(gamesHead);
        var checkNew = new StackPanel { Spacing = 4, Margin = new Thickness(14, 6, 14, 10), Children = { CheckNewButton, CheckNewText } };
        CheckNewText.Bind(TextBlock.ForegroundProperty, "Muted");
        DockPanel.SetDock(checkNew, Dock.Bottom);
        left.Children.Add(checkNew);
        left.Children.Add(new ScrollViewer { Content = Games, HorizontalScrollBarVisibility = Avalonia.Controls.Primitives.ScrollBarVisibility.Disabled });

        // the picked game: cover, title and chips, then the two steps
        var top = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 14 };
        _coverHolder.Child = _cover;
        top.Children.Add(_coverHolder);
        top.Children.Add(new StackPanel { Spacing = 6, VerticalAlignment = VerticalAlignment.Center, Width = 230, Children = { _title, UpdateText, _chips } });
        var dumpCard = Card(new StackPanel { Spacing = 4, Children =
        {
            Caps("YOUR DUMP"),
            _dump,
        } });
        _resultCard.Child = new DockPanel { Children = { _resultIcon.Also(i => DockPanel.SetDock(i, Dock.Left)),
                                                         new StackPanel { Spacing = 3, Children = { ResultTitle, Result, ImageText } } } };
        _steps.Children.Add(ChooseButton);
        _steps.Children.Add(_resultCard);
        _steps.Children.Add(MakeButton);
        _steps.Children.Add(FindButton);
        _detail.Children.Add(top);
        _detail.Children.Add(dumpCard);
        _detail.Children.Add(_steps);
        var right = new ScrollViewer
        {
            HorizontalScrollBarVisibility = Avalonia.Controls.Primitives.ScrollBarVisibility.Disabled,
            Content = new Grid { Margin = new Thickness(16), Children = { _detail, _empty } },
        };

        var body = new Grid { ColumnDefinitions = new ColumnDefinitions("*,400"), Margin = new Thickness(14, 0, 14, 0) };
        var leftPane = new Border { Classes = { "pane" }, Margin = new Thickness(0, 0, 5, 0), Child = left };
        var rightPane = new Border { Classes = { "pane" }, Margin = new Thickness(5, 0, 0, 0), Child = right };
        Grid.SetColumn(rightPane, 1);
        body.Children.Add(leftPane); body.Children.Add(rightPane);

        var bannerText = new StackPanel { Spacing = 2, VerticalAlignment = VerticalAlignment.Center, Children = { NoCardText, NoCardHint } };
        var bannerIcon = new TextBlock { Text = "!", FontSize = 18, FontWeight = FontWeight.Bold, Width = 24, VerticalAlignment = VerticalAlignment.Center,
                                         [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Warn") };
        DockPanel.SetDock(bannerIcon, Dock.Left);
        DockPanel.SetDock(OpenCardButton, Dock.Right);
        OpenCardButton.Margin = new Thickness(12, 0, 0, 0);
        NoCardBanner.Child = new DockPanel { Children = { bannerIcon, OpenCardButton, bannerText } };

        var close = new Button { Content = "Close", IsDefault = true, IsCancel = true };
        close.Click += (_, _) => Close();
        var foot = new DockPanel { Margin = new Thickness(20, 12) };
        DockPanel.SetDock(close, Dock.Right);
        foot.Children.Add(close);
        foot.Children.Add(_footText);
        var root = new DockPanel();
        DockPanel.SetDock(head, Dock.Top); DockPanel.SetDock(NoCardBanner, Dock.Top); DockPanel.SetDock(foot, Dock.Bottom);
        root.Children.Add(head); root.Children.Add(NoCardBanner); root.Children.Add(foot); root.Children.Add(body);
        return root;
    }

    static TextBlock Caps(string t) => new() { Text = t, FontSize = 11, FontWeight = FontWeight.Bold, LetterSpacing = 1, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") };

    static Border Card(Control child) => new()
    {
        CornerRadius = new CornerRadius(10), Padding = new Thickness(12), BorderThickness = new Thickness(1), [!Border.BorderBrushProperty] = AppTheme.Dyn("Line"), Child = child,
    };

    /// <summary>Tests: the picked game's chips.</summary>
    public IEnumerable<string> ChipTexts => _chips.Children.OfType<Border>().Select(b => (b.Child as TextBlock)?.Text ?? "");

    static Border Chip(string text, string fg = "Text") => new()
    {
        [!Border.BackgroundProperty] = AppTheme.Dyn("PillBg"), CornerRadius = new CornerRadius(10), Padding = new Thickness(8, 2), Margin = new Thickness(0, 0, 5, 5),
        Child = new TextBlock { Text = text, FontSize = 11, FontWeight = FontWeight.SemiBold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn(fg) },
    };

    static string Players(OnlineGame g) => g.MinPlayers == g.Seats ? $"{g.Seats} players" : $"{g.MinPlayers}–{g.Seats} players";

    static string RegionOf(OnlineGame g) => g.Base.FirstOrDefault()?.Region.ToUpperInvariant() switch { "U" => "USA", "J" => "Japan", "E" => "Europe", var r => r ?? "" };

    /// <summary>The names of the image a game is made from: Redump's, and TOSEC's when the list has one.</summary>
    public static string Expected(OnlineGame g)
    {
        var b = g.Base.FirstOrDefault();
        if (b == null) return "";
        if (b.Redump == null) return $"{b.Product} {b.Region} {b.Version}".Trim();
        return $"{b.Redump} (Redump)" + (b.Tosec != null ? $" or {b.Tosec} (TOSEC)" : "");
    }

    /// <summary>The name of the image that was matched.</summary>
    public static string MatchLabel(OnlineSourceFound f) => f.Label;

    /// <summary>Turns "SATURN BOMBERMAN" into "Saturn Bomberman"; build tags (H8, W17, 4P, II) stay as they are.</summary>
    public static string Pretty(string t) => string.Join(' ', t.Split(' ').Select(w =>
        w.Length <= 3 && w.Any(char.IsAsciiDigit) || w is "II" or "III" ? w : w.Length == 0 ? w : w[0] + w[1..].ToLowerInvariant()));

    Bitmap? CoverOf(OnlineGame g) => _covers.TryGetValue(g, out var b) ? b : _covers[g] = _art(g);

    Control CoverThumb(OnlineGame g, double w, double h) => (CoverOf(g) ?? _tile) is Bitmap bmp
        ? new Image { Source = bmp, Width = w, Height = h, Stretch = Stretch.Uniform }
        : new Border { Width = w, Height = h, CornerRadius = new CornerRadius(4), [!Border.BackgroundProperty] = AppTheme.Dyn("PillBg"),
                       Child = new TextBlock { Text = "?", FontSize = 16, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center,
                                               [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") } };

    Control Row(OnlineGame g)
    {
        bool soon = g.Patches.Count == 0;
        var name = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Children =
            { new TextBlock { Text = _name(g), FontWeight = FontWeight.SemiBold, VerticalAlignment = VerticalAlignment.Center } } };
        if (soon) name.Children.Add(Chip("Coming soon", "Muted").Also(c => c.Margin = new Thickness(0)));
        string region = RegionOf(g);
        var row = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 12, Margin = new Thickness(6, 5), Children =
        {
            CoverThumb(g, 34, 48),
            new StackPanel { Spacing = 2, VerticalAlignment = VerticalAlignment.Center, Children =
            {
                name,
                new TextBlock { Text = Players(g) + (region != "" ? $" · {region} release" : ""), FontSize = 12, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
            } },
        } };
        if (soon) { row.Opacity = 0.5; ToolTip.SetTip(row, "This game's patch is not published yet"); }
        return row;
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
        ImageText.Text = "";
        bool on = Game != null;
        _detail.IsVisible = on;
        _empty.IsVisible = !on;
        if (Game is not { } g) { RefreshCardState(); return; }
        _title.Text = _name(g);
        UpdateText.Text = _updateOf(g) ?? "";
        UpdateText.IsVisible = UpdateText.Text.Length > 0;
        UpdateText.Bind(TextBlock.ForegroundProperty, "Warn");
        MakeButton.Content = UpdateText.IsVisible ? "Update" : "Make disc";
        _cover.Source = CoverOf(g) ?? _tile;
        _cover.Stretch = CoverOf(g) != null ? Stretch.Uniform : Stretch.None;
        _cover.IsVisible = _cover.Source != null;
        _chips.Children.Clear();
        if (RegionOf(g) is { Length: > 0 } region) _chips.Children.Add(Chip(region));
        if (g.Base.FirstOrDefault()?.Product is string p) _chips.Children.Add(Chip(p));
        _chips.Children.Add(Chip(Players(g)));
        if (g.PerSaturn > 1) _chips.Children.Add(Chip($"{g.PerSaturn} on each Saturn"));
        if (g.Hardware is not null) { var (pt, warn) = OnlinePlayed.Chip(g); _chips.Children.Add(Chip(pt, warn ? "Warn" : "Text")); }
        bool soon = g.Patches.Count == 0;
        var b = g.Base.FirstOrDefault();
        _dump.Text = b?.Redump is string r
            ? $"{r}\nfrom Redump" + (b.Tosec is string t ? $", or the TOSEC {t}" : "") + ". Other dumps of this disc will not work."
            : Expected(g) is { Length: > 0 } e ? e : "Not listed yet.";
        ChooseButton.IsVisible = FindButton.IsVisible = MakeButton.IsVisible = !soon;
        MakeButton.IsEnabled = false;
        MakeButton.IsVisible = false;
        ChooseButton.Content = "Choose your disc image…";
        ChooseButton.Classes.Set("primary", !soon);
        if (soon) ShowResult("…", "Muted", "Coming soon", "This game's online patch is not published yet. It will appear here when it is.");
        RefreshCardState();
    }

    void ShowList(OnlineGames list) =>
        Games.ItemsSource = OnlineGameNames.OnePerDisc(list.Games).OrderBy(g => g.Patches.Count == 0).ToList();

    /// <summary>Fetches the list again; the one shown stays when that fails.</summary>
    public async Task CheckForNewGames()
    {
        if (_refresh == null) return;
        CheckNewButton.IsEnabled = false;
        CheckNewText.Text = "Checking…";
        try
        {
            var before = ((Games.ItemsSource as IEnumerable<OnlineGame>) ?? []).Where(g => g.Patches.Count > 0).Select(g => g.MatchId).ToHashSet();
            string? picked = Game?.Title;
            if (await _refresh() is { } list)
            {
                ShowList(list);
                if (picked != null) SelectGame(picked);
                int added = ((Games.ItemsSource as IEnumerable<OnlineGame>) ?? []).Count(g => g.Patches.Count > 0 && !before.Contains(g.MatchId));
                CheckNewText.Text = added > 0 ? $"{added} new game(s) added." : "You have the latest games.";   // counted by match id, since the fetched list replaces the old one
            }
            else CheckNewText.Text = "Could not check right now (offline?). The games shown still work.";
        }
        finally { CheckNewButton.IsEnabled = true; }
    }

    /// <summary>Tests: picks a game in the list.</summary>
    public void SelectGame(string title) => Games.SelectedItem = (Games.ItemsSource as IEnumerable<OnlineGame>)?.FirstOrDefault(g => g.Title == title);

    async Task Choose()
    {
        var files = await StorageProvider.OpenFilePickerAsync(new FilePickerOpenOptions
        {
            Title = "Your disc image of " + (Game is { } g ? _name(g) : "the game"), AllowMultiple = false,
            FileTypeFilter = [new FilePickerFileType("Disc images (.cue, .iso, .ccd, .chd)") { Patterns = ["*.cue", "*.iso", "*.ccd", "*.chd"] }],
        });
        if (files.Count > 0 && files[0].TryGetLocalPath() is string p) await CheckImage(p);
    }

    /// <summary>Checks an image against the picked game and shows the result.</summary>
    public async Task CheckImage(string path)
    {
        if (Game is not { } g) return;
        Done = false;
        Matched = null;
        ShowResult("…", "Muted", "Checking your image…", "");
        ImageText.Text = "";
        ToolTip.SetTip(_resultCard, path);
        ChooseButton.IsEnabled = MakeButton.IsEnabled = false;
        try
        {
            var (found, message) = await _check(g, path);
            Matched = found;
            if (found != null)
            {
                ShowResult("✓", "Green", $"Your image: {_name(g)}, {RegionOf(g)} release", message);
                ImageText.Text = path;
            }
            else ShowResult("!", "Warn", "This image won't work", message);
            ChooseButton.Classes.Set("primary", found == null);
            ChooseButton.Content = found != null ? "Choose another image…" : "Choose your disc image…";
        }
        finally { ChooseButton.IsEnabled = true; RefreshCardState(); }
    }

    async Task FindIn()
    {
        if (Game is not { } g) return;
        var picked = await StorageProvider.OpenFolderPickerAsync(new FolderPickerOpenOptions { Title = "Where your disc images are" });
        if (picked.Count == 0 || picked[0].TryGetLocalPath() is not string dir) return;
        await FindInFolder(dir);
    }

    /// <summary>Looks in a folder for the picked game's image.</summary>
    public async Task FindInFolder(string dir)
    {
        if (Game is not { } g) return;
        ShowResult("…", "Muted", "Looking for your disc…", dir);
        var s = await _find(g, dir);
        if (s.Found.FirstOrDefault(f => f.Game == g) is { } f) await CheckImage(f.Source);
        else ShowResult("!", "Warn", "Not found in that folder", s.Notes.TryGetValue(g, out var note) ? note : $"Nothing in {dir} is {Expected(g)}.");
    }

    /// <summary>Makes the picked game's disc again from the image it was made from last. False when that image is unknown
    /// or gone; the window then asks for it.</summary>
    public async Task<bool> UpdateNow()
    {
        if (Game is not { } g) return false;
        if (_remembered(g) is not string path || !File.Exists(path))
        {
            ShowResult("!", "Warn", "Choose your disc image", "The image this game was made from is not where it was: choose it again.");
            return false;
        }
        await CheckImage(path);
        if (Matched == null) return false;
        await Make();
        return Done;
    }

    public async Task Make()
    {
        if (Matched is not { } f || Game is not { } g || !CardOpen) return;
        MakeButton.IsEnabled = ChooseButton.IsEnabled = false;
        ShowResult("…", "Acc2", "Making your disc…", "Applying the patch to a copy of your image.");
        try
        {
            var (ok, message) = await _make(f);
            if (ok)
            {
                Done = true;
                Matched = null;
                ShowResult("✓", "Green", $"{_name(g)} is ready in Aether Online",
                           "Click Save changes in the main window to put it on the card. Ctrl+Z takes it back.");
                ImageText.Text = "";
                MakeButton.IsVisible = FindButton.IsVisible = ChooseButton.IsVisible = false;
                ChooseButton.Content = "Choose your disc image…";
            }
            else ShowResult("!", "Warn", "The disc was not made", message);
        }
        finally { ChooseButton.IsEnabled = true; RefreshCardState(); }
    }
}
