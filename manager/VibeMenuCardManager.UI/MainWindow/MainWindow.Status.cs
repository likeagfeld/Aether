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
    /// <summary>The current step's files done; hidden when the number is not known.</summary>
    public readonly ProgressBar WorkBar = new() { Width = 140, Minimum = 0, IsVisible = false, VerticalAlignment = VerticalAlignment.Center };
    /// <summary>Tests: every progress report of the long operations.</summary>
    public readonly List<WorkProgress> WorkLog = [];
    /// <summary>The drive's label and free space next to the drive list.</summary>
    public readonly TextBlock CardChipLabel = new() { FontWeight = FontWeight.Bold, VerticalAlignment = VerticalAlignment.Center };
    public readonly TextBlock CardChipSubtitle = new() { [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted"), FontSize = 11 };
    Border? _cardDot;
    public readonly TextBlock CountsText = new(), UnsavedText = new();

    /// <summary>A meter that reports to the status bar and enables Cancel only while the work may be stopped.</summary>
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

    /// <summary>Shows a plain message with an OK button.</summary>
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


    /// <summary>Every problem of the card now, found again with each count; the views and their counts read it.</summary>
    public List<Core.Card.Problem> CurrentProblems { get; private set; } = [];

    /// <summary>Without the "no cover" of games the cover pack fills at the next Prepare.</summary>
    List<Core.Card.Problem> FindProblems() => Load == null ? [] :
        [.. Core.Card.Problems.Find(Load).Where(p => !(p.Kind == Core.Card.ProblemKind.NoCover && p.Row is GameRow r && !NoCoverAnywhere(r)))];

    void UpdateStatusCounts()
    {
        int games = 0, covers = 0, unsaved = 0;
        CurrentProblems = FindProblems();
        if (!_discSetsFresh) RecomputeDiscSets();   // otherwise RefreshGameList has just done it
        _discSetsFresh = false;
        _cardDot?.Bind(Border.BackgroundProperty, Load is { Problem: null } ? "Green" : "Placeholder");
        if (Load != null)
        {
            var live = Load.Rows.Where(r => !r.Removed).ToList();
            games = live.Count;
            covers = live.Count((GameRow r) => r.HasArt || r.PendingCover != null);
            unsaved = live.Count((GameRow r) => r.Dirty) + Load.Folders.Count(f => f.Dirty);
            // A staged restore counts even when it changes no row, as in CardEditSession.HasChanges: the status line and
            // the Save changes button must agree.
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
        RefreshViewsList();   // keeps the views' own counts right
    }

    /// <summary>Shows the drive's label, the number of games and the free space. Only a light look at the drive: this runs
    /// on every keystroke of a search.</summary>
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
