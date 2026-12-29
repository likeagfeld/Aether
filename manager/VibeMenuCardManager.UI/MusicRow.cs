// Aether Card Manager, GPL-3.0-or-later.
// The menu music's row: a text, a progress bar and its buttons for a Core.Music.MusicModel. Also the body of MusicWindow.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Threading;
using VibeMenuCardManager.Core.Music;

namespace VibeMenuCardManager.UI;

public sealed class MusicRow : StackPanel
{
    public readonly TextBlock LineText = new() { TextWrapping = TextWrapping.Wrap };
    public readonly ProgressBar Bar = new() { Minimum = 0, Maximum = 1, Height = 6, IsVisible = false };
    public readonly Button AddButton = new() { Classes = { "primary" } };
    public readonly Button PauseButton = new() { Content = MusicText.Pause, IsVisible = false };
    public readonly Button CancelButton = new() { Content = MusicText.Cancel, IsVisible = false };
    /// <summary>"Not now" for the offer, "Close" after a failure; only in the window.</summary>
    public readonly Button OtherButton = new() { Content = MusicText.NotNow, IsVisible = false };

    public MusicModel? Model { get; private set; }
    /// <summary>What the Add button does: download, or in Menu settings add the music to the open card.</summary>
    public Func<Task>? Add;
    /// <summary>Hides the Add button for good. A flag, because a Refresh the model posted earlier would show the button
    /// again.</summary>
    public bool AddHidden;
    /// <summary>A line shown in place of the model's, such as the result of a card write.</summary>
    public string? Said { get; private set; }

    public MusicRow()
    {
        Spacing = 8;
        Children.Add(LineText);
        Children.Add(Bar);
        Children.Add(new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, Children = { AddButton, PauseButton, CancelButton, OtherButton } });
        AddButton.Click += async (_, _) => { if (Add != null) await Add(); };
        PauseButton.Click += (_, _) => { if (Model is { CanResume: true }) Model.Resume(); else Model?.Pause(); };
        CancelButton.Click += (_, _) => Model?.Cancel();
    }

    public void Bind(MusicModel model)
    {
        if (Model != null) Model.Changed -= Post;
        Model = model;
        Said = null;
        model.Changed += Post;
        Refresh();
    }

    void Post() => Dispatcher.UIThread.Post(Refresh);

    public void Say(string line) { Said = line; Refresh(); }

    /// <summary>Shows the model as it is now.</summary>
    public void Refresh()
    {
        if (Model is not { } m) return;
        bool busy = m.Busy;
        LineText.Text = busy ? m.Line : Said ?? m.Line;
        Bar.IsVisible = busy;
        Bar.Value = m.Total > 0 ? (double)m.Done / m.Total : 0;
        Bar.IsIndeterminate = m.Step == MusicStep.Checking && m.Done == 0;
        AddButton.IsVisible = !busy && !AddHidden;
        if (!busy) AddButton.Content = m.Step == MusicStep.Ready || m.Cache.Find(m.Manifest.File) != null ? MusicText.AddToCard : MusicText.Add(m.Manifest);
        PauseButton.IsVisible = m.CanPause || m.CanResume;
        PauseButton.Content = m.CanResume ? MusicText.Resume : MusicText.Pause;
        CancelButton.IsVisible = m.CanCancel;
    }
}

/// <summary>The window that offers the music while a card is prepared, then shows the download. Closes by itself when the
/// music has arrived.</summary>
public static class MusicWindow
{
    /// <summary>Tests: called with the window and its row once it is open.</summary>
    public static Action<Window, MusicRow>? OpenedForTests;

    /// <returns>Accepted: the player said yes, or was not asked. Path: the music on this PC, or null.</returns>
    public static async Task<(bool Accepted, string? Path)> Run(Window owner, MusicModel model, string? card, bool offer)
    {
        var row = new MusicRow { Margin = new Thickness(16) };
        var w = new Window { Title = MusicText.Title, Width = 520, SizeToContent = SizeToContent.Height, CanResize = false, Content = row };
        AppTheme.ApplyToWindow(w);
        bool accepted = !offer;
        string? path = null;
        Task? work = null;
        async Task Go()
        {
            accepted = true;
            row.OtherButton.IsVisible = false;
            path = await model.EnsureAsync(card);
            if (path != null) { w.Close(); return; }
            row.AddHidden = true;                            // a failure shows its line and Close only
            row.Refresh();
            row.OtherButton.Content = MusicText.Close;
            row.OtherButton.IsVisible = true;
        }
        row.Bind(model);
        row.Add = () => work = Go();
        row.OtherButton.IsVisible = offer;
        row.OtherButton.Click += (_, _) => w.Close();
        w.Closing += (_, _) => model.Cancel();               // closing the window cancels the download
        w.Opened += (_, _) => OpenedForTests?.Invoke(w, row);
        if (!offer) w.Opened += (_, _) => work = Go();
        await w.ShowDialog(owner);
        if (work != null) await work;
        return (accepted, path);
    }
}
