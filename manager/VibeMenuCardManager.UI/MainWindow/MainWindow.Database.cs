// Aether Card Manager, GPL-3.0-or-later.
// The main window: Match to game, and a game's own database entry.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>Tests answer the database-entry dialog without showing it: null = cancelled.</summary>
    public Func<MainWindow, GameRow, Core.Formats.UserEditRecord, Task<Core.Formats.UserEditRecord?>>? DatabaseEntryPrompt;
    Core.Formats.GamesDbData? _builtInDb;
    bool _builtInDbAttempted;

    /// <summary>The Card Manager's bundled GAMES.DB (embedded resource, built from build/db/GAMES.DB), for "Match to
    /// game..." to search -- a fuller/newer database than whatever is on the card. Falls back to the card's own
    /// Load.Db when the resource was not embedded (a dev build with no build/db at build time).</summary>
    Core.Formats.GamesDbData? EnsureBuiltInDb()
    {
        if (!_builtInDbAttempted) { _builtInDbAttempted = true; _builtInDb = Core.Formats.BuiltInDb.Load(); }
        return _builtInDb ?? Load?.Db;
    }

    public void SetBuiltInDbForTests(Core.Formats.GamesDbData? db) { _builtInDb = db; _builtInDbAttempted = true; }

    // ----- Match to game… -----

    /// <summary>Tests answer the Match dialog without showing it: null = cancelled, else the chosen GAMES.DB key.</summary>
    public Func<MainWindow, GameRow, Task<string?>>? MatchGameDialogPrompt;

    public async Task MatchToGame()
    {
        if (SelectedGame is not GameRow row || Load == null) return;
        string? chosen = await (MatchGameDialogPrompt ?? DefaultMatchGameDialog)(this, row);
        if (chosen == null) return;
        if (!Load.Db.Records.Any(r => r.Key == chosen)) { Status.Text = $"{chosen} is not in this card's database; nothing was staged."; return; }
        Stage();
        row.MatchOverride = chosen;
        InvalidateCover(row);
        ShowDetails(row);
        RefreshGameList();
        UpdateStatusCounts();
        Status.Text = $"Staged: match {row.FileName} to {chosen} (applied on Save changes).";
    }

    async Task<string?> DefaultMatchGameDialog(Window owner, GameRow row)
    {
        string? result = null;
        var db = EnsureBuiltInDb();
        var search = new TextBox { Width = 320, Text = row.Code != "" ? row.Code : row.FileName, PlaceholderText = "Title or product code" };
        var results = new ListBox { Height = 320 };
        List<GameRecord> matches = [];
        void Refresh()
        {
            string q = (search.Text ?? "").Trim();
            matches = (db?.Records ?? []).Where(r => q == "" || r.TitleEn.Contains(q, StringComparison.OrdinalIgnoreCase) || r.Key.Contains(q, StringComparison.OrdinalIgnoreCase))
                .OrderBy(r => r.TitleEn, StringComparer.OrdinalIgnoreCase).Take(50).ToList();
            results.ItemsSource = matches.Select(r => $"{r.TitleEn}  [{r.Key}]  {GamesDb.RegionLettersFrom(r.RegionFlags)}  {(r.Year > 0 ? r.Year.ToString(System.Globalization.CultureInfo.InvariantCulture) : "")}").ToList();
        }
        search.TextChanged += (_, _) => Refresh();
        Refresh();
        var w = new Window { Title = $"Match to game — {row.FileName}", Width = 560, Height = 480, CanResize = true };
        var ok = new Button { Content = "Choose", IsDefault = true };
        var cancel = new Button { Content = "Cancel" };
        ok.Click += (_, _) => { if (results.SelectedIndex is int i and >= 0) result = matches[i].Key; w.Close(); };
        cancel.Click += (_, _) => w.Close();
        results.DoubleTapped += (_, _) => { if (results.SelectedIndex is int i and >= 0) { result = matches[i].Key; w.Close(); } };
        w.Content = new DockPanel
        {
            Margin = new Thickness(16),
            Children =
            {
                search.Also(c => DockPanel.SetDock(c, Dock.Top)),
                new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 10, 0, 0),
                    Children = { cancel, ok } }.Also(c => DockPanel.SetDock(c, Dock.Bottom)),
                results,
            },
        };
        await w.ShowDialog(owner);
        return result;
    }

    // ----- Add to database… / Edit database entry… -----

    /// <summary>The user's own GAMES.DB entry for the selected game (the user, 2026-11-24: "click them and manually add
    /// a database entry"): a game the database does not know gets a user record (Core.Card.UserRecords.Add -- its code,
    /// or a synthetic key for homebrew); a known one gets its USEREDIT.INI fields. Staged, one Ctrl+Z, written into
    /// GAMES.DB (user-title flag set) and LIBRARY.IDX at Save changes, so the menu shows it.</summary>
    public async Task EditDatabaseEntry()
    {
        if (SelectedGame is not GameRow row || Load == null) return;
        var db = DbByKey();
        db.TryGetValue(row.Key, out var rec);
        var cur = row.Key != "" ? Load.UserEdits.GetValueOrDefault(row.Key)?.Clone() ?? new() : new();
        var start = new Core.Formats.UserEditRecord
        {
            Title = cur.Title != "" ? cur.Title : rec?.TitleEn ?? row.DisplayTitle(db, Load.UserEdits),
            Genre = cur.Genre != "" ? cur.Genre : GenreFor(row, db),
            Year = cur.Year != 0 ? cur.Year : rec?.Year ?? 0,
            Region = cur.Region != "" ? cur.Region : rec != null ? GamesDb.RegionLettersFrom(rec.RegionFlags) : row.RegionText.Replace(" ", ""),
            Players = cur.Players != 0 ? cur.Players : rec?.Players ?? 0,
            New = cur.New,
        };
        var got = await (DatabaseEntryPrompt ?? DefaultDatabaseEntryDialog)(this, row, start);
        if (got == null) return;
        if (got.Title.Trim() == "") { Status.Text = "A database entry needs a title; nothing was staged."; return; }
        Stage();
        if (row.Key == "")
        {
            string key = Core.Card.UserRecords.Add(Load, row, got);
            Status.Text = $"Staged: \"{got.Title.Trim()}\" added to the database (written at Save changes).";
        }
        else
        {
            // only what differs from GAMES.DB's own record is an override (as CommitMetaEdit); a user record keeps new=1
            string region = got.Region.Trim().ToUpperInvariant();
            var e = new Core.Formats.UserEditRecord
            {
                Title = rec != null && got.Title.Trim() == rec.TitleEn ? "" : got.Title.Trim(),
                Genre = rec != null && Load.Db.Genres.ElementAtOrDefault(rec.Genre) == got.Genre.Trim() ? "" : got.Genre.Trim(),
                Year = rec != null && got.Year == rec.Year ? 0 : got.Year,
                Region = rec != null && GamesDb.RegionFlagsFrom(region) == rec.RegionFlags ? "" : region,
                Players = rec != null && got.Players == rec.Players ? 0 : got.Players,
                New = cur.New,
            };
            if (e.IsEmpty) Load.UserEdits.Remove(row.Key); else Load.UserEdits[row.Key] = e;
            Status.Text = $"Staged: the database entry for {row.FileName} (written at Save changes).";
        }
        InvalidateCover(row);
        RefreshGameList();
        GameList.SelectedItem = row;
        ShowDetails(row);
        UpdateStatusCounts();
    }

    async Task<Core.Formats.UserEditRecord?> DefaultDatabaseEntryDialog(Window owner, GameRow row, Core.Formats.UserEditRecord start)
    {
        Core.Formats.UserEditRecord? result = null;
        bool adding = row.Key == "";
        var title = new TextBox { Text = start.Title, PlaceholderText = "The name the menu shows (required)" };
        var genre = new TextBox { Text = start.Genre, PlaceholderText = "e.g. Action - Platform" };
        var year = new TextBox { Text = start.Year > 0 ? start.Year.ToString(System.Globalization.CultureInfo.InvariantCulture) : "", PlaceholderText = "e.g. 1996" };
        var region = new TextBox { Text = start.Region, PlaceholderText = "U, J, E or a mix (e.g. JU)" };
        var players = new TextBox { Text = start.Players > 0 ? start.Players.ToString(System.Globalization.CultureInfo.InvariantCulture) : "", PlaceholderText = "1-8" };
        var problem = new TextBlock { [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Warn"), TextWrapping = Avalonia.Media.TextWrapping.Wrap };
        var w = new Window { Title = adding ? "Add to database" : "Edit database entry", Width = 460, SizeToContent = SizeToContent.Height, CanResize = false };
        AppTheme.ApplyToWindow(w);
        var form = new Grid { ColumnDefinitions = new ColumnDefinitions("80,*"), RowDefinitions = new RowDefinitions("Auto,Auto,Auto,Auto,Auto"), RowSpacing = 6 };
        int r = 0;
        foreach (var (label, box) in new (string, Control)[] { ("Title", title), ("Genre", genre), ("Year", year), ("Region", region), ("Players", players) })
        {
            var l = new TextBlock { Text = label, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), VerticalAlignment = VerticalAlignment.Center };
            Grid.SetRow(l, r); Grid.SetRow(box, r); Grid.SetColumn(box, 1);
            form.Children.Add(l); form.Children.Add(box);
            r++;
        }
        var ok = new Button { Content = adding ? "Add" : "Save entry", IsDefault = true, FontWeight = FontWeight.Bold, Classes = { "primary" } };
        var cancel = new Button { Content = "Cancel", IsCancel = true };
        cancel.Click += (_, _) => w.Close();
        ok.Click += (_, _) =>
        {
            int y = 0, pl = 0;
            if ((title.Text ?? "").Trim() == "") { problem.Text = "The title is required."; return; }
            if ((year.Text ?? "").Trim() is { Length: > 0 } ys && (!int.TryParse(ys, out y) || y is < 1990 or > 2099)) { problem.Text = "The year is a number like 1996."; return; }
            if ((players.Text ?? "").Trim() is { Length: > 0 } ps && (!int.TryParse(ps, out pl) || pl is < 1 or > 12)) { problem.Text = "Players is a number from 1 to 12."; return; }
            string rg = (region.Text ?? "").Replace(",", "").Replace(" ", "").ToUpperInvariant();
            if (rg.Any(c => !"JTUEB".Contains(c))) { problem.Text = "Region is made of the letters J, T, U, E or B."; return; }
            result = new Core.Formats.UserEditRecord { Title = title.Text!.Trim(), Genre = (genre.Text ?? "").Trim(), Year = y, Region = rg, Players = pl, New = start.New };
            w.Close();
        };
        w.Content = new StackPanel
        {
            Margin = new Thickness(18, 16), Spacing = 10,
            Children =
            {
                new TextBlock { Text = adding ? "Add this game to the database" : "Edit this game's database entry", FontSize = 17, FontWeight = FontWeight.Bold },
                new TextBlock { Text = (adding ? $"{row.FileName} ({(row.Code != "" ? row.Code : "no product code")}) is not in the database. " : "")
                                       + "The menu shows this after Save changes; a database update or a rescan keeps it.",
                                [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), TextWrapping = Avalonia.Media.TextWrapping.Wrap },
                form, problem,
                new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right, Children = { cancel, ok } },
            },
        };
        await w.ShowDialog(owner);
        return result;
    }
}
