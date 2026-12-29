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

    /// <summary>A made Aether Online disc's row in the Aether Online bucket (written at Save changes).</summary>
    public sealed record PendingOnlineRow(Core.Online.PendingOnlineDisc Disc);

    /// <summary>Tests and screenshots answer the Make Aether Online discs window (null: shown as a dialog).</summary>
    public Func<MainWindow, MakeOnlineWindow, Task>? MakeOnlinePrompt;
    /// <summary>Where made discs' patched Track 01 waits for Save changes (tests: a scratch folder).</summary>
    public string? OnlineWorkDirForTests;

    /// <summary>Cleans the made discs' work folder: keeps only the staged discs this session (or an undo or redo) can
    /// still write. Runs on opening a card (after a save too, which reopens it), after an undo or redo, on a discarded
    /// close and at start-up; only in the real app (OnlineSweep) or when a test gives its own folder.</summary>
    public int SweepOnlineWork()
    {
        if (!OnlineSweep && OnlineWorkDirForTests == null) return 0;
        var keep = (Load?.PendingOnlineDiscs ?? []).Select(d => d.Track1Temp)
                   .Concat(History.Snapshots.SelectMany(s => s.PendingOnlineDiscs).Select(d => d.Track1Temp));
        return Core.Online.OnlinePatcher.SweepWork(OnlineWorkDir(), keep);
    }

    /// <summary>The real app sweeps the per-user work folder (tests never touch it unless they give their own).</summary>
    public bool OnlineSweep;

    string OnlineWorkDir() => OnlineWorkDirForTests ?? Path.Combine(VibeMenuCardManager.Core.Backup.AppDataDir.Get(), "online-made");

    /// <summary>The Make Aether Online discs window, wired to this card: each game's cover from the cover pack, the image
    /// check, Make disc (staged), and Find my images.</summary>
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

    // ----- Aether Online Lite: its own tool, no card -----

    public const string LiteMenuItem = "Aether Online Lite: make a disc for another drive or burning…";
    /// <summary>Tests and screenshots answer the Lite window (null: shown as a dialog).</summary>
    public Func<MainWindow, LiteWindow, Task>? LitePrompt;

    /// <summary>File > Aether Online Lite: the Lite window, with or without a card open (it never touches one).</summary>
    public async Task ShowLite() => await (LitePrompt ?? (async (o, w) => await w.ShowDialog(o)))(this, NewLiteWindow());

    /// <summary>The Lite window, wired to the feed (the same patches, sha256 checks and kept copies as the card's Make):
    /// the feed's Lite games, the disc made and checked in a work folder, copied where the user says.</summary>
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
        Discard = made =>                                   // its work folder: <temp>/aether-lite-<id>/disc/<name>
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

    /// <summary>The update for a game on the open card, or null: the badge's own answer (OnlineUpdateCount) for one game,
    /// so with the list's rows of each game's discs. Without them a disc that is its game's newest by its own stamp, with
    /// another md5 than the feed's (its lobby written in place, its cover in it), was offered an update here and nowhere else.</summary>
    public Core.Online.OnlineUpdate? OnlineUpdateOf(Core.Online.OnlineGame g) => Load is { Problem: null } load
        ? Core.Online.OnlineUpdates.Find(new Core.Online.OnlineGames { Games = [g], Origin = OnlineList.Origin, RoomGames = OnlineList.RoomGames }, load.Root).FirstOrDefault()
        : null;

    /// <summary>The retail image a game's online disc was last made from (kept in the settings), or null.</summary>
    public string? RememberedImage(Core.Online.OnlineGame g) => _settings.OnlineImages.GetValueOrDefault(g.Disc ?? g.Folder);
    public void RememberImage(Core.Online.OnlineGame g, string path) { _settings.OnlineImages[g.Disc ?? g.Folder] = path; _settings.Save(); }

    /// <summary>The open card's online games with an update.</summary>
    public int OnlineUpdateCount() => Load is { Problem: null } load ? Core.Online.OnlineUpdates.Find(OnlineList, load.Root).Count : 0;

    /// <summary>A games-list game's name as the library shows its base disc: GAMES.DB's title for its product code
    /// ("Saturn Bomberman", "Keriotosse!"), else (a coming-soon disc from switchboard's manifest) its manifest name, else
    /// the list's own title.</summary>
    public string OnlineName(Core.Online.OnlineGame g) =>
        Core.Online.OnlineGameNames.Resolve(g, EnsureBuiltInDb()).Title ?? (g.ComingSoon ? g.Name : null) ?? MakeOnlineWindow.Pretty(g.Title);

    /// <summary>A games-list game's cover as the library finds one: the cover pack by its GAMES.DB key (Sega's US
    /// "MK-81070" is the database's "81070"), then by the product code as written, then with the MK- prefix.</summary>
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

    /// <summary>Make disc: gets (bundled, kept, else downloaded) and applies the patch (the user's image only read), then stages the disc into
    /// AetherOnlineGames/&lt;game&gt;/ for Save changes (one Ctrl+Z).</summary>
    public async Task<(bool Ok, string Message)> StageOnlineDisc(Core.Online.OnlineSourceFound found)
    {
        if (Load is not { Problem: null } load) return (false, "Open an Aether card first.");
        // an update replaces the disc on the card (after it verifies, at Save); a card with no ONLINE.MAN: its disc's Track 01
        // is read once here (OnlineUpdates.Check)
        var (update, upToDate) = await Task.Run(() => Core.Online.OnlineUpdates.Check(found.Game, load.Root, OnlineList.RoomGames));
        if (upToDate) return (false, $"{OnlineName(found.Game)} on the card is already up to date ({found.Game.Version}): nothing was made.");
        if (update == null && Core.Online.OnlinePatcher.SameGameOnCard(load.Root, found.Game.MatchId) is string other)
            return (false, $"This game is already on the card in /{other}: nothing was made (remove it first to make it again).");
        if (load.PendingOnlineDiscs.FirstOrDefault(d => d.Game.MatchId == found.Game.MatchId) is { } same)
            return (false, $"/{same.To} is staged already: click Save changes to write it.");
        // the disc's folder: the game's name (OnlineNames), unique among the card's folders and the discs staged already;
        // an update's old folder is set aside at Save, its BOX.TGA and other non-disc files copied into the new one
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
