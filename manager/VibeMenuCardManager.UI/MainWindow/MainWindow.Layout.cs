// Aether Card Manager, GPL-3.0-or-later.
// The main window: the window's layout, menus and light or dark theme.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Primitives;
using Avalonia.Controls.Templates;
using Avalonia.Input;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using Avalonia.Platform;
using VibeMenuCardManager.Core.About;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>The window's icon; null when the build has none.</summary>
    static readonly Lazy<WindowIcon?> AppIcon = new(() =>
    {
        try { using var s = AssetLoader.Open(new Uri("avares://AetherCardManager/Assets/icon.ico")); return new WindowIcon(s); }
        catch (Exception e) when (e is FileNotFoundException or IOException) { return null; }
    });

    /// <summary>Tests: true when the icon was found in the program.</summary>
    public static bool IconLoaded => AppIcon.Value != null;

    /// <summary>The Aether mark in the row under the system's title bar.</summary>
    static readonly Lazy<Bitmap?> AppLogoBitmap = new(() =>
    {
        try { using var s = AssetLoader.Open(new Uri("avares://AetherCardManager/Assets/header_mark.png")); return new Bitmap(s); }
        catch (Exception e) when (e is FileNotFoundException or IOException or NotSupportedException or ArgumentException) { return null; }
    });

    /// <summary>Styles this window only; the other windows style themselves.</summary>
    void ApplyTheme()
    {
        AppTheme.ApplyToWindow(this);
        foreach (var list in new ListBox[] { ViewsList, GameList, CoversList }) AppTheme.ApplyToList(list);
    }

    Control BuildLayout()
    {
        var menu = new Menu
        {
            Items =
            {
                new MenuItem { Header = "_File", Items = { MI("Open card…", async () => await PickCard()),
                                                            MI("Refresh", () => OpenCard(CardPath.Text ?? "")),
                                                            MI("Export report…", async () => await ExportReport()),
                                                            new Separator(),
                                                            MI("Open backups folder", OpenBackupsFolder),
                                                            MI("Restore from backup…", async () => await ShowRestoreWindow()),
                                                            new Separator(),
                                                            MI("Menu settings…", async () => await EditMenuSettings()),
                                                            MI("Convert disc images…", async () => await new ConvertWindow(_settings).ShowDialog(this)),
                                                            MI("Make Aether Online discs from my images…", async () => await MakeOnlineDiscs()),
                                                            MI(LiteMenuItem, async () => await ShowLite()),
                                                            MI("Set up Aether Online…", async () => await ShowOnlineSetup()),
                                                            MI("Make a theme from a picture…", async () => await MakeTheme()),
                                                            MI("Export covers…", async () => await ExportCovers()),
                                                            MI("Import covers…", async () => await ImportCovers()),
                                                            MI("Saves on the card…", async () => await ShowSaves()),
                                                            MI("Import saves from Kai / Rings…", async () => await ShowImport()),
                                                            MI(OlderImportMenuItem, async () => await ImportOlderSettings()),
                                                            new Separator(), MI("Exit", Close) } },
                _editMenu,
                new MenuItem { Header = "_View", Items = { MI("Expand all", () => SetAllCollapsed(false)),
                                                            MI("Collapse all", () => SetAllCollapsed(true)),
                                                            new Separator(),
                                                            new MenuItem { Header = "_Theme", Items = { _lightThemeItem, _darkThemeItem } } } },
                new MenuItem { Header = "_Help", Items = { MI("Check for updates…", async () => await CheckForUpdates(manual: true)),
                                                            _autoUpdateItem,
                                                            new Separator(),
                                                            MI("Send feedback…", async () => await new FeedbackWindow(AetherBuildForReport(), context: FeedbackContextFor()).ShowDialog(this)),
                                                            MI("About", async () => await new AboutWindow().ShowDialog(this)) } },
            },
        };

        // The dot is green only when a card is open and was read.
        var cardDot = new Border { Width = 10, Height = 10, CornerRadius = new CornerRadius(5), [!Border.BackgroundProperty] = AppTheme.Dyn("Placeholder"),
                                   VerticalAlignment = VerticalAlignment.Center };
        _cardDot = cardDot;
        var cardChipLabels = new StackPanel { Children = { CardChipLabel, CardChipSubtitle } };
        // Styled here and not in the shared style: only these two look like this.
        DrivePicker.Background = Brushes.Transparent; DrivePicker.BorderThickness = new Thickness(0);
        DrivePicker.Bind(TextBlock.ForegroundProperty, "Muted"); DrivePicker.MinWidth = 0; DrivePicker.Padding = new Thickness(6, 0);
        DrivePicker.HorizontalContentAlignment = HorizontalAlignment.Left;
        // A long volume label must not push the search box out of the toolbar.
        DrivePicker.MaxWidth = 150;
        DrivePicker.ItemTemplate = new Avalonia.Controls.Templates.FuncDataTemplate<object>((item, _) =>
            new TextBlock { Text = item?.ToString(), [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), MaxWidth = 150,
                            TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis });
        RefreshDrives.Content = "⟳"; RefreshDrives.Width = 28; RefreshDrives.Padding = new Thickness(0);
        ToolTip.SetTip(RefreshDrives, "Refresh the drive list");
        ToolTip.SetTip(ListModeButton, "Show the games as a list");
        ToolTip.SetTip(CoversModeButton, "Show the games as a wall of covers");
        ToolTip.SetTip(SaveChangesButton, "No unsaved changes");
        // these two are often disabled, and their tooltips say why
        ToolTip.SetShowOnDisabled(PrepareCardButton, true);
        ToolTip.SetShowOnDisabled(SaveChangesButton, true);
        var cardChip = new Border
        {
            // a small margin, so that this box does not make the whole top row taller
            Classes = { "pane" }, Padding = new Thickness(10, 3), VerticalAlignment = VerticalAlignment.Center,
            Child = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 6, VerticalAlignment = VerticalAlignment.Center,
                                     Children = { cardDot, cardChipLabels, DrivePicker, RefreshDrives } },
        };
        // The "Ctrl F" hint only lies over the box: a click must reach the box under it.
        var searchHint = new Border
        {
            [!Border.BackgroundProperty] = AppTheme.Dyn("PillBg"), CornerRadius = new CornerRadius(5), Padding = new Thickness(6, 1),
            Margin = new Thickness(0, 0, 6, 0), HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Center,
            IsHitTestVisible = false,
            Child = new TextBlock { Text = "Ctrl F", [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), FontSize = 11, FontWeight = FontWeight.SemiBold },
        };
        var searchBoxArea = new Grid { MinWidth = 140, HorizontalAlignment = HorizontalAlignment.Stretch, Margin = new Thickness(10, 0, 10, 0),
                                       VerticalAlignment = VerticalAlignment.Center, Children = { SearchBox, searchHint } };
        KeyBindings.Add(new KeyBinding { Gesture = new KeyGesture(Key.F, KeyModifiers.Control), Command = new RelayCommand(() => SearchBox.Focus()) });

        PrepareCardButton.Click += async (_, _) => await PrepareCard();
        ListModeButton.CornerRadius = new CornerRadius(8, 0, 0, 8);
        CoversModeButton.CornerRadius = new CornerRadius(0, 8, 8, 0);
        ListModeButton.Padding = CoversModeButton.Padding = new Thickness(10, 5);
        ListModeButton.Click += (_, _) => SetCoversMode(false);
        CoversModeButton.Click += (_, _) => SetCoversMode(true);
        var viewModeToggle = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 1, VerticalAlignment = VerticalAlignment.Center,
                                              Children = { ListModeButton, CoversModeButton } };
        var topBarRight = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, VerticalAlignment = VerticalAlignment.Center,
                                           Children = { ThemeToggleButton, viewModeToggle, PrepareCardButton, SaveChangesButton, OnlineBar } };
        DockPanel.SetDock(cardChip, Dock.Left);
        DockPanel.SetDock(topBarRight, Dock.Right);
        // column 0 grows with the window up to 420 px, beside the card's controls; column 1 takes the rest
        var searchFlex = new Grid { ColumnDefinitions = { new ColumnDefinition(1, GridUnitType.Star) { MaxWidth = 430 }, new ColumnDefinition(0.0001, GridUnitType.Star) }, Children = { searchBoxArea } };
        var topBar = new DockPanel { Margin = new Thickness(8, 6), Children = { cardChip, topBarRight, searchFlex } };
        DockPanel.SetDock(topBar, Dock.Top);

        _editMenu.Items.Add(_undoItem);
        _editMenu.Items.Add(_redoItem);
        _editMenu.Items.Add(new Separator());
        _editMenu.Items.Add(_batchRenameItem);
        _batchRenameItem.Click += async (_, _) => await BatchRenameSelected();
        _editMenu.SubmenuOpened += (_, _) => { RefreshUndoRedoMenu(); _batchRenameItem.IsEnabled = BatchRenameButton.IsEnabled; };
        _undoItem.Click += (_, _) => UndoLast();
        _redoItem.Click += (_, _) => RedoLast();
        KeyBindings.Add(new KeyBinding { Gesture = new KeyGesture(Key.Z, KeyModifiers.Control), Command = new RelayCommand(UndoLast) });
        KeyBindings.Add(new KeyBinding { Gesture = new KeyGesture(Key.Y, KeyModifiers.Control), Command = new RelayCommand(RedoLast) });

        DrivePicker.SelectionChanged += (_, _) => OnDrivePicked();
        RefreshDrives.Click += (_, _) => RefreshDriveList();
        SearchBox.TextChanged += (_, _) => RefreshGameList();
        SaveChangesButton.Click += async (_, _) => await SaveChanges();
        LobbyBox.IsCheckedChanged += (_, _) => LobbyTicked();
        BatchRenameButton.Click += async (_, _) => await BatchRenameSelected();

        DockPanel.SetDock(NotSystemDrive, Dock.Top);
        // The lobby tick box has a row of its own: in the bar it pushed other controls out of the window.
        LobbyBox.HorizontalAlignment = HorizontalAlignment.Right;
        LobbyBox.Margin = new Thickness(8, 0, 16, 4);
        DockPanel.SetDock(LobbyBox, Dock.Top);

        // no width here: the splitter sets the column's (treeCol, below)
        var leftContent = new DockPanel();
        SwitchModeButton.Click += async (_, _) => await SwitchMenuMode();
        var viewsFooter = new Border { Padding = new Thickness(10), BorderThickness = new Thickness(0, 1, 0, 0), [!Border.BorderBrushProperty] = AppTheme.Dyn("Line"),
                                       Child = new StackPanel { Children = { MenuModeText, SwitchModeButton, MenuBinNote, ViewsFooterText } } };
        DockPanel.SetDock(viewsFooter, Dock.Bottom);
        leftContent.Children.Add(viewsFooter);
        var welcome = BuildOnlineWelcome();
        DockPanel.SetDock(welcome, Dock.Top);
        leftContent.Children.Add(welcome);
        leftContent.Children.Add(new ScrollViewer { Content = ViewsList, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled });
        var left = leftContent;
        ViewsList.ItemTemplate = new FuncDataTemplate<object>((item, _) => item switch
        {
            string header => BuildViewSectionHeader(header),
            NavViewItem v => BuildViewItemView(v),
            _ => new TextBlock(),
        }, supportsRecycling: true);
        ViewsList.SelectionChanged += (_, _) => _ = OnViewSelected();

        GameList.AddHandler(KeyDownEvent, OnLibraryKeyDown, Avalonia.Interactivity.RoutingStrategies.Tunnel);

        BuildGameListHeader();
        GameList.ItemsPanel = new FuncTemplate<Panel?>(() => new VirtualizingStackPanel());
        // Off, or the list shows a second horizontal scrollbar inside centerScroll's.
        ScrollViewer.SetHorizontalScrollBarVisibility(GameList, ScrollBarVisibility.Disabled);
        GameList.ItemTemplate = new FuncDataTemplate<object>((item, _) => item switch
        {
            FolderListRow f => BuildFolderRowView(f),
            DiscSetListRow d => BuildDiscSetRowView(d),
            GameRow r => BuildGameRowView(r),
            PendingAddRow p => BuildPendingAddRowView(p),
            PendingOnlineRow o => BuildPendingOnlineRowView(o),
            _ => new TextBlock(),
        }, supportsRecycling: true);
        GameList.SelectionChanged += (_, _) => OnGameSelectionChanged();
        WireGameListContextMenu(GameList);
        var center = new DockPanel { MinWidth = ColSum() };
        DockPanel.SetDock(_headerRow, Dock.Top);
        center.Children.Add(_headerRow);
        center.Children.Add(GameList);
        // One ScrollViewer around the header and the rows, so that they scroll sideways together. RecalcTitleColumn
        // normally keeps its bar away; a very narrow window needs it.
        var centerScroll = new ScrollViewer { Content = center, HorizontalScrollBarVisibility = ScrollBarVisibility.Auto, VerticalScrollBarVisibility = ScrollBarVisibility.Disabled };
        // Title is fitted here on every resize; the header and the rows cannot share a star-sized column.
        _centerListContainer = center;
        _centerScroll = centerScroll;
        centerScroll.SizeChanged += (_, e) => { _listAvailWidth = e.NewSize.Width; RecalcTitleColumn(_listAvailWidth, center); };

        SortBox.SelectionChanged += (_, _) =>
        {
            _sortCol = (SortBox.SelectedItem as string) switch { "Region" => "region", "Genre" => "genre", "Discs" => "disc", _ => "title" };
            _sortDesc = _sortCol == "disc";   // the sets with the most discs first
            BuildGameListHeader();
            RefreshGameList();
        };
        var libraryHeader = new DockPanel { Margin = new Thickness(14, 10, 14, 8) };
        var sortRow = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 6, Children = { new TextBlock { Text = "Sort:", [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), VerticalAlignment = VerticalAlignment.Center }, SortBox } };
        DockPanel.SetDock(sortRow, Dock.Right);
        libraryHeader.Children.Add(sortRow);
        libraryHeader.Children.Add(new StackPanel { Orientation = Orientation.Horizontal, Children = { LibraryTitle, LibrarySubtitle } });
        // The covers view shares the list's cell; SetCoversMode only switches which of the two is visible.
        CoversList.ItemsPanel = new FuncTemplate<Panel?>(() => new WrapPanel());
        CoversList.ItemTemplate = new FuncDataTemplate<object>((item, _) => item is GameRow r ? BuildCoverTile(r) : new TextBlock(), supportsRecycling: true);
        CoversList.SelectionChanged += (_, _) => { if (CoversList.SelectedItem is GameRow r) GameList.SelectedItem = r; };
        CoversList.IsVisible = false;
        var coversScroll = new ScrollViewer { Content = CoversList, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, IsVisible = false };
        _coversScroll = coversScroll;
        var centerSwitch = new Grid { Children = { centerScroll, coversScroll } };

        var centerContent = new DockPanel();
        DockPanel.SetDock(libraryHeader, Dock.Top);
        centerContent.Children.Add(libraryHeader);
        var bucketBar = BuildBucketBar();
        DockPanel.SetDock(bucketBar, Dock.Top);
        centerContent.Children.Add(bucketBar);
        centerContent.Children.Add(centerSwitch);

        var side = BuildSidePanel();

        // The pane keeps the width the player dragged it to, also over a restart.
        double treeWidth = _settings.TreePaneWidth ?? 212;
        double detailsWidth = Math.Max(280, _settings.DetailsPaneWidth ?? 300);
        var treeCol = new ColumnDefinition(treeWidth, GridUnitType.Pixel) { MinWidth = 180 };
        var centerCol = new ColumnDefinition(1, GridUnitType.Star);
        var detailsCol = new ColumnDefinition(detailsWidth, GridUnitType.Pixel) { MinWidth = 280 };
        var mainGrid = new Grid { ColumnDefinitions = { treeCol, new ColumnDefinition(5, GridUnitType.Pixel), centerCol, new ColumnDefinition(5, GridUnitType.Pixel), detailsCol } };
        var leftPane = new Border { Classes = { "pane" }, Margin = new Thickness(0, 10, 4, 10), Child = left };
        var centerPane = new Border { Classes = { "pane" }, Margin = new Thickness(4, 10, 4, 10), Child = centerContent };
        side.Classes.Add("pane");
        side.Margin = new Thickness(4, 10, 0, 10);
        Grid.SetColumn(leftPane, 0); Grid.SetColumn(centerPane, 2); Grid.SetColumn(side, 4);
        var treeSplitter = BuildPaneSplitter(treeCol, growsRight: true, () => { _settings.TreePaneWidth = treeCol.Width.Value; _settings.Save(); });
        var detailsSplitter = BuildPaneSplitter(detailsCol, growsRight: false, () => { _settings.DetailsPaneWidth = detailsCol.Width.Value; _settings.Save(); });
        Grid.SetColumn(treeSplitter, 1); Grid.SetColumn(detailsSplitter, 3);
        mainGrid.Children.Add(leftPane); mainGrid.Children.Add(treeSplitter); mainGrid.Children.Add(centerPane);
        mainGrid.Children.Add(detailsSplitter); mainGrid.Children.Add(side);
        mainGrid.Margin = new Thickness(14, 0, 14, 12);
        mainGrid.ColumnSpacing = 0;   // the splitters are the gap

        // The status line shares one row with the counts. It is cut off, not wrapped, so its tooltip carries the whole text.
        var statusBar = new Grid { ColumnDefinitions = new ColumnDefinitions("Auto,*,Auto,Auto,Auto,Auto"), Margin = new Thickness(8, 4) };
        Status.TextWrapping = Avalonia.Media.TextWrapping.NoWrap;
        Status.TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis;
        Status.Margin = new Thickness(12, 0);
        Status.PropertyChanged += (_, e) => { if (e.Property == TextBlock.TextProperty) ToolTip.SetTip(Status, Status.Text); };
        Grid.SetColumn(CountsText, 0); Grid.SetColumn(Status, 1); Grid.SetColumn(UnsavedText, 2); Grid.SetColumn(Progress, 3); Grid.SetColumn(WorkBar, 4); Grid.SetColumn(CancelButton, 5);
        WorkBar.Margin = new Thickness(8, 0, 4, 0);
        UnsavedText.Margin = Progress.Margin = new Thickness(12, 0, 0, 0);
        statusBar.Children.Add(CountsText); statusBar.Children.Add(Status); statusBar.Children.Add(UnsavedText);
        statusBar.Children.Add(Progress); statusBar.Children.Add(WorkBar); statusBar.Children.Add(CancelButton);
        DockPanel.SetDock(statusBar, Dock.Bottom);

        var headerRow = new Border
        {
            [!Border.BackgroundProperty] = AppTheme.Dyn("HeaderBarBg"), BorderThickness = new Thickness(0, 0, 0, 1), [!Border.BorderBrushProperty] = AppTheme.Dyn("Line"),
            Padding = new Thickness(14, 8),
            Child = new StackPanel
            {
                Orientation = Orientation.Horizontal, Spacing = 10,
                Children =
                {
                    HeaderLogo(),
                    new TextBlock { Text = $"{Credits.Product}", FontWeight = FontWeight.Bold, FontSize = 15, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Acc2"), VerticalAlignment = VerticalAlignment.Center },
                    new TextBlock { Text = Credits.Version, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), VerticalAlignment = VerticalAlignment.Center },
                },
            },
        };
        DockPanel.SetDock(headerRow, Dock.Top);

        statusBar.Bind(Border.BackgroundProperty, "HeaderBg");

        var root = new DockPanel();
        root.Children.Add(headerRow);
        DockPanel.SetDock(menu, Dock.Top);
        root.Children.Add(menu);
        root.Children.Add(statusBar);
        root.Children.Add(topBar);
        root.Children.Add(LobbyBox);
        DockPanel.SetDock(UpdateBanner, Dock.Top);
        root.Children.Add(UpdateBanner);
        root.Children.Add(NotSystemDrive);
        root.Children.Add(mainGrid);
        return root;
    }

    /// <summary>The Aether mark. It is drawn for a dark header, so the Light theme uses its shape filled with blue.</summary>
    static Control HeaderLogo()
    {
        if (AppLogoBitmap.Value is not Bitmap logo) return new Panel { IsVisible = false };
        return new Panel
        {
            Width = 44, Height = 26.5,
            Children =
            {
                new Image { Source = logo, [!IsVisibleProperty] = AppTheme.Dyn("IsDark") },
                new Border { [!Border.BackgroundProperty] = AppTheme.Dyn("Acc"), [!IsVisibleProperty] = AppTheme.Dyn("IsLight"),
                             OpacityMask = new ImageBrush(logo) { Stretch = Stretch.Uniform } },
            },
        };
    }

    readonly MenuItem _lightThemeItem = new() { Header = "_Light", ToggleType = MenuItemToggleType.Radio, GroupName = "theme" };
    readonly MenuItem _darkThemeItem = new() { Header = "_Dark", ToggleType = MenuItemToggleType.Radio, GroupName = "theme" };
    public readonly Button ThemeToggleButton = new()
    {
        Width = 30, Height = 30, Padding = new Thickness(0), VerticalAlignment = VerticalAlignment.Center,
        HorizontalContentAlignment = HorizontalAlignment.Center, VerticalContentAlignment = VerticalAlignment.Center,
        Content = new Panel
        {
            Width = 14, Height = 14,
            Children =
            {
                new Avalonia.Controls.Shapes.Ellipse { Width = 14, Height = 14, StrokeThickness = 1.6, [!Avalonia.Controls.Shapes.Shape.StrokeProperty] = AppTheme.Dyn("Text") },
                new Avalonia.Controls.Shapes.Path { Data = Geometry.Parse("M 7,0 A 7,7 0 0 0 7,14 Z"), [!Avalonia.Controls.Shapes.Shape.FillProperty] = AppTheme.Dyn("Text") },
            },
        },
    };

    void WireThemeControls()
    {
        _lightThemeItem.Click += (_, _) => SetTheme(ThemeKind.Light);
        _darkThemeItem.Click += (_, _) => SetTheme(ThemeKind.Dark);
        ThemeToggleButton.Click += (_, _) => SetTheme(AppTheme.Kind == ThemeKind.Light ? ThemeKind.Dark : ThemeKind.Light);
        RefreshThemeControls();
    }

    /// <summary>Changes the theme of every open window and remembers it.</summary>
    public void SetTheme(ThemeKind kind)
    {
        AppTheme.Use(kind);
        _settings.Theme = kind.ToString();
        _settings.Save();
        RefreshThemeControls();
    }

    void RefreshThemeControls()
    {
        _lightThemeItem.IsChecked = AppTheme.Kind == ThemeKind.Light;
        _darkThemeItem.IsChecked = AppTheme.Kind == ThemeKind.Dark;
        ToolTip.SetTip(ThemeToggleButton, AppTheme.Kind == ThemeKind.Light ? "Switch to the Dark theme" : "Switch to the Light theme");
    }

    static MenuItem MI(string text, Action action) => new() { Header = text, Command = new RelayCommand(action) };
    static MenuItem MI(string text, Func<Task> action) => new() { Header = text, Command = new RelayCommand(() => _ = action()) };

    /// <summary>The 5 px handle between two panes. It resizes the column in place, and calls `onReleased` when the drag
    /// ends.</summary>
    Control BuildPaneSplitter(ColumnDefinition col, bool growsRight, Action onReleased)
    {
        var split = new Border { Width = 5, Background = Brushes.Transparent, Cursor = new Cursor(StandardCursorType.SizeWestEast) };
        Point? dragFrom = null;
        double startWidth = 0;
        split.PointerEntered += (_, _) => split.Bind(Border.BackgroundProperty, "HoverOverlay");
        split.PointerExited += (_, _) => { if (dragFrom == null) split.Bind(Border.BackgroundProperty, "Clear"); };
        split.PointerPressed += (_, e) => { dragFrom = e.GetPosition(this); startWidth = col.Width.Value; e.Pointer.Capture(split); };
        split.PointerMoved += (_, e) =>
        {
            if (dragFrom is not Point from) return;
            double dx = e.GetPosition(this).X - from.X;
            col.Width = new GridLength(Math.Max(col.MinWidth, startWidth + (growsRight ? dx : -dx)), GridUnitType.Pixel);
        };
        split.PointerReleased += (_, e) =>
        {
            if (dragFrom == null) return;
            dragFrom = null;
            e.Pointer.Capture(null);
            split.Bind(Border.BackgroundProperty, "Clear");
            onReleased();
        };
        return split;
    }
}
