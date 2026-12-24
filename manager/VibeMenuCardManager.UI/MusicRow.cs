// Aether Card Manager, GPL-3.0-or-later.
// The menu music's row: one line of text, a progress bar while the music is checked or downloaded, and its buttons
// (Add, Pause or Resume, Cancel). It only draws a Core.Music.MusicModel; the same row is the body of the card
// preparation's music window (MusicWindow) and the "Menu music" row of Menu settings.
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
    /// <summary>"Not now" (the offer) or "Close" (after a failure): only in the window.</summary>
    public readonly Button OtherButton = new() { Content = MusicText.NotNow, IsVisible = false };

    public MusicModel? Model { get; private set; }
    /// <summary>What the Add button does (the window: start the download; Menu settings: add it to the open card).</summary>
    public Func<Task>? Add;
    /// <summary>No Add button (the window after a failure: its line and Close). Refresh owns the button, and a
    /// Refresh the model posted earlier may run after the host's own code.</summary>
    public bool AddHidden;
    /// <summary>A line of the host's own in place of the model's (a card write's result).</summary>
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

    /// <summary>Draws the model as it is now (tests call it; the app gets here from the model's Changed).</summary>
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

/// <summary>The card preparation's music window: the offer ("Add the menu music (945 MB, one time)" / "Not now"), then
/// the download with Pause and Cancel. It closes by itself when the music is on this PC.</summary>
public static class MusicWindow
{
    /// <summary>Tests: called when the window has opened, with the window and its row.</summary>
    public static Action<Window, MusicRow>? OpenedForTests;

    /// <returns>Accepted: the player said yes (or was not asked); Path: the music on this PC, null when it is not.</returns>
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
            row.AddHidden = true;                            // a failure: its line, and Close
            row.Refresh();
            row.OtherButton.Content = MusicText.Close;
            row.OtherButton.IsVisible = true;
        }
        row.Bind(model);
        row.Add = () => work = Go();
        row.OtherButton.IsVisible = offer;
        row.OtherButton.Click += (_, _) => w.Close();
        w.Closing += (_, _) => model.Cancel();               // the window's own X while it downloads: a Cancel
        w.Opened += (_, _) => OpenedForTests?.Invoke(w, row);
        if (!offer) w.Opened += (_, _) => work = Go();
        await w.ShowDialog(owner);
        if (work != null) await work;
        return (accepted, path);
    }
}
