// Aether Card Manager, GPL-3.0-or-later.
// The online buckets in the Card Manager (Core/Card/OnlineBuckets.cs): the sidebar's Aether Online and Classic Online
// views with their logos and counts, CHECK's "Online games outside their bucket", each bucket's toolbar (Add games...,
// Make Aether Online discs..., Move to..., Remove, Gather from my folders...), the row menu's moves, drag and drop
// (files from Explorer onto a bucket = add, a copy; rows onto a bucket = move), and the Gather wizard. Everything is
// staged on CardLoad (BucketMoves, PendingAdds: one Ctrl+Z each) and written by Save changes through CardWriteGuard,
// as one journaled MovePlan beside the disc-set organize; nothing moves before then. Remove takes a game out of its
// bucket to the card root (or drops a staged add): the Card Manager never deletes a game from the card.
// The detector reads every disc's ISO9660 root once, in the background after the card opens (cached by path, size and
// time), so a 689-game card opens as fast as before; the bucket counts are by path and need no read.
using Avalonia;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using Avalonia.Platform.Storage;
using Avalonia.Threading;
using Avalonia.VisualTree;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Card;

namespace VibeMenuCardManager.UI;

public sealed partial class MainWindow
{
    /// <summary>A staged add's own row in a bucket view (not on the card until Save changes).</summary>
    public sealed record PendingAddRow(PendingAdd Add);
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

    /// <summary>In the online buckets, a game is shown by its GAMES.DB title (its matched key: a patched disc keeps its
    /// retail code), unless the user renamed it; null elsewhere (the library's own rule applies).</summary>
    string? OnlineBucketTitle(GameRow row, Dictionary<string, Core.Formats.GameRecord> db)
    {
        if (!IsBucketView(_activeView) || row.TitleOverride != "" || row.Key == "") return null;
        if (Load?.UserEdits.GetValueOrDefault(row.Key) is { Title.Length: > 0 }) return null;
        if (db.TryGetValue(row.Key, out var rec) && rec.TitleEn != "") return rec.TitleEn;
        return EnsureBuiltInDb()?.Records.FirstOrDefault(r => r.Key == row.Key)?.TitleEn is { Length: > 0 } t ? t : null;
    }

    /// <summary>Tests: a row's title as the list shows it in the current view.</summary>
    public string ListTitleForTests(GameRow row) => OnlineBucketTitle(row, DbByKey()) ?? row.DisplayTitle(DbByKey(), Load?.UserEdits);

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

    /// <summary>Tests and screenshots answer the Set up Aether Online window (null: shown as a dialog).</summary>
    public Func<MainWindow, OnlineSetupWindow, Task>? OnlineSetupPrompt;
    /// <summary>Tests: the setup window's platform (null: this computer's).</summary>
    public Core.Online.Setup.LocalOs? OnlineSetupOsForTests;

    static async Task<bool> ProbeUrl(string url, CancellationToken ct)
    {
        try
        {
            using var http = new System.Net.Http.HttpClient { Timeout = TimeSpan.FromSeconds(6) };
            using var r = await http.GetAsync(url, ct);
            return true;                                    // any answer: the server is there
        }
        catch (Exception e) when (e is System.Net.Http.HttpRequestException or TaskCanceledException) { return false; }
    }

    static string? LanAddress()
    {
        foreach (var ni in System.Net.NetworkInformation.NetworkInterface.GetAllNetworkInterfaces())
        {
            if (ni.OperationalStatus != System.Net.NetworkInformation.OperationalStatus.Up) continue;
            foreach (var a in ni.GetIPProperties().UnicastAddresses)
            {
                var b = a.Address.GetAddressBytes();
                if (b.Length == 4 && (b[0] == 10 || b[0] == 192 && b[1] == 168 || b[0] == 172 && b[1] is >= 16 and <= 31)) return a.Address.ToString();
            }
        }
        return null;
    }

    /// <summary>The Set up Aether Online window: SSH.NET to a DreamPi, Mac or Linux PC (host keys remembered in the app's
    /// data folder), or online/service's installer on this computer; Python found on the PATH; pages probed with a GET.</summary>
    public OnlineSetupWindow NewOnlineSetupWindow(Func<string, string, Task<bool>>? askOverride = null)
    {
        var os = OnlineSetupOsForTests ?? Core.Online.Setup.LocalSetup.ThisOs;
        var run = new Core.Online.Setup.ProcessRunner();
        OnlineSetupWindow? w = null;
        return w = new OnlineSetupWindow(new OnlineSetupDeps
        {
            NewRemote = kind => new Core.Online.Setup.DreamPiSetup(new SshNetConnector(), new Core.Online.Setup.KnownHosts(Core.Online.Setup.KnownHosts.DefaultPath()),
                                                                   probePage: ProbeUrl, kind: kind),
            NewLocal = o => new Core.Online.Setup.LocalSetup(run, o, probePage: ProbeUrl, lanAddress: LanAddress),
            FindPython = p => Core.Online.Setup.PythonFinder.FindAsync(run, os, p),
            ThisOs = os,
            Settings = _settings,
            Logo = AppLogoBitmap.Value,
            StateChanged = _ => { RefreshViewsList(); RefreshOnlineWelcome(); },
            Tunnel = os == Core.Online.Setup.LocalOs.Windows ? OwnTunnelDeps(OnlineBar?.Controller) : UnixTunnelDeps(os, OnlineBar?.Controller),
            Ask = askOverride ?? ((title, text) => (Ask ?? CardWriteGuard.Dialog)(w!, title, text)),
        });
    }

    // ---------------- the top bar's Online helper pill (OnlineHelperBar) ----------------

    /// <summary>The Online helper pill and its gear, next to Save changes.</summary>
    public OnlineHelperBar OnlineBar { get; private set; } = null!;

    OnlineHelperBar MakeOnlineBar()
    {
        var os = OnlineSetupOsForTests ?? Core.Online.Setup.LocalSetup.ThisOs;
        var ctl = new OnlineHelperController(os == Core.Online.Setup.LocalOs.Windows ? OwnTunnelDeps(null) : UnixTunnelDeps(os, null), _settings);
        return new OnlineHelperBar(new OnlineHelperBarDeps
        {
            Controller = ctl,
            Os = os,
            Settings = _settings,
            OpenSetup = ShowOnlineSetup,
            Ask = (title, text) => (Ask ?? CardWriteGuard.Dialog)(this, title, text),
            // Windows: installing again keeps the checked Python and fetches eaudunord's latest tunnel and this build's helper
            Update = () => InSetupWindow(async w => await w.Update()),
            Repair = () => InSetupWindow(async w => await w.Update()),
            Uninstall = () => InSetupWindow(async w => await w.Uninstall()),
            HelperStatus = async () =>
            {
                var root = _settings.OnlineSetupRoot ?? Core.Online.Setup.LocalOptions.DefaultRoot(os);
                using var local = new Core.Online.Setup.LocalSetup(new Core.Online.Setup.ProcessRunner(), new Core.Online.Setup.LocalOptions(os, root, _settings.OnlineSetupPython, null));
                var st = await local.StatusAsync();
                return st.Installed ? st : null;
            },
        });
    }

    /// <summary>Tests: the bar drives this controller (fake processes and ports) instead of the real tunnel.</summary>
    public void UseOnlineHelperForTests(OnlineHelperController ctl) { OnlineBar.Use(ctl); RefreshViewsList(); RefreshOnlineWelcome(); }

    /// <summary>Opens Set up Aether Online at Manage for this computer and runs `act` there (the bar already asked
    /// for any confirmation, so the window does not ask again); the window stays open to show the result.</summary>
    async Task InSetupWindow(Func<OnlineSetupWindow, Task> act)
    {
        var w = NewOnlineSetupWindow(askOverride: (_, _) => Task.FromResult(true));
        w.Show(this);
        await w.Start(manage: true);
        await act(w);
        RefreshViewsList();
        RefreshOnlineWelcome();
    }

