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
    /// <summary>The Views pane's own footer (consolidation round, mockup's "Backed up to PC" note).</summary>
    public readonly TextBlock ViewsFooterText = new() { [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), FontSize = 11, TextWrapping = Avalonia.Media.TextWrapping.Wrap };
    /// <summary>The card panel's mode (Core.Card.MenuImage): how Aether starts on the open card, and the switch.</summary>
    public readonly TextBlock MenuModeText = new() { FontSize = 11, TextWrapping = Avalonia.Media.TextWrapping.Wrap, IsVisible = false };
    public readonly Button SwitchModeButton = new() { FontSize = 11, Padding = new Thickness(6, 2), Margin = new Thickness(0, 4, 0, 6), IsVisible = false };
    /// <summary>The gentle note for a /menu.bin that is not the official Satiator menu (Aether as the main menu).</summary>
    public readonly TextBlock MenuBinNote = new() { [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Warn"), FontSize = 11,
                                                    TextWrapping = Avalonia.Media.TextWrapping.Wrap, IsVisible = false, Margin = new Thickness(0, 0, 0, 6) };

    /// <summary>Consolidation round ("one library instead of two panes"): the left pane is a short, fixed list of
    /// views, not a folder browser -- what you want to see, not where files live. All replaces the old folder-tree
    /// browsing (now the library list's own expand-in-place, still _collapsed-driven); the others are flat,
    /// cross-folder filters, same idea as the old "\0FAV"/"\0RECENT" sentinels but named instead of stringly typed.</summary>
    public enum LibraryView { All, Favorites, Recent, Attention, NoCover, NotInDb, DiscSets, DiscSetsReview, Backups, AetherBucket, ClassicBucket, HomebrewBucket, OutsideBucket, OnlineSetup }
    LibraryView _activeView = LibraryView.All;

    // =========================== Tree / list ===========================

    /// <summary>One row of the Views pane (consolidation round): a fixed, named view, never a folder path. Count is
    /// shown muted, or in the warn color (Warn) for "Needs attention". Backups is not a filter at all -- selecting
    /// it opens the restore window (ShowRestoreWindow) and leaves whatever view was showing alone.</summary>
    public sealed record NavViewItem(string Icon, string Text, LibraryView Kind, int Count, bool Warn)
    {
        /// <summary>A picture in place of the icon glyph (the online buckets' logos).</summary>
        public Bitmap? Logo { get; init; }
        /// <summary>A word badge in place of the count (the online setup's state; online games' updates).</summary>
        public string? Badge { get; init; }
        /// <summary>The badge's color (null: the online setup state's).</summary>
        public string? BadgeColor { get; init; }
    }

    /// <summary>The Views pane's own fixed rows and their live counts (consolidation round) -- rebuilt whenever the
    /// counts are (UpdateStatusCounts), so a staged favorite/match/cover change updates a badge immediately. Section
    /// headers are plain strings; NavViewItem.Kind == Backups is excluded from RefreshGameList's filter switch.
    /// </summary>
    void RefreshViewsList()
    {
        var items = new List<object>();
        if (Load is { Problem: null })
        {
            var rows = Load.Rows.Where(r => !r.Removed).ToList();
            // CurrentProblems, not a fresh Problems.Find(Load): UpdateStatusCounts (the only real caller of this,
            // directly or via OnViewSelected/TriggerPcBackup after their own prior UpdateStatusCounts) already
            // recomputed it -- a third full pass over every row on a 689-game card for the exact same answer.
            var problems = CurrentProblems;
            int attention = problems.Select(p => p.Row).Where(r => r != null).Distinct().Count();
            int noCover = rows.Count(NoCoverAnywhere);
            // Sid != null, not just Key == "": an unreadable header (Sid == null) is a different problem
            // (UnreadableHeader, part of "Needs attention"), never double-counted here too -- same distinction
            // Problems.Find itself keeps between NotInDatabase and UnreadableHeader.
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

    /// <summary>The most recent OpenCard's PC-backup outcome, for the Views pane's footer (RefreshViewsList).</summary>
    Core.Backup.BackupResult? _lastBackup;

    // Small caps, dim, letter-spaced (punch-list round, mockup's own ".sh"): not the shared ".sectionHeader" Style
    // (Acc2, bold, 12px) used elsewhere -- a Views-pane section label is a quiet divider, not a bright heading.
    Control BuildViewSectionHeader(string text) =>
        new TextBlock { Text = text.ToUpperInvariant(), FontSize = 10.5, FontWeight = FontWeight.Bold, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"),
                        LetterSpacing = 1.2, Margin = new Thickness(10, 14, 10, 4) };

    Control BuildViewItemView(NavViewItem item)
    {
        // Foreground set explicitly here, not left to inherit from the ListBoxItem container (the restyle round's
        // own lesson: a few TextBlocks nested that way still rendered Fluent's black regardless of the ListBoxItem-
        // level Style fix, for reasons not fully root-caused there either -- explicit is what actually works).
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

    /// <summary>Picking a view (consolidation round): Backups is not a filter -- it opens the restore window and
    /// leaves whatever was showing alone; every other row sets _activeView and re-filters the one library list.</summary>
    async Task OnViewSelected()
    {
        if (ViewsList.SelectedItem is not NavViewItem item) return;
        if (item.Kind == LibraryView.Backups) { await ShowRestoreWindow(); RefreshViewsList(); return; }
        if (item.Kind == LibraryView.OnlineSetup)
        {
            // not a view: the selection goes back first (the rebuilt list's equal item would stay selected and reopen it)
            ViewsList.SelectedItem = ((IEnumerable<object>?)ViewsList.ItemsSource)?.OfType<NavViewItem>().FirstOrDefault(v => v.Kind == _activeView);
            if (!_onlineSetupOpen) await ShowOnlineSetup();
            return;
        }
        // RefreshViewsList rebuilds its own items (fresh NavViewItem instances, including a re-selection of the
        // kind already active) every time the counts change -- without this guard, re-selecting the same kind would
        // call RefreshGameList -> UpdateStatusCounts -> RefreshViewsList -> re-select -> SelectionChanged, forever.
        if (item.Kind == _activeView) return;
        _activeView = item.Kind;
        RefreshGameList();
    }

    /// <summary>The Aether version of the open card's own image (MenuImage.Active: /aether/Aether.iso, else /autoboot.iso).</summary>
    string? InstalledOnCard() =>
        Load is { Root: not "" } l && MenuImage.Active(l.Root) is string a ? InstalledVersion(Path.Combine(l.Root, a.Replace('/', Path.DirectorySeparatorChar))) : null;

    /// <summary>The card panel: how Aether starts on the open card, the switch to the other mode, and the note for a
    /// /menu.bin that is not the official one (only when Aether is the main menu: the Satiator's menu starts it).</summary>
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

    /// <summary>The card panel's switch: Prepare with the other mode selected first (the same question, transaction
    /// and confirmation as any install).</summary>
    public async Task SwitchMenuMode()
    {
        if (Load is not { Root: not "" } l || MenuImage.Mode(l.Root) is not MenuMode now) return;
        await PrepareCard(now == MenuMode.Main ? MenuMode.OtherMenu : MenuMode.Main);
    }
}
