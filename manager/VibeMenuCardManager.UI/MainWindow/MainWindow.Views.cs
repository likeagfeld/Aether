// Aether Card Manager, GPL-3.0-or-later.
// The main window: the views on the left (All games, Favorites ...) and the menu mode under them.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using Avalonia.Styling;
using VibeMenuCardManager.Core.Backup;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    public readonly ListBox ViewsList = new();
    /// <summary>The line at the foot of the views that says when the card was backed up.</summary>
    public readonly TextBlock ViewsFooterText = new() { [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), FontSize = 11, TextWrapping = Avalonia.Media.TextWrapping.Wrap };
    /// <summary>How Aether starts on the open card, with the button that switches it.</summary>
    public readonly TextBlock MenuModeText = new() { FontSize = 11, TextWrapping = Avalonia.Media.TextWrapping.Wrap, IsVisible = false };
    public readonly Button SwitchModeButton = new() { FontSize = 11, Padding = new Thickness(6, 2), Margin = new Thickness(0, 4, 0, 6), IsVisible = false };
    /// <summary>The note that the card's /menu.bin is not the official Satiator menu.</summary>
    public readonly TextBlock MenuBinNote = new() { [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Warn"), FontSize = 11,
                                                    TextWrapping = Avalonia.Media.TextWrapping.Wrap, IsVisible = false, Margin = new Thickness(0, 0, 0, 6) };

    /// <summary>The views on the left. Each but All shows a flat list of matching games from every folder.</summary>
    public enum LibraryView { All, Favorites, Recent, Attention, NoCover, NotInDb, DiscSets, DiscSetsReview, Backups, AetherBucket, ClassicBucket, HomebrewBucket, OutsideBucket, OnlineSetup }
    LibraryView _activeView = LibraryView.All;

    /// <summary>One row of the views pane. Backups is no view: selecting it opens the restore window.</summary>
    public sealed record NavViewItem(string Icon, string Text, LibraryView Kind, int Count, bool Warn)
    {
        /// <summary>A picture in place of the icon.</summary>
        public Bitmap? Logo { get; init; }
        /// <summary>A word in place of the count.</summary>
        public string? Badge { get; init; }
        /// <summary>The badge's color; null means the color of the online setup's state.</summary>
        public string? BadgeColor { get; init; }
    }

    /// <summary>Builds the views' rows and counts; runs again with every change of a count. Section headers are plain
    /// strings.</summary>
    void RefreshViewsList()
    {
        var items = new List<object>();
        if (Load is { Problem: null })
        {
            var rows = Load.Rows.Where(r => !r.Removed).ToList();
            // found by UpdateStatusCounts just before; looking again takes long on a large card
            var problems = CurrentProblems;
            int attention = problems.Select(p => p.Row).Where(r => r != null).Distinct().Count();
            int noCover = rows.Count(NoCoverAnywhere);
            // a game with an unreadable header (Sid is null) counts under "Needs attention", not here
            int notInDb = rows.Count(r => r.Sid != null && r.Key == "");
            int recent = rows.Count(r => Load.RecentPaths.Contains(r.Path));
            items.Add("LIBRARY");
            items.Add(new NavViewItem("🎮", "All games", LibraryView.All, rows.Count, false));
            items.Add(new NavViewItem("★", "Favorites", LibraryView.Favorites, rows.Count(r => r.Favorite), false));
            items.Add(new NavViewItem("⏱", "Recently played", LibraryView.Recent, recent, false));
            AddBucketViews(items, check: false);
            items.Add(new NavViewItem("◎", "Disc sets", LibraryView.DiscSets, DiscSetList.Count, false));
            items.Add("CHECK");
            items.Add(new NavViewItem("⚠", "Needs attention", LibraryView.Attention, attention, true));
            items.Add(new NavViewItem("🖼", "No cover", LibraryView.NoCover, noCover, false));
            items.Add(new NavViewItem("?", "Not in database", LibraryView.NotInDb, notInDb, false));
            items.Add(new NavViewItem("◎", "Disc sets to review", LibraryView.DiscSetsReview, DiscSetList.Count(v => v.NeedsReview), true));
            AddBucketViews(items, check: true);
            items.Add("CARD");
            string backupNote = _lastBackup is BackupResult { Created: true } r2 ? $"today, {DateTime.Now:h:mm tt}"
                               : _lastBackup != null ? "no changes since" : "not yet";
            items.Add(new NavViewItem("⟲", "Backups", LibraryView.Backups, 0, false) { });
            ViewsFooterText.Text = $"Backed up to PC\n{backupNote}";
        }
        else
        {
            ViewsFooterText.Text = "";
            items.Add("ONLINE");
            items.Add(OnlineSetupItem());
        }
        ViewsList.ItemsSource = items;
        var sel = items.OfType<NavViewItem>().FirstOrDefault(v => v.Kind == _activeView);
        if (sel != null) ViewsList.SelectedItem = sel;
    }

    /// <summary>How the last backup of this card ended, for the line at the foot of the views.</summary>
    Core.Backup.BackupResult? _lastBackup;

    Control BuildViewSectionHeader(string text) =>
        new TextBlock { Text = text.ToUpperInvariant(), FontSize = 10.5, FontWeight = FontWeight.Bold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"),
                        LetterSpacing = 1.2, Margin = new Thickness(10, 14, 10, 4) };

    Control BuildViewItemView(NavViewItem item)
    {
        // Set the color here: text inside these rows does not take it from the list's item style.
        Control icon = item.Logo is Bitmap logo
            ? new Image { Source = logo, Width = 18, Height = 18, Margin = new Thickness(0, 0, 8, 0), VerticalAlignment = VerticalAlignment.Center }
            : new TextBlock { Text = item.Icon, Width = 18, Margin = new Thickness(0, 0, 8, 0), TextAlignment = Avalonia.Media.TextAlignment.Center,
                              VerticalAlignment = VerticalAlignment.Center, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Text") };
        var label = new TextBlock { Text = item.Text, VerticalAlignment = VerticalAlignment.Center, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Text") };
        Border count = new Border
        {
            [!Border.BackgroundProperty] = AppTheme.Dyn(item.Warn && item.Count > 0 ? "Warn" : "Clear"),
            CornerRadius = new CornerRadius(10), Padding = new Thickness(7, 1), Margin = new Thickness(8, 0, 0, 0),
            HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Center,
            Child = new TextBlock { Text = item.Count.ToString(System.Globalization.CultureInfo.InvariantCulture),
                                    [!TextBlock.ForegroundProperty] = AppTheme.Dyn(item.Warn && item.Count > 0 ? "WarnBadgeText" : "Muted"), FontWeight = FontWeight.SemiBold, FontSize = 11 },
        };
        if (item.Badge is string badge)
        {
            var color = item.BadgeColor ?? OnlineSetupBadge(OnlineSetupState).Color;
            count = new Border
            {
                CornerRadius = new CornerRadius(10), Padding = new Thickness(7, 1), Margin = new Thickness(8, 0, 0, 0), BorderThickness = new Thickness(1),
                HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Center,
                [!Border.BorderBrushProperty] = AppTheme.Dyn(color), [!Border.BackgroundProperty] = AppTheme.Dyn("PillBg"),
                Child = new TextBlock { Text = badge, FontSize = 10.5, FontWeight = FontWeight.SemiBold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn(color) },
            };
            label.TextWrapping = Avalonia.Media.TextWrapping.Wrap;
        }
        var row = new Grid { ColumnDefinitions = new ColumnDefinitions("18,*,Auto"), MinHeight = 32, Margin = new Thickness(4, 0) };
        Grid.SetColumn(icon, 0); Grid.SetColumn(label, 1); Grid.SetColumn(count, 2);
        row.Children.Add(icon); row.Children.Add(label); row.Children.Add(count);
        return row;
    }

    /// <summary>Shows the picked view.</summary>
    async Task OnViewSelected()
    {
        if (ViewsList.SelectedItem is not NavViewItem item) return;
        if (item.Kind == LibraryView.Backups) { await ShowRestoreWindow(); RefreshViewsList(); return; }
        if (item.Kind == LibraryView.OnlineSetup)
        {
            // Not a view: put the selection back first, or the rebuilt list selects it again and the window reopens.
            ViewsList.SelectedItem = ((IEnumerable<object>?)ViewsList.ItemsSource)?.OfType<NavViewItem>().FirstOrDefault(v => v.Kind == _activeView);
            if (!_onlineSetupOpen) await ShowOnlineSetup();
            return;
        }
        // RefreshViewsList selects the same kind again after every count; without this the two call each other forever.
        if (item.Kind == _activeView) return;
        _activeView = item.Kind;
        RefreshGameList();
    }

    /// <summary>The Aether version on the open card; null when there is none.</summary>
    string? InstalledOnCard() =>
        Load is { Root: not "" } l && MenuImage.Active(l.Root) is string a ? InstalledVersion(Path.Combine(l.Root, a.Replace('/', Path.DirectorySeparatorChar))) : null;

    /// <summary>Shows how Aether starts on the open card. The menu.bin note only matters when Aether is the main menu,
    /// where the Satiator's menu starts it.</summary>
    void RefreshMenuModePanel()
    {
        var mode = Load is { Root: not "" } l ? MenuImage.Mode(l.Root) : null;
        MenuModeText.IsVisible = SwitchModeButton.IsVisible = mode != null;
        MenuModeText.Text = mode == MenuMode.OtherMenu ? "Aether starts from your other menu" : mode == MenuMode.Main ? "Aether is your main menu" : "";
        SwitchModeButton.Content = mode == MenuMode.OtherMenu ? "Make Aether the main menu…" : "Launch from another menu instead…";
        ToolTip.SetTip(SwitchModeButton, mode == MenuMode.OtherMenu
            ? "Aether starts at power-on; your other menu is kept as a backup"
            : "Your other menu starts at power-on, and you start Aether from it");
        SwitchModeButton.IsEnabled = !IsBusy;
        MenuBinNote.Text = InstallChoiceWindow.UnofficialMenuNote;
        MenuBinNote.IsVisible = mode == MenuMode.Main && OfficialMenuPin.Kind(Load!.Root) == Core.Install.MenuBinKind.Other;
    }

    /// <summary>Runs Prepare with the other way of starting selected.</summary>
    public async Task SwitchMenuMode()
    {
        if (Load is not { Root: not "" } l || MenuImage.Mode(l.Root) is not MenuMode now) return;
        await PrepareCard(now == MenuMode.Main ? MenuMode.OtherMenu : MenuMode.Main);
    }
}
