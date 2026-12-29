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
    /// <summary>The Aether mark on its navy tile (assets/logo/aether_icon_1024.png), packed into Assets/icon.ico at commit time;
    /// loaded once so the title-bar render matches the .exe's icon exactly. Null (never throws) when the resource is
    /// missing, e.g. a build that did not embed it.</summary>
    static readonly Lazy<WindowIcon?> AppIcon = new(() =>
    {
        try { using var s = AssetLoader.Open(new Uri("avares://AetherCardManager/Assets/icon.ico")); return new WindowIcon(s); }
        catch (Exception e) when (e is FileNotFoundException or IOException) { return null; }
    });

    /// <summary>Tests: the window and taskbar icon actually loaded (the embedded Assets/icon.ico resource resolved).</summary>
    public static bool IconLoaded => AppIcon.Value != null;

    /// <summary>The Aether mark (no tile, its glow baked for the dark header; Assets/header_mark.png, 88 x 53, shown at
    /// 44 x 26.5) for the branded header row's own Image -- the native OS title bar/chrome stays
    /// (ExtendClientAreaToDecorationsHint and a custom drag/min/max/close is a cross-platform risk this restyle does not
    /// need), so this is a second, in-content header row just below it, not a chrome replacement.</summary>
    static readonly Lazy<Bitmap?> AppLogoBitmap = new(() =>
    {
        try { using var s = AssetLoader.Open(new Uri("avares://AetherCardManager/Assets/header_mark.png")); return new Bitmap(s); }
        catch (Exception e) when (e is FileNotFoundException or IOException or NotSupportedException or ArgumentException) { return null; }
    });

    /// <summary>The Saturn-menu look (user-approved mockup): the window's own gradient
    /// background and text color, plus a few Style rules for the things that repeat across the window (panes,
    /// buttons, text inputs, the tree/list selection highlight) -- never set on App, so this stays scoped to this
    /// window and never touches AboutWindow or ProblemsWindow, neither of which this restyle covers.</summary>
    void ApplyTheme()
    {
        AppTheme.ApplyToWindow(this);
        // the tree's and the game list's selected/hovered row (".tree .on" / "tr.on" in the mockup): a blue-gradient
        // bar with a left accent edge, on both FolderList and GameList -- Fluent's own ListBoxItem control theme sets
        // an explicit (light-theme, near-black) Foreground on the item container, which ApplyToList corrects.
        foreach (var list in new ListBox[] { ViewsList, GameList, CoversList }) AppTheme.ApplyToList(list);
    }

    // =========================== Layout ===========================

    Control BuildLayout()
    {
        // "Fill missing covers…" (Tools), "Import from Kai/Rings…" and "Tidy saves…" (Saves) are removed for 0.1
        // (user: the bulk cover fill is "too broad and dangerous"; saves import/tidy return post-0.1 with proper
        // UI). Both menus had only those items, so both menus are gone too, not left empty. Per-game Change
        // cover/Restore cover are untouched; the Core save-import/tidy/cover-fill code is untouched, just unreached
        // from here -- see RunImport/RunTidy/FillMissingCovers' own removal notes in git history if this returns.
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

        // The card chip (mockup ".card"): a rounded pane around the drive picker, with a green
        // dot when a card is actually open and read (never lying about "connected" when nothing has been opened).
        var cardDot = new Border { Width = 10, Height = 10, CornerRadius = new CornerRadius(5), [!Border.BackgroundProperty] = AppTheme.Dyn("Placeholder"),
                                   VerticalAlignment = VerticalAlignment.Center };
        _cardDot = cardDot;
        var cardChipLabels = new StackPanel { Children = { CardChipLabel, CardChipSubtitle } };
        // Punch-list round: the drive ComboBox/Refresh read as low-contrast grey boxes inside the chip -- restyled
        // here as minimal-chrome (transparent, no border, just a caret/icon), not via the shared Window-level Style
        // (which every other ComboBox/Button in the app still uses), since only the chip's own pair should look
        // this way.
        DrivePicker.Background = Brushes.Transparent; DrivePicker.BorderThickness = new Thickness(0);
        DrivePicker.Bind(TextBlock.ForegroundProperty, "Muted"); DrivePicker.MinWidth = 0; DrivePicker.Padding = new Thickness(6, 0);
        DrivePicker.HorizontalContentAlignment = HorizontalAlignment.Left;
        // Capped so a long volume label (or the --card dev flag's own full folder path, used only for screenshots
        // and never real hardware) can't balloon the chip and squeeze the search box out of the single-row toolbar.
        DrivePicker.MaxWidth = 150;
        DrivePicker.ItemTemplate = new Avalonia.Controls.Templates.FuncDataTemplate<object>((item, _) =>
            new TextBlock { Text = item?.ToString(), [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), MaxWidth = 150,
                            TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis });
        RefreshDrives.Content = "⟳"; RefreshDrives.Width = 28; RefreshDrives.Padding = new Thickness(0);
        ToolTip.SetTip(RefreshDrives, "Refresh the drive list");
        ToolTip.SetTip(ListModeButton, "Show the games as a list");
        ToolTip.SetTip(CoversModeButton, "Show the games as a wall of covers");
        ToolTip.SetTip(SaveChangesButton, "No unsaved changes");
        // Prepare and Save changes are often disabled (nothing to do); their tips explain that too
        ToolTip.SetShowOnDisabled(PrepareCardButton, true);
        ToolTip.SetShowOnDisabled(SaveChangesButton, true);
        var cardChip = new Border
        {
            // Padding (10,3), not the pane default's own 7: this row's real height should come from its 28px
            // ComboBox/Button contents, not an oversized chip forcing the whole top bar (SearchBox included) taller.
            Classes = { "pane" }, Padding = new Thickness(10, 3), VerticalAlignment = VerticalAlignment.Center,
            Child = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 6, VerticalAlignment = VerticalAlignment.Center,
                                     Children = { cardDot, cardChipLabels, DrivePicker, RefreshDrives } },
        };
        // The search box's "Ctrl F" hint (mockup's own <kbd>) is a decorative overlay, not a real control -- a Grid
        // over the TextBox, right-aligned, IsHitTestVisible false so it never steals a click from the field under it.
        var searchHint = new Border
        {
            [!Border.BackgroundProperty] = AppTheme.Dyn("PillBg"), CornerRadius = new CornerRadius(5), Padding = new Thickness(6, 1),
            Margin = new Thickness(0, 0, 6, 0), HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Center,
            IsHitTestVisible = false,
            Child = new TextBlock { Text = "Ctrl F", [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), FontSize = 11, FontWeight = FontWeight.SemiBold },
        };
        // flex:1, max-width 420 (mockup's own ".search"): grows with the window but never past 420, pill-radius 10
        // (already ApplyToWindow's default TextBox CornerRadius); a Grid, not a StackPanel, so this single child can
        // actually be the DockPanel's own "fill" region below. HorizontalAlignment.Left, not Stretch (advisor
        // round): the DockPanel's fill child is always arranged to the FULL remaining rect between the chip and the
        // right-hand buttons, so once MaxWidth caps this Grid below that rect's width, Stretch alignment centered it
        // in the leftover space instead of sitting next to the chip the way the mockup's own search box does.
        var searchBoxArea = new Grid { MinWidth = 140, HorizontalAlignment = HorizontalAlignment.Stretch, Margin = new Thickness(10, 0, 10, 0),
                                       VerticalAlignment = VerticalAlignment.Center, Children = { SearchBox, searchHint } };
        KeyBindings.Add(new KeyBinding { Gesture = new KeyGesture(Key.F, KeyModifiers.Control), Command = new RelayCommand(() => SearchBox.Focus()) });

        // One toolbar row (punch-list round): chip | search (flex) | [List/Covers toggle's own place, Phase C] |
        // installed pill/Prepare button | Save changes. Batch rename moved to the Edit menu (it has no place of its
        // own in the mockup's own toolbar).
        PrepareCardButton.Click += async (_, _) => await PrepareCard();
        // List/Covers (Phase C, filling in the place the toolbar restructure round reserved): a segmented pair,
        // styled as one pill (shared CornerRadius split left/right) rather than two separate buttons.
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
        // the fill region: column 0 grows with the window up to 420px and sits next to the chip; column 1 takes the rest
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
        // the lobby tick box: a row of its own under the top bar, at the right below Save changes. Inside the bar it
        // pushed the search box under the buttons and the online chip off a window of the default width (seen in the
        // packaged run)
        LobbyBox.HorizontalAlignment = HorizontalAlignment.Right;
        LobbyBox.Margin = new Thickness(8, 0, 16, 4);
        DockPanel.SetDock(LobbyBox, Dock.Top);

        // The left pane is a short, fixed list of views (consolidation round, "the left side becomes a short list of
        // views: what you want to see, not where files live") -- not a folder browser any more. No explicit Width
        // here: the pane's own Grid ColumnDefinition (treeCol, below) sets it, so the splitter's drag has somewhere
        // to apply it.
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
        // Advisor round: GameList's own control-template ScrollViewer defaults its OWN HorizontalScrollBarVisibility
        // to Auto too, same as centerScroll's -- a real screenshot still showed a horizontal thumb at 1065 after
        // widening RecalcTitleColumn's safety margin, which this (a redundant inner bar, not an actual further
        // width overflow) explains. centerScroll is the one and only horizontal scrollbar this list should ever show.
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
        // Resizable columns make the list wider than the pane at the default sizes (coordinator round, "no text
        // anywhere should be unreachable"): one ScrollViewer around header + rows together, so they always scroll in
        // lock-step; vertical scrolling stays GameList's own (it is a ListBox, already virtualized/scrollable).
        // Auto, not Disabled: a tested, deliberate safety valve for a window narrower than this round's own two
        // target sizes (TreeAndProblemsTests, "the game list scrolls horizontally") -- a column would otherwise
        // silently clip below the Title column's own 100px floor. RecalcTitleColumn is what should keep this bar
        // from ever actually appearing at 1400x900/1065x783 specifically; its own buffer is what needed widening.
        var centerScroll = new ScrollViewer { Content = center, HorizontalScrollBarVisibility = ScrollBarVisibility.Auto, VerticalScrollBarVisibility = ScrollBarVisibility.Disabled };
        // Punch-list round, "no horizontal scrollbar at 1400px or 1065px": Title is the one column that grows/
        // shrinks with the window (the mockup's own minmax(0,1fr)), recomputed here on every resize rather than as
        // a real Grid Star column -- the header (_headerRow, a StackPanel of fixed-width Buttons) and the data rows
        // (a Grid built from the same _colWidths) are two independently-measured layouts kept in sync only by both
        // reading that one array, so a Star column in the Grid alone would desync from the header's own static
        // button widths as the window resizes. Recomputing the fixed width here, then rebuilding both from it,
        // reaches the same visual result without that split.
        _centerListContainer = center;
        _centerScroll = centerScroll;
        centerScroll.SizeChanged += (_, e) => { _listAvailWidth = e.NewSize.Width; RecalcTitleColumn(_listAvailWidth, center); };

        // The library pane's own title row (consolidation round, mockup's ".lh") -- fixed, never scrolls with the
        // columns, unlike _headerRow/GameList inside centerScroll above.
        SortBox.SelectionChanged += (_, _) =>
        {
            _sortCol = (SortBox.SelectedItem as string) switch { "Region" => "region", "Genre" => "genre", "Discs" => "disc", _ => "title" };
            _sortDesc = _sortCol == "disc";   // the sets first, most discs first
            BuildGameListHeader();
            RefreshGameList();
        };
        var libraryHeader = new DockPanel { Margin = new Thickness(14, 10, 14, 8) };
        var sortRow = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 6, Children = { new TextBlock { Text = "Sort:", [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), VerticalAlignment = VerticalAlignment.Center }, SortBox } };
        DockPanel.SetDock(sortRow, Dock.Right);
        libraryHeader.Children.Add(sortRow);
        libraryHeader.Children.Add(new StackPanel { Orientation = Orientation.Horizontal, Children = { LibraryTitle, LibrarySubtitle } });
        // Phase C: the cover wall. A WrapPanel of bigger tiles (BuildCoverTile), its own ScrollViewer (vertical
        // only -- a wall wraps instead of needing horizontal scroll), in the same Grid cell as centerScroll so
        // SetCoversMode can just flip IsVisible between the two instead of rebuilding centerContent each time.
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

        // Pane proportions: the Views pane defaults to the mockup's own ~212px (punch-list round, superseding the
        // earlier user-feedback round's ~33%/300px-minimum -- a fixed list of 7 short view names never needed that
        // much room the way a folder tree did); still a draggable splitter, with the last-dragged width remembered
        // across launches (UiSettings) -- never reset by a resize of the window itself, only by dragging again.
        double treeWidth = _settings.TreePaneWidth ?? 212;
        double detailsWidth = Math.Max(280, _settings.DetailsPaneWidth ?? 300);
        var treeCol = new ColumnDefinition(treeWidth, GridUnitType.Pixel) { MinWidth = 180 };
        var centerCol = new ColumnDefinition(1, GridUnitType.Star);
        var detailsCol = new ColumnDefinition(detailsWidth, GridUnitType.Pixel) { MinWidth = 280 };
        var mainGrid = new Grid { ColumnDefinitions = { treeCol, new ColumnDefinition(5, GridUnitType.Pixel), centerCol, new ColumnDefinition(5, GridUnitType.Pixel), detailsCol } };
        // Rounded translucent panels (Saturn-menu look): each pane is wrapped in its own
        // Border.pane (ApplyTheme's Style), never changing what FolderList/GameList/DetailsScrollViewer's own
        // Parent chain is -- just one more layer outside what was already there.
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
        mainGrid.ColumnSpacing = 0;   // the splitters themselves are the gap; a real ColumnSpacing would double it

        // "N problems" (the status-bar pill) is gone (consolidation round): the Views pane's "Needs attention"/
        // "No cover"/"Not in database" rows replace it -- selecting one shows exactly those games, in place, instead
        // of a separate window.
        // Punch-list round, "One bar": Status used to be its own Dock.Bottom row above this one -- a second line
        // for the same "N games · M covers / what's staged / Ctrl+Z to undo" idea the mockup draws as a single row.
        // Status itself is unchanged (every Status.Text assignment across the app still works exactly the same);
        // it just lives in the middle column here now, ellipsised (not wrapped, which would grow the bar's own
        // height) with its full text always available as a tooltip for a long message like "Save changes blocked:".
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

        // The branded header row ("the Saturn-ring logo in the title bar"): the native OS title
        // bar/chrome stays (a custom one is a cross-platform risk this restyle does not need), so this is a second
        // row, just below it, with the same dark overlay + ring logo the mockup's own title bar shows.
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
                    // Credits.Product is already the full "Aether Card Manager" -- a second "Card Manager" label
                    // here used to repeat it (user feedback round).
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

    /// <summary>The header's Aether mark: the PNG as drawn (pale, its glow baked for a dark header) in the Dark theme;
    /// in Light, the same shape filled with the accent blue (the PNG as an opacity mask), since a pale mark would
    /// vanish on the white header bar.</summary>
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

    // ---- View > Theme ----
    readonly MenuItem _lightThemeItem = new() { Header = "_Light", ToggleType = MenuItemToggleType.Radio, GroupName = "theme" };
    readonly MenuItem _darkThemeItem = new() { Header = "_Dark", ToggleType = MenuItemToggleType.Radio, GroupName = "theme" };
    /// <summary>The toolbar's one-click Light/Dark switch (a half-filled circle), beside the List/Covers toggle.</summary>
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

    /// <summary>View > Theme (or the toolbar switch): applies live to every open window and is remembered in the
    /// per-user UI settings.</summary>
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

    /// <summary>A 5px drag handle between two panes ("pane proportions"): resizes the pane's own
    /// ColumnDefinition directly (never rebuilding the Grid mid-drag), highlights on hover/drag, and persists the
    /// new width (UiSettings) once the drag ends.</summary>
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
