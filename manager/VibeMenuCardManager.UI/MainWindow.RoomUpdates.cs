// Aether Card Manager, GPL-3.0-or-later.
// "An update is ready for N online games on this card": the offer when an open card has discs that can take their
// game's newest update in place (Core/Online/RoomUpdates.cs), and the Update button. Every line the player sees is
// in Core/Online/RoomUpdateText.cs.
using Avalonia.Controls;
using Avalonia.Threading;
using VibeMenuCardManager.Core.Backup;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    string? _roomUpdatesDeclinedFor;
    bool _roomUpdatesRunning;

    /// <summary>How many of the open card's online games can be updated in place.</summary>
    public int RoomUpdateCount() => Load is { Problem: null } load ? RoomUpdates.Find(OnlineList, load.Root).Count : 0;

    /// <summary>The offer, in the banner: when a card is opened and when the games list arrives. Never over another
    /// notice, never again for a card it was declined for, never while an update that was cut off waits (Save
    /// changes finishes that one first).</summary>
    public void OfferRoomUpdates()
    {
        if (Load is not { Problem: null } load || UpdateBanner.IsVisible || IsBusy || _roomUpdatesDeclinedFor == load.Root || load.PendingRoomUpdate != null) return;
        int n = RoomUpdateCount();
        if (n >= 0) return;     // SWITCHED OFF for the red run
        var update = new Button { Content = RoomUpdateText.Update };
        var later = new Button { Content = RoomUpdateText.NotNow };
        update.Click += async (_, _) => { UpdateBanner.IsVisible = false; await UpdateRooms(); };
        later.Click += (_, _) => { _roomUpdatesDeclinedFor = load.Root; UpdateBanner.IsVisible = false; };
        ShowBanner(BannerText(RoomUpdateText.Banner(n)), update, later);
    }

    /// <summary>The Update button: after the card's own confirmation, each game in turn (the status line says which),
    /// then the card is read again and the result said.</summary>
    public async Task UpdateRooms()
    {
        if (Load is not { Problem: null }) return;
        if (Target(out string root) is not CardTarget target) return;
        if (target.Volume.Identity is not string identity) { Status.Text = $"{root}: its volume could not be resolved, nothing was written."; return; }
        var found = RoomUpdates.Find(OnlineList, root);
        if (found.Count == 0) return;
        var writes = found.Select(u => $"/{u.Folder}/ ({u.Title})").Append(OnlineIndex.SdPath).Append(OnlineManifest.SdPath);
        string? refused = await CardWriteGuard.Check(this, target, RoomUpdateText.Action, writes, Ask);
        if (refused != null) { Status.Text = refused; return; }
        Busy(true);
        _roomUpdatesRunning = true;
        RoomRun run;
        try
        {
            string dir = OnlineDataDirForTests ?? AppDataDir.Get();
            var list = OnlineList;
            run = await Task.Run(() => RoomUpdates.Run(new CardFs(root, identity), list, p => AetherFeed.KeptRoom(dir, p),
                (game, i, n) => Dispatcher.UIThread.Post(() => { if (_roomUpdatesRunning) Status.Text = RoomUpdateText.Progress(game, i, n); })));
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or CardChangedException)
        {
            _roomUpdatesRunning = false;
            Busy(false);
            OpenCard(root);
            Status.Text = RoomUpdateText.Stopped;
            return;
        }
        _roomUpdatesRunning = false;
        Busy(false);
        UpdateBanner.IsVisible = false;
        if (run.Refused.Count > 0) _roomUpdatesDeclinedFor = root;      // not offered again and again for a game that cannot take it
        OpenCard(root);
        Status.Text = RoomRunLine(run);
    }

    /// <summary>What a run did, in the status line: how many were updated, then each game that was not.</summary>
    public static string RoomRunLine(RoomRun run) =>
        string.Join(" ", new[] { run.Updated > 0 || run.Refused.Count == 0 ? RoomUpdateText.Done(run.Updated) : null }
            .Concat(run.Refused.Select(RoomUpdateText.Refused)).Where(s => s != null));
}
