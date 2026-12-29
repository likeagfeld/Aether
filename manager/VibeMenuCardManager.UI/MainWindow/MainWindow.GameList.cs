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
    // centered, or the box stretches to the height of the card's controls beside it
    public readonly TextBox SearchBox = new() { PlaceholderText = "Search titles, files or codes", MinWidth = 140, Padding = new Thickness(6, 3, 56, 3), VerticalAlignment = VerticalAlignment.Center };
    public readonly ListBox GameList = new() { SelectionMode = SelectionMode.Multiple };
    /// <summary>The covers view: every game of the current view as a tile, without the folders' rows.</summary>
    public readonly ListBox CoversList = new();
    /// <summary>The List and Covers buttons work as a pair: exactly one is on.</summary>
    public readonly ToggleButton ListModeButton = new() { Content = "☰ List", IsChecked = true };
    public readonly ToggleButton CoversModeButton = new() { Content = "▦ Covers", IsChecked = false };
    bool _coversMode;
    readonly StackPanel _headerRow = new() { Orientation = Orientation.Horizontal };
    /// <summary>The name of the current view above the list, with its counts beside it.</summary>
    public readonly TextBlock LibraryTitle = new() { FontWeight = FontWeight.Bold, FontSize = 15, VerticalAlignment = VerticalAlignment.Center };
    public readonly TextBlock LibrarySubtitle = new() { [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(8, 0, 0, 0) };
    /// <summary>Sorts the list. The Title, Disc and Region headers sort the same way; genre has no column.</summary>
    public readonly ComboBox SortBox = new() { MinWidth = 120, ItemsSource = new[] { "Title", "Region", "Genre", "Discs" }, SelectedIndex = 0 };
    List<object> _view = [];
    string _sortCol = "title";
    bool _sortDesc;

    // The columns and their starting widths. The header and the rows are separate layouts that both read _colWidths, so a
    // star-sized column would let them drift apart; RecalcTitleColumn fits Title instead.
    static readonly (string Header, double Width)[] Columns =
        [("", 64), ("Title", 160), ("Disc", 64), ("Region", 68), ("Loader", 85), ("Status", 170)];

    readonly double[] _colWidths = Columns.Select(c => c.Width).ToArray();
    /// <summary>What RecalcTitleColumn needs when a folder opens or closes. RefreshGameList calls it only when the deepest
    /// level changed, or it would undo a column width the player dragged.</summary>
    Control? _centerListContainer;
    double _listAvailWidth;
    double _lastMaxDepthForRecalc = -1;
    ScrollViewer? _centerScroll, _coversScroll;

    /// <summary>The columns' widths for the header and the rows alike.</summary>
    string ColSpec() => string.Join(",", _colWidths.Select(w => w.ToString(System.Globalization.CultureInfo.InvariantCulture)));
    /// <summary>An indented row takes its indent from its own Title column, so that the other columns line up with the
    /// header.</summary>
    string ColSpec(double indent) => string.Join(",", _colWidths.Select((w, i) => (i == 1 ? Math.Max(40, w - indent) : w).ToString(System.Globalization.CultureInfo.InvariantCulture)));
    double ColSum() => _colWidths.Sum();

    /// <summary>Gives Title the width the other columns leave, within limits; 24 px stay free for the list's own
    /// scrollbar.</summary>
    void RecalcTitleColumn(double availableWidth, Control center)
    {
        if (availableWidth <= 0) return;
        double others = _colWidths.Where((_, i) => i != 1).Sum();
        // 12 px of padding, the splitters and the row margins come on top of the columns' own widths; leave one out and a
        // horizontal scrollbar appears.
        double maxDepth = _view.Count == 0 ? 0 : _view.Max(DepthOf);
        double headerSplitters = (Columns.Length - 1) * 4;
        double rowOwnWidth = 12 + 8;   // a nested row's indent comes out of its own Title column
        double buffer = Math.Max(headerSplitters, rowOwnWidth);
        // Below 110 px for Title the other columns give way first, down to the widths their text still fits; only then does
        // Title shrink to 70.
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
            string col = header.ToLowerInvariant();
            // the first click on Disc puts the sets with the most discs first
            if (col is "title" or "region" or "disc") b.Click += (_, _) => { if (_sortCol == col) _sortDesc = !_sortDesc; else { _sortCol = col; _sortDesc = col == "disc"; } BuildGameListHeader(); RefreshGameList(); };
            _headerButtons.Add(b);
            _headerRow.Children.Add(b);
            if (i < Columns.Length - 1) _headerRow.Children.Add(BuildColumnSplitter(i));
        }
    }

    /// <summary>The 4 px handle between two header cells. It resizes in place: building the header row again would lose the
    /// pointer during the drag.</summary>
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

    /// <summary>The selected game; for a disc set's row, its lead disc.</summary>
    GameRow? SelectedGame => GameList.SelectedItem switch { GameRow r => r, DiscSetListRow d => d.Lead, _ => null };

    Dictionary<string, GameRecord> DbByKey() => Load?.Db.Records.ToDictionary(r => r.Key) ?? new();

    /// <summary>A game's genre: the staged edit, else GAMES.DB's, else "".</summary>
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
            // most discs first; a set's discs stay together in disc order, alternates last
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

    /// <summary>Fills the list. A search looks through every game, whatever the view; "All games" is the folder tree; every
    /// other view is a flat list.</summary>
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
        CoversList.ItemsSource = _view.OfType<GameRow>().ToList();
        RefreshLibraryHeader(q);
        RefreshBucketBar();
        UpdateStatusCounts();
        // Only when the deepest level changed: running this on every refresh would undo a column width the player dragged.
        double maxDepth = _view.Count == 0 ? 0 : _view.Max(DepthOf);
        if (maxDepth != _lastMaxDepthForRecalc)
        {
            _lastMaxDepthForRecalc = maxDepth;
            if (_listAvailWidth > 0 && _centerListContainer != null) RecalcTitleColumn(_listAvailWidth, _centerListContainer);
        }
    }

    /// <summary>Switches between the list and the covers view, and keeps the two buttons opposite.</summary>
    void SetCoversMode(bool covers)
    {
        _coversMode = covers;
        ListModeButton.IsChecked = !covers;
        CoversModeButton.IsChecked = covers;
        if (_centerScroll != null) _centerScroll.IsVisible = !covers;
        if (_coversScroll != null) _coversScroll.IsVisible = covers;
        CoversList.IsVisible = covers;
    }

    /// <summary>One tile of the covers view: the cover and the title, with the whole title as a tooltip.</summary>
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

    /// <summary>Shows the view's name and its counts above the list; a search is named instead of the view under it.</summary>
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
