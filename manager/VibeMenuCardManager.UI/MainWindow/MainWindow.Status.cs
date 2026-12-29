// Aether Card Manager, GPL-3.0-or-later.
// The main window: the status line, the progress bar, the counts and the card's chip.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Threading;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    public readonly TextBlock Status = new() { TextWrapping = Avalonia.Media.TextWrapping.Wrap };
    public readonly TextBlock Progress = new() { Opacity = 0.75, MaxWidth = 520, TextTrimming = Avalonia.Media.TextTrimming.CharacterEllipsis };
    /// <summary>The current step's files done of its total (hidden when there is no operation or no total).</summary>
    public readonly ProgressBar WorkBar = new() { Width = 140, Minimum = 0, IsVisible = false, VerticalAlignment = VerticalAlignment.Center };
    /// <summary>Tests: every detailed progress report a long operation made (Save changes, Prepare/Update, backups).</summary>
    public readonly List<WorkProgress> WorkLog = [];
    /// <summary>The card chip's own label/subtitle (consolidation round: the real volume label and its free space,
    /// not a static "SD card"), updated by UpdateStatusCounts whenever a card is opened or its counts change.</summary>
    public readonly TextBlock CardChipLabel = new() { FontWeight = FontWeight.Bold, VerticalAlignment = VerticalAlignment.Center };
    public readonly TextBlock CardChipSubtitle = new() { [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), FontSize = 11 };
    Border? _cardDot;
    public readonly TextBlock CountsText = new(), UnsavedText = new();

    // ----- Detailed progress -----

    /// <summary>A meter whose reports reach the status bar (the step, files done of total, the current file, an ETA
    /// when measurable) and whose CanCancel enables or disables Cancel.</summary>
    ProgressMeter Meter() => new(p => Dispatcher.UIThread.Post(() => ShowWork(p)));

    void ShowWork(WorkProgress p)
    {
        WorkLog.Add(p);
        Progress.Text = p.Text;
        ToolTip.SetTip(Progress, p.Text);
        WorkBar.IsVisible = p.Total > 0;
        WorkBar.Maximum = Math.Max(1, p.Total);
        WorkBar.Value = p.Done;
        if (CancelButton.IsVisible) CancelButton.IsEnabled = p.CanCancel && _cts is { IsCancellationRequested: false };
        ToolTip.SetTip(CancelButton, p.CanCancel ? null : "This step can't be stopped safely: it finishes in a moment");
    }

    void EndWork()
    {
        WorkBar.IsVisible = false;
        CancelButton.IsEnabled = CancelButton.IsVisible = false;
    }
    /// <summary>Tests answer a plain message (title, text) shown with an OK button.</summary>
    public Func<MainWindow, string, string, Task>? InfoPrompt;

    /// <summary>A plain message with OK, in the app's look (InfoPrompt in tests).</summary>
    async Task ShowInfo(string title, string text)
    {
        if (InfoPrompt != null) { await InfoPrompt(this, title, text); return; }
        var w = new Window { Title = title, Width = 480, SizeToContent = SizeToContent.Height, CanResize = false };
        var ok = new Button { Content = "OK", IsDefault = true, IsCancel = true };
        ok.Click += (_, _) => w.Close();
        w.Content = new StackPanel { Margin = new Thickness(20, 18), Spacing = 16, Children =
        {
            new TextBlock { Text = text, TextWrapping = TextWrapping.Wrap },
            new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, Children = { ok } },
        } };
        AppTheme.ApplyToWindow(w);
        await w.ShowDialog(this);
    }


    // =========================== Save changes ===========================

    /// <summary>Every current problem, by row: recomputed whenever the counts are (every staged
    /// edit, OpenCard, Refresh), read by the Views pane's counts and the "Needs attention"/"No cover"/"Not in
    /// database" views alike -- the Problems window is gone (consolidation round); those views replace it.</summary>
    public List<Core.Card.Problem> CurrentProblems { get; private set; } = [];

    /// <summary>Problems.Find, less a "no cover" the bundled pack fills at the next Prepare (NoCoverAnywhere).</summary>
    List<Core.Card.Problem> FindProblems() => Load == null ? [] :
        [.. Core.Card.Problems.Find(Load).Where(p => !(p.Kind == Core.Card.ProblemKind.NoCover && p.Row is GameRow r && !NoCoverAnywhere(r)))];

    void UpdateStatusCounts()
    {
        int games = 0, covers = 0, unsaved = 0;
        CurrentProblems = FindProblems();
        if (!_discSetsFresh) RecomputeDiscSets();   // else RefreshGameList has just done it
        _discSetsFresh = false;
        _cardDot?.Bind(Border.BackgroundProperty, Load is { Problem: null } ? "Green" : "Placeholder");
        if (Load != null)
        {
            var live = Load.Rows.Where(r => !r.Removed).ToList();
            games = live.Count;
            covers = live.Count((GameRow r) => r.HasArt || r.PendingCover != null);
            unsaved = live.Count((GameRow r) => r.Dirty) + Load.Folders.Count(f => f.Dirty);
            // A staged PC-backup restore counts too, even in the (rare) case it touches nothing any row/folder's own
            // Dirty flag would catch on its own (e.g. a PERGAME.INI-only restore with no row.Loader difference) --
            // CardEditSession.HasChanges already includes this; the status line and Save changes button must agree.
            if (Load.PendingRestoreFrom != null) unsaved++;
            if (CardEditSession.DiscSetsDirty(Load)) unsaved++;
            unsaved += CardEditSession.ChangedCheatKeys(Load).Count + CardEditSession.ChangedPerGame(Load).Count + (CardEditSession.SettingsChanged(Load) ? 1 : 0)
                       + Load.PendingThemes.Count + Load.BucketMoves.Count + Load.PendingAdds.Count + Load.PendingOnlineDiscs.Count + Load.StaleBucketArt.Count
                       + Load.UnlistedOnlineDiscs.Count + (Load.OnlineArtMissing && Load.UnlistedOnlineDiscs.Count == 0 ? 1 : 0)
                       + (Load.PendingRoomUpdate != null && !Load.SkipLobby ? 1 : 0) + (CardEditSession.LobbyToUpdate(Load) > 0 ? 1 : 0);
        }
        ShowLobbyBox();
        CountsText.Text = $"{games} games · {covers} covers";
        UnsavedText.Text = unsaved > 0 ? $"{unsaved} unsaved change{(unsaved == 1 ? "" : "s")} · Ctrl+Z to undo" : "No unsaved changes";
        SaveChangesButton.Content = unsaved > 0
            ? new StackPanel { Orientation = Orientation.Horizontal, Spacing = 6, Children =
                {
                    new TextBlock { Text = "Save changes", VerticalAlignment = VerticalAlignment.Center },
                    new Border { [!Border.BackgroundProperty] = AppTheme.Dyn("CountBubble"), CornerRadius = new CornerRadius(10),
                                 Padding = new Thickness(7, 1),
                                 Child = new TextBlock { Text = unsaved.ToString(System.Globalization.CultureInfo.InvariantCulture), FontSize = 11, FontWeight = FontWeight.Bold } },
                } }
            : "Save changes";
        SaveChangesButton.IsEnabled = unsaved > 0 && !IsBusy;
        ToolTip.SetTip(SaveChangesButton, unsaved > 0 ? "Write your staged changes to the card" : "No unsaved changes");
        RefreshCardChip(games);
        RefreshViewsList();   // the Views pane's own counts (Favorites/Needs attention/No cover/...) stay in sync
    }

    /// <summary>The card chip's own label/subtitle (consolidation round, mockup's ".chip"): the drive's real volume
    /// label (never a static "SD card"), and "N games - M free" once a card is actually open. A lightweight, read-
    /// only DriveInfo lookup, not the full CardTarget.Inspect (UpdateStatusCounts runs on every keystroke via
    /// RefreshGameList -- Inspect's own autoboot.iso read and system-drive side effects do not belong on that path).</summary>
    void RefreshCardChip(int games)
    {
        if (Load is not { Problem: null })
        {
            CardChipLabel.Text = "No card open";
            CardChipSubtitle.Text = "";
            return;
        }
        string drive = Path.GetPathRoot(Load.Root) is { Length: > 0 } r ? r.TrimEnd('\\', '/') : Load.Root;
        string label = drive;
        try
        {
            var di = new DriveInfo(drive);
            if (di.IsReady && !string.IsNullOrEmpty(di.VolumeLabel)) label += " " + di.VolumeLabel;
        }
        catch (Exception e) when (e is IOException or ArgumentException or UnauthorizedAccessException) { }
        CardChipLabel.Text = label;
        long free = FreeBytes(Load.Root);
        string freeText = free == long.MaxValue ? "" : $" · {free / 1024.0 / 1024.0 / 1024.0:F0} GB free";
        CardChipSubtitle.Text = $"{games} game{(games == 1 ? "" : "s")}{freeText}";
    }
}
