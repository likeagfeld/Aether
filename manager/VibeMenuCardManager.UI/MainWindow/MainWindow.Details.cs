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
    /// <summary>The game's launch options, kept where the console's own Launch Options keeps them (PERGAME.INI). Default
    /// follows the menu's setting.</summary>
    public readonly ComboBox PgSaves = new() { ItemsSource = new[] { "Default", "On", "Off" }, MinWidth = 110 };
    public readonly ComboBox PgCheats = new() { ItemsSource = new[] { "Default", "On", "Off" }, MinWidth = 110 };
    public readonly ComboBox PgIgr = new() { ItemsSource = new[] { "Default", "On", "Off" }, MinWidth = 110 };
    public readonly ComboBox PgSlot = new() { ItemsSource = new[] { "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "Ask" }, MinWidth = 110 };
    public readonly TextBlock DetailTitle = new() { FontSize = 16, FontWeight = FontWeight.SemiBold, TextWrapping = Avalonia.Media.TextWrapping.Wrap };
    /// <summary>Region, code, genre and year at a glance under the title; the fields below are where they are edited.</summary>
    public readonly WrapPanel DetailChips = new() { Margin = new Thickness(0, 4, 0, 4) };
    public readonly TextBlock DetailCode = new(), DetailSaves = new(), DetailPath = new() { TextWrapping = Avalonia.Media.TextWrapping.Wrap };
    /// <summary>The player's own entry for the game: staged when a box loses the focus, written to USEREDIT.INI and
    /// GAMES.DB at Save changes.</summary>
    public readonly TextBox MetaTitleBox = new() { PlaceholderText = "Database title" };
    public readonly TextBox DetailRegion = new() { PlaceholderText = "e.g. U, JU" }, DetailGenre = new(), DetailYear = new(), MetaPlayersBox = new();
    public readonly ComboBox LoaderBox = new() { MinWidth = 110 };
    /// <summary>Says which loader Auto means for this disc.</summary>
    public readonly TextBlock LoaderHintText = new() { [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), FontSize = 11 };
    public readonly Button RenameToDbButton = new() { Content = "Rename to DB title" };
    public readonly ToggleSwitch FavoriteButton = new() { OnContent = "On", OffContent = "Off" };
    public readonly Button MatchButton = new() { Content = "Match to game…" };
    /// <summary>Opens the database entry: "Add to database…" for a game GAMES.DB does not know, "Edit database entry…" for
    /// one it does.</summary>
    public readonly Button DatabaseEntryButton = new() { Content = "Add to database…" };
    /// <summary>Takes back every staged change of the selected game.</summary>
    public readonly Button ResetEditsButton = new() { Content = "Reset edits" };
    /// <summary>Opens the game's cheats in an editor with the console editor's rules.</summary>
    public readonly Button CheatsButton = new() { Content = "Cheats…" };
    bool _loadingDetails;

    // WrapPanels: at the panel's smallest width these buttons do not fit one row.
    readonly WrapPanel _gameCoverButtons = new() { Orientation = Orientation.Horizontal };
    readonly StackPanel _folderArtButtons = new() { Orientation = Orientation.Horizontal, Spacing = 6, IsVisible = false };
    readonly WrapPanel _gameOnlyButtons = new() { Orientation = Orientation.Horizontal };

    // The rows that do not apply to a folder; SetDetailMode hides them with their labels.
    readonly List<Control> _gameOnlyDetailRows = [];

    /// <summary>What the panel shows for a selected game or folder, hidden as one when nothing is selected.</summary>
    readonly StackPanel _detailContent = new() { Spacing = 8 };
    readonly TextBlock _emptyHint = new()
    {
        HorizontalAlignment = HorizontalAlignment.Center, TextAlignment = Avalonia.Media.TextAlignment.Center,
        TextWrapping = Avalonia.Media.TextWrapping.Wrap, Opacity = 0.6, Margin = new Thickness(12, 40, 12, 0), IsVisible = false,
    };

    Control BuildSidePanel()
    {
        View3DButton.IsVisible = false;   // ShowDetails decides
        ToolTip.SetTip(View3DButton, "A 3D box render from the cover pack");
        _detailContent.Children.Add(BuildCoverArea());
        AddCoverButtons();
        _detailContent.Children.Add(DetailTitle);
        _detailContent.Children.Add(DetailChips);
        FillDiscSetCard();
        _detailContent.Children.Add(_discSetCard);
        _detailContent.Children.Add(BuildOnlineCard());
        WireDiscSetButtons();
        _detailContent.Children.Add(BuildMainFields());
        _detailContent.Children.Add(BuildMoreFields());
        _detailContent.Children.Add(BuildPathRow());
        AddGameButtons();
        WireDetailEdits();
        // no fixed width: the panel must never be wider than its column
        var panel = new StackPanel { Margin = new Thickness(12), Spacing = 8, MinWidth = 260, Children = { _detailContent, _emptyHint } };
        DetailsScrollViewer = new ScrollViewer { Content = panel, HorizontalScrollBarVisibility = Avalonia.Controls.Primitives.ScrollBarVisibility.Disabled };
        return new Border { MinWidth = 280, Child = DetailsScrollViewer };   // ApplyTheme's ".pane" style draws the frame
    }

    /// <summary>The cover with its source in a corner, and its reflection.</summary>
    StackPanel BuildCoverArea()
    {
        // The badge lies over the cover, so it needs a nearly opaque background to be readable.
        _coverSourceTagBadge.Bind(Border.BackgroundProperty, "HeaderBg");
        _coverSourceTagBadge.CornerRadius = new CornerRadius(4);
        _coverSourceTagBadge.Padding = new Thickness(6, 2);
        _coverSourceTagBadge.Margin = new Thickness(0, 6, 6, 0);
        _coverSourceTagBadge.HorizontalAlignment = HorizontalAlignment.Right;
        _coverSourceTagBadge.VerticalAlignment = VerticalAlignment.Top;
        _coverSourceTagBadge.Child = CoverSourceTag;
        var coverStage = new Grid { HorizontalAlignment = HorizontalAlignment.Center,
            Children = { _coverPlaceholder, CoverImage, _coverSourceTagBadge } };
        return new StackPanel { HorizontalAlignment = HorizontalAlignment.Center,
            Children = { coverStage, CoverReflection } };
    }

    void AddCoverButtons()
    {
        _gameCoverButtons.Children.Add(ChangeCoverButton); _gameCoverButtons.Children.Add(RestoreCoverButton); _gameCoverButtons.Children.Add(View3DButton);
        _folderArtButtons.Children.Add(ChangeFolderArtButton); _folderArtButtons.Children.Add(RemoveFolderArtButton);
        _detailContent.Children.Add(_gameCoverButtons);
        _detailContent.Children.Add(_folderArtButtons);
    }

    void FillDiscSetCard()
    {
        _discSetCard.Bind(Border.BorderBrushProperty, "Line");
        var discSetButtons = new WrapPanel { Margin = new Thickness(0, 8, 0, 0) };
        foreach (var b in new[] { EditDiscSetButton, SplitDiscSetButton, KeepDiscSetButton })
        {
            b.Margin = new Thickness(0, 0, 6, 6);
            discSetButtons.Children.Add(b);
        }
        _discSetCard.Child = new StackPanel { Spacing = 6, Children =
        {
            new TextBlock { Text = "DISC SET", FontSize = 11, FontWeight = FontWeight.Bold, LetterSpacing = 1, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
            DiscSetLines, discSetButtons,
        } };
    }

    void WireDiscSetButtons()
    {
        EditDiscSetButton.Click += async (_, _) => await EditDiscSet();
        SplitDiscSetButton.Click += (_, _) => SplitDiscSet();
        KeepDiscSetButton.Click += (_, _) => KeepDiscSet();
        ToolTip.SetTip(SplitDiscSetButton, "Every disc of this set becomes a separate game again (nothing is moved)");
        ToolTip.SetTip(KeepDiscSetButton, "Keep this set exactly as detected and stop listing it under Disc sets to review");
    }

    /// <summary>A grid of labels and values, for AddField.</summary>
    static Grid FieldGrid(string rows) => new() { ColumnDefinitions = new ColumnDefinitions("92,*"), RowDefinitions = new RowDefinitions(rows), RowSpacing = 4 };

    /// <summary>Fills the grid's next row. A folder has none of these fields.</summary>
    void AddField(Grid grid, string label, Control value)
    {
        int row = grid.Children.Count / 2;
        var name = new TextBlock { Text = label, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), VerticalAlignment = VerticalAlignment.Center, TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis };
        value.VerticalAlignment = VerticalAlignment.Center;
        value.HorizontalAlignment = HorizontalAlignment.Stretch;
        Grid.SetRow(name, row); Grid.SetColumn(name, 0);
        Grid.SetRow(value, row); Grid.SetColumn(value, 1);
        grid.Children.Add(name); grid.Children.Add(value);
        _gameOnlyDetailRows.Add(name); _gameOnlyDetailRows.Add(value);
    }

    Grid BuildMainFields()
    {
        var fields = FieldGrid("Auto,Auto,Auto,Auto,Auto,Auto");
        AddField(fields, "Title", MetaTitleBox);
        AddField(fields, "Genre", DetailGenre);
        AddField(fields, "Year", DetailYear);
        AddField(fields, "Loader", LoaderBox);
        AddField(fields, "", LoaderHintText);
        AddField(fields, "Favorite", FavoriteButton);
        return fields;
    }

    Expander BuildMoreFields()
    {
        DetailCode.VerticalAlignment = VerticalAlignment.Center;
        DetailCode.TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis;
        DetailSaves.VerticalAlignment = VerticalAlignment.Center;
        var fields = FieldGrid("Auto,Auto,Auto,Auto,Auto,Auto,Auto,Auto");
        fields.Margin = new Thickness(0, 4, 0, 0);
        AddField(fields, "Code", DetailCode);
        AddField(fields, "Region", DetailRegion);
        AddField(fields, "Players", MetaPlayersBox);
        AddField(fields, "Saves", DetailSaves);
        AddField(fields, "Per-game saves", PgSaves);
        AddField(fields, "Save slot", PgSlot);
        AddField(fields, "Cheats", PgCheats);
        AddField(fields, "In-game reset", PgIgr);
        foreach (var choice in new[] { PgSaves, PgSlot, PgCheats, PgIgr }) choice.SelectionChanged += (_, _) => { if (!_loadingDetails) CommitPerGame(); };
        var expander = new Expander { Header = "More", Content = fields, IsExpanded = false, Margin = new Thickness(0, 2, 0, 0) };
        _gameOnlyDetailRows.Add(expander);
        return expander;
    }

    StackPanel BuildPathRow()
    {
        DetailPath.TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis;
        return new StackPanel { Orientation = Orientation.Horizontal, Spacing = 4,
            Children = { new TextBlock { Text = "Path  ", [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), VerticalAlignment = VerticalAlignment.Top }, DetailPath } };
    }

    void AddGameButtons()
    {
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
        _detailContent.Children.Add(_gameOnlyButtons);
    }

    void WireDetailEdits()
    {
        ToolTip.SetTip(MetaTitleBox, "Overrides this game's database title (every entry of it)");
        ChangeCoverButton.Click += async (_, _) => await ChooseCover();
        RestoreCoverButton.Click += (_, _) => RestoreCover();
        ChangeFolderArtButton.Click += async (_, _) => await ChangeFolderArt();
        RemoveFolderArtButton.Click += (_, _) => RemoveFolderArt();
        RenameToDbButton.Click += (_, _) => RenameToDbTitle();
        // Guarded: ShowDetails sets IsChecked too, and must not change the game it is showing.
        FavoriteButton.IsCheckedChanged += (_, _) => { if (!_loadingDetails) ToggleFavorite(); };
        LoaderBox.SelectionChanged += (_, _) => OnLoaderChanged();
        MetaTitleBox.LostFocus += (_, _) => CommitMetaEdit();
        DetailGenre.LostFocus += (_, _) => CommitMetaEdit();
        DetailYear.LostFocus += (_, _) => CommitMetaEdit();
        DetailRegion.LostFocus += (_, _) => CommitMetaEdit();
        MetaPlayersBox.LostFocus += (_, _) => CommitMetaEdit();
    }

    /// <summary>The panel's ScrollViewer. Its horizontal bar must stay disabled: only then do the button rows wrap instead
    /// of being cut off.</summary>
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

    /// <summary>Sets the path, and a tooltip that shows it in full.</summary>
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
            // The 2D/3D buttons have no action yet, so they are never shown.
            View3DButton.IsVisible = false;
            RestoreCoverButton.IsEnabled = RenameToDbButton.IsEnabled = FavoriteButton.IsEnabled = LoaderBox.IsEnabled = true;
            // A loose game has no folder of its own: a new cover would replace the BOX.TGA it shares with other games.
            ChangeCoverButton.IsEnabled = row.OwnFolder;
            ToolTip.SetTip(ChangeCoverButton, row.OwnFolder ? null
                : "This game shares its folder (or sits at the card root), so it has no folder of its own for a cover. Move it into its own folder first.");
            MetaTitleBox.IsEnabled = DetailRegion.IsEnabled = DetailGenre.IsEnabled = DetailYear.IsEnabled = MetaPlayersBox.IsEnabled = row.Key != "";
            DetailTitle.Text = row.DisplayTitle(db, Load?.UserEdits);
            DetailCode.Text = row.Code;
            db.TryGetValue(row.Key, out var record);
            var edit = row.Key != "" ? Load!.UserEdits.GetValueOrDefault(row.Key) : null;
            MetaTitleBox.Text = edit?.Title is { Length: > 0 } et ? et : (record?.TitleEn ?? "");
            // This field edits GAMES.DB's region, not the disc's own area codes; those are only the placeholder.
            DetailRegion.Text = edit?.Region is { Length: > 0 } er ? er : (record != null ? GamesDb.RegionLettersFrom(record.RegionFlags) : "");
            DetailRegion.PlaceholderText = row.RegionText != "" ? $"disc: {row.RegionText}" : "e.g. U, JU";
            DetailGenre.Text = edit?.Genre is { Length: > 0 } eg ? eg : (record != null && record.Genre != 0xFF && record.Genre < Load!.Db.Genres.Count ? Load.Db.Genres[record.Genre] : "");
            DetailYear.Text = (edit?.Year > 0 ? edit.Year : record?.Year) is int yr and > 0 ? yr.ToString(System.Globalization.CultureInfo.InvariantCulture) : "";
            MetaPlayersBox.Text = (edit?.Players > 0 ? edit.Players : record?.Players) is int pl and > 0 ? pl.ToString(System.Globalization.CultureInfo.InvariantCulture) : "";
            SetPathText("/" + row.Path);
            DetailChips.Children.Clear();
            foreach (string chip in new[] { RegionLabel(row), row.Code, DetailGenre.Text, DetailYear.Text })
                if (chip != "") DetailChips.Children.Add(new Border { [!Border.BackgroundProperty] = AppTheme.Dyn("ButtonBg"), CornerRadius = new CornerRadius(10),
                    Padding = new Thickness(7, 1), Margin = new Thickness(0, 0, 4, 4),
                    Child = new TextBlock { Text = chip, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Text"), FontSize = 11, FontWeight = FontWeight.SemiBold } });
            DetailSaves.Text = SavesSummary(row);
            FavoriteButton.IsChecked = row.Favorite;
            RenameToDbButton.IsEnabled = record != null && record.TitleEn != "" && row.TitleOverride != record.TitleEn;
            DatabaseEntryButton.Content = row.Key == "" ? "Add to database…" : "Edit database entry…";
            CheatsButton.IsEnabled = row.Key != "";
            var options = row.GameIdIni != "" ? CardEditSession.PerGameOf(Load!, row.GameIdIni) : null;
            static int Tri(string v) => v switch { "on" => 1, "off" => 2, _ => 0 };
            PgSaves.SelectedIndex = Tri(options?.Saves ?? "default");
            PgCheats.SelectedIndex = Tri(options?.Cheats ?? "default");
            PgIgr.SelectedIndex = Tri(options?.Igr ?? "default");
            PgSlot.SelectedIndex = options?.Slot == "ask" ? 10 : int.TryParse(options?.Slot, out int sl) && sl is >= 0 and <= 9 ? sl : 0;
            PgSaves.IsEnabled = PgCheats.IsEnabled = PgIgr.IsEnabled = PgSlot.IsEnabled = options != null;
            ToolTip.SetTip(CheatsButton, row.Key != "" ? null : "Cheats are kept by the game's database entry: match it to a game first");

            string hintLabel = record != null && record.LoaderHint == 1 ? "JHL" : "CWX";
            LoaderBox.ItemsSource = new[] { "Auto", "JHL", "CWX" };
            LoaderBox.SelectedIndex = row.Loader switch { "jhl" => 1, "cwx" => 2, _ => 0 };
            LoaderHintText.Text = $"Auto uses {hintLabel}" + (hintLabel == "JHL" ? " for this disc" : "");

            SetCover(CoverBitmap(row), CoverSourceTagFor(row));
        }
        finally { _loadingDetails = false; }
    }

    /// <summary>Stages the entry's boxes. A blank box, or one that says what GAMES.DB says, is no override. Does nothing
    /// while ShowDetails fills the boxes, or for a game with no GAMES.DB key.</summary>
    public void CommitMetaEdit()
    {
        if (_loadingDetails || Load == null || _selectedFolderPath != null || SelectedGame is not GameRow row || row.Key == "") return;
        DbByKey().TryGetValue(row.Key, out var record);
        string title = (MetaTitleBox.Text ?? "").Trim();
        string genre = (DetailGenre.Text ?? "").Trim();
        string region = (DetailRegion.Text ?? "").Trim().ToUpperInvariant();
        int.TryParse((DetailYear.Text ?? "").Trim(), out int year);
        int.TryParse((MetaPlayersBox.Text ?? "").Trim(), out int players);
        var edited = new Core.Formats.UserEditRecord
        {
            Title = record != null && title == record.TitleEn ? "" : title,
            Genre = record != null && Load.Db.Genres.ElementAtOrDefault(record.Genre) == genre ? "" : genre,
            Region = record != null && GamesDb.RegionFlagsFrom(region) == record.RegionFlags ? "" : region,
            Year = record != null && year == record.Year ? 0 : year,
            Players = record != null && players == record.Players ? 0 : players,
        };
        var existing = Load.UserEdits.GetValueOrDefault(row.Key) ?? new Core.Formats.UserEditRecord();
        if (!edited.SameAs(existing))
        {
            Stage();
            if (edited.IsEmpty) Load.UserEdits.Remove(row.Key); else Load.UserEdits[row.Key] = edited;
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

    /// <summary>Stages the game's launch options into PERGAME.INI.</summary>
    void CommitPerGame()
    {
        if (Load == null || SelectedGame is not GameRow row || row.GameIdIni == "") return;
        static string Tri(int i) => i switch { 1 => "on", 2 => "off", _ => "default" };
        var now = CardEditSession.PerGameOf(Load, row.GameIdIni);
        string saves = Tri(PgSaves.SelectedIndex), cheats = Tri(PgCheats.SelectedIndex), igr = Tri(PgIgr.SelectedIndex);
        string slot = PgSlot.SelectedIndex == 10 ? "ask" : Math.Max(0, PgSlot.SelectedIndex).ToString(System.Globalization.CultureInfo.InvariantCulture);
        if ((now.Saves, now.Slot, now.Cheats, now.Igr) == (saves, slot, cheats, igr)) return;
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

    /// <summary>Takes back every staged change of the selected game, itself one step of undo.</summary>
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
