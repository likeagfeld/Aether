// Aether Card Manager, GPL-3.0-or-later.
// The main window: the list of online games, and making their discs from the player's images.
using Avalonia.Controls;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Backup;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>The list of online games in use: the player counts written to ONLINE.IDX, and the patches offered.</summary>
    public Core.Online.OnlineGames OnlineList { get; private set; } = Core.Online.OnlineGames.Empty.WithSwitchboard();
    public void SetOnlineListForTests(Core.Online.OnlineGames list) => OnlineList = list;

    /// <summary>Fetches the list of online games (AetherFeed) and keeps it for the next start. False when offline or
    /// unreadable: the one in use stays.</summary>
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

    /// <summary>Adds "N online games have updates" to the status line; nothing when there are none.</summary>
    void NoteOnlineUpdates()
    {
        if (Core.Online.OnlineUpdates.Notice(OnlineUpdateCount()) is string n && !(Status.Text ?? "").Contains(n, StringComparison.Ordinal))
            Status.Text = (Status.Text is { Length: > 0 } t ? t + " " : "") + n + ".";
    }

    /// <summary>Tests: where the fetched list and patches are kept. Null means the app-data folder, and patches are then
    /// only kept in the real app.</summary>
    public string? OnlineDataDirForTests;

    /// <summary>Where patches come from, in this order: this package, the ones kept earlier, the download.</summary>
    public Core.Online.PatchSources OnlinePatchSources() =>
        Core.Online.PatchSources.Feed(OnlineDataDirForTests ?? (OnlineSweep ? AppDataDir.Get() : null));   // kept by their sha256

    /// <summary>Patches the player's own images that a listed patch is for (by size and CRC32) into online discs on the
    /// card, then writes ONLINE.IDX again. Patches are downloaded, images never.</summary>
    public async Task MakeOnlineDiscs(string? dir = null)
    {
        if (dir == null)
        {
            // the card first: nothing is patched until one is open
            if (!await EnsureCardOpen("make Aether Online discs on it",
                    ask: "Insert the SD card the Aether Online disc should go on, then click Open card… to pick it. Nothing is made until it is open.")) return;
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

    /// <summary>Makes each found disc on the card after the write confirmation, reports each one, then writes ONLINE.IDX
    /// again and reopens the card.</summary>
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
        var notes = new List<string>();          // such as an old disc the write left where it was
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
                try { await Task.Run(() => OnlineManifest.Write(root, identity, rooms: OnlineList.RoomGames, bodies: Core.Online.BodyMd5s.Kept())); }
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

    /// <summary>The row of a made disc that is written at Save changes.</summary>
    public sealed record PendingOnlineRow(Core.Online.PendingOnlineDisc Disc);

    /// <summary>Tests and screenshots answer this window instead of showing it.</summary>
    public Func<MainWindow, MakeOnlineWindow, Task>? MakeOnlinePrompt;
    /// <summary>Where a made disc's patched Track 01 waits for Save changes (tests: a scratch folder).</summary>
    public string? OnlineWorkDirForTests;

    /// <summary>Empties the made discs' work folder except for discs that this session, an undo or a redo can still write.
    /// Only in the real app, or when a test gives a folder of its own.</summary>
    public int SweepOnlineWork()
    {
        if (!OnlineSweep && OnlineWorkDirForTests == null) return 0;
        var keep = (Load?.PendingOnlineDiscs ?? []).Select(d => d.Track1Temp)
                   .Concat(History.Snapshots.SelectMany(s => s.PendingOnlineDiscs).Select(d => d.Track1Temp));
        return Core.Online.OnlinePatcher.SweepWork(OnlineWorkDir(), keep);
    }

    /// <summary>True in the real app only, so that a test never empties the per-user work folder.</summary>
    public bool OnlineSweep;

    string OnlineWorkDir() => OnlineWorkDirForTests ?? Path.Combine(VibeMenuCardManager.Core.Backup.AppDataDir.Get(), "online-made");

    /// <summary>Builds the window that makes online discs, connected to this card.</summary>
    public MakeOnlineWindow NewMakeOnlineWindow() => new(OnlineList,
        g => OnlineCover(g) is { } img ? ToBitmap(img) : null,
        (g, path) => Task.Run(() => Core.Online.OnlinePatcher.Check(g, path)),
        StageOnlineDisc,
        (g, dir) => Task.Run(() => Core.Online.OnlinePatcher.Survey(new Core.Online.OnlineGames { Games = [g], Origin = OnlineList.Origin }, dir)),
        AppLogoBitmap.Value, AetherOnlineLogo.Value, OnlineName,
        async () => await RefreshOnlineList() ? OnlineList : null,
        cardOpen: () => Load is { Problem: null },
        openCard: OpenCardFrom,
        updateOf: g => OnlineUpdateOf(g)?.Text,
        remembered: RememberedImage);

    public const string AdapterMenuItem = "Setup WiFi Adapter…";
    /// <summary>Tests answer the adapter window instead of showing it.</summary>
    public Func<MainWindow, AdapterWindow, Task>? AdapterPrompt;

    /// <summary>Closed until it has worked on real adapters; a test build opens it with -p:AdapterInstall=open.</summary>
#if ADAPTER_INSTALL_OPEN
    const bool AdapterInstallOpen = true;
#else
    const bool AdapterInstallOpen = false;
#endif

    /// <summary>Opens the WiFi adapter window; it needs no card.</summary>
    public async Task ShowAdapter()
    {
        using var http = new HttpClient();
        Core.Adapter.IBlueRetroRadio radio = OperatingSystem.IsWindows() ? new Core.Adapter.WinBluetooth() : new Core.Adapter.NoBlueRetroRadio();
        using var closing = radio as IDisposable;
        var full = Core.Adapter.FullFirmware.Shipped();
        var session = new Core.Adapter.AdapterSession(radio, new Core.Adapter.AdapterNet(http), Core.Adapter.DoorFile.Shipped(),
                                                      installOpen: AdapterInstallOpen, full: full, one: Core.Adapter.OneAdapter.Shipped(full));
        var w = new AdapterWindow(session);
        await (AdapterPrompt ?? (async (o, x) => await x.ShowDialog(o)))(this, w);
        await w.Finished;
    }

    public const string LiteMenuItem = "Aether Online Lite: make a disc for another drive or burning…";
    /// <summary>Tests and screenshots answer the Lite window instead of showing it.</summary>
    public Func<MainWindow, LiteWindow, Task>? LitePrompt;

    /// <summary>Shows the Lite window; it needs no card and never touches one.</summary>
    public async Task ShowLite() => await (LitePrompt ?? (async (o, w) => await w.ShowDialog(o)))(this, NewLiteWindow());

    /// <summary>Builds the Lite window with the same patches and checks as the card's own discs. The disc is made in a work
    /// folder and then copied where the player says.</summary>
    public LiteWindow NewLiteWindow() => new(new LiteDeps
    {
        List = Core.Online.OnlineLite.Games(OnlineList),
        Art = g => OnlineCover(g) is { } img ? ToBitmap(img) : null,
        Name = OnlineName,
        Check = (g, path) => Task.Run(() => Core.Online.OnlinePatcher.Check(g, path)),
        Prepare = async (found, single) =>
        {
            string work = Core.Online.OnlinePatcher.WorkDir();
            try
            {
                using var http = UpdateHttp();
                using var pack = Core.Art.CoverPack.OpenDefault();
                return await Core.Online.OnlinePatcher.PrepareFolderAsync(http, found, work, single, OnlinePatchSources(),
                                                                          covers: new Core.Online.LiteCovers(EnsureBuiltInDb(), pack));
            }
            catch { Core.Online.OnlinePatcher.DeleteWork(work); throw; }
        },
        Copy = (made, folder, replace) => Task.Run(() => Core.Online.OnlinePatcher.CopyDisc(made, folder, replace)),
        Discard = made =>                                   // its work folder is <temp>/aether-lite-<id>/disc/<name>
        {
            if (Path.GetDirectoryName(Path.GetDirectoryName(made.Folder)) is string work && Path.GetFileName(work).StartsWith("aether-lite-", StringComparison.Ordinal))
                Core.Online.OnlinePatcher.DeleteWork(work);
        },
        FindUpdates = folder => Task.Run(() => Core.Online.OnlineLiteUpdates.Find(OnlineList, folder)),
        Update = async (disc, found) =>
        {
            using var http = UpdateHttp();
            using var pack = Core.Art.CoverPack.OpenDefault();
            return await Core.Online.OnlineLiteUpdates.UpdateAsync(http, disc, found, OnlinePatchSources(),
                                                                   covers: new Core.Online.LiteCovers(EnsureBuiltInDb(), pack));
        },
        Refresh = async () => await RefreshOnlineList() ? Core.Online.OnlineLite.Games(OnlineList) : null,
        Logo = AetherOnlineLogo.Value,
        Tile = AetherOnlineLogo.Value,
    });

    /// <summary>The update for a game on the open card, or null. It must be asked with the list's own rows of the game's
    /// discs, as the badge does, or a disc that is up to date by its stamp gets an update offered.</summary>
    public Core.Online.OnlineUpdate? OnlineUpdateOf(Core.Online.OnlineGame g) => Load is { Problem: null } load
        ? Core.Online.OnlineUpdates.Find(new Core.Online.OnlineGames { Games = [g], Origin = OnlineList.Origin, RoomGames = OnlineList.RoomGames }, load.Root).FirstOrDefault()
        : null;

    /// <summary>The retail image a game's online disc was last made from, kept in the settings; null when there is none.</summary>
    public string? RememberedImage(Core.Online.OnlineGame g) => _settings.OnlineImages.GetValueOrDefault(g.Disc ?? g.Folder);
    public void RememberImage(Core.Online.OnlineGame g, string path) { _settings.OnlineImages[g.Disc ?? g.Folder] = path; _settings.Save(); }

    public int OnlineUpdateCount() => Load is { Problem: null } load ? Core.Online.OnlineUpdates.Find(OnlineList, load.Root).Count : 0;

    /// <summary>A listed game's name as the library shows it: GAMES.DB's title for its product code, else the list's own
    /// name.</summary>
    public string OnlineName(Core.Online.OnlineGame g) =>
        Core.Online.OnlineGameNames.Resolve(g, EnsureBuiltInDb()).Title ?? (g.ComingSoon ? g.Name : null) ?? MakeOnlineWindow.Pretty(g.Title);

    /// <summary>A listed game's cover from the pack: by its GAMES.DB key, then by the product code as written, then with
    /// "MK-" before it (Sega's US discs say "MK-81070", GAMES.DB "81070").</summary>
    public RgbaImage? OnlineCover(Core.Online.OnlineGame g)
    {
        if (g.Base.FirstOrDefault() is not { } b) return null;
        var forms = new List<string>();
        if (Core.Online.OnlineGameNames.Resolve(g, EnsureBuiltInDb()).Key is string key) { forms.Add(key); forms.Add("MK-" + key); }
        forms.Add(b.Product);
        foreach (var f in forms.Distinct())
            if (BestPackCover(f) is { } img) return img;
        return null;
    }

    /// <summary>Applies the patch (the player's image is only read) and stages the disc for Save changes.</summary>
    public async Task<(bool Ok, string Message)> StageOnlineDisc(Core.Online.OnlineSourceFound found)
    {
        if (Load is not { Problem: null } load) return (false, "Open an Aether card first.");
        // An update replaces the disc on the card at Save changes, after its check. Without ONLINE.MAN this reads the
        // disc's Track 01.
        var (update, upToDate) = await Task.Run(() => Core.Online.OnlineUpdates.Check(found.Game, load.Root, OnlineList.RoomGames));
        if (upToDate) return (false, $"{OnlineName(found.Game)} on the card is already up to date ({found.Game.Version}): nothing was made.");
        if (update == null && Core.Online.OnlinePatcher.SameGameOnCard(load.Root, found.Game.MatchId) is string other)
            return (false, $"This game is already on the card in /{other}: nothing was made (remove it first to make it again).");
        if (load.PendingOnlineDiscs.FirstOrDefault(d => d.Game.MatchId == found.Game.MatchId) is { } same)
            return (false, $"/{same.To} is staged already: click Save changes to write it.");
        // Unique among the card's folders and the staged discs. At Save changes an update's old folder is set aside, and
        // what is not disc data (BOX.TGA) is copied into the new one.
        var taken = Core.Online.OnlinePatcher.CardNames(load.Root, update?.Folder);     // an update may take its old folder's name
        foreach (var p in load.PendingOnlineDiscs) taken.Add(Path.GetFileName(p.To));
        Core.Online.PendingOnlineDisc disc;
        try
        {
            using var http = UpdateHttp();
            disc = await Core.Online.OnlinePatcher.PrepareAsync(http, found, OnlineWorkDir(), default, OnlinePatchSources(), taken);
        }
        catch (Exception e) when (e is Core.Online.OnlinePatchException or IOException or UnauthorizedAccessException)
        { return (false, "Not made: " + e.Message); }
        if (update != null) disc = disc with { Replaces = update.Folder };
        string to = disc.To;
        RememberImage(found.Game, found.Source);
        Stage();
        load.PendingOnlineDiscs.Add(disc);
        AfterBucketChange($"Staged: {OnlineName(found.Game)} in /{to}, written to the card at Save changes.");
        return (true, $"Made: /{to} is staged. Click Save changes to write it to the card (Ctrl+Z undoes it).");
    }

    Control BuildPendingOnlineRowView(PendingOnlineRow p) =>
        BuildPendingAddRowView(new PendingAddRow(new PendingAdd(p.Disc.Source, p.Disc.To, OnlineName(p.Disc.Game), OnlineKind.AetherOnline, p.Disc.Bytes)),
                               $"Made from your {Path.GetFileName(p.Disc.Source)} ({p.Disc.Label})");
}
