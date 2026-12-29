// Aether Card Manager, GPL-3.0-or-later.
// The main window: closing the window with unsaved changes or a running helper.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    bool _closeWhenDone;

    public enum CloseDecision { Save, Discard, Cancel }

    /// <summary>Tests answer the unsaved-changes prompt without a dialog.</summary>
    public Func<Window, Task<CloseDecision>>? CloseAsk;

    void OnClosing(object? sender, WindowClosingEventArgs e)
    {
        if (IsBusy) { e.Cancel = true; _closeWhenDone = true; _cts?.Cancel(); Status.Text = "Closing as soon as the card write stops safely -- do not remove the card."; return; }
        if (Load != null && CardEditSession.HasChanges(Load))
        {
            e.Cancel = true;
            _ = ConfirmCloseWithUnsavedChanges();
            return;
        }
        if (OnlineBar.Controller is { Running: true, Deps.StartsAtLogin: false } && !_helperCloseDecided)
        {
            e.Cancel = true;
            _ = ConfirmCloseWithHelperRunning();
        }
    }

    public enum HelperCloseDecision { Stop, KeepRunning, Cancel }

    /// <summary>Tests answer the "Stop the online helper?" prompt without a dialog.</summary>
    public Func<Window, Task<HelperCloseDecision>>? HelperCloseAsk;
    bool _helperCloseDecided;

    /// <summary>Closing while the helper and tunnel run: Stop (both end, then the window closes), Keep running (they
    /// carry on without the window), or Cancel (stays open).</summary>
    async Task ConfirmCloseWithHelperRunning()
    {
        var decision = await (HelperCloseAsk ?? DefaultHelperCloseDialog)(this);
        if (decision == HelperCloseDecision.Cancel) return;
        if (decision == HelperCloseDecision.Stop && OnlineBar.Controller is { } c) await c.StopAsync();
        _helperCloseDecided = true;
        Close();
    }

    static async Task<HelperCloseDecision> DefaultHelperCloseDialog(Window owner)
    {
        var result = HelperCloseDecision.Cancel;
        var stop = new Button { Content = "Stop" };
        var keep = new Button { Content = "Keep running" };
        var cancel = new Button { Content = "Cancel", IsDefault = true };
        var w = new Window { Title = "Stop the online helper?", Width = 440, SizeToContent = SizeToContent.Height, CanResize = false };
        stop.Click += (_, _) => { result = HelperCloseDecision.Stop; w.Close(); };
        keep.Click += (_, _) => { result = HelperCloseDecision.KeepRunning; w.Close(); };
        cancel.Click += (_, _) => { result = HelperCloseDecision.Cancel; w.Close(); };
        w.Content = new StackPanel
        {
            Margin = new Thickness(16), Spacing = 12,
            Children =
            {
                new TextBlock { Text = "The online helper and the NetLink tunnel are running. Stop them, or keep them running after the Card Manager closes?", TextWrapping = Avalonia.Media.TextWrapping.Wrap },
                new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right,
                                 Children = { cancel, keep, stop } },
            },
        };
        await w.ShowDialog(owner);
        return result;
    }

    /// <summary>Three choices, never two: Save changes (still confirmed through CardWriteGuard; the window stays open
    /// if that is cancelled or refused), Discard and exit (writes nothing), or Cancel (stays open).</summary>
    async Task ConfirmCloseWithUnsavedChanges()
    {
        var decision = await (CloseAsk ?? DefaultCloseDialog)(this);
        switch (decision)
        {
            case CloseDecision.Discard:
                Load = null;
                History.Clear();
                SweepOnlineWork();
                Close();
                break;
            case CloseDecision.Save:
                await SaveChanges();
                if (Load == null || !CardEditSession.HasChanges(Load)) Close();   // saved (or declined -> stays open)
                break;
            case CloseDecision.Cancel:
            default:
                break;
        }
    }

    static async Task<CloseDecision> DefaultCloseDialog(Window owner)
    {
        var result = CloseDecision.Cancel;
        var save = new Button { Content = "Save changes" };
        var discard = new Button { Content = "Discard and exit" };
        var cancel = new Button { Content = "Cancel", IsDefault = true };
        var w = new Window { Title = "Unsaved changes", Width = 420, SizeToContent = SizeToContent.Height, CanResize = false };
        save.Click += (_, _) => { result = CloseDecision.Save; w.Close(); };
        discard.Click += (_, _) => { result = CloseDecision.Discard; w.Close(); };
        cancel.Click += (_, _) => { result = CloseDecision.Cancel; w.Close(); };
        w.Content = new StackPanel
        {
            Margin = new Thickness(16), Spacing = 12,
            Children =
            {
                new TextBlock { Text = "There are unsaved changes.", TextWrapping = Avalonia.Media.TextWrapping.Wrap },
                new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right,
                                 Children = { cancel, discard, save } },
            },
        };
        await w.ShowDialog(owner);
        return result;
    }
}
