// Aether Card Manager, GPL-3.0-or-later.
// The main window: how a game, a disc set and a folder look in the library list.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using Avalonia.VisualTree;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    GameRow? _editingRow;

    /// <summary>The number of problems this game has now.</summary>
    public int ProblemCountFor(GameRow row) => CurrentProblems.Count(p => p.Row == row);

    /// <summary>One game's row: cover, title over file name, disc, region, loader and status. Indented by folder depth in
    /// "All games", flat elsewhere.</summary>
    Control BuildGameRowView(GameRow row)
    {
        int depth = _gameDepth.GetValueOrDefault(row, 0);
        var grid = new Grid { ColumnDefinitions = new ColumnDefinitions(ColSpec(depth * 20)), Margin = new Thickness(4 + depth * 20, 3, 4, 3), MinWidth = ColSum() - depth * 20 };
        Control cover = ThumbFor(row) is Bitmap thumb
            ? new Image { Width = 28, Height = 36, Stretch = Stretch.Uniform, Source = thumb }
            : NoCoverThumb(26, 36);
        Grid.SetColumn(cover, 0);

        Control titleCell;
        if (_editingRow == row)
        {
            var box = new TextBox { Text = row.TitleOverride != "" ? row.TitleOverride : row.DisplayTitle(DbByKey(), Load?.UserEdits) };
            box.AttachedToVisualTree += (_, _) => { box.Focus(); box.SelectAll(); };
            box.KeyDown += (_, e) =>
            {
                if (e.Key == Avalonia.Input.Key.Enter) { CommitRename(row, box.Text ?? ""); }
                else if (e.Key == Avalonia.Input.Key.Escape) { _editingRow = null; RefreshGameList(); }
            };
            box.LostFocus += (_, _) => { if (_editingRow == row) CommitRename(row, box.Text ?? ""); };
            titleCell = box;
        }
        else
        {
            var db = DbByKey();
            string? online = OnlineBucketTitle(row, db);
            string text = online ?? row.DisplayTitle(db, Load?.UserEdits);
            string dbTitle = DbTitle(row, db);
            int n = ProblemCountFor(row);
            var titleLine = new TextBlock { Text = text, VerticalAlignment = VerticalAlignment.Center, TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis,
                                            FontWeight = FontWeight.SemiBold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Text") };
            // The file's own name is the main line, as in Satiator Rings; the database title is below it.
            string second = online != null ? row.DisplayTitle(db, Load?.UserEdits) : dbTitle != "" ? dbTitle : row.Key == "" ? "Not in database" : "";
            if (InSetView && _slotOf.TryGetValue(row, out var slot) && slot.Slot.Alt) second = second != "" ? $"{second} (alternate)" : "(alternate)";
            var fileLine = new TextBlock { Text = second, VerticalAlignment = VerticalAlignment.Center,
                                           TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis, FontSize = 11.5, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"),
                                           FontStyle = dbTitle == "" ? FontStyle.Italic : FontStyle.Normal };
            // a gap before the Disc column, so that a cut-off title never runs into "1/3"
            var stack = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 8, 0), Children = { titleLine, fileLine } };
            string tip = n > 0 ? string.Join("\n", CurrentProblems.Where(p => p.Row == row).Select(p => $"{Problem.KindText(p.Kind)}: {p.Explanation}")) : text;
            ToolTip.SetTip(stack, tip);
            ToolTip.SetTip(titleLine, tip);   // the tests look for the tooltip on the text itself
            stack.DoubleTapped += (_, _) => { _editingRow = row; RefreshGameList(); };
            titleCell = stack;
        }
        Grid.SetColumn(titleCell, 1);

        var disc = DiscCell(row);
        var region = Cell(RegionLabel(row));
        var loader = Cell(row.Loader == "auto" ? "Auto" : row.Loader.ToUpperInvariant());
        var status = BuildStatusCell(row);
        Grid.SetColumn(disc, 2); Grid.SetColumn(region, 3); Grid.SetColumn(loader, 4); Grid.SetColumn(status, 5);

        grid.Children.Add(cover); grid.Children.Add(titleCell); grid.Children.Add(disc); grid.Children.Add(region); grid.Children.Add(loader); grid.Children.Add(status);
        return grid;
    }

    /// <summary>The Status column: one pill for the cover the menu will show, "Edited" for a staged change, and a star for
    /// a favorite.</summary>
    Control BuildStatusCell(GameRow row)
    {
        var panel = new WrapPanel { VerticalAlignment = VerticalAlignment.Center };
        // An unreadable disc header (Sid is null) is another problem, not "Not in DB".
        if (row.Sid != null && row.Key == "") panel.Children.Add(StatusPill("Not in DB", "Warn"));
        else if (NoCoverAnywhere(row)) panel.Children.Add(StatusPill("No cover", "Warn"));
        else if (row.HasBox || row.PendingCover != null) panel.Children.Add(StatusPill("Your cover", "Muted"));
        else
        {
            var pill = StatusPill(PackLabel(row) is string l ? $"{l} cover" : "Cover pack", "Muted");
            if (!row.HasArt) ToolTip.SetTip(pill, "From the bundled cover pack: it goes on the card at the next Save changes or Prepare");
            panel.Children.Add(pill);
        }
        if (row.Key != "" && CheatsOnFor(row.Key) is int on and > 0)
            panel.Children.Add(StatusPill($"{on} cheat{(on == 1 ? "" : "s")} on", "Acc2"));
        if (row.Dirty) panel.Children.Add(StatusPill("Edited", "Acc2"));
        AddBucketPills(row, panel);
        if (row.Favorite) panel.Children.Add(new TextBlock { Text = "★", [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Gold"), VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(2, 0, 0, 0) });
        return panel;
    }

    static Border StatusPill(string text, string fg) => new()
    {
        [!Border.BackgroundProperty] = AppTheme.Dyn("PillBg"), CornerRadius = new CornerRadius(10), Padding = new Thickness(7, 1), Margin = new Thickness(0, 0, 4, 2),
        Child = new TextBlock { Text = text, [!TextBlock.ForegroundProperty] = AppTheme.Dyn(fg), FontSize = 11, FontWeight = FontWeight.SemiBold },
    };

    /// <summary>The second line of a game's row: the player's own title, else the one from GAMES.DB, else "".</summary>
    string DbTitle(GameRow row, Dictionary<string, GameRecord> db)
    {
        if (row.Key != "" && Load?.UserEdits.GetValueOrDefault(row.Key) is { Title.Length: > 0 } ue) return ue.Title;
        return row.Key != "" && db.TryGetValue(row.Key, out var rec) ? rec.TitleEn : "";
    }

    /// <summary>The region as one label, never raw area letters. A disc with several areas goes by its file name or
    /// GAMES.DB, then by the first of US, JP and EU it has, else "Multi"; one with no readable area goes by GAMES.DB, then
    /// its file name.</summary>
    public string RegionLabel(GameRow row)
    {
        static string Name(char c) => c switch { 'U' => "US", 'J' => "JP", 'E' => "EU", 'T' => "TW", 'B' => "BR", _ => "" };
        string area = new string([.. row.RegionText.ToUpperInvariant().Where(c => "JTUEBKAL".Contains(c)).Distinct()]);
        string fromName = row.Path.Contains("(USA", StringComparison.OrdinalIgnoreCase) || row.Path.Contains("(US)", StringComparison.Ordinal) ? "US"
                        : row.Path.Contains("(Japan", StringComparison.OrdinalIgnoreCase) || row.Path.Contains("(JP)", StringComparison.Ordinal) ? "JP"
                        : row.Path.Contains("(Europe", StringComparison.OrdinalIgnoreCase) || row.Path.Contains("(EU)", StringComparison.Ordinal) ? "EU" : "";
        string fromDb = row.Key != "" && DbByKey().TryGetValue(row.Key, out var rec) && GamesDb.RegionLettersFrom(rec.RegionFlags) is { Length: 1 } one ? Name(one[0]) : "";
        if (area.Length == 1 && Name(area[0]) != "") return Name(area[0]);
        if (area.Length == 0) return fromDb != "" ? fromDb : fromName != "" ? fromName : "—";
        if (fromName != "" && area.Contains(fromName == "US" ? 'U' : fromName == "JP" ? 'J' : 'E')) return fromName;
        if (fromDb != "" && area.Contains(fromDb[0] == 'U' ? 'U' : fromDb[0] == 'J' ? 'J' : fromDb[0] == 'E' ? 'E' : '?')) return fromDb;
        foreach (char c in "UJE") if (area.Contains(c)) return Name(c);
        return "Multi";
    }

    /// <summary>The placeholder for a game with no cover, in the list and in the details.</summary>
    static Control NoCoverThumb(double w, double h) => new Grid
    {
        Width = w, Height = h,
        Children =
        {
            new Border { [!Border.BackgroundProperty] = AppTheme.Dyn("Placeholder"), CornerRadius = new CornerRadius(3) },
            AppTheme.Hatch(w, h).Also(p => p.Opacity = 0.6),
            new TextBlock { Text = "?", [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), FontWeight = FontWeight.Bold, FontSize = Math.Max(11, h * 0.4),
                            HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center },
        },
    };

    /// <summary>The picture for a folder with no cover of its own. Drawn from shapes: a folder emoji looks different, or
    /// colorless, from one system to the next.</summary>
    static Control FolderGlyph() => new Grid
    {
        Width = 26, Height = 36,
        Children =
        {
            new Border { Width = 11, Height = 5, CornerRadius = new CornerRadius(2, 2, 0, 0), [!Border.BackgroundProperty] = AppTheme.Dyn("Gold"),
                        HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(-5, -8, 0, 0) },
            new Border { Width = 20, Height = 14, CornerRadius = new CornerRadius(2), [!Border.BackgroundProperty] = AppTheme.Dyn("Gold"),
                        HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 2, 0, 0) },
        },
    };

    static TextBlock Cell(string text)
    {
        var tb = new TextBlock { Text = text, VerticalAlignment = VerticalAlignment.Center, TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis,
                                 [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Text") };
        if (text != "") ToolTip.SetTip(tb, text);
        return tb;
    }

    /// <summary>The Disc column: the slot in the disc's set ("2/4", "1/3 (alt)"), else the number in its header, else
    /// "1/1".</summary>
    public string DiscText(GameRow row)
    {
        var (d, t, alt) = DiscOf(row);
        return $"{d}/{t}" + (alt ? " (alt)" : "");
    }

    (int Disc, int Total, bool Alt) DiscOf(GameRow row) =>
        _slotOf.TryGetValue(row, out var s) ? (s.Slot.Disc, s.Set.Total, s.Slot.Alt)
        : row.DiscTotal > 1 && row.Disc >= 1 && row.Disc <= row.DiscTotal ? (row.Disc, row.DiscTotal, false) : (1, 1, false);

    TextBlock DiscCell(GameRow row)
    {
        var (_, total, _) = DiscOf(row);
        var tb = Cell(DiscText(row));
        tb.FontWeight = FontWeight.SemiBold;
        if (total <= 1) tb.Bind(TextBlock.ForegroundProperty, AppTheme.Dyn("Muted"));
        return tb;
    }

    bool InSetView => _activeView is LibraryView.DiscSets or LibraryView.DiscSetsReview && (SearchBox.Text ?? "").Trim() == "";

    /// <summary>A disc set's own row in the "Disc sets" views, with its status or the reason it needs a review. Its discs
    /// follow it unless it is folded; its key is one no folder path can have.</summary>
    Control BuildDiscSetRowView(DiscSetListRow d)
    {
        var v = d.Set;
        var lead = d.Lead;
        var grid = new Grid { ColumnDefinitions = new ColumnDefinitions(ColSpec()), Margin = new Thickness(4, 2, 4, 2), MinWidth = ColSum() };
        bool collapsed = _collapsed.Contains(d.Key);
        var chevron = Chevron(collapsed, () => ToggleCollapsed(d.Key), collapsed ? "Show this set's discs" : "Hide this set's discs");
        Control art = ThumbFor(lead) is Bitmap thumb ? new Image { Width = 28, Height = 36, Stretch = Stretch.Uniform, Source = thumb } : NoCoverThumb(26, 36);
        var cover = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 4, VerticalAlignment = VerticalAlignment.Center, Children = { chevron, art } };
        int alts = v.Slots.Count(s => s.Alt);
        string sub = (v.Organized ? "In one folder" : "Not organized") + (alts > 0 ? $" · {alts} alternate{(alts == 1 ? "" : "s")}" : "");
        var title = new StackPanel
        {
            VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 8, 0),
            Children =
            {
                new TextBlock { Text = v.Name, FontWeight = FontWeight.SemiBold, TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Text") },
                new TextBlock { Text = sub, FontSize = 11, TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
            },
        };
        ToolTip.SetTip(title, $"{v.Name}  {sub}");
        var disc = Cell($"{v.Total} discs");
        disc.FontWeight = FontWeight.SemiBold;
        var region = Cell(RegionLabel(lead));
        var loader = Cell(lead.Loader == "auto" ? "Auto" : lead.Loader.ToUpperInvariant());
        var status = new TextBlock { Text = v.ListStatus, VerticalAlignment = VerticalAlignment.Center, TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis,
                                     FontWeight = FontWeight.SemiBold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn(v.NeedsReview ? "Warn" : "Green") };
        ToolTip.SetTip(status, v.Warnings.Count > 0 ? string.Join("\n", v.Warnings) : v.ListStatus);
        Grid.SetColumn(cover, 0); Grid.SetColumn(title, 1); Grid.SetColumn(disc, 2); Grid.SetColumn(region, 3); Grid.SetColumn(loader, 4); Grid.SetColumn(status, 5);
        grid.Children.Add(cover); grid.Children.Add(title); grid.Children.Add(disc); grid.Children.Add(region); grid.Children.Add(loader); grid.Children.Add(status);
        grid.DoubleTapped += (_, _) => ToggleCollapsed(d.Key);
        return grid;
    }

    /// <summary>The arrow that folds a folder's or a disc set's row.</summary>
    Control Chevron(bool collapsed, Action toggle, string tip)
    {
        var chevronGlyph = new Border
        {
            Width = 22, Height = 22, CornerRadius = new CornerRadius(6), [!Border.BackgroundProperty] = AppTheme.Dyn("ButtonBg"),
            HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center,
            Child = new Avalonia.Controls.Shapes.Path
            {
                Data = Geometry.Parse(collapsed ? "M 3,0 L 8,5 L 3,10" : "M 0,3 L 5,8 L 10,3"), Width = 11, Height = 11,
                [!Avalonia.Controls.Shapes.Shape.StrokeProperty] = AppTheme.Dyn("Text"), StrokeThickness = 1.8, StrokeLineCap = PenLineCap.Round, StrokeJoin = PenLineJoin.Round,
                HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(collapsed ? 2 : 0, collapsed ? 0 : 1, 0, 0),
            },
        };
        var chevron = new Border { Width = 24, Height = 24, Background = Brushes.Transparent, Cursor = new Cursor(StandardCursorType.Hand), Child = chevronGlyph };
        chevron.PointerEntered += (_, _) => chevronGlyph.Bind(Border.BackgroundProperty, "HoverOverlay");
        chevron.PointerExited += (_, _) => chevronGlyph.Bind(Border.BackgroundProperty, "ButtonBg");
        chevron.PointerPressed += (_, e) => { toggle(); e.Handled = true; };
        ToolTip.SetTip(chevron, tip);
        return chevron;
    }

    /// <summary>A folder's row in the list. A click selects it; a double click or its arrow folds it.</summary>
    Control BuildFolderRowView(FolderListRow f)
    {
        var grid = new Grid { ColumnDefinitions = new ColumnDefinitions(ColSpec(f.Depth * 20)), Margin = new Thickness(4 + f.Depth * 20, 2, 4, 2), MinWidth = ColSum() - f.Depth * 20 };
        bool collapsed = _collapsed.Contains(f.Folder.Path);
        // 24 x 24 is the smallest area that is easy to click; the visible box inside it is 22
        var chevron = Chevron(collapsed, () => ToggleCollapsed(f.Folder.Path), collapsed ? "Expand folder" : "Collapse folder");
        var folderArt = FolderArtBitmap(f.Folder);
        Control art = folderArt is Bitmap thumb
            ? new Image { Width = 28, Height = 36, Stretch = Stretch.Uniform, Source = thumb }
            : FolderGlyph();
        var cover = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 4, VerticalAlignment = VerticalAlignment.Center, Children = { chevron, art } };
        Grid.SetColumn(cover, 0);
        string sub = $"{f.Count} game{(f.Count == 1 ? "" : "s")}" + (folderArt != null ? " · folder cover" : "");
        var nameLine = new TextBlock { Text = f.Folder.Name, VerticalAlignment = VerticalAlignment.Center,
                                       FontWeight = FontWeight.SemiBold, TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis };
        var subLine = new TextBlock { Text = sub, VerticalAlignment = VerticalAlignment.Center, FontSize = 11,
                                      [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis };
        var title = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Children = { nameLine, subLine } };
        ToolTip.SetTip(title, $"{f.Folder.Name}  {sub}");
        Grid.SetColumn(title, 1);
        grid.Children.Add(cover);
        grid.Children.Add(title);
        grid.DoubleTapped += (_, _) => ToggleCollapsed(f.Folder.Path);
        return grid;
    }

    /// <summary>Adds the right-click menu. A right click does not select in Avalonia's ListBox, so the row under the
    /// pointer is selected first.</summary>
    void WireGameListContextMenu(ListBox list)
    {
        var matchItem = new MenuItem { Header = "Match to game…" };
        var dbItem = new MenuItem { Header = "Add to / edit database…" };
        dbItem.Click += async (_, _) => await EditDatabaseEntry();
        matchItem.Click += async (_, _) => await MatchToGame();
        list.ContextMenu = new ContextMenu { Items = { matchItem, dbItem } };
        foreach (var c in BucketMenuItems()) list.ContextMenu.Items.Add(c);
        list.AddHandler(Control.ContextRequestedEvent, (_, e) =>
        {
            for (var v = e.Source as Visual; v != null; v = v.GetVisualParent())
                if (v is ListBoxItem { DataContext: GameRow row }) { list.SelectedItem = row; break; }
        });
    }

    void CommitRename(GameRow row, string text)
    {
        Stage();
        row.TitleOverride = text.Trim();
        _editingRow = null;
        RefreshGameList();
        UpdateStatusCounts();
    }
}
