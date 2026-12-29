// Aether Card Manager, GPL-3.0-or-later.
// The main window: the library list: columns, sorting, search, the covers view.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Primitives;
using Avalonia.Input;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using Avalonia.Styling;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    // VerticalAlignment.Center (user feedback round): without it, this TextBox stretches to the top bar's own row
    // height (set by the taller "SD card" chip on the other side of the same DockPanel row), ending up noticeably
    // taller than the drive ComboBox/Refresh button next to it, which both size to their own content.
    public readonly TextBox SearchBox = new() { PlaceholderText = "Search titles, files or codes", MinWidth = 140, Padding = new Thickness(6, 3, 56, 3), VerticalAlignment = VerticalAlignment.Center };
    public readonly ListBox GameList = new() { SelectionMode = SelectionMode.Multiple };
    /// <summary>Phase C: the cover-wall alternative to GameList's own row list -- every GameRow in the current
    /// view/filter, flattened (a cover wall has no use for a folder's own row), each its own bigger tile
    /// (BuildCoverTile). A ListBox, not a plain ItemsControl, so it keeps the same keyboard/selection behavior.</summary>
    public readonly ListBox CoversList = new();
    /// <summary>The toolbar's List/Covers segmented toggle (punch-list round reserved this place; Phase C fills
    /// it in) -- two mutually-exclusive ToggleButtons, not a single one, so both states read as a real segmented
    /// control (the mockup's own pair) rather than one lone on/off switch.</summary>
    public readonly ToggleButton ListModeButton = new() { Content = "☰ List", IsChecked = true };
    public readonly ToggleButton CoversModeButton = new() { Content = "▦ Covers", IsChecked = false };
    bool _coversMode;
    readonly StackPanel _headerRow = new() { Orientation = Orientation.Horizontal };
    /// <summary>The library pane's own header (consolidation round, mockup's ".lh"): the active view's name and a
    /// live count/subtitle, plus the Sort dropdown.</summary>
    public readonly TextBlock LibraryTitle = new() { FontWeight = FontWeight.Bold, FontSize = 15, VerticalAlignment = VerticalAlignment.Center };
    public readonly TextBlock LibrarySubtitle = new() { [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(8, 0, 0, 0) };
    /// <summary>Title/Region/Genre/Discs (the coordinator: "a single-entry dropdown looks broken" -- all are already
    /// in the data and cheap to sort on). Clicking the Title, Disc or Region column header sorts the same way
    /// (BuildGameListHeader); Genre has no column of its own, dropdown-only.</summary>
    public readonly ComboBox SortBox = new() { MinWidth = 120, ItemsSource = new[] { "Title", "Region", "Genre", "Discs" }, SelectedIndex = 0 };
    List<object> _view = [];
    string _sortCol = "title";
    bool _sortDesc;

    // Column headers and their starting widths (coordinator round: resizable, so these are only the defaults --
    // _colWidths is what every header cell, row cell and the shared MinWidth actually reads). Consolidation round:
    // Code/Folder are gone as separate columns (Code moved to the inspector's own chips, Folder is now the row's own
    // position in the tree) -- Status replaces the lone "⚠" with the mockup's pill set. Disc (n/N, 0.2) is back as a
    // column of its own, sortable. Column 0 is wide enough for a folder row's chevron + its own thumbnail side by side.
    // Punch-list round: a fixed pixel budget, not true minmax(0,1fr) -- the header (_headerRow, a StackPanel of
    // fixed-width Buttons) and the data rows (a Grid with these same widths) are kept in sync only by both reading
    // _colWidths, so a Star/flex column in the Grid alone would desync from the header's static buttons as the
    // window resizes. Title's own 160 here is only its starting value -- RecalcTitleColumn (below) recomputes it on
    // every resize to fill whatever the other four columns don't need, the mockup's own minmax(0,1fr) without a
    // real Star column. Status stays comfortably above the 128px the status pills need so "Not in DB"/"Cover
    // pack"/"Edited"/a star never clip (screenshot-verified at both 1400x900 and 1065x783).
    static readonly (string Header, double Width)[] Columns =
        [("", 64), ("Title", 160), ("Disc", 64), ("Region", 68), ("Loader", 85), ("Status", 170)];

    readonly double[] _colWidths = Columns.Select(c => c.Width).ToArray();
    /// <summary>RecalcTitleColumn's own target and its last known available width -- a folder expanding/collapsing
    /// (ToggleCollapsed, via RefreshGameList below) can change the deepest row's own depth without the window
    /// itself resizing, so RefreshGameList re-checks the Title width too, not only centerScroll.SizeChanged. Gated
    /// on maxDepth actually changing (_lastMaxDepthForRecalc), not run on every RefreshGameList call: a user's own
    /// manual drag-resize of the Title column (BuildColumnSplitter, which also calls RefreshGameList) must survive
    /// a later refresh that has nothing to do with indentation -- a real test caught this recomputing (and
    /// silently undoing) a manual resize the very first time something else refreshed the list afterward.</summary>
    Control? _centerListContainer;
    double _listAvailWidth;
    double _lastMaxDepthForRecalc = -1;
    /// <summary>Phase C: the two Views the toolbar's List/Covers toggle swaps between -- set once in BuildLayout,
    /// read by SetCoversMode.</summary>
    ScrollViewer? _centerScroll, _coversScroll;

    /// <summary>The row Grid's column spec, shared by the header and every data row so a drag-resize (coordinator
    /// round) moves both together; its sum is the list's MinWidth, so a narrow window gets a horizontal scrollbar
    /// (ScrollViewer.SetHorizontalScrollBarVisibility on GameList) instead of silently clipping a column.</summary>
    string ColSpec() => string.Join(",", _colWidths.Select(w => w.ToString(System.Globalization.CultureInfo.InvariantCulture)));
    /// <summary>A row indented `indent` px gives that much up from its Title column, so Region/Loader/Status line up
    /// with the header on every row, nested or not (polish round).</summary>
    string ColSpec(double indent) => string.Join(",", _colWidths.Select((w, i) => (i == 1 ? Math.Max(40, w - indent) : w).ToString(System.Globalization.CultureInfo.InvariantCulture)));
    double ColSum() => _colWidths.Sum();

    /// <summary>Title (_colWidths[1]) grows or shrinks to fill whatever the other four columns don't need, so the
    /// game list fills the available width at any window size instead of leaving a gap (wide) or forcing a
    /// horizontal scrollbar (narrow) -- see centerScroll.SizeChanged's own comment for why this is a recompute, not
    /// a real Star column. 24px is a ListBox's own vertical scrollbar reserve (centerScroll's horizontal bar is
    /// Auto, but GameList's internal vertical one still eats into availableWidth); the 100/500 clamp keeps the
    /// column sane at both an unusually narrow and an unusually wide window.</summary>
    void RecalcTitleColumn(double availableWidth, Control center)
    {
        if (availableWidth <= 0) return;
        double others = _colWidths.Where((_, i) => i != 1).Sum();
        // The real rendered width is ColSum() plus a few things _colWidths itself doesn't account for: the header's
        // own 4px splitters between Columns.Length-1 cells (BuildGameListHeader), ApplyToList's own ListBoxItem
        // Padding (6+6 horizontal), and a nested row's own left margin (4 + depth*20, BuildGameRowView/
        // BuildFolderRowView) -- the deepest row in the current _view, not just depth 0, or an expanded folder two
        // levels deep would still get a scrollbar. A headless-test probe (ScrollViewer.Extent vs .Viewport) pinned
        // this exactly: Extent - ColSum() was 40px at maxDepth 1 and 60px at maxDepth 2, precisely 12 (ListBoxItem
        // padding) + 8 (row margin's own 4-left-base + 4-right) + depth*20 -- no extra fudge factor needed once this
        // is right, confirmed the same probe way.
        double maxDepth = _view.Count == 0 ? 0 : _view.Max(DepthOf);
        double headerSplitters = (Columns.Length - 1) * 4;
        double rowOwnWidth = 12 + 8;   // a nested row gives its indent up from its own Title column (ColSpec(indent))
        double buffer = Math.Max(headerSplitters, rowOwnWidth);
        // Floor 70, not 100: at 1065x783 with the Views pane at 212px and the inspector at its 280px floor, the
        // same probe measured only 78px left for Title after Region/Loader/Status/cover and the row overhead above
        // -- a 100px floor was the actual cause of the scrollbar this was meant to prevent (Title couldn't shrink
        // low enough to fit, not that the arithmetic was short). 70px still shows a few characters plus an ellipsis.
        // 1065x783 (the residual thin line at the list's foot was this list's horizontal scrollbar: Title hit its floor
        // and the row overflowed by ~9px): below a 110px Title, Status, Loader and Region give up their slack first,
        // down to 124/76/68 (Region keeps room for its own header), so Title has room and nothing scrolls sideways.
        // Disc gives up to 48 ("2/4" still fits; "1/3 (alt)" ellipsizes, its tooltip whole).
        double[] wide = [.. Columns.Skip(2).Select(c => c.Width)], narrow = [48, 68, 76, 124];
        double slack = wide.Sum() - narrow.Sum();
        double need = Math.Clamp(110 - (availableWidth - (Columns[0].Width + wide.Sum()) - buffer), 0, slack);
        double[] was = [.. _colWidths];
        for (int i = 0; i < wide.Length; i++) _colWidths[i + 2] = wide[i] - (wide[i] - narrow[i]) * (need / slack);
        others = _colWidths.Where((_, i) => i != 1).Sum();
        double title = Math.Clamp(availableWidth - others - buffer, 70, 500);
        if (Math.Abs(was[1] - title) < 0.5 && Enumerable.Range(2, wide.Length).All(i => Math.Abs(was[i] - _colWidths[i]) < 0.5)) return;
        _colWidths[1] = title;
        center.MinWidth = ColSum();
        BuildGameListHeader();
        RefreshGameList();
    }

    readonly List<Button> _headerButtons = [];

    void BuildGameListHeader()
    {
        _headerRow.Children.Clear();
        _headerButtons.Clear();
        _headerRow.Bind(Border.BackgroundProperty, "HeaderBg");
        _headerRow.MinWidth = ColSum();
        for (int i = 0; i < Columns.Length; i++)
        {
            var (header, _) = Columns[i];
            var b = new Button { Content = header == "" ? " " : (header.ToUpperInvariant() + (_sortCol == header.ToLowerInvariant() ? (_sortDesc ? " ▼" : " ▲") : "")),
                                 Width = _colWidths[i], HorizontalContentAlignment = HorizontalAlignment.Left,
                                 Background = Brushes.Transparent, BorderThickness = new Thickness(0), FontWeight = FontWeight.Bold,
                                 [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Acc2"), FontSize = 12 };
            // Clicking a column header sorts the same way the Sort dropdown does (consolidation round) -- Title,
            // Disc and Region; Genre is dropdown-only (there is no Genre column to click).
            string col = header.ToLowerInvariant();
            // Disc's first click is most discs first (the sets on top), like picking "Discs" in the dropdown.
            if (col is "title" or "region" or "disc") b.Click += (_, _) => { if (_sortCol == col) _sortDesc = !_sortDesc; else { _sortCol = col; _sortDesc = col == "disc"; } BuildGameListHeader(); RefreshGameList(); };
            _headerButtons.Add(b);
            _headerRow.Children.Add(b);
            if (i < Columns.Length - 1) _headerRow.Children.Add(BuildColumnSplitter(i));
        }
    }

    /// <summary>A 4px drag handle between two header cells ("resizable columns"): drags
    /// _colWidths[i] and resizes the header button and the row MinWidth in place (never rebuilding _headerRow mid-
    /// drag, which would drop the pointer capture) -- RefreshGameList() alone is enough to re-lay the data rows.
    /// A splitter's own width is not part of _colWidths, so it does not shrink the columns it sits between.</summary>
    Control BuildColumnSplitter(int i)
    {
        var split = new Border { Width = 4, Background = Brushes.Transparent, Cursor = new Cursor(StandardCursorType.SizeWestEast) };
        Point? dragFrom = null;
        double startWidth = 0;
        split.PointerPressed += (_, e) => { dragFrom = e.GetPosition(this); startWidth = _colWidths[i]; e.Pointer.Capture(split); };
        split.PointerMoved += (_, e) =>
        {
            if (dragFrom is not Point from) return;
            _colWidths[i] = Math.Max(24, startWidth + (e.GetPosition(this).X - from.X));
            _headerButtons[i].Width = _colWidths[i];
            _headerRow.MinWidth = ColSum();
            RefreshGameList();
        };
        split.PointerReleased += (_, e) => { dragFrom = null; e.Pointer.Capture(null); };
        return split;
    }

    /// <summary>The selected game: a game row itself, or a disc set row's lead disc (what the menu launches and names
    /// the set by), so the inspector and its buttons act on the set's row as on its first disc.</summary>
    GameRow? SelectedGame => GameList.SelectedItem switch { GameRow r => r, DiscSetListRow d => d.Lead, _ => null };

    Dictionary<string, GameRecord> DbByKey() => Load?.Db.Records.ToDictionary(r => r.Key) ?? new();

    /// <summary>A row's genre (the consolidation round's Sort dropdown, and the details panel's own Genre field):
    /// a staged USEREDIT.INI edit first, else GAMES.DB's own genre table, else "" (never automatic for an unmatched
    /// game -- there is no record to read one from).</summary>
    string GenreFor(GameRow row, Dictionary<string, GameRecord> db)
    {
        var edit = row.Key != "" ? Load?.UserEdits.GetValueOrDefault(row.Key) : null;
        if (edit?.Genre is { Length: > 0 } eg) return eg;
        return db.TryGetValue(row.Key, out var rec) && rec.Genre != 0xFF && Load != null && rec.Genre < Load.Db.Genres.Count
            ? Load.Db.Genres[rec.Genre] : "";
    }

    List<GameRow> SortGames(IEnumerable<GameRow> rows, Dictionary<string, GameRecord> db)
    {
        if (_sortCol == "disc")
        {
            // by how many discs (descending: most first), then a set's discs together in disc order, alternates after
            var keyed = rows.Select(r => (Row: r, D: DiscOf(r), Group: _slotOf.TryGetValue(r, out var s) ? s.Set.Name : r.DisplayTitle(db, Load?.UserEdits))).ToList();
            var byTotal = _sortDesc ? keyed.OrderByDescending(k => k.D.Total) : keyed.OrderBy(k => k.D.Total);
            return [.. byTotal.ThenBy(k => k.Group, StringComparer.OrdinalIgnoreCase).ThenBy(k => k.D.Disc).ThenBy(k => k.D.Alt)
                              .ThenBy(k => k.Row.Path, StringComparer.Ordinal).Select(k => k.Row)];
        }
        Func<GameRow, object> key = _sortCol switch
        {
            "code" => r => r.Code, "region" => r => r.RegionText,
            "loader" => r => r.Loader, "folder" => r => r.Folder, "problems" => r => ProblemCountFor(r),
            "genre" => r => GenreFor(r, db),
            _ => r => r.DisplayTitle(db, Load?.UserEdits),
        };
        var cmp = Comparer<object>.Create((a, b) => Comparer.DefaultInvariant.Compare(a, b));
        return (_sortDesc ? rows.OrderByDescending(key, cmp) : rows.OrderBy(key, cmp)).ToList();
    }

    /// <summary>The one library list's contents (consolidation round): a text search always flattens to every
    /// matching game, cutting across whatever view is active. Otherwise, "All games" is the real folder tree,
    /// recursively walked and interleaved with its own games, honoring _collapsed (BuildLibraryTree); every other
    /// view is a flat, cross-folder filter over Load.Rows, no folders at all -- a view is "what you want to see",
    /// not a place to browse into.</summary>
    void RefreshGameList()
    {
        _gameDepth.Clear();
        if (Load == null || Load.Problem != null) { GameList.ItemsSource = _view = []; UpdateStatusCounts(); return; }
        RecomputeDiscSets();
        _discSetsFresh = true;
        var db = DbByKey();
        string q = (SearchBox.Text ?? "").Trim();
        if (q != "")
        {
            var rows = Load.Rows.Where(r => !r.Removed)
                .Where(r => r.DisplayTitle(db, Load?.UserEdits).Contains(q, StringComparison.OrdinalIgnoreCase)
                         || r.Code.Contains(q, StringComparison.OrdinalIgnoreCase) || r.FileName.Contains(q, StringComparison.OrdinalIgnoreCase));
            _view = SortGames(rows, db).Cast<object>().ToList();
        }
        else if (_activeView == LibraryView.All)
        {
            _view = BuildLibraryTree(db);
        }
        else if (_activeView is LibraryView.DiscSets or LibraryView.DiscSetsReview)
        {
            _view = BuildDiscSetTree(db);
        }
        else if (IsBucketView(_activeView))
        {
            _view = BuildBucketList(db);
        }
        else
        {
            var problems = FindProblems();
            CurrentProblems = problems;
            IEnumerable<GameRow> rows = Load.Rows.Where(r => !r.Removed);
            rows = _activeView switch
            {
                LibraryView.Favorites => rows.Where(r => r.Favorite),
                LibraryView.Recent => rows.Where(r => Load.RecentPaths.Contains(r.Path)),
                LibraryView.Attention => rows.Where(r => problems.Any(p => p.Row == r)),
                LibraryView.NoCover => rows.Where(NoCoverAnywhere),
                LibraryView.NotInDb => rows.Where(r => r.Sid != null && r.Key == ""),
                _ => rows,
            };
            _view = SortGames(rows, db).Cast<object>().ToList();
        }
        GameList.ItemsSource = _view;
        // Phase C: the cover wall flattens -- a folder row has no cover-wall meaning of its own, only the games
        // under it do, so this is just the GameRows already in _view, whatever the list view's own current
        // filter/collapsed-folder state left in it.
        CoversList.ItemsSource = _view.OfType<GameRow>().ToList();
        RefreshLibraryHeader(q);
        RefreshBucketBar();
        UpdateStatusCounts();
        // A folder expanding/collapsing changes the deepest visible row's own indent without the window itself
        // resizing (centerScroll.SizeChanged, which this would otherwise rely on alone) -- re-check here too, but
        // only when maxDepth actually changed: this runs on every refresh (a search keystroke, a favorite toggle,
        // a manual column drag's own RefreshGameList call), and re-running RecalcTitleColumn on all of those would
        // silently undo a manual Title-column resize the next time anything else refreshed the list.
        double maxDepth = _view.Count == 0 ? 0 : _view.Max(DepthOf);
        if (maxDepth != _lastMaxDepthForRecalc)
        {
            _lastMaxDepthForRecalc = maxDepth;
            if (_listAvailWidth > 0 && _centerListContainer != null) RecalcTitleColumn(_listAvailWidth, _centerListContainer);
        }
    }

    /// <summary>Phase C: swaps the center pane between GameList's own row list and CoversList's wall of tiles --
    /// ListModeButton/CoversModeButton are a segmented pair, not two independent toggles, so this is the one place
    /// that keeps them (and the two ScrollViewers) in the opposite state from each other.</summary>
    void SetCoversMode(bool covers)
    {
        _coversMode = covers;
        ListModeButton.IsChecked = !covers;
        CoversModeButton.IsChecked = covers;
        if (_centerScroll != null) _centerScroll.IsVisible = !covers;
        if (_coversScroll != null) _coversScroll.IsVisible = covers;
        CoversList.IsVisible = covers;
    }

    /// <summary>One tile in the cover wall (Phase C): a bigger cover (ThumbFor's own bitmap, or NoCoverThumb's
    /// hatched placeholder -- the same two sources BuildGameRowView's own thumbnail uses, just larger), the title
    /// beneath it wrapped to two lines, and a tooltip with the full title for whatever that truncates.</summary>
    Control BuildCoverTile(GameRow row)
    {
        Control cover = ThumbFor(row) is Bitmap thumb
            ? new Image { Width = 100, Height = 140, Stretch = Stretch.Uniform, Source = thumb, [!Visual.EffectProperty] = AppTheme.Dyn("TileEffect") }
            : NoCoverThumb(100, 140);
        string text = row.DisplayTitle(DbByKey(), Load?.UserEdits);
        var title = new TextBlock
        {
            Text = text, Width = 108, TextAlignment = Avalonia.Media.TextAlignment.Center, TextWrapping = Avalonia.Media.TextWrapping.Wrap,
            FontSize = 11, FontWeight = FontWeight.SemiBold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Text"), MaxHeight = 32,
        };
        var tile = new StackPanel { Width = 108, Margin = new Thickness(6), Spacing = 4, Children = { cover, title } };
        ToolTip.SetTip(tile, text);
        return tile;
    }

    /// <summary>The library pane's own title row (consolidation round, mockup's ".lh"): the active view's name, and
    /// a subtitle -- "N games · M folders" for "All games" (unfiltered, matching the old tree's own count), else
    /// just "N games" (a flat, cross-folder view has no folder count of its own). A text search names itself
    /// instead of whatever view is still selected underneath it.</summary>
    void RefreshLibraryHeader(string searchText)
    {
        int games = _view.OfType<GameRow>().Count();
        if (searchText != "") { LibraryTitle.Text = "Search results"; LibrarySubtitle.Text = $"{games} game{(games == 1 ? "" : "s")}"; return; }
        LibraryTitle.Text = _activeView switch
        {
            LibraryView.Favorites => "Favorites", LibraryView.Recent => "Recently played", LibraryView.Attention => "Needs attention",
            LibraryView.NoCover => "No cover", LibraryView.NotInDb => "Not in database", LibraryView.DiscSets => "Disc sets",
            LibraryView.DiscSetsReview => "Disc sets to review", _ => "All games",
        };
        if (IsBucketView(_activeView)) { LibraryTitle.Text = BucketTitle(); LibrarySubtitle.Text = BucketSubtitle(); return; }
        if (_activeView is LibraryView.DiscSets or LibraryView.DiscSetsReview)
        {
            int review = DiscSetList.Count(v => v.NeedsReview);
            LibrarySubtitle.Text = $"{DiscSetList.Count} disc set{(DiscSetList.Count == 1 ? "" : "s")} · {review} to review";
            return;
        }
        LibrarySubtitle.Text = _activeView == LibraryView.All && Load != null
            ? $"{games} game{(games == 1 ? "" : "s")} · {Load.Folders.Count(f => f.Path != "")} folder{(Load.Folders.Count(f => f.Path != "") == 1 ? "" : "s")}"
            : $"{games} game{(games == 1 ? "" : "s")}";
    }

    static class Comparer
    {
        public static readonly StringComparer DefaultInvariant = StringComparer.OrdinalIgnoreCase;
    }

    void OnGameSelectionChanged()
    {
        BatchRenameButton.IsEnabled = GameList.SelectedItems?.OfType<GameRow>().Any() == true;
        if (GameList.SelectedItem is FolderListRow flr) ShowFolderDetails(flr.Folder.Path);
        else ShowDetails(SelectedGame);
    }
}
