// Aether Card Manager, GPL-3.0-or-later.
// The main window: the details panel on the right and its edits.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Styling;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>The game's own launch options as the console's Launch Options remembers them (PERGAME.INI): Default
    /// follows the menu's setting.</summary>
    public readonly ComboBox PgSaves = new() { ItemsSource = new[] { "Default", "On", "Off" }, MinWidth = 110 };
    public readonly ComboBox PgCheats = new() { ItemsSource = new[] { "Default", "On", "Off" }, MinWidth = 110 };
    public readonly ComboBox PgIgr = new() { ItemsSource = new[] { "Default", "On", "Off" }, MinWidth = 110 };
    public readonly ComboBox PgSlot = new() { ItemsSource = new[] { "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "Ask" }, MinWidth = 110 };
    public readonly TextBlock DetailTitle = new() { FontSize = 16, FontWeight = FontWeight.SemiBold, TextWrapping = Avalonia.Media.TextWrapping.Wrap };
    /// <summary>Region/Code/Genre/Year as small pill chips under the title (consolidation round, mockup's ".meta"):
    /// a quick-glance summary; the fields further down stay the one editable source of truth for the same values.</summary>
    public readonly WrapPanel DetailChips = new() { Margin = new Thickness(0, 4, 0, 4) };
    public readonly TextBlock DetailCode = new(), DetailSaves = new(), DetailPath = new() { TextWrapping = Avalonia.Media.TextWrapping.Wrap };
    /// <summary>Metadata overrides: edited in place, staged into
    /// Load.UserEdits[row.Key] (USEREDIT.INI) on LostFocus, re-applied onto GAMES.DB at Save changes.</summary>
    public readonly TextBox MetaTitleBox = new() { PlaceholderText = "Database title" };
    public readonly TextBox DetailRegion = new() { PlaceholderText = "e.g. U, JU" }, DetailGenre = new(), DetailYear = new(), MetaPlayersBox = new();
    public readonly ComboBox LoaderBox = new() { MinWidth = 110 };
    /// <summary>The Loader row's own plain hint line (punch-list round, the mockup's own text): "Auto uses JHL for
    /// this disc" / "Auto uses CWX" -- set by ShowDetails from the matched record's LoaderHint, not baked into the
    /// ComboBox item text any more (that used to read "Auto (JHL)").</summary>
    public readonly TextBlock LoaderHintText = new() { [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), FontSize = 11 };
    public readonly Button RenameToDbButton = new() { Content = "Rename to DB title" };
    // Punch-list round: a toggle switch (the mockup's own "Favorite [=On]"), not a button whose own label had to
    // say which state it was in -- the field name stays FavoriteButton (no test references it by name, a repo-wide
    // search turned up none) so ToggleFavorite()'s own wiring below is the only thing that changed.
    public readonly ToggleSwitch FavoriteButton = new() { OnContent = "On", OffContent = "Off" };
    public readonly Button MatchButton = new() { Content = "Match to game…" };
    /// <summary>"Add to database…" for a game GAMES.DB does not know (a user record, Core.Card.UserRecords), "Edit
    /// database entry…" for one it does (its USEREDIT.INI fields): one dialog, staged, written at Save changes.</summary>
    public readonly Button DatabaseEntryButton = new() { Content = "Add to database…" };
    /// <summary>"Reset edits" (consolidation round, mockup's own button): undoes every staged change on the
    /// selected game alone -- title override, favorite, loader, cover, match override, and its USEREDIT.INI metadata
    /// -- back to what Load() actually read, through Stage() so the reset is itself one Ctrl+Z.</summary>
    public readonly Button ResetEditsButton = new() { Content = "Reset edits" };
    /// <summary>"Cheats…": the game's cheats with the console editor's rules (CheatsWindow), staged, one Ctrl+Z.</summary>
    public readonly Button CheatsButton = new() { Content = "Cheats…" };
    bool _loadingDetails;

    // WrapPanel, not a horizontal StackPanel (panel-layout fix round): "Change cover.../Restore cover/2D/3D" and
    // "Rename to DB title/Favorite/Cheats/Match to game" no longer fit one row at the panel's minimum width --
    // wrap instead of clip.
    readonly WrapPanel _gameCoverButtons = new() { Orientation = Orientation.Horizontal };
    readonly StackPanel _folderArtButtons = new() { Orientation = Orientation.Horizontal, Spacing = 6, IsVisible = false };
    readonly WrapPanel _gameOnlyButtons = new() { Orientation = Orientation.Horizontal };

    // Rows that do not apply to a folder (SetDetailMode hides both the label and the value together, so a folder
    // never shows an empty "Loader"/"Saves" label beside nothing -- the panel-layout fix round, diagnosed on the
    // user's own screenshot: labels with no value, a wrapped "Title (DB)" label pushing its box out of line).
    readonly List<Control> _gameOnlyDetailRows = [];

    /// <summary>Everything the panel shows for a selected game or folder, as one group so "nothing selected" can
    /// hide it all at once behind _emptyHint (panel-layout fix round: no more empty fields).</summary>
    readonly StackPanel _detailContent = new() { Spacing = 8 };
    readonly TextBlock _emptyHint = new()
    {
        HorizontalAlignment = HorizontalAlignment.Center, TextAlignment = Avalonia.Media.TextAlignment.Center,
        TextWrapping = Avalonia.Media.TextWrapping.Wrap, Opacity = 0.6, Margin = new Thickness(12, 40, 12, 0), IsVisible = false,
    };

    Control BuildSidePanel()
    {
        View3DButton.IsVisible = false;   // shown only when the matched game's pack cover has a 3D render (ShowDetails)
        ToolTip.SetTip(View3DButton, "A 3D box render from the cover pack");
        // No fixed Width: the panel fills its Border/Grid column (mainGrid's "300" column), so it cannot overflow
        // that column regardless of the window's actual size; MinWidth keeps every value box readably wide even if
        // a future layout gives the side column less room.
        var panel = new StackPanel { Margin = new Thickness(12), Spacing = 8, MinWidth = 260 };
        var inner = _detailContent;
        // The cover "stage" (punch-list round): the 156x256 cover plus its source-tag badge (top-right corner,
        // Grid-overlaid), then its own reflection directly beneath -- one HorizontalAlignment.Center column so the
        // whole stage stays centered in the panel regardless of the panel's own (wider) width.
        // HeaderBg (near-opaque), not ButtonBg (8% white) -- advisor round: an 8% overlay sat almost unreadably low-
        // contrast directly over a bright cover image, unlike every other place ButtonBg is used (a dark pane).
        _coverSourceTagBadge.Bind(Border.BackgroundProperty, "HeaderBg");
        _coverSourceTagBadge.CornerRadius = new CornerRadius(4);
        _coverSourceTagBadge.Padding = new Thickness(6, 2);
        _coverSourceTagBadge.Margin = new Thickness(0, 6, 6, 0);
        _coverSourceTagBadge.HorizontalAlignment = HorizontalAlignment.Right;
        _coverSourceTagBadge.VerticalAlignment = VerticalAlignment.Top;
        _coverSourceTagBadge.Child = CoverSourceTag;
        var coverStage = new Grid { HorizontalAlignment = HorizontalAlignment.Center,
            Children = { _coverPlaceholder, CoverImage, _coverSourceTagBadge } };
        var coverArea = new StackPanel { HorizontalAlignment = HorizontalAlignment.Center,
            Children = { coverStage, CoverReflection } };
        inner.Children.Add(coverArea);
        _gameCoverButtons.Children.Add(ChangeCoverButton); _gameCoverButtons.Children.Add(RestoreCoverButton); _gameCoverButtons.Children.Add(View3DButton);
        _folderArtButtons.Children.Add(ChangeFolderArtButton); _folderArtButtons.Children.Add(RemoveFolderArtButton);
        inner.Children.Add(_gameCoverButtons);
        inner.Children.Add(_folderArtButtons);
        inner.Children.Add(DetailTitle);
        inner.Children.Add(DetailChips);
        _discSetCard.Bind(Border.BorderBrushProperty, "Line");
        var discSetButtons = new WrapPanel { Margin = new Thickness(0, 8, 0, 0) };
        foreach (var b in new[] { EditDiscSetButton, SplitDiscSetButton, KeepDiscSetButton }) { b.Margin = new Thickness(0, 0, 6, 6); discSetButtons.Children.Add(b); }
        _discSetCard.Child = new StackPanel { Spacing = 6, Children =
        {
            new TextBlock { Text = "DISC SET", FontSize = 11, FontWeight = FontWeight.Bold, LetterSpacing = 1, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
            DiscSetLines, discSetButtons,
        } };
        inner.Children.Add(_discSetCard);
        inner.Children.Add(BuildOnlineCard());
        EditDiscSetButton.Click += async (_, _) => await EditDiscSet();
        SplitDiscSetButton.Click += (_, _) => SplitDiscSet();
        KeepDiscSetButton.Click += (_, _) => KeepDiscSet();
        ToolTip.SetTip(SplitDiscSetButton, "Every disc of this set becomes a separate game again (nothing is moved)");
        ToolTip.SetTip(KeepDiscSetButton, "Keep this set exactly as detected and stop listing it under Disc sets to review");
        // Punch-list round, the mockup's own field set and order: Title, Genre, Year, Loader (+ its own plain hint
        // line), Favorite as a toggle, then the path box, then Match to game.../Reset edits. Code/Region/Players
        // move into the "More" Expander below -- still staged the same way (CommitMetaEdit doesn't care which
        // panel a TextBox lives in), just not first-class rows any more.
        var kv = new Grid
        {
            ColumnDefinitions = new ColumnDefinitions("92,*"),
            RowDefinitions = new RowDefinitions("Auto,Auto,Auto,Auto,Auto,Auto"),
            RowSpacing = 4,   // user feedback round: the form's rows were reading as far apart even once each one shrank
        };
        void Row(Grid g, int r, string label, Control value, bool gameOnly)
        {
            var l = new TextBlock { Text = label, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), VerticalAlignment = VerticalAlignment.Center, TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis };
            value.VerticalAlignment = VerticalAlignment.Center;
            value.HorizontalAlignment = HorizontalAlignment.Stretch;
            Grid.SetRow(l, r); Grid.SetColumn(l, 0);
            Grid.SetRow(value, r); Grid.SetColumn(value, 1);
            g.Children.Add(l); g.Children.Add(value);
            if (gameOnly) { _gameOnlyDetailRows.Add(l); _gameOnlyDetailRows.Add(value); }
        }
        // "Title", not "Title (DB)" (advisor round, matching the mockup's own wording exactly) -- the tooltip below
        // still explains what it actually overrides.
        Row(kv, 0, "Title", MetaTitleBox, gameOnly: true);
        Row(kv, 1, "Genre", DetailGenre, gameOnly: true);
        Row(kv, 2, "Year", DetailYear, gameOnly: true);
        Row(kv, 3, "Loader", LoaderBox, gameOnly: true);
        Row(kv, 4, "", LoaderHintText, gameOnly: true);
        Row(kv, 5, "Favorite", FavoriteButton, gameOnly: true);
        inner.Children.Add(kv);

        // "More" (punch-list round): Code/Region/Players, collapsed by default -- an IsExpanded-driven Expander,
        // not a second always-visible grid, so the trimmed field set above stays the thing people actually see.
        DetailCode.VerticalAlignment = VerticalAlignment.Center;
        DetailCode.TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis;
        DetailSaves.VerticalAlignment = VerticalAlignment.Center;
        var more = new Grid
        {
            ColumnDefinitions = new ColumnDefinitions("92,*"), RowDefinitions = new RowDefinitions("Auto,Auto,Auto,Auto,Auto,Auto,Auto,Auto"), RowSpacing = 4,
            Margin = new Thickness(0, 4, 0, 0),
        };
        Row(more, 0, "Code", DetailCode, gameOnly: true);
        Row(more, 1, "Region", DetailRegion, gameOnly: true);
        Row(more, 2, "Players", MetaPlayersBox, gameOnly: true);
        Row(more, 3, "Saves", DetailSaves, gameOnly: true);
        Row(more, 4, "Per-game saves", PgSaves, gameOnly: true);
        Row(more, 5, "Save slot", PgSlot, gameOnly: true);
        Row(more, 6, "Cheats", PgCheats, gameOnly: true);
        Row(more, 7, "In-game reset", PgIgr, gameOnly: true);
        foreach (var c in new[] { PgSaves, PgSlot, PgCheats, PgIgr }) c.SelectionChanged += (_, _) => { if (!_loadingDetails) CommitPerGame(); };
        var moreExpander = new Expander { Header = "More", Content = more, IsExpanded = false, Margin = new Thickness(0, 2, 0, 0) };
        _gameOnlyDetailRows.Add(moreExpander);
        inner.Children.Add(moreExpander);

        DetailPath.TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis;
        inner.Children.Add(new StackPanel { Orientation = Orientation.Horizontal, Spacing = 4,
            Children = { new TextBlock { Text = "Path  ", [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), VerticalAlignment = VerticalAlignment.Top }, DetailPath } });
        DatabaseEntryButton.Click += async (_, _) => await EditDatabaseEntry();
        CheatsButton.Click += async (_, _) => await EditCheats();
        DiscInfoButton.Click += async (_, _) => await ShowDiscInfo();
        foreach (var b in new[] { DatabaseEntryButton, RenameToDbButton, MatchButton, CheatsButton, DiscInfoButton, ResetEditsButton })
        {
            b.Margin = new Thickness(0, 0, 6, 6);
            _gameOnlyButtons.Children.Add(b);
        }
        MatchButton.Click += async (_, _) => await MatchToGame();
        ResetEditsButton.Click += (_, _) => ResetEdits();
        inner.Children.Add(_gameOnlyButtons);
        panel.Children.Add(inner);
        panel.Children.Add(_emptyHint);

        ToolTip.SetTip(MetaTitleBox, "Overrides this game's database title (every entry of it)");
        ChangeCoverButton.Click += async (_, _) => await ChooseCover();
        RestoreCoverButton.Click += (_, _) => RestoreCover();
        ChangeFolderArtButton.Click += async (_, _) => await ChangeFolderArt();
        RemoveFolderArtButton.Click += (_, _) => RemoveFolderArt();
        RenameToDbButton.Click += (_, _) => RenameToDbTitle();
        // IsCheckedChanged (not Click -- ToggleSwitch has no Click), guarded by _loadingDetails the same way every
        // other field's commit is: ShowDetails sets FavoriteButton.IsChecked to reflect the row it is populating,
        // which would otherwise fire this handler and flip the very row it just finished reading.
        FavoriteButton.IsCheckedChanged += (_, _) => { if (!_loadingDetails) ToggleFavorite(); };
        LoaderBox.SelectionChanged += (_, _) => OnLoaderChanged();
        MetaTitleBox.LostFocus += (_, _) => CommitMetaEdit();
        DetailGenre.LostFocus += (_, _) => CommitMetaEdit();
        DetailYear.LostFocus += (_, _) => CommitMetaEdit();
        DetailRegion.LostFocus += (_, _) => CommitMetaEdit();
        MetaPlayersBox.LostFocus += (_, _) => CommitMetaEdit();
        DetailsScrollViewer = new ScrollViewer { Content = panel, HorizontalScrollBarVisibility = Avalonia.Controls.Primitives.ScrollBarVisibility.Disabled };
        return new Border { MinWidth = 280, Child = DetailsScrollViewer };   // Border/BorderBrush/CornerRadius: ApplyTheme's ".pane" style (set by the caller)
    }

    /// <summary>The details panel's own ScrollViewer (panel-layout fix round): HorizontalScrollBarVisibility must
    /// stay Disabled, which is what lets its WrapPanel button rows wrap instead of clip (a regression guard, and a
    /// named reference for tests -- the panel also contains GameList/FolderList's own internal ScrollViewers, which
    /// a blind visual-tree search could find first).</summary>
    public ScrollViewer? DetailsScrollViewer;

    void SetDetailMode(bool folder)
    {
        _gameCoverButtons.IsVisible = !folder;
        _folderArtButtons.IsVisible = folder;
        _gameOnlyButtons.IsVisible = !folder;
        LoaderBox.IsVisible = !folder;
        foreach (var c in _gameOnlyDetailRows) c.IsVisible = !folder;
        if (folder) _discSetCard.IsVisible = false;
    }

    /// <summary>Sets DetailPath's text and a matching tooltip, so a long SD path that is ellipsised still reads in
    /// full on hover (panel-layout fix round).</summary>
    void SetPathText(string text)
    {
        DetailPath.Text = text;
        ToolTip.SetTip(DetailPath, text);
    }

    void ShowDetails(GameRow? row)
    {
        _selectedFolderPath = null;
        SetDetailMode(folder: false);
        _loadingDetails = true;
        try
        {
            var db = DbByKey();
            if (row == null)
            {
                _detailContent.IsVisible = false;
                _emptyHint.IsVisible = true;
                _emptyHint.Text = Load == null || Load.Problem != null ? "Select an SD card" : "Select a game";
                DetailTitle.Text = ""; DetailCode.Text = DetailSaves.Text = ""; SetPathText(""); DetailChips.Children.Clear();
                MetaTitleBox.Text = DetailRegion.Text = DetailGenre.Text = DetailYear.Text = MetaPlayersBox.Text = "";
                SetCover(null, null); LoaderBox.ItemsSource = null; LoaderHintText.Text = ""; FavoriteButton.IsChecked = false;
                ChangeCoverButton.IsEnabled = RestoreCoverButton.IsEnabled = RenameToDbButton.IsEnabled = FavoriteButton.IsEnabled = LoaderBox.IsEnabled = false;
                ToolTip.SetTip(ChangeCoverButton, null);
                MetaTitleBox.IsEnabled = DetailRegion.IsEnabled = DetailGenre.IsEnabled = DetailYear.IsEnabled = MetaPlayersBox.IsEnabled = false;
                _discSetCard.IsVisible = false;
                ShowOnlineCard(null);
                return;
            }
            ShowDiscSet(row);
            ShowOnlineCard(row);
            _detailContent.IsVisible = true;
            _emptyHint.IsVisible = false;
            // Advisor round: this had no Click/IsCheckedChanged handler at all (IsEnabled was permanently false from
            // its own field initializer, with nothing anywhere ever setting it true) -- a real 3D source made it
            // visible but still unclickable, a dead control with no feature behind it yet, not something this round
            // should half-wire. Hidden until the actual 2D/3D cover swap exists, the same call the four 0.1 feature
            // removals made earlier in this project.
            View3DButton.IsVisible = false;
            RestoreCoverButton.IsEnabled = RenameToDbButton.IsEnabled = FavoriteButton.IsEnabled = LoaderBox.IsEnabled = true;
            // Final review I1: a loose game (sharing its folder with other things, or sitting at the card root) has
            // no folder of its own for a BOX.TGA -- "Change cover" would otherwise overwrite that shared/root
            // BOX.TGA, replacing every other loose game's cover in it (or the last Fill wins, on a flat card root).
            ChangeCoverButton.IsEnabled = row.OwnFolder;
            ToolTip.SetTip(ChangeCoverButton, row.OwnFolder ? null
                : "This game shares its folder (or sits at the card root), so it has no folder of its own for a cover. Move it into its own folder first.");
            MetaTitleBox.IsEnabled = DetailRegion.IsEnabled = DetailGenre.IsEnabled = DetailYear.IsEnabled = MetaPlayersBox.IsEnabled = row.Key != "";
            DetailTitle.Text = row.DisplayTitle(db, Load?.UserEdits);
            DetailCode.Text = row.Code;
            db.TryGetValue(row.Key, out var rec);
            var edit = row.Key != "" ? Load!.UserEdits.GetValueOrDefault(row.Key) : null;
            MetaTitleBox.Text = edit?.Title is { Length: > 0 } et ? et : (rec?.TitleEn ?? "");
            // The region field edits GAMES.DB's own RegionFlags (what CommitMetaEdit compares against), not the
            // disc's own System ID area -- shown instead as a placeholder hint when GAMES.DB has no region set.
            DetailRegion.Text = edit?.Region is { Length: > 0 } er ? er : (rec != null ? GamesDb.RegionLettersFrom(rec.RegionFlags) : "");
            DetailRegion.PlaceholderText = row.RegionText != "" ? $"disc: {row.RegionText}" : "e.g. U, JU";
            DetailGenre.Text = edit?.Genre is { Length: > 0 } eg ? eg : (rec != null && rec.Genre != 0xFF && rec.Genre < Load!.Db.Genres.Count ? Load.Db.Genres[rec.Genre] : "");
            DetailYear.Text = (edit?.Year > 0 ? edit.Year : rec?.Year) is int yr and > 0 ? yr.ToString(System.Globalization.CultureInfo.InvariantCulture) : "";
            MetaPlayersBox.Text = (edit?.Players > 0 ? edit.Players : rec?.Players) is int pl and > 0 ? pl.ToString(System.Globalization.CultureInfo.InvariantCulture) : "";
            SetPathText("/" + row.Path);
            DetailChips.Children.Clear();
            foreach (string chip in new[] { RegionLabel(row), row.Code, DetailGenre.Text, DetailYear.Text })
                if (chip != "") DetailChips.Children.Add(new Border { [!Border.BackgroundProperty] = AppTheme.Dyn("ButtonBg"), CornerRadius = new CornerRadius(10),
                    Padding = new Thickness(7, 1), Margin = new Thickness(0, 0, 4, 4),
                    Child = new TextBlock { Text = chip, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Text"), FontSize = 11, FontWeight = FontWeight.SemiBold } });
            DetailSaves.Text = SavesSummary(row);
            FavoriteButton.IsChecked = row.Favorite;
            RenameToDbButton.IsEnabled = rec != null && rec.TitleEn != "" && row.TitleOverride != rec.TitleEn;
            DatabaseEntryButton.Content = row.Key == "" ? "Add to database…" : "Edit database entry…";
            CheatsButton.IsEnabled = row.Key != "";
            var pg = row.GameIdIni != "" ? CardEditSession.PerGameOf(Load!, row.GameIdIni) : null;
            static int Tri(string v) => v switch { "on" => 1, "off" => 2, _ => 0 };
            PgSaves.SelectedIndex = Tri(pg?.Saves ?? "default");
            PgCheats.SelectedIndex = Tri(pg?.Cheats ?? "default");
            PgIgr.SelectedIndex = Tri(pg?.Igr ?? "default");
            PgSlot.SelectedIndex = pg?.Slot == "ask" ? 10 : int.TryParse(pg?.Slot, out int sl) && sl is >= 0 and <= 9 ? sl : 0;
            PgSaves.IsEnabled = PgCheats.IsEnabled = PgIgr.IsEnabled = PgSlot.IsEnabled = pg != null;
            ToolTip.SetTip(CheatsButton, row.Key != "" ? null : "Cheats are kept by the game's database entry: match it to a game first");

            // Punch-list round: the hint moved out of the ComboBox item text ("Auto (JHL)") into its own plain line
            // underneath (the mockup's own wording), so the dropdown itself just says "Auto".
            string hintLabel = rec != null && rec.LoaderHint == 1 ? "JHL" : "CWX";
            LoaderBox.ItemsSource = new[] { "Auto", "JHL", "CWX" };
            LoaderBox.SelectedIndex = row.Loader switch { "jhl" => 1, "cwx" => 2, _ => 0 };
            LoaderHintText.Text = $"Auto uses {hintLabel}" + (hintLabel == "JHL" ? " for this disc" : "");

            SetCover(CoverBitmap(row), CoverSourceTagFor(row));
        }
        finally { _loadingDetails = false; }
    }

    /// <summary>Stages the metadata panel's current text into Load.UserEdits[row.Key] (USEREDIT.INI): a field left
    /// blank, or matching the record's own GAMES.DB value, is not an override. Ignored while ShowDetails is
    /// (re)populating the boxes, and for a row with no GAMES.DB match (nothing to key an override on).</summary>
    public void CommitMetaEdit()
    {
        if (_loadingDetails || Load == null || _selectedFolderPath != null || SelectedGame is not GameRow row || row.Key == "") return;
        DbByKey().TryGetValue(row.Key, out var rec);
        string title = (MetaTitleBox.Text ?? "").Trim();
        string genre = (DetailGenre.Text ?? "").Trim();
        string region = (DetailRegion.Text ?? "").Trim().ToUpperInvariant();
        int.TryParse((DetailYear.Text ?? "").Trim(), out int year);
        int.TryParse((MetaPlayersBox.Text ?? "").Trim(), out int players);
        var e = new Core.Formats.UserEditRecord
        {
            Title = rec != null && title == rec.TitleEn ? "" : title,
            Genre = rec != null && Load.Db.Genres.ElementAtOrDefault(rec.Genre) == genre ? "" : genre,
            Region = rec != null && GamesDb.RegionFlagsFrom(region) == rec.RegionFlags ? "" : region,
            Year = rec != null && year == rec.Year ? 0 : year,
            Players = rec != null && players == rec.Players ? 0 : players,
        };
        var existing = Load.UserEdits.GetValueOrDefault(row.Key) ?? new Core.Formats.UserEditRecord();
        if (!e.SameAs(existing))
        {
            Stage();
            if (e.IsEmpty) Load.UserEdits.Remove(row.Key); else Load.UserEdits[row.Key] = e;
            UpdateStatusCounts();
        }
    }

    string SavesSummary(GameRow row)
    {
        if (row.GameIdIni == "" || Load == null) return "none (the disc could not be read)";
        string? dir = Core.Saves.GameId.Dir(row.GameIdIni);
        if (dir == null) return "none";
        string folder = Path.Combine(Load.Root, "aether", "SAVES", dir);
        if (!Directory.Exists(folder)) return "no saves";
        var bups = Directory.EnumerateFiles(folder, "*.BUP", SearchOption.AllDirectories).ToList();
        if (bups.Count == 0) return "no saves";
        var last = bups.Select(f => File.GetLastWriteTime(f)).Max();
        return $"{bups.Count} save file(s) · last {last:yyyy-MM-dd}";
    }

    /// <summary>The inspector's per-game options (saves, slot, cheats, in-game reset), staged into PERGAME.INI.</summary>
    void CommitPerGame()
    {
        if (Load == null || SelectedGame is not GameRow row || row.GameIdIni == "") return;
        static string Tri(int i) => i switch { 1 => "on", 2 => "off", _ => "default" };
        var cur = CardEditSession.PerGameOf(Load, row.GameIdIni);
        string saves = Tri(PgSaves.SelectedIndex), cheats = Tri(PgCheats.SelectedIndex), igr = Tri(PgIgr.SelectedIndex);
        string slot = PgSlot.SelectedIndex == 10 ? "ask" : Math.Max(0, PgSlot.SelectedIndex).ToString(System.Globalization.CultureInfo.InvariantCulture);
        if ((cur.Saves, cur.Slot, cur.Cheats, cur.Igr) == (saves, slot, cheats, igr)) return;
        Stage();
        Load.PerGameEdits[row.GameIdIni] = new Core.Formats.PerGameEntry { Id = row.GameIdIni, Saves = saves, Slot = slot, Cheats = cheats, Igr = igr };
        UpdateStatusCounts();
        RefreshUndoRedoMenu();
    }

    void OnLoaderChanged()
    {
        if (_loadingDetails || SelectedGame is not GameRow row) return;
        string loader = LoaderBox.SelectedIndex switch { 1 => "jhl", 2 => "cwx", _ => "auto" };
        if (loader == row.Loader) return;
        Stage();
        row.Loader = loader;
        UpdateStatusCounts();
    }

    void ToggleFavorite()
    {
        Stage();
        var rows = GameList.SelectedItems!.OfType<GameRow>().ToList();
        if (rows.Count == 0 && SelectedGame is GameRow lead) rows.Add(lead);   // a disc set's own row: its lead disc
        foreach (var row in rows) row.Favorite = !row.Favorite;
        var keepKey = CollapseKey(GameList.SelectedItem);
        RefreshGameList();
        if (keepKey != null) SelectCollapsible(keepKey);
        ShowDetails(SelectedGame);
        UpdateStatusCounts();
    }

    /// <summary>"Reset edits" (consolidation round): the selected game's own staged changes, back to what Load()
    /// actually read -- title override, favorite, loader, a pending cover change, the match override, and its
    /// USEREDIT.INI metadata record. Through Stage() like every other staging action, so the reset is itself one
    /// Ctrl+Z, not a second, separate kind of undo.</summary>
    void ResetEdits()
    {
        if (SelectedGame is not GameRow row || Load == null) return;
        Stage();
        row.TitleOverride = row.OriginalTitleOverride;
        row.Favorite = row.OriginalFavorite;
        row.Loader = row.OriginalLoader;
        row.MatchOverride = row.OriginalMatchOverride;
        row.PendingCover = null;
        row.RestoreCoverStaged = false;
        if (row.Key != "")
        {
            if (Load.OriginalUserEdits.TryGetValue(row.Key, out var orig)) Load.UserEdits[row.Key] = orig.Clone();
            else Load.UserEdits.Remove(row.Key);
        }
        InvalidateCover(row);
        RefreshGameList();
        ShowDetails(row);
        UpdateStatusCounts();
        Status.Text = $"Reset: every staged change on {row.FileName} is back to what's on the card.";
    }
}
