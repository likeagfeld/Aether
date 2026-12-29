// Aether Card Manager, GPL-3.0-or-later.
// The main window: the list of online games, and making their discs from the player's images.
using VibeMenuCardManager.Core.Backup;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    // ----- Aether Online -----

    /// <summary>The Aether Online games list in use: ONLINE.IDX's seats and the patches "Make Aether Online discs" offers.</summary>
    public Core.Online.OnlineGames OnlineList { get; private set; } = Core.Online.OnlineGames.Empty.WithSwitchboard();
    public void SetOnlineListForTests(Core.Online.OnlineGames list) => OnlineList = list;

    /// <summary>R11's feed (AetherFeed: switchboard main's aether/games.json and its patches), kept for the next start,
    /// with the vendored switchboard's coming-soon discs; offline or a feed that does not read keeps the one in use (false).</summary>
    public async Task<bool> RefreshOnlineList()
    {
        using var http = UpdateHttp();
        string dir = OnlineDataDirForTests ?? AppDataDir.Get();
        var got = await Core.Online.AetherFeed.LoadAsync(http, dir);
        if (got.Origin != "fetched") return false;
        OnlineList = got.WithSwitchboard();
        if (Load is { Problem: null }) { NoteOnlineUpdates(); RefreshViewsList(); RefreshLobbyUpdates(); }      // the sidebar's badge too
        return true;
    }

    /// <summary>A quiet "N online games have updates" after the card's status line (none: unchanged).</summary>
    void NoteOnlineUpdates()
    {
        if (Core.Online.OnlineUpdates.Notice(OnlineUpdateCount()) is string n && !(Status.Text ?? "").Contains(n, StringComparison.Ordinal))
            Status.Text = (Status.Text is { Length: > 0 } t ? t + " " : "") + n + ".";
    }

    /// <summary>Tests: where the fetched list and patches are kept (null: the app-data folder; patches only in the real app).</summary>
    public string? OnlineDataDirForTests;

    /// <summary>Where Make disc's patches come from: the bundled ones, then the ones kept in the app-data folder (the
    /// real app, or a test's own folder), then the feed.</summary>
    public Core.Online.PatchSources OnlinePatchSources() =>
        Core.Online.PatchSources.Feed(OnlineDataDirForTests ?? (OnlineSweep ? AppDataDir.Get() : null));   // kept by sha256

    /// <summary>"Make Aether Online discs from my images…": the user's own images that a listed patch applies to (by
    /// size and CRC32), each made into an online disc in the card's AetherOnlineGames/ folder, then ONLINE.IDX
    /// refreshed. The patches come with the app (a newer game's is downloaded from the feed), never an image.</summary>
    public async Task MakeOnlineDiscs(string? dir = null)
    {
        if (dir == null)
        {
            // the SD card the disc goes on first (the user, 2026-12-11): nothing is patched or made until one is open
            if (!await EnsureCardOpen("make Aether Online discs on it",
                    ask: "Insert the SD card the Aether Online disc should go on, then click Open card… to pick it. Nothing is made until it is open.")) return;
            // pick a game, choose its image, Make disc: staged for Save changes
            await (MakeOnlinePrompt ?? (async (o, w) => await w.ShowDialog(o)))(this, NewMakeOnlineWindow());
            return;
        }
        if (Load is not { Problem: null }) { Status.Text = "Open an Aether card first."; return; }
        int listed = OnlineList.Games.Sum(g => g.Patches.Count);
        if (listed == 0) { Status.Text = "The Aether Online games list has no patches yet: there is nothing to make."; return; }
        Status.Text = $"Looking for the images the {listed} Aether Online patch(es) are for...";
        List<Core.Online.OnlineSourceFound> found;
        try { found = await Task.Run(() => Core.Online.OnlinePatcher.Find(OnlineList, dir)); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { Status.Text = $"Could not read {dir}: {e.Message}"; return; }
        if (found.Count == 0) { Status.Text = $"No image in {dir} is one an Aether Online patch is for."; return; }
        await MakeFoundAsync(found, null);
    }

    /// <summary>Makes each found disc on the card (after the card write confirmation), reporting each one's progress
    /// and result, then refreshes ONLINE.IDX and reopens the card.</summary>
    public async Task MakeFoundAsync(IReadOnlyList<Core.Online.OnlineSourceFound> found, Action<Core.Online.OnlineSourceFound, string, bool?>? report)
    {
        if (Load is not { Problem: null }) { Status.Text = "Open an Aether card first."; return; }
        if (Target(out string root) is not CardTarget target) return;
        if (target.Volume.Identity is not string identity) { Status.Text = $"{root}: this drive could not be identified, nothing was written."; return; }
        var writes = found.Select(f => $"/{OnlineIndex.Folder}/{Core.Online.OnlineNames.For(f.Game)}/ ({f.Game.Title}, from your {Path.GetFileName(f.Source)})").Append("the card's list of online games").ToList();
        string? refused = await CardWriteGuard.Check(this, target, "Make Aether Online discs", writes, Ask);
        if (refused != null) { Status.Text = refused; foreach (var f in found) report?.Invoke(f, "Not made (cancelled)", false); return; }
        Busy(true);
        var done = new List<string>();
        var failed = new List<string>();
        var notes = new List<string>();          // a leftover old disc the write left untouched
        try
        {
            using var http = UpdateHttp();
            var fs = new CardFs(root, identity);
            foreach (var f in found)
            {
                Status.Text = $"Making {f.Game.Title}...";
                report?.Invoke(f, "Patching...", null);
                try
                {
                    var made = await Core.Online.OnlinePatcher.MakeAsync(http, fs, f, default, OnlinePatchSources(), n => { lock (notes) notes.Add(n); });
                    done.Add(f.Game.Title);
                    report?.Invoke(f, "Made: " + made.Folder, true);
                }
                catch (Exception e) when (e is Core.Online.OnlinePatchException or IOException or UnauthorizedAccessException or CardChangedException)
                {
                    failed.Add($"{f.Game.Title}: {e.Message}");
                    report?.Invoke(f, "Failed: " + e.Message, false);
                }
            }
            if (done.Count > 0)
            {
                await Task.Run(() => OnlineIndex.Write(root, identity, OnlineList));
                try { await Task.Run(() => OnlineManifest.Write(root, identity, rooms: OnlineList.RoomGames, bodies: Core.Online.BodyMd5s.Kept())); }      // the lab's manifest of the discs
                catch (Exception e) when (e is OnlineManifestException or IOException or UnauthorizedAccessException or CardChangedException)
                { global::VibeMenuCardManager.Core.About.AppLog.Write($"Make online discs: {OnlineManifest.Name}: {e.Message}"); }
            }
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or CardChangedException) { failed.Add(global::VibeMenuCardManager.Core.About.AppLog.Say($"the menu's online games list: {e.Message}", $"{OnlineIndex.Name}: {e.Message}")); }
        finally { Busy(false); }
        if (done.Count > 0) OpenCard(root);
        Status.Text = (done.Count > 0 ? $"Made {string.Join(", ", done)} in /{OnlineIndex.Folder}." : "No disc was made.") +
                      (failed.Count > 0 ? " Not made: " + string.Join("; ", failed) : "") +
                      (notes.Count > 0 ? " Note: " + string.Join("; ", notes.Distinct()) : "");
    }
}