    /// <summary>Aether's own copy of eaudunord's NetLink tunnel on this Windows PC, in %LOCALAPPDATA%\aether-netlink.</summary>
    OwnTunnelDeps OwnTunnelDeps(OnlineHelperController? shared)
    {
        var root = Core.Online.Setup.OwnTunnel.DefaultRoot;
        var ports = new Core.Online.Setup.ComPorts();
        return new OwnTunnelDeps
        {
            Root = root,
            Install = async (python, ct) =>
            {
                using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(60) };
                var got = await Core.Online.Setup.OwnTunnel.InstallFilesAsync(http, root, ct);
                Core.Online.Setup.OwnTunnel.WriteConfigIfNew(root, got.UpstreamConfig);
                await Core.Online.Setup.OwnTunnel.PrepareVenvAsync(new Core.Online.Setup.ProcessRunner(), python, root, ct);
                return got;
            },
            CheckVenv = python => Core.Online.Setup.OwnTunnel.CheckVenvSupportAsync(new Core.Online.Setup.ProcessRunner(), python),
            Ports = ports.Names,
            CheckPort = ports.Check,
            NewSupervisor = com => new Core.Online.Setup.TunnelSupervisor(new Core.Online.Setup.ProcessLauncher(),
                Core.Online.Setup.OwnTunnel.StartSpecs(root, com), Core.Online.Setup.OwnTunnel.LogPath(root)),
            HelperPortInUse = () => Core.Online.Setup.LocalSetup.Listening(Core.Online.Setup.SetupChecks.HelperPort),
            DetectModem = ports.DetectModem,
            NewSetup = async () =>
            {
                var run = new Core.Online.Setup.ProcessRunner();
                var local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
                var roots = new[] { _settings.OnlineSetupRoot, local }.Where(r => !string.IsNullOrWhiteSpace(r)).Select(r => r!).Distinct(StringComparer.OrdinalIgnoreCase).ToList();
                var legacy = await Core.Online.Setup.LegacyHelper.FindAsync(run, roots);
                return new Core.Online.Setup.OwnTunnelSetup(run, new HttpClient { Timeout = TimeSpan.FromMinutes(5) }, new Core.Online.Setup.SetupKit(), root,
                    Core.Online.Setup.BundledPython.For(System.Runtime.InteropServices.RuntimeInformation.OSArchitecture), legacy,
                    () => OnlineBar?.Controller?.StopAsync() ?? Task.CompletedTask, probe: ProbeUrl);
            },
            Shared = shared,
        };
    }

    /// <summary>Aether's own folder on this Mac or Linux PC (the same one folder as on Windows, in the app-data folder
    /// of this account), run by a log-in item instead of by the Card Manager.</summary>
    OwnTunnelDeps UnixTunnelDeps(Core.Online.Setup.LocalOs os, OnlineHelperController? shared)
    {
        var root = Core.Online.Setup.OwnTunnel.DefaultRoot;
        var ports = new Core.Online.Setup.UnixPorts(os);
        var run = new Core.Online.Setup.ProcessRunner();
        Task<Core.Online.Setup.LoginItem> Item() => Core.Online.Setup.LoginItem.HereAsync(run, os, root);
        return new OwnTunnelDeps
        {
            Root = root,
            Install = (_, _) => throw new NotSupportedException(),          // the one-folder set-up (NewSetup) is the only one here
            Ports = ports.Names,
            CheckPort = ports.Check,
            ExplainPort = ports.Explain,
            DetectModem = ports.DetectModem,
            StartsAtLogin = true,
            PortChosen = com => Core.Online.Setup.LoginRun.WritePort(root, com),
            NewSupervisor = com => new Core.Online.Setup.LoginRun(Task.Run(Item).GetAwaiter().GetResult(), root, com),
            RunningPort = async () =>
            {
                var item = await Task.Run(Item);
                return item.Written && await item.RunningAsync() ? Core.Online.Setup.LoginRun.ChosenPort(root) ?? _settings.OnlineTunnelCom ?? "" : null;
            },
            NewSetup = async () =>
            {
                var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
                var roots = new[] { _settings.OnlineSetupRoot, home }.Where(r => !string.IsNullOrWhiteSpace(r)).Select(r => r!).Distinct().ToList();
                return new Core.Online.Setup.UnixOwnSetup(run, new HttpClient { Timeout = TimeSpan.FromMinutes(5) }, new Core.Online.Setup.SetupKit(), root, os,
                    Core.Online.Setup.StandalonePython.For(os, System.Runtime.InteropServices.RuntimeInformation.OSArchitecture), await Task.Run(Item),
                    Core.Online.Setup.EarlierUnixInstall.Find(os, roots), () => OnlineBar?.Controller?.StopAsync() ?? Task.CompletedTask, probe: ProbeUrl,
                    modemProblem: () => ports.Problem(Core.Online.Setup.LoginRun.ChosenPort(root)));
            },
            Shared = shared,
        };
    }

    /// <summary>File > Set up Aether Online…, the sidebar's entry, the Aether Online bucket's button and the welcome card.</summary>
    public async Task ShowOnlineSetup()
    {
        if (_onlineSetupOpen) return;
        if (!_settings.OnlineWelcomeDismissed) { _settings.OnlineWelcomeDismissed = true; _settings.Save(); }
        _onlineSetupOpen = true;
        try { await (OnlineSetupPrompt ?? (async (o, w) => await w.ShowDialog(o)))(this, NewOnlineSetupWindow()); }
        finally { _onlineSetupOpen = false; }
        RefreshViewsList();
        RefreshOnlineWelcome();
    }

    /// <summary>The sidebar badge's words for the setup's state.</summary>
    public static (string Text, string Color) OnlineSetupBadge(string? state) => state switch
    {
        "ready" => ("Ready", "Green"),
        "attention" => ("Needs attention", "Warn"),
        _ => ("Not set up", "Muted"),
    };

    /// <summary>The setup's state for the sidebar and the welcome card: this PC's own tunnel as it is now when it is installed
    /// (running: ready; failed or its port busy: attention; stopped: the setup window's last word, else ready), else what the
    /// setup window last found (a DreamPi or another computer is not checked from here).</summary>
    public string? OnlineSetupState => OnlineBar?.Controller is { Installed: true } c
        ? c.State switch
        {
            HelperState.Running => "ready",
            HelperState.Failed or HelperState.Busy => "attention",
            _ => _settings.OnlineSetupState ?? "ready",
        }
        : _settings.OnlineSetupState;
    bool _onlineSetupOpen;

    // ---------------- the one-time welcome card ("Play online?") ----------------

    public readonly Border OnlineWelcomeCard = new() { CornerRadius = new CornerRadius(12), Padding = new Thickness(12), Margin = new Thickness(8, 8, 8, 0), BorderThickness = new Thickness(1) };
    public readonly Button OnlineWelcomeSetupButton = new() { Content = "Set up Aether Online", Classes = { "primary" }, HorizontalAlignment = HorizontalAlignment.Stretch, HorizontalContentAlignment = HorizontalAlignment.Center };
    public readonly Button OnlineWelcomeDismissButton = new() { Content = "Not now" };

    Control BuildOnlineWelcome()
    {
        OnlineWelcomeCard.Bind(Border.BorderBrushProperty, "Acc");
        OnlineWelcomeCard.Bind(Border.BackgroundProperty, "Selection");
        OnlineWelcomeDismissButton.Background = Brushes.Transparent;
        OnlineWelcomeDismissButton.BorderThickness = new Thickness(0);
        OnlineWelcomeDismissButton.HorizontalAlignment = HorizontalAlignment.Center;
        OnlineWelcomeDismissButton.Bind(Button.ForegroundProperty, "Muted");
        OnlineWelcomeSetupButton.FontWeight = FontWeight.Bold;
        OnlineWelcomeSetupButton.Click += async (_, _) => await ShowOnlineSetup();
        OnlineWelcomeDismissButton.Click += (_, _) => { _settings.OnlineWelcomeDismissed = true; _settings.Save(); RefreshOnlineWelcome(); };
        var head = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8 };
        if (AetherOnlineLogo.Value is { } logo) head.Children.Add(new Image { Source = logo, Width = 26, Height = 26, VerticalAlignment = VerticalAlignment.Center });
        head.Children.Add(new TextBlock { Text = "Play online?", FontSize = 14, FontWeight = FontWeight.Bold, VerticalAlignment = VerticalAlignment.Center });
        OnlineWelcomeCard.Child = new StackPanel { Spacing = 8, Children =
        {
            head,
            new TextBlock { Text = "Your Saturn can play Aether Online games with friends. Set up the helper on your DreamPi or this computer in a few clicks.",
                            TextWrapping = TextWrapping.Wrap, FontSize = 11.5, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
            OnlineWelcomeSetupButton, OnlineWelcomeDismissButton,
        } };
        RefreshOnlineWelcome();
        return OnlineWelcomeCard;
    }

    void RefreshOnlineWelcome() => OnlineWelcomeCard.IsVisible = !_settings.OnlineWelcomeDismissed && OnlineSetupState == null;

    /// <summary>The setup's own row in the sidebar, after the online buckets (and alone under ONLINE with no card open).</summary>
    NavViewItem OnlineSetupItem() =>
        new("◎", "Set up Aether Online", LibraryView.OnlineSetup, 0, false) { Logo = AetherOnlineLogo.Value, Badge = OnlineSetupBadge(OnlineSetupState).Text };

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


    /// <summary>Each image's detected kind (path -> kind), filled in the background after OpenCard.</summary>
    readonly Dictionary<string, OnlineKind> _onlineKinds = new(StringComparer.Ordinal);
    /// <summary>Tests: the background detection OpenCard started.</summary>
    public Task? OnlineScanTaskForTests;
    int _onlineScanGen;

    public readonly Button BucketAddButton = new() { Content = "Add games…" };
    public readonly Button BucketMakeOnlineButton = new() { Content = "Make Aether Online discs…" };
    public readonly Button BucketSetupOnlineButton = new() { Content = "Set up Aether Online…" };
    public readonly Button BucketMoveButton = new() { Content = "Move to…" };
    public readonly Button BucketRemoveButton = new() { Content = "Remove" };
    public readonly Button BucketGatherButton = new() { Content = "Gather from my folders…" };
    public readonly Button BucketLeaveButton = new() { Content = "Leave it here" };
    readonly WrapPanel _bucketBar = new() { Margin = new Thickness(14, 0, 14, 8), IsVisible = false };
    readonly Border _onlineCard = new() { CornerRadius = new CornerRadius(10), Padding = new Thickness(12), BorderThickness = new Thickness(1), IsVisible = false };
    readonly TextBlock _onlineCardTitle = new() { FontWeight = FontWeight.SemiBold, TextWrapping = TextWrapping.Wrap };
    readonly TextBlock _onlineCardText = new() { FontSize = 11, TextWrapping = TextWrapping.Wrap };
    readonly Button _onlineCardMove = new() { Content = "Move to…" };

    /// <summary>Tests answer "Move to…" without the dialog (null = cancelled).</summary>
    public Func<MainWindow, IReadOnlyList<BucketTarget>, Task<BucketTarget?>>? MoveToPrompt;
    /// <summary>Tests answer the Gather wizard without showing it: the items as chosen, null = cancelled.</summary>
    public Func<MainWindow, IReadOnlyList<GatherItem>, Task<IReadOnlyList<GatherItem>?>>? GatherPrompt;
    /// <summary>Tests answer "Add games…" without the file picker.</summary>
    public Func<MainWindow, Task<IReadOnlyList<string>?>>? AddGamesPrompt;
    /// <summary>Tests answer a yes/no question (a plain disc dropped on Aether Online).</summary>
    public Func<MainWindow, string, string, Task<bool>>? YesNoPrompt;

    static readonly Lazy<Bitmap?> ClassicLogo = new(() => LogoOf(OnlineKind.Classic));
    static readonly Lazy<Bitmap?> AetherOnlineLogo = new(() => LogoOf(OnlineKind.AetherOnline));
    static readonly Lazy<Bitmap?> HomebrewLogo = new(() => LogoOf(OnlineKind.Homebrew));
    static Bitmap? LogoOf(OnlineKind k)
    {
        try { using var s = new MemoryStream(OnlineBuckets.FolderArt(k)); return new Bitmap(s); }
        catch (Exception e) when (e is InvalidOperationException or IOException or ArgumentException or NotSupportedException) { return null; }
    }

    static bool IsBucketView(LibraryView v) => v is LibraryView.AetherBucket or LibraryView.ClassicBucket or LibraryView.HomebrewBucket or LibraryView.OutsideBucket;
    static OnlineKind BucketOfView(LibraryView v) => v switch
    {
        LibraryView.ClassicBucket => OnlineKind.Classic, LibraryView.AetherBucket => OnlineKind.AetherOnline, LibraryView.HomebrewBucket => OnlineKind.Homebrew,
        _ => OnlineKind.None,
    };

    /// <summary>A row's path after the staged bucket moves.</summary>
    string PlannedPath(GameRow r) => Load == null ? r.Path : OnlineBuckets.Planned(r.Path, Load.BucketMoves);

    OnlineKind KindOf(GameRow r) => _onlineKinds.GetValueOrDefault(r.Path);

    // ---------------- "Leave it here" (per card, in the app's data, never on the card) ----------------

    static string LeavePath() => Path.Combine(VibeMenuCardManager.Core.Backup.AppDataDir.Get(), "online-leave.json");
    /// <summary>Tests: a scratch file instead of the per-user one. Per async flow (each test its own), so parallel
    /// tests never share it.</summary>
    public static string? LeavePathOverrideForTests { get => LeaveOverride.Value; set => LeaveOverride.Value = value; }
    static readonly AsyncLocal<string?> LeaveOverride = new();
    HashSet<string>? _leave;

    string CardKey() => Load == null ? "" : (VolumeResolver.Resolve(Load.Root).Id ?? Load.Root);

    HashSet<string> LeaveSet()
    {
        if (_leave != null) return _leave;
        _leave = new HashSet<string>(StringComparer.Ordinal);
        try
        {
            string p = LeavePathOverrideForTests ?? LeavePath();
            if (File.Exists(p) && System.Text.Json.JsonSerializer.Deserialize<Dictionary<string, List<string>>>(File.ReadAllText(p)) is { } all
                && all.TryGetValue(CardKey(), out var mine))
                _leave.UnionWith(mine);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.Text.Json.JsonException) { }
        return _leave;
    }

    void SaveLeaveSet()
    {
        try
        {
            string p = LeavePathOverrideForTests ?? LeavePath();
            var all = File.Exists(p) ? System.Text.Json.JsonSerializer.Deserialize<Dictionary<string, List<string>>>(File.ReadAllText(p)) ?? [] : [];
            all[CardKey()] = [.. LeaveSet().Order(StringComparer.Ordinal)];
            Directory.CreateDirectory(Path.GetDirectoryName(p)!);
            File.WriteAllText(p, System.Text.Json.JsonSerializer.Serialize(all));
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.Text.Json.JsonException) { }
    }

    // ---------------- detection ----------------

    /// <summary>Reads every image's disc root off the UI thread, then refreshes the counts (CHECK, the pills).</summary>
    void StartOnlineScan()
    {
        _onlineKinds.Clear();
        _leave = null;
        if (Load is not { Problem: null } load) { OnlineScanTaskForTests = Task.CompletedTask; return; }
        int gen = ++_onlineScanGen;
        var paths = load.Rows.Select(r => r.Path).ToList();
        string root = load.Root;
        var done = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);   // the offers below start first
        OnlineScanTaskForTests = done.Task;
        Task.Run(() => paths.Select(p => (p, OnlineBuckets.Detect(Path.Combine(root, p.Replace('/', Path.DirectorySeparatorChar))))).ToList())
            .ContinueWith(t => Dispatcher.UIThread.Post(() =>
            {
                try
                {
                    if (t.IsFaulted || gen != _onlineScanGen) return;    // another card (or a refresh) since
                    foreach (var (p, k) in t.Result) _onlineKinds[p] = k;
                    if (IsBucketView(_activeView)) RefreshGameList(); else UpdateStatusCounts();
                }
                finally { done.TrySetResult(); }
                if (gen == _onlineScanGen) _ = OfferOnCardOpen(root);
            }), TaskScheduler.Default);
    }

    /// <summary>The card's one-time offers, one after the other: the old homebrew folder's move, then the online renames.</summary>
    async Task OfferOnCardOpen(string root)
    {
        if (Directory.Exists(Path.Combine(root, OnlineBuckets.OldHomebrewFolder.Replace('/', Path.DirectorySeparatorChar))))
            await OfferHomebrewMigration();
        await OfferOnlineRenames();
    }

    /// <summary>Detected online discs that are not in their bucket (planned paths; "Leave it here" ones left out).</summary>
    List<GameRow> OutsideBucket()
    {
        if (Load == null) return [];
        var leave = LeaveSet();
        // an online disc in no bucket, or an Aether Online one outside Aether Online (a classic disc with no retail code is
        // at home in Classic Online or Online Homebrew alike)
        return [.. Load.Rows.Where(r => !r.Removed && KindOf(r) != OnlineKind.None && !leave.Contains(r.Path)
                                        && OnlineBuckets.BucketOf(PlannedPath(r)) is var b
                                        && (b == OnlineKind.None || (KindOf(r) == OnlineKind.AetherOnline) != (b == OnlineKind.AetherOnline)))];
    }

    int BucketCount(OnlineKind bucket) =>
        Load == null ? 0 : Load.Rows.Count(r => !r.Removed && OnlineBuckets.BucketOf(PlannedPath(r)) == bucket)
                           + Load.PendingAdds.Count(a => OnlineBuckets.BucketOf(a.To) == bucket)
                           + (bucket == OnlineKind.AetherOnline ? Load.PendingOnlineDiscs.Count : 0);

    /// <summary>The sidebar's bucket rows (LIBRARY, after Recently played) and CHECK's row.</summary>
    void AddBucketViews(List<object> items, bool check)
    {
        if (!check)
        {
            int updates = OnlineUpdateCount();
            items.Add(new NavViewItem("◎", "Aether Online", LibraryView.AetherBucket, BucketCount(OnlineKind.AetherOnline), false)
                { Logo = AetherOnlineLogo.Value, Badge = updates > 0 ? $"{updates} update{(updates == 1 ? "" : "s")}" : null, BadgeColor = updates > 0 ? "Warn" : null });
            items.Add(new NavViewItem("◎", OnlineBuckets.ClassicFolder, LibraryView.ClassicBucket, BucketCount(OnlineKind.Classic), false) { Logo = ClassicLogo.Value });
            items.Add(new NavViewItem("◎", "Online Homebrew", LibraryView.HomebrewBucket, BucketCount(OnlineKind.Homebrew), false) { Logo = HomebrewLogo.Value });
            items.Add(OnlineSetupItem());
        }
        else items.Add(new NavViewItem("⌂", "Outside their bucket", LibraryView.OutsideBucket, OutsideBucket().Count, true));
    }

    /// <summary>A bucket view's list: its games by planned path (staged moves in, staged moves out), then its staged
    /// adds; the CHECK view: the online discs outside their bucket.</summary>
    List<object> BuildBucketList(Dictionary<string, Core.Formats.GameRecord> db)
    {
        if (Load == null) return [];
        if (_activeView == LibraryView.OutsideBucket) return [.. SortGames(OutsideBucket(), db)];
        var bucket = BucketOfView(_activeView);
        var rows = Load.Rows.Where(r => !r.Removed && OnlineBuckets.BucketOf(PlannedPath(r)) == bucket).ToList();
        var adds = Load.PendingAdds.Where(a => OnlineBuckets.BucketOf(a.To) == bucket).ToList();
        if (bucket != OnlineKind.Classic)
        {
            var o = SortGames(rows, db).Cast<object>().ToList();
            o.AddRange(adds.Select(a => (object)new PendingAddRow(a)));
            if (bucket == OnlineKind.AetherOnline) o.AddRange(Load.PendingOnlineDiscs.Select(d => (object)new PendingOnlineRow(d)));
            return o;
        }
        // Classic Online: its subfolders (Japan, USA, then any other), each a folder row with its games
        // under it (collapsible as in All games)
        static string Sub(string planned) => planned.Split('/') is { Length: > 2 } p ? p[1] : "";
        var subs = rows.Select(r => Sub(PlannedPath(r))).Concat(adds.Select(a => Sub(a.To + "/x")))
                       .Distinct(StringComparer.OrdinalIgnoreCase)
                       .OrderBy(n => Array.FindIndex(SubOrder, x => string.Equals(x, n, StringComparison.OrdinalIgnoreCase)) is int i and >= 0 ? i : 9)
                       .ThenBy(n => n, StringComparer.OrdinalIgnoreCase).ToList();
        var list = new List<object>();
        foreach (var sub in subs)
        {
            var mine = rows.Where(r => string.Equals(Sub(PlannedPath(r)), sub, StringComparison.OrdinalIgnoreCase)).ToList();
            var myAdds = adds.Where(a => string.Equals(Sub(a.To + "/x"), sub, StringComparison.OrdinalIgnoreCase)).ToList();
            if (sub == "") { foreach (var g in SortGames(mine, db)) list.Add(g); list.AddRange(myAdds.Select(a => (object)new PendingAddRow(a))); continue; }
            string path = OnlineBuckets.ClassicFolder + "/" + sub;
            var folder = Load.Folders.FirstOrDefault(f => string.Equals(f.Path, path, StringComparison.OrdinalIgnoreCase)) ?? new FolderRow { Path = path, IsNew = true };
            list.Add(new FolderListRow(folder, mine.Count + myAdds.Count, 0));
            if (_collapsed.Contains(folder.Path)) continue;
            foreach (var g in SortGames(mine, db)) { _gameDepth[g] = 1; list.Add(g); }
            list.AddRange(myAdds.Select(a => (object)new PendingAddRow(a)));
        }
        return list;
    }

    static readonly string[] SubOrder = [OnlineBuckets.Japan, OnlineBuckets.Usa];

    void RefreshBucketBar()
    {
        bool on = IsBucketView(_activeView) && Load is { Problem: null };
        _bucketBar.IsVisible = on;
        BucketAddButton.IsVisible = BucketMakeOnlineButton.IsVisible = _activeView != LibraryView.OutsideBucket;
        BucketLeaveButton.IsVisible = _activeView == LibraryView.OutsideBucket;
        BucketGatherButton.IsVisible = _activeView != LibraryView.AetherBucket;
        BucketSetupOnlineButton.IsVisible = _activeView == LibraryView.AetherBucket;
        BucketMoveButton.Content = _activeView == LibraryView.OutsideBucket ? "Move to its bucket" : "Move to…";
    }

    string BucketTitle() => _activeView switch
    {
        LibraryView.AetherBucket => "Aether Online", LibraryView.ClassicBucket => OnlineBuckets.ClassicFolder, LibraryView.HomebrewBucket => "Online Homebrew",
        _ => "Online games outside their bucket",
    };

    string BucketSubtitle()
    {
        int games = _view.OfType<GameRow>().Count(), adds = _view.OfType<PendingAddRow>().Count();
        string s = $"{games} game{(games == 1 ? "" : "s")}" + (adds > 0 ? $" + {adds} to add" : "");
        return _activeView switch
        {
            LibraryView.AetherBucket => s + " · /" + OnlineBuckets.AetherFolder,
            LibraryView.ClassicBucket => s + " · /" + OnlineBuckets.ClassicFolder + " (Japan, USA)",
            LibraryView.HomebrewBucket => s + " · /" + OnlineBuckets.HomebrewFolder,
            _ => s + " · online discs in other folders",
        };
    }

    /// <summary>The bucket toolbar and the inspector's Online card (built once, from BuildLayout/BuildSidePanel).</summary>
    Control BuildBucketBar()
    {
        foreach (var b in new[] { BucketAddButton, BucketMakeOnlineButton, BucketSetupOnlineButton, BucketMoveButton, BucketRemoveButton, BucketGatherButton, BucketLeaveButton })
        {
            b.Margin = new Thickness(0, 0, 6, 4);
            _bucketBar.Children.Add(b);
        }
        BucketAddButton.Click += async (_, _) => await AddGames();
        BucketMakeOnlineButton.Click += async (_, _) => await MakeOnlineDiscs();
        BucketSetupOnlineButton.Click += async (_, _) => await ShowOnlineSetup();
        ToolTip.SetTip(BucketSetupOnlineButton, "Set up the helper your Saturn plays online through, on your DreamPi or a computer");
        BucketMoveButton.Click += async (_, _) =>
        {
            if (_activeView == LibraryView.OutsideBucket) MoveSelectedToOwnBucket(); else await MoveSelectedTo();
        };
        BucketRemoveButton.Click += (_, _) => RemoveSelectedFromBucket();
        BucketGatherButton.Click += async (_, _) => await GatherFromMyFolders();
        BucketLeaveButton.Click += (_, _) => LeaveSelectedHere();
        ToolTip.SetTip(BucketAddButton, "Copy disc images from this PC into this bucket (on Save changes); you can also drop them here");
        ToolTip.SetTip(BucketRemoveButton, "Take the selected games out of this bucket to the card root (nothing is deleted), or drop a staged add");
        ToolTip.SetTip(BucketGatherButton, "Bring your own NetLink folders and the online discs found elsewhere on the card into the buckets");
        ToolTip.SetTip(BucketLeaveButton, "Keep the selected games where they are and stop listing them here");
        DragDrop.SetAllowDrop(GameList, true);
        GameList.AddHandler(DragDrop.DragOverEvent, (_, e) => OnDragOver(e, BucketOfView(_activeView)));
        GameList.AddHandler(DragDrop.DropEvent, async (_, e) => await OnDrop(e, BucketOfView(_activeView)));
        DragDrop.SetAllowDrop(ViewsList, true);
        ViewsList.AddHandler(DragDrop.DragOverEvent, (_, e) => OnDragOver(e, DropBucketAt(e)));
        ViewsList.AddHandler(DragDrop.DropEvent, async (_, e) => await OnDrop(e, DropBucketAt(e)));
        GameList.AddHandler(PointerPressedEvent, OnRowPointerPressed, Avalonia.Interactivity.RoutingStrategies.Tunnel);
        GameList.AddHandler(PointerMovedEvent, OnRowPointerMoved, Avalonia.Interactivity.RoutingStrategies.Tunnel);
        return _bucketBar;
    }

    Control BuildOnlineCard()
    {
        _onlineCard.Bind(Border.BorderBrushProperty, "Line");
        _onlineCardText.Bind(TextBlock.ForegroundProperty, "Muted");
        _onlineCardMove.Click += async (_, _) => await MoveSelectedTo();
        _onlineCard.Child = new StackPanel { Spacing = 4, Children =
        {
            new TextBlock { Text = "ONLINE", FontSize = 11, FontWeight = FontWeight.Bold, LetterSpacing = 1, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
            _onlineCardTitle, _onlineCardText, _onlineCardMove,
        } };
        return _onlineCard;
    }

    /// <summary>The inspector's Online card: shown for a game that is online (detected) or in a bucket.</summary>
    void ShowOnlineCard(GameRow? row)
    {
        if (row == null || Load == null) { _onlineCard.IsVisible = false; return; }
        var kind = KindOf(row);
        string planned = PlannedPath(row);
        var bucket = OnlineBuckets.BucketOf(planned);
        if (kind == OnlineKind.None && bucket == OnlineKind.None) { _onlineCard.IsVisible = false; return; }
        _onlineCard.IsVisible = true;
        _onlineCardTitle.Text = bucket switch
        {
            OnlineKind.Classic => "Bucket: " + OnlineBuckets.ClassicFolder, OnlineKind.AetherOnline => "Bucket: Aether Online", OnlineKind.Homebrew => "Bucket: Online Homebrew",
            _ => kind == OnlineKind.AetherOnline ? "Aether Online disc, outside its bucket" : "Classic online disc, outside its bucket",
        };
        string found = kind switch
        {
            OnlineKind.AetherOnline => "Found: an Aether Online disc",
            OnlineKind.Classic => "Found: a classic online disc",
            _ => "Placed by you (not detected as an online disc)",
        };
        _onlineCardText.Text = found + "\nPath: /" + planned + (planned != row.Path ? "  (moves at Save changes)" : "");
    }

    /// <summary>The Status column's online pills, in the bucket views.</summary>
    void AddBucketPills(GameRow row, WrapPanel panel)
    {
        if (!IsBucketView(_activeView)) return;
        var kind = KindOf(row);
        if (kind == OnlineKind.AetherOnline) panel.Children.Add(StatusPill("Aether Online", "Green"));
        else if (kind == OnlineKind.Classic) panel.Children.Add(StatusPill("Online disc", "Green"));
        else panel.Children.Add(StatusPill("Added by you", "Acc2"));
        if (PlannedPath(row) != row.Path) panel.Children.Add(StatusPill("Moves at save", "Acc2"));
    }

    Control BuildPendingOnlineRowView(PendingOnlineRow p) =>
        BuildPendingAddRowView(new PendingAddRow(new PendingAdd(p.Disc.Source, p.Disc.To, OnlineName(p.Disc.Game), OnlineKind.AetherOnline, p.Disc.Bytes)),
                               $"Made from your {Path.GetFileName(p.Disc.Source)} ({p.Disc.Label})");

    Control BuildPendingAddRowView(PendingAddRow p, string? tip = null)
    {
        var grid = new Grid { ColumnDefinitions = new ColumnDefinitions(ColSpec()), Margin = new Thickness(4, 3, 4, 3), MinWidth = ColSum() };
        var cover = NoCoverThumb(26, 36);
        var title = new StackPanel { VerticalAlignment = VerticalAlignment.Center, Children =
        {
            new TextBlock { Text = p.Add.Title, FontWeight = FontWeight.SemiBold, TextTrimming = TextTrimming.CharacterEllipsis, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Text") },
            new TextBlock { Text = "/" + p.Add.To, FontSize = 11.5, TextTrimming = TextTrimming.CharacterEllipsis, [!TextBlock.ForegroundProperty] = AppTheme.Dyn("Muted") },
        } };
        ToolTip.SetTip(title, tip ?? $"{p.Add.Source}\ncopied to /{p.Add.To} at Save changes");
        var status = new WrapPanel { VerticalAlignment = VerticalAlignment.Center, Children = { StatusPill("Copies at save", "Acc2") } };
        if (p.Add.Kind == OnlineKind.Classic) status.Children.Add(StatusPill("Online disc", "Green"));
        if (p.Add.Kind == OnlineKind.AetherOnline) status.Children.Add(StatusPill("Aether Online", "Green"));
        Grid.SetColumn(cover, 0); Grid.SetColumn(title, 1); Grid.SetColumn(status, 5);
        grid.Children.Add(cover); grid.Children.Add(title); grid.Children.Add(status);
        return grid;
    }

    // ---------------- staging ----------------

    void AfterBucketChange(string status)
    {
        RefreshGameList();
        ShowDetails(SelectedGame);
        UpdateStatusCounts();
        RefreshUndoRedoMenu();
        Status.Text = status;
    }

    IEnumerable<GameRow> SelectedRows() => (GameList.SelectedItems?.Cast<object>() ?? []).Select(i => i switch
    {
        GameRow r => r, DiscSetListRow d => d.Lead, _ => null,
    }).OfType<GameRow>().Distinct();

    /// <summary>Stages moves of `rows` into `target` (one Ctrl+Z). A game that is in the target already, or whose staged
    /// move already takes it there, is left. A move of a game staged before is replaced, so the last choice wins.</summary>
    public void StageMove(IEnumerable<GameRow> rows, BucketTarget target) => StageMove(rows, _ => target, stage: true);

    /// <summary>Each row to its own target (one Ctrl+Z for the lot when `stage`).</summary>
    public void StageMove(IEnumerable<GameRow> rows, Func<GameRow, BucketTarget> targetOf, bool stage)
    {
        if (Load is not { Problem: null }) return;
        var list = rows.Where(r => !r.Removed && OnlineBuckets.FolderOf(targetOf(r)) != null).ToList();
        if (list.Count == 0) { Status.Text = "Select the games to move first."; return; }
        if (stage) Stage();
        var taken = new HashSet<string>(Load.BucketMoves.Select(m => m.To), StringComparer.OrdinalIgnoreCase);
        taken.UnionWith(Load.PendingAdds.Select(a => a.To));
        int n = 0;
        var labels = new HashSet<string>();
        foreach (var r in list)
        {
            var target = targetOf(r);
            string folder = OnlineBuckets.FolderOf(target)!;
            labels.Add(OnlineBuckets.Label(target));
            var mv = OnlineBuckets.MoveFor(r.Path, r.OwnFolder, folder);
            // an earlier staged move of the same game goes: it moves once, from where it is on the card
            Load.BucketMoves.RemoveAll(m => m.From == mv.From);
            taken.RemoveWhere(t => !Load.BucketMoves.Any(m => m.To == t) && !Load.PendingAdds.Any(a => a.To == t));
            string currentParent = mv.Folder ? (mv.From.LastIndexOf('/') is int i and >= 0 ? mv.From[..i] : "") : (r.Folder);
            if (string.Equals(currentParent, folder, StringComparison.OrdinalIgnoreCase)) continue;   // there already
            string parent = mv.To.LastIndexOf('/') is int k and >= 0 ? mv.To[..k] : "";
            string name = OnlineBuckets.FreeName(Load.Root, parent, mv.To[(parent.Length == 0 ? 0 : parent.Length + 1)..], taken);
            var staged = mv with { To = parent == "" ? name : parent + "/" + name };
            Load.BucketMoves.Add(staged);
            taken.Add(staged.To);
            n++;
        }
        string where = string.Join(", ", labels);
        AfterBucketChange(n > 0 ? $"Staged: {n} game(s) move to {where} at Save changes (nothing is moved before then)." : $"Already in {where}.");
    }

    static readonly BucketTarget[] AllTargets = [BucketTarget.Japan, BucketTarget.Usa, BucketTarget.AetherOnline, BucketTarget.Homebrew, BucketTarget.Root];

    /// <summary>Put in Classic Online by hand: its region's folder (a disc with no retail code: USA, its own choice).</summary>
    static BucketTarget ClassicRegionOf(Core.Disc.SystemId? sid) =>
        OnlineBuckets.Region(sid) == BucketTarget.Japan ? BucketTarget.Japan : BucketTarget.Usa;

    static BucketTarget ClassicRegion(GameRow r) => ClassicRegionOf(r.Sid);

    /// <summary>A card with the old classic folder's Homebrew subfolder: asks once (yes stages the move into Online
    /// Homebrew; no is remembered for this card on this PC). Nothing moves before Save changes.</summary>
    public async Task OfferHomebrewMigration()
    {
        if (Load is not { Problem: null } load || LeaveSet().Contains(OnlineBuckets.OldHomebrewFolder)) return;
        if (load.BucketMoves.Any(m => m.From.StartsWith(OnlineBuckets.OldHomebrewFolder, StringComparison.OrdinalIgnoreCase))) return;
        var moves = OnlineBuckets.MigrationMoves(load.Root);
        if (moves.Count == 0) return;
        bool yes = await Ask2("Move your homebrew to Online Homebrew?",
            $"Homebrew now has its own bucket, /{OnlineBuckets.HomebrewFolder}. Move /{OnlineBuckets.OldHomebrewFolder} into it? " +
            "Nothing moves until you click Save changes; your saves stay where they are.");
        if (!yes)
        {
            LeaveSet().Add(OnlineBuckets.OldHomebrewFolder);
            SaveLeaveSet();
            Status.Text = $"Left /{OnlineBuckets.OldHomebrewFolder} where it is (you can move it with Move to… any time).";
            return;
        }
        Stage();
        load.BucketMoves.AddRange(moves);
        AfterBucketChange($"Staged: /{OnlineBuckets.OldHomebrewFolder} moves into /{OnlineBuckets.HomebrewFolder} at Save changes.");
    }

    /// <summary>The "no" to renaming the Aether Online discs, kept in the same per-card store as "Leave it here" (a key
    /// no card path can be).</summary>
    const string NoOnlineRenames = "?online-renames";
    Task? _renameOffer;

    /// <summary>A card with Aether Online discs not under their names (OnlineRename.Plan): asks once, listing each
    /// rename and each skipped game with why (yes stages the renames; no is remembered for this card on this PC; each
    /// game is still renamed by its next update). Nothing is renamed before Save changes. Only skipped games: no ask.
    /// A second call while one is asking waits for it.</summary>
    public Task OfferOnlineRenames() =>
        _renameOffer is { IsCompleted: false } running ? running : (_renameOffer = OfferOnlineRenamesNow());

    Task? _renamePlan;

    /// <summary>The reads of the card's discs that opening it started (the scan, then the renames' plan), ended: a folder with
    /// a file open cannot be renamed on Windows, so a save that moves or replaces one waits for them.</summary>
    async Task CardReadsDone()
    {
        if (OnlineScanTaskForTests is { } scan) await scan;
        if (_renamePlan is { } plan)
            try { await plan; } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    async Task OfferOnlineRenamesNow()
    {
        if (Load is not { Problem: null } load || LeaveSet().Contains(NoOnlineRenames)) return;
        var feed = OnlineList;
        IReadOnlyList<Core.Online.OnlineRenameItem> plan;
        var reads = Task.Run(() => Core.Online.OnlineRename.Plan(load.Root, feed));
        _renamePlan = reads;
        try { plan = await reads; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return; }
        if (!ReferenceEquals(Load, load)) return;                                   // another card since
        var renames = plan.Where(i => i.Skip == null && !load.OnlineRenames.Any(s => string.Equals(s.OldFolder, i.OldFolder, StringComparison.OrdinalIgnoreCase))).ToList();
        if (renames.Count == 0) return;
        static string Leaf(string p) => p[(p.LastIndexOf('/') + 1)..];
        string q = renames.Count == 1 ? "Rename 1 online game to its new name?" : $"Rename {renames.Count} online games to their new names?";
        var text = new System.Text.StringBuilder();
        text.AppendJoin("\n", renames.Select(i => i.OldFolder == i.NewFolder ? $"{Leaf(i.NewFolder)} (its files)" : $"{Leaf(i.OldFolder)} -> {Leaf(i.NewFolder)}"));
        var skipped = plan.Where(i => i.Skip != null).ToList();
        if (skipped.Count > 0) text.Append("\n\nNot renamed:\n").AppendJoin("\n", skipped.Select(i => $"{Leaf(i.OldFolder)}: {i.Skip}"));
        text.Append("\n\nNothing is renamed until you click Save changes.");
        bool yes = await Ask2(q, text.ToString());
        if (!ReferenceEquals(Load, load)) return;
        if (!yes)
        {
            LeaveSet().Add(NoOnlineRenames);
            SaveLeaveSet();
            Status.Text = "Online games keep their names for now (each is renamed when it is updated).";
            return;
        }
        Stage();
        Core.Online.OnlineRename.Stage(load, renames);
        AfterBucketChange($"Staged: {renames.Count} online game(s) renamed at Save changes.");
    }

    public async Task MoveSelectedTo()
    {
        var rows = SelectedRows().ToList();
        if (rows.Count == 0) { Status.Text = "Select the games to move first."; return; }
        var choice = await (MoveToPrompt ?? DefaultMoveToDialog)(this, AllTargets);
        if (choice is BucketTarget t and not BucketTarget.Leave) StageMove(rows, t);
    }

    /// <summary>CHECK's "Move to its bucket": each selected game to where its own disc says.</summary>
    public void MoveSelectedToOwnBucket()
    {
        var rows = SelectedRows().Where(r => KindOf(r) != OnlineKind.None).ToList();
        if (rows.Count == 0) { Status.Text = "Select the games to move first."; return; }
        StageMove(rows, r => OnlineBuckets.TargetFor(KindOf(r), r.Sid), stage: true);
    }

    /// <summary>Remove: a staged add is dropped; a game in a bucket goes back to the card root (a move, staged).</summary>
    public void RemoveSelectedFromBucket()
    {
        if (Load is not { Problem: null }) return;
        var adds = (GameList.SelectedItems?.Cast<object>() ?? []).OfType<PendingAddRow>().ToList();
        var discs = (GameList.SelectedItems?.Cast<object>() ?? []).OfType<PendingOnlineRow>().ToList();
        var rows = SelectedRows().Where(r => OnlineBuckets.BucketOf(PlannedPath(r)) != OnlineKind.None).ToList();
        if (adds.Count == 0 && rows.Count == 0 && discs.Count == 0) { Status.Text = "Select the games to take out of the bucket first."; return; }
        Stage();
        foreach (var a in adds) Load.PendingAdds.Remove(a.Add);
        foreach (var d in discs) Load.PendingOnlineDiscs.Remove(d.Disc);
        // a game only staged into the bucket: its move is dropped; one on the card in the bucket: moved to the root
        var staged = rows.Where(r => PlannedPath(r) != r.Path && OnlineBuckets.BucketOf(r.Path) == OnlineKind.None).ToList();
        if (staged.Count > 0)
        {
            foreach (var r in staged) Load.BucketMoves.RemoveAll(m => m.From == r.Path || (m.Folder && (r.Path.StartsWith(m.From + "/", StringComparison.Ordinal))));
        }
        var onCard = rows.Except(staged).ToList();
        if (onCard.Count > 0) StageMove(onCard, _ => BucketTarget.Root, stage: false);
        else AfterBucketChange($"Removed {adds.Count + discs.Count + staged.Count} staged change(s).");
    }

    public void LeaveSelectedHere()
    {
        var rows = SelectedRows().ToList();
        if (rows.Count == 0) return;
        foreach (var r in rows) LeaveSet().Add(r.Path);
        SaveLeaveSet();
        AfterBucketChange($"Left {rows.Count} game(s) where they are (kept in this PC's settings for this card).");
    }

    /// <summary>Stages copies of images from the PC (.cue/.iso, or folders searched for them) into `bucket` (None: where
    /// each disc's header puts it). A plain disc dropped on Aether Online is offered "Make an Aether Online disc" when a
    /// listed patch is for it, else Classic Online instead.</summary>
    public async Task StageAdds(IEnumerable<string> paths, OnlineKind bucket)
    {
        if (Load is not { Problem: null }) { Status.Text = "Open an Aether card first."; return; }
        var images = new List<string>();
        foreach (var p in paths)
        {
            if (Directory.Exists(p))
            {
                var all = Directory.EnumerateFiles(p, "*", SearchOption.AllDirectories).ToList();
                var cues = all.Where(f => f.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)).ToList();
                var named = cues.SelectMany(c => OnlineBuckets.AddFiles(c).Skip(1)).ToHashSet(StringComparer.OrdinalIgnoreCase);
                images.AddRange(cues);
                images.AddRange(all.Where(f => f.EndsWith(".iso", StringComparison.OrdinalIgnoreCase) && !named.Contains(f)));
            }
            else images.Add(p);
        }
        var taken = new HashSet<string>(Load.BucketMoves.Select(m => m.To), StringComparer.OrdinalIgnoreCase);
        taken.UnionWith(Load.PendingAdds.Select(a => a.To));
        var adds = new List<PendingAdd>();
        var refused = new List<string>();
        bool askedAether = false, toClassic = false;
        foreach (var img in images)
        {
            var kind = await Task.Run(() => OnlineBuckets.Detect(img));
            BucketTarget? target = null;
            if (bucket == OnlineKind.AetherOnline && kind != OnlineKind.AetherOnline)
            {
                if (!askedAether)
                {
                    askedAether = true;
                    bool patch = false;
                    try { patch = (await Task.Run(() => Core.Online.OnlinePatcher.Find(OnlineList, Path.GetDirectoryName(img)!))).Count > 0; }
                    catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
                    if (patch && await Ask2("Make an Aether Online disc?", $"{Path.GetFileName(img)} is not an Aether Online disc, but an Aether Online patch is for it. Make an Aether Online disc from it now?"))
                    { await MakeOnlineDiscs(Path.GetDirectoryName(img)); return; }
                    toClassic = await Ask2($"Put it in {OnlineBuckets.ClassicFolder}?", $"Aether Online holds only Aether Online discs. Put the other disc(s) in {OnlineBuckets.ClassicFolder} instead?");
                }
                if (!toClassic) { refused.Add($"{Path.GetFileName(img)}: not an Aether Online disc"); continue; }
            }
            else if (bucket == OnlineKind.AetherOnline) target = BucketTarget.AetherOnline;
            else if (bucket == OnlineKind.Homebrew) target = BucketTarget.Homebrew;
            else if (bucket == OnlineKind.Classic)
            {
                Core.Disc.SystemId? sid = null;
                try { sid = Core.Disc.SystemIdReader.ReadImage(img); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
                target = ClassicRegionOf(sid);
            }
            if (OnlineBuckets.MakeAdd(Load.Root, img, target, taken, out var why) is PendingAdd a) adds.Add(a);
            else refused.Add(why ?? img);
        }
        if (adds.Count > 0)
        {
            Stage();
            Load.PendingAdds.AddRange(adds);
        }
        AfterBucketChange((adds.Count > 0 ? $"Staged: {adds.Count} disc image(s) copied onto the card at Save changes ({string.Join(", ", adds.Take(3).Select(a => "/" + a.To))}{(adds.Count > 3 ? ", ..." : "")})." : "Nothing was added.")
                          + (refused.Count > 0 ? " Not added: " + string.Join("; ", refused.Take(4)) : ""));
    }

    Task<bool> Ask2(string title, string text) => (YesNoPrompt ?? DefaultYesNo)(this, title, text);

    async Task<bool> DefaultYesNo(MainWindow owner, string title, string text) => await CardWriteGuardStyleAsk(owner, title, text);

    static async Task<bool> CardWriteGuardStyleAsk(Window owner, string title, string text)
    {
        bool result = false;
        var w = new Window { Title = title, Width = 480, SizeToContent = SizeToContent.Height, CanResize = false };
        var yes = new Button { Content = "Yes" };
        var no = new Button { Content = "No", IsDefault = true };
        yes.Click += (_, _) => { result = true; w.Close(); };
        no.Click += (_, _) => w.Close();
        w.Content = new StackPanel { Margin = new Thickness(16), Spacing = 12, Children =
        {
            new TextBlock { Text = text, TextWrapping = TextWrapping.Wrap },
            new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right, Children = { no, yes } },
        } };
        AppTheme.ApplyToWindow(w);
        await w.ShowDialog(owner);
        return result;
    }

    public async Task AddGames()
    {
        if (Load is not { Problem: null }) { Status.Text = "Open an Aether card first."; return; }
        IReadOnlyList<string>? picked;
        if (AddGamesPrompt != null) picked = await AddGamesPrompt(this);
        else
        {
            var files = await StorageProvider.OpenFilePickerAsync(new FilePickerOpenOptions
            {
                Title = "Disc images to add (.cue or .iso)", AllowMultiple = true,
                FileTypeFilter = [new FilePickerFileType("Disc images") { Patterns = ["*.cue", "*.iso"] }],
            });
            picked = [.. files.Select(f => f.TryGetLocalPath()).OfType<string>()];
        }
        if (picked is { Count: > 0 }) await StageAdds(picked, BucketOfView(_activeView));
    }

    /// <summary>The Gather wizard: the card's online discs outside the buckets and the user's own "!_NET..." folders,
    /// each with its destination (editable); confirming stages the moves (one Ctrl+Z); Save changes writes them.</summary>
    public async Task GatherFromMyFolders()
    {
        if (Load is not { Problem: null } load) { Status.Text = "Open an Aether card first."; return; }
        if (OnlineScanTaskForTests != null) await OnlineScanTaskForTests;
        Status.Text = "Reading the card's online discs...";
        var staged = load.BucketMoves.Select(m => m.From).ToHashSet(StringComparer.Ordinal);
        var discs = load.Rows.Where(r => !r.Removed && !staged.Any(s => r.Path == s || r.Path.StartsWith(s + "/", StringComparison.Ordinal)))
                        .Select(r => new OnlineBuckets.Disc(r.Path, KindOf(r), r.Sid)).ToList();
        var leave = LeaveSet();
        var items = (await Task.Run(() => OnlineBuckets.Gather(load.Root, discs))).Where(i => !leave.Contains(i.From)).ToList();
        if (items.Count == 0) { Status.Text = "Nothing to gather: every online disc is in its bucket already."; return; }
        var chosen = await (GatherPrompt ?? DefaultGatherDialog)(this, items);
        if (chosen == null) { Status.Text = "Gather: cancelled, nothing staged."; return; }
        var go = chosen.Where(i => i.Target != BucketTarget.Leave).ToList();
        if (go.Count == 0) { Status.Text = "Gather: everything left where it is."; return; }
        Stage();
        var taken = new HashSet<string>(load.BucketMoves.Select(m => m.To), StringComparer.OrdinalIgnoreCase);
        taken.UnionWith(load.PendingAdds.Select(a => a.To));
        foreach (var i in go)
        {
            string parent = OnlineBuckets.FolderOf(i.Target)!;
            string name = OnlineBuckets.FreeName(load.Root, parent, i.Name, taken);
            string to = parent == "" ? name : parent + "/" + name;
            taken.Add(to);
            load.BucketMoves.Add(new BucketMove(i.From, to, i.Folder));
        }
        AfterBucketChange($"Staged: {go.Count} item(s) move into the buckets at Save changes ({chosen.Count - go.Count} left where they are). Nothing has moved yet.");
    }

    async Task<IReadOnlyList<GatherItem>?> DefaultGatherDialog(MainWindow owner, IReadOnlyList<GatherItem> items)
    {
        var w = new GatherWindow(items);
        await w.ShowDialog(owner);
        return w.Result;
    }

    async Task<BucketTarget?> DefaultMoveToDialog(MainWindow owner, IReadOnlyList<BucketTarget> targets)
    {
        BucketTarget? result = null;
        var w = new Window { Title = "Move to", Width = 360, SizeToContent = SizeToContent.Height, CanResize = false };
        var panel = new StackPanel { Margin = new Thickness(16), Spacing = 6 };
        panel.Children.Add(new TextBlock { Text = "Move the selected games to:", Margin = new Thickness(0, 0, 0, 6) });
        foreach (var t in targets)
        {
            var b = new Button { Content = OnlineBuckets.Label(t), HorizontalAlignment = HorizontalAlignment.Stretch };
            b.Click += (_, _) => { result = t; w.Close(); };
            panel.Children.Add(b);
        }
        var cancel = new Button { Content = "Cancel", IsDefault = true, HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 8, 0, 0) };
        cancel.Click += (_, _) => w.Close();
        panel.Children.Add(cancel);
        w.Content = panel;
        AppTheme.ApplyToWindow(w);
        await w.ShowDialog(owner);
        return result;
    }

    /// <summary>The row menu's move items.</summary>
    IEnumerable<Control> BucketMenuItems()
    {
        MenuItem Item(string text, Func<Task> act) { var m = new MenuItem { Header = text }; m.Click += async (_, _) => await act(); return m; }
        yield return new Separator();
        yield return Item("Move to Aether Online", () => { StageMove(SelectedRows(), BucketTarget.AetherOnline); return Task.CompletedTask; });
        yield return Item($"Move to {OnlineBuckets.ClassicFolder} (by its region)", () =>
        {
            StageMove(SelectedRows(), ClassicRegion, stage: true);
            return Task.CompletedTask;
        });
        yield return Item("Move to the library root", () => { StageMove(SelectedRows(), BucketTarget.Root); return Task.CompletedTask; });
        yield return Item("Move to…", MoveSelectedTo);
    }

    // ---------------- drag and drop ----------------

    static readonly DataFormat<string> RowsFormat = DataFormat.CreateInProcessFormat<string>("aether-card-rows");
    Point? _dragStart;
    PointerPressedEventArgs? _dragPress;

    void OnRowPointerPressed(object? sender, PointerPressedEventArgs e)
    {
        _dragStart = null;
        _dragPress = null;
        if (!e.GetCurrentPoint(GameList).Properties.IsLeftButtonPressed) return;
        // only a press on a game's own row starts a drag (never in the rename box, a chevron or a folder row)
        bool onGame = false;
        for (var v = e.Source as Visual; v != null && v != GameList; v = v.GetVisualParent())
        {
            if (v is TextBox) return;
            if (v is ListBoxItem { DataContext: GameRow or DiscSetListRow }) { onGame = true; break; }
        }
        if (!onGame) return;
        _dragStart = e.GetPosition(GameList);
        _dragPress = e;
    }

    async void OnRowPointerMoved(object? sender, PointerEventArgs e)
    {
        if (_dragStart is not Point start || _dragPress is not { } press || !e.GetCurrentPoint(GameList).Properties.IsLeftButtonPressed) return;
        var p = e.GetPosition(GameList);
        if (Math.Abs(p.X - start.X) + Math.Abs(p.Y - start.Y) < 12) return;
        _dragStart = null;
        _dragPress = null;
        var rows = SelectedRows().ToList();
        if (rows.Count == 0) return;
        var data = new DataTransfer();
        data.Add(DataTransferItem.Create(RowsFormat, string.Join("\n", rows.Select(r => r.Path))));
        try { await DragDrop.DoDragDropAsync(press, data, DragDropEffects.Move); }
        catch (Exception ex) when (ex is InvalidOperationException or NotSupportedException) { }
    }

    /// <summary>The bucket under the pointer in the sidebar (None when not over a bucket row).</summary>
    OnlineKind DropBucketAt(DragEventArgs e)
    {
        for (var v = e.Source as Visual; v != null; v = v.GetVisualParent())
            if (v is ListBoxItem { DataContext: NavViewItem item }) return BucketOfView(item.Kind);
        return OnlineKind.None;
    }

    void OnDragOver(DragEventArgs e, OnlineKind bucket)
    {
        bool files = e.DataTransfer.Contains(DataFormat.File), rows = e.DataTransfer.Contains(RowsFormat);
        e.DragEffects = bucket != OnlineKind.None && (files || rows) ? (rows ? DragDropEffects.Move : DragDropEffects.Copy) : DragDropEffects.None;
        e.Handled = true;
    }

    async Task OnDrop(DragEventArgs e, OnlineKind bucket)
    {
        e.Handled = true;
        if (bucket == OnlineKind.None || Load is not { Problem: null }) return;
        if (e.DataTransfer.TryGetValue(RowsFormat) is string rowText)
        {
            var paths = rowText.Split('\n').ToHashSet(StringComparer.Ordinal);
            await DropRows(Load.Rows.Where(r => paths.Contains(r.Path)).ToList(), bucket);
        }
        else if (e.DataTransfer.TryGetFiles() is { } items)
            await StageAdds([.. items.Select(i => i.TryGetLocalPath()).OfType<string>()], bucket);
    }

    /// <summary>Rows dropped on a bucket: Aether Online as such; Classic Online into each disc's own subfolder.</summary>
    public Task DropRows(IReadOnlyList<GameRow> rows, OnlineKind bucket)
    {
        if (bucket == OnlineKind.AetherOnline) StageMove(rows, BucketTarget.AetherOnline);
        else if (bucket == OnlineKind.Homebrew) StageMove(rows, BucketTarget.Homebrew);
        else StageMove(rows, ClassicRegion, stage: true);
        return Task.CompletedTask;
    }
}
