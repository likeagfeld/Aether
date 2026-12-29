// Aether Card Manager, GPL-3.0-or-later.
// The main window: Rename to DB title and Batch rename.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Styling;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    public readonly Button BatchRenameButton = new() { Content = "Batch rename…", IsEnabled = false };
    /// <summary>"Batch rename…" moved off the toolbar and into the Edit menu (punch-list round: one toolbar row).</summary>
    readonly MenuItem _batchRenameItem = new() { Header = "Batch rename…", IsEnabled = false };

    /// <summary>"Rename to DB title" is now an explicit override: the GAMES.DB title
    /// is never an automatic fallback any more, so this stages TitleOverride = the DB title, rather than clearing
    /// the override to fall through to it.</summary>
    public void RenameToDbTitle()
    {
        if (SelectedGame is not GameRow row) return;
        if (!DbByKey().TryGetValue(row.Key, out var rec) || rec.TitleEn == "") return;
        Stage();
        row.TitleOverride = rec.TitleEn;
        RefreshGameList();
        ShowDetails(row);
        UpdateStatusCounts();
    }

    // =========================== Batch rename ===========================

    /// <summary>Tests answer the batch-rename dialog without showing it: null = cancelled.</summary>
    public Func<MainWindow, IReadOnlyList<GameRow>, Task<(RenameSource Source, bool TitleCase)?>>? BatchRenamePrompt;

    public async Task BatchRenameSelected()
    {
        if (Load == null || GameList.SelectedItems == null || GameList.SelectedItems.Count == 0) return;
        var rows = GameList.SelectedItems.OfType<GameRow>().ToList();
        if (rows.Count == 0) return;
        var choice = await (BatchRenamePrompt ?? DefaultBatchRenameDialog)(this, rows);
        if (choice == null) return;
        var preview = Core.Card.BatchRename.Compute(rows, choice.Value.Source, choice.Value.TitleCase, DbByKey());
        Stage();
        int n = Core.Card.BatchRename.Apply(preview);
        RefreshGameList();
        ShowDetails(SelectedGame);
        UpdateStatusCounts();
        Status.Text = n > 0 ? $"Staged: renamed {n} of {rows.Count} game(s)." : "Nothing to rename (the chosen source was empty for every selected game).";
    }

    static readonly (string Label, RenameSource Source)[] RenameSources =
    [("Database title", RenameSource.DbTitle), ("Name on the disc", RenameSource.DiscHeader),
     ("Folder name", RenameSource.FolderName), ("File name", RenameSource.FileName)];

    async Task<(RenameSource Source, bool TitleCase)?> DefaultBatchRenameDialog(Window owner, IReadOnlyList<GameRow> rows)
    {
        (RenameSource Source, bool TitleCase)? result = null;
        var db = DbByKey();
        var sourceBox = new ComboBox { ItemsSource = RenameSources.Select(s => s.Label).ToList(), SelectedIndex = 0, MinWidth = 160 };
        var titleCaseBox = new CheckBox { Content = "Title case" };
        var preview = new ListBox { Height = 220 };
        void Refresh()
        {
            var src = RenameSources[sourceBox.SelectedIndex].Source;
            var p = Core.Card.BatchRename.Compute(rows, src, titleCaseBox.IsChecked == true, db);
            preview.ItemsSource = p.Select(x => $"{x.OldTitle}  ->  {(x.NewTitle == "" ? "(no change: source is empty)" : x.NewTitle)}").ToList();
        }
        sourceBox.SelectionChanged += (_, _) => Refresh();
        titleCaseBox.IsCheckedChanged += (_, _) => Refresh();
        Refresh();
        var w = new Window { Title = $"Batch rename {rows.Count} game(s)", Width = 520, Height = 420, CanResize = false };
        var ok = new Button { Content = "Rename", IsDefault = true };
        var cancel = new Button { Content = "Cancel" };
        ok.Click += (_, _) => { result = (RenameSources[sourceBox.SelectedIndex].Source, titleCaseBox.IsChecked == true); w.Close(); };
        cancel.Click += (_, _) => w.Close();
        w.Content = new DockPanel
        {
            Margin = new Thickness(16),
            Children =
            {
                new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Children = { new TextBlock { Text = "Rename from:", VerticalAlignment = VerticalAlignment.Center }, sourceBox, titleCaseBox } }.Also(b => DockPanel.SetDock(b, Dock.Top)),
                new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 10, 0, 0), Children = { cancel, ok } }.Also(b => DockPanel.SetDock(b, Dock.Bottom)),
                preview,
            },
        };
        await w.ShowDialog(owner);
        return result;
    }
}
