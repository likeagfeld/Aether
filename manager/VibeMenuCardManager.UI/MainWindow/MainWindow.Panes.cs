// Aether Card Manager, GPL-3.0-or-later.
// The main window's three panes: the views, the library and the details, with the splitters between them.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Primitives;
using Avalonia.Controls.Templates;
using Avalonia.Input;
using Avalonia.Layout;
using Avalonia.Media;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    Grid BuildPanes()
    {
        var views = new Border { Classes = { "pane" }, Margin = new Thickness(0, 10, 4, 10), Child = BuildViewsPane() };
        var library = new Border { Classes = { "pane" }, Margin = new Thickness(4, 10, 4, 10), Child = BuildLibraryPane() };
        var details = BuildSidePanel();
        details.Classes.Add("pane");
        details.Margin = new Thickness(4, 10, 0, 10);

        // The panes keep the widths the player dragged them to, also over a restart.
        var viewsColumn = new ColumnDefinition(_settings.TreePaneWidth ?? 212, GridUnitType.Pixel) { MinWidth = 180 };
        var libraryColumn = new ColumnDefinition(1, GridUnitType.Star);
        var detailsColumn = new ColumnDefinition(Math.Max(280, _settings.DetailsPaneWidth ?? 300), GridUnitType.Pixel) { MinWidth = 280 };
        var viewsSplitter = BuildPaneSplitter(viewsColumn, growsRight: true, () => { _settings.TreePaneWidth = viewsColumn.Width.Value; _settings.Save(); });
        var detailsSplitter = BuildPaneSplitter(detailsColumn, growsRight: false, () => { _settings.DetailsPaneWidth = detailsColumn.Width.Value; _settings.Save(); });

        var grid = new Grid
        {
            ColumnDefinitions = { viewsColumn, new ColumnDefinition(5, GridUnitType.Pixel), libraryColumn, new ColumnDefinition(5, GridUnitType.Pixel), detailsColumn },
            Margin = new Thickness(14, 0, 14, 12),
            ColumnSpacing = 0,   // the splitters are the gap
        };
        AddColumns(grid, views, viewsSplitter, library, detailsSplitter, details);
        return grid;
    }

    /// <summary>Puts each control into the next column, from the left.</summary>
    static void AddColumns(Grid grid, params Control[] controls)
    {
        for (int column = 0; column < controls.Length; column++)
        {
            Grid.SetColumn(controls[column], column);
            grid.Children.Add(controls[column]);
        }
    }

    static void AddDocked(DockPanel panel, Dock side, Control child)
    {
        DockPanel.SetDock(child, side);
        panel.Children.Add(child);
    }

    DockPanel BuildViewsPane()
    {
        var pane = new DockPanel();   // no width here: the splitter sets the column's (BuildPanes)
        SwitchModeButton.Click += async (_, _) => await SwitchMenuMode();
        var footer = new Border { Padding = new Thickness(10), BorderThickness = new Thickness(0, 1, 0, 0), [!Border.BorderBrushProperty] = AppTheme.Dyn("Line"),
                                  Child = new StackPanel { Children = { MenuModeText, SwitchModeButton, MenuBinNote, ViewsFooterText } } };
        AddDocked(pane, Dock.Bottom, footer);
        AddDocked(pane, Dock.Top, BuildOnlineWelcome());
        pane.Children.Add(new ScrollViewer { Content = ViewsList, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled });
        ViewsList.ItemTemplate = new FuncDataTemplate<object>((item, _) => item switch
        {
            string header => BuildViewSectionHeader(header),
            NavViewItem v => BuildViewItemView(v),
            _ => new TextBlock(),
        }, supportsRecycling: true);
        ViewsList.SelectionChanged += (_, _) => _ = OnViewSelected();
        return pane;
    }

    DockPanel BuildLibraryPane()
    {
        var gameTable = BuildGameTable();
        var header = BuildLibraryHeader();
        // The covers view shares the list's cell; SetCoversMode only switches which of the two is visible.
        var listOrCovers = new Grid { Children = { gameTable, BuildCoversView() } };
        var pane = new DockPanel();
        AddDocked(pane, Dock.Top, header);
        AddDocked(pane, Dock.Top, BuildBucketBar());
        pane.Children.Add(listOrCovers);
        return pane;
    }

    /// <summary>The list of games under its column headers.</summary>
    ScrollViewer BuildGameTable()
    {
        GameList.AddHandler(KeyDownEvent, OnLibraryKeyDown, Avalonia.Interactivity.RoutingStrategies.Tunnel);
        BuildGameListHeader();
        GameList.ItemsPanel = new FuncTemplate<Panel?>(() => new VirtualizingStackPanel());
        // Off, or the list shows a second horizontal scrollbar inside the outer one's.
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
        var table = new DockPanel { MinWidth = ColSum() };
        AddDocked(table, Dock.Top, _headerRow);
        table.Children.Add(GameList);
        // One ScrollViewer around the header and the rows, so that they scroll sideways together. RecalcTitleColumn
        // normally keeps its bar away; a very narrow window needs it.
        var scroll = new ScrollViewer { Content = table, HorizontalScrollBarVisibility = ScrollBarVisibility.Auto, VerticalScrollBarVisibility = ScrollBarVisibility.Disabled };
        // Title is fitted here on every resize; the header and the rows cannot share a star-sized column.
        _centerListContainer = table;
        _centerScroll = scroll;
        scroll.SizeChanged += (_, e) => { _listAvailWidth = e.NewSize.Width; RecalcTitleColumn(_listAvailWidth, table); };
        return scroll;
    }

    DockPanel BuildLibraryHeader()
    {
        SortBox.SelectionChanged += (_, _) =>
        {
            _sortCol = (SortBox.SelectedItem as string) switch { "Region" => "region", "Genre" => "genre", "Discs" => "disc", _ => "title" };
            _sortDesc = _sortCol == "disc";   // the sets with the most discs first
            BuildGameListHeader();
            RefreshGameList();
        };
        var header = new DockPanel { Margin = new Thickness(14, 10, 14, 8) };
        var sortRow = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 6, Children = { new TextBlock { Text = "Sort:", [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), VerticalAlignment = VerticalAlignment.Center }, SortBox } };
        AddDocked(header, Dock.Right, sortRow);
        header.Children.Add(new StackPanel { Orientation = Orientation.Horizontal, Children = { LibraryTitle, LibrarySubtitle } });
        return header;
    }

    ScrollViewer BuildCoversView()
    {
        CoversList.ItemsPanel = new FuncTemplate<Panel?>(() => new WrapPanel());
        CoversList.ItemTemplate = new FuncDataTemplate<object>((item, _) => item is GameRow r ? BuildCoverTile(r) : new TextBlock(), supportsRecycling: true);
        CoversList.SelectionChanged += (_, _) => { if (CoversList.SelectedItem is GameRow r) GameList.SelectedItem = r; };
        CoversList.IsVisible = false;
        _coversScroll = new ScrollViewer { Content = CoversList, HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled, IsVisible = false };
        return _coversScroll;
    }

    /// <summary>The 5 px handle between two panes. It resizes the column in place, and calls `onReleased` when the drag
    /// ends.</summary>
    Control BuildPaneSplitter(ColumnDefinition column, bool growsRight, Action onReleased)
    {
        var splitter = new Border { Width = 5, Background = Brushes.Transparent, Cursor = new Cursor(StandardCursorType.SizeWestEast) };
        Point? dragFrom = null;
        double startWidth = 0;
        splitter.PointerEntered += (_, _) => splitter.Bind(Border.BackgroundProperty, "HoverOverlay");
        splitter.PointerExited += (_, _) => { if (dragFrom == null) splitter.Bind(Border.BackgroundProperty, "Clear"); };
        splitter.PointerPressed += (_, e) => { dragFrom = e.GetPosition(this); startWidth = column.Width.Value; e.Pointer.Capture(splitter); };
        splitter.PointerMoved += (_, e) =>
        {
            if (dragFrom is not Point from) return;
            double dx = e.GetPosition(this).X - from.X;
            column.Width = new GridLength(Math.Max(column.MinWidth, startWidth + (growsRight ? dx : -dx)), GridUnitType.Pixel);
        };
        splitter.PointerReleased += (_, e) =>
        {
            if (dragFrom == null) return;
            dragFrom = null;
            e.Pointer.Capture(null);
            splitter.Bind(Border.BackgroundProperty, "Clear");
            onReleased();
        };
        return splitter;
    }
}
