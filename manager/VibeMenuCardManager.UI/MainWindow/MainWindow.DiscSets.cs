// Aether Card Manager, GPL-3.0-or-later.
// The main window: a game's disc set in the details, and the disc-set editor.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    // ---- disc sets (the disc-set editor; user-approved mockup, section 1's inspector card) ----
    /// <summary>The selected game's disc set: its discs by number, alternates marked, and its warnings.</summary>
    readonly Border _discSetCard = new() { CornerRadius = new CornerRadius(10), Padding = new Thickness(12), BorderThickness = new Thickness(1), IsVisible = false };
    public readonly StackPanel DiscSetLines = new() { Spacing = 4 };
    public readonly Button EditDiscSetButton = new() { Content = "Edit disc set…", Classes = { "primary" } };
    public readonly Button SplitDiscSetButton = new() { Content = "Split up" };
    /// <summary>"Disc sets to review"'s Ignore: keeps a detected set exactly as it is and stops listing it.</summary>
    public readonly Button KeepDiscSetButton = new() { Content = "Looks right" };
    /// <summary>Tests answer the disc-set editor without showing it: null = cancelled.</summary>
    public Func<MainWindow, DiscSetEdit, Task<DiscSetEdit?>>? DiscSetEditorPrompt;
    /// <summary>Every set the next save writes (DiscSetViews.All), recomputed with the counts.</summary>
    public List<SetView> DiscSetList { get; private set; } = [];

    /// <summary>Each image in a set, its slot and set (DiscSetList), for the Disc column and the disc sort.</summary>
    readonly Dictionary<GameRow, (SetSlot Slot, SetView Set)> _slotOf = new();
    bool _discSetsFresh;

    void RecomputeDiscSets()
    {
        DiscSetList = Load is { Problem: null } ? DiscSetViews.All(Load) : [];
        _slotOf.Clear();
        foreach (var v in DiscSetList) foreach (var s in v.Slots) _slotOf[s.Row] = (s, v);
    }

    // ----- Disc sets (the disc-set editor) -----

    /// <summary>The inspector's DISC SET card for the selected game: each disc by number (an alternate outlined), its
    /// status and warnings, and the set's buttons. A game in no set still gets "Edit disc set…" (make one with it).</summary>
    void ShowDiscSet(GameRow row)
    {
        DiscSetLines.Children.Clear();
        var set = DiscSetViews.Of(DiscSetList, row);
        _discSetCard.IsVisible = true;
        SplitDiscSetButton.IsVisible = set != null;
        KeepDiscSetButton.IsVisible = set is { Edit: null };
        EditDiscSetButton.Content = set != null ? "Edit disc set…" : "Make a disc set…";
        ToolTip.SetTip(EditDiscSetButton, set != null ? null : "Tag this image and others on the card as discs 1, 2, ... of one game, for the lid swap");
        if (set == null)
        {
            DiscSetLines.Children.Add(new TextBlock { Text = "Not part of a multi-disc set.", [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") });
            return;
        }
        DiscSetLines.Children.Add(new TextBlock { Text = $"{set.Name} · {set.Total} discs · {set.Status}", FontWeight = FontWeight.SemiBold, TextWrapping = Avalonia.Media.TextWrapping.Wrap });
        foreach (var s in set.Slots)
        {
            var badge = new Border
            {
                Width = 22, Height = 22, CornerRadius = new CornerRadius(6), BorderThickness = new Thickness(2), [!Border.BorderBrushProperty] = AppTheme.Dyn("Acc"),
                [!Border.BackgroundProperty] = AppTheme.Dyn(s.Alt ? "Clear" : "Acc"),
                Child = new TextBlock { Text = s.Disc.ToString(System.Globalization.CultureInfo.InvariantCulture), FontWeight = FontWeight.Bold, FontSize = 12,
                                        HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center,
                                        [!TextBlock.ForegroundProperty] = AppTheme.Dyn(s.Alt ? "Acc" : "OnAccent") },
            };
            var name = new TextBlock { Text = (s.Row == row ? "▸ " : "") + s.Row.FileName + (s.Alt ? "  (alternate)" : ""), VerticalAlignment = VerticalAlignment.Center,
                                       TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis };
            ToolTip.SetTip(name, s.Row.Path);
            DiscSetLines.Children.Add(new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Children = { badge, name } });
        }
        foreach (var w in set.Warnings)
            DiscSetLines.Children.Add(new TextBlock { Text = "⚠ " + w, TextWrapping = Avalonia.Media.TextWrapping.Wrap, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Warn") });
        if (set.Edit is { Organize: true } staged)
            DiscSetLines.Children.Add(new TextBlock { Text = $"Organize into /{staged.FolderName} on Save changes", TextWrapping = Avalonia.Media.TextWrapping.Wrap, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Acc") });
    }

    /// <summary>"Edit disc set…" (or "Make a disc set…") for the selected game: the editor starts from the set as the
    /// next build writes it (a staged organize/cover kept), or from this image alone; Apply stages it, one Ctrl+Z.</summary>
    public async Task EditDiscSet()
    {
        if (SelectedGame is not GameRow row || Load == null) return;
        var set = DiscSetViews.Of(DiscSetList, row);
        DiscSetEdit start;
        if (set != null)
        {
            start = set.ToEdit();
            if (set.Edit != null) { start.Organize = set.Edit.Organize; start.Folder = set.Edit.Folder; start.Cover = set.Edit.Cover; }
        }
        else start = new DiscSetEdit { Name = DiscSetViews.DefaultName(row), Members = [new DiscSetMember(row.Path, row.DiscTotal > 1 ? row.Disc : 1, false)] };
        var result = await (DiscSetEditorPrompt ?? DefaultDiscSetEditor)(this, start);
        if (result == null) return;
        StageDiscSet(result, start.Members.Select(m => m.Path));
        Status.Text = $"Staged: disc set \"{result.Name}\" ({result.Members.Select(m => m.Disc).Distinct().Count()} discs)" +
                      (result.Organize ? $", organized into /{result.FolderName} on Save changes (files moved, not copied)" : "") + ".";
    }

    async Task<DiscSetEdit?> DefaultDiscSetEditor(MainWindow owner, DiscSetEdit start)
    {
        var w = new DiscSetWindow(Load!, start, PickCoverFile);
        await w.ShowDialog(owner);
        return w.Result;
    }

    /// <summary>Stages `set` as the user's: its images leave any other user set, and an image that was in the set before
    /// and is not now is kept out of every set (else the build would find it again).</summary>
    public void StageDiscSet(DiscSetEdit set, IEnumerable<string> before)
    {
        if (Load == null) return;
        Stage();
        var now = set.Members.Select(m => m.Path).ToHashSet(StringComparer.Ordinal);
        var dropped = before.Where(p => !now.Contains(p)).ToList();
        foreach (var e in Load.DiscSets) e.Members.RemoveAll(m => now.Contains(m.Path) || dropped.Contains(m.Path));
        Load.DiscSets.RemoveAll(e => e.Members.Count == 0);
        // USEREDIT.INI groups a set's lines by its name: two sets of one name would read back as one
        string name = set.Name;
        for (int k = 2; Load.DiscSets.Any(e => !e.Split && string.Equals(e.Name, name, StringComparison.OrdinalIgnoreCase)); k++) name = $"{set.Name} {k}";
        set.Name = name;
        Load.DiscSets.Add(set);
        if (dropped.Count > 0) Load.DiscSets.Add(new DiscSetEdit { Split = true, Members = [.. dropped.Select(p => new DiscSetMember(p, 0, false))] });
        AfterDiscSetChange();
    }

    /// <summary>"Split up": every image of the selected game's set becomes a game of its own (kept out of detection).</summary>
    public void SplitDiscSet()
    {
        if (SelectedGame is not GameRow row || Load == null || DiscSetViews.Of(DiscSetList, row) is not SetView set) return;
        Stage();
        var paths = set.Slots.Select(s => s.Row.Path).ToHashSet(StringComparer.Ordinal);
        foreach (var e in Load.DiscSets) e.Members.RemoveAll(m => paths.Contains(m.Path));
        Load.DiscSets.RemoveAll(e => e.Members.Count == 0);
        Load.DiscSets.Add(new DiscSetEdit { Split = true, Members = [.. paths.Select(p => new DiscSetMember(p, 0, false))] });
        AfterDiscSetChange();
        Status.Text = $"Staged: {set.Name} split into {paths.Count} separate games (nothing is moved).";
    }

    /// <summary>"Looks right" (the review list's Ignore): the detected set kept exactly as it is, as the user's own.</summary>
    public void KeepDiscSet()
    {
        if (SelectedGame is not GameRow row || Load == null || DiscSetViews.Of(DiscSetList, row) is not { Edit: null } set) return;
        StageDiscSet(set.ToEdit(), []);
        Status.Text = $"Staged: {set.Name} kept as detected.";
    }

    void AfterDiscSetChange()
    {
        var keep = GameList.SelectedItem as GameRow;
        string? keepKey = CollapseKey(GameList.SelectedItem);   // a disc set's own row, kept by its key
        RefreshGameList();
        if (keep != null && _view.Contains(keep)) GameList.SelectedItem = keep;
        else if (keepKey != null) SelectCollapsible(keepKey);
        ShowDetails(SelectedGame);
        RefreshUndoRedoMenu();
    }
}
