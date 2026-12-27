// Aether Card Manager, GPL-3.0-or-later.
// The online buckets in the window (headless): the sidebar's Aether Online and Classic Online rows with their logos
// and counts, CHECK's "Online games outside their bucket" (after the background read of the discs), each bucket's list
// and toolbar, Move to / Remove / Leave it here, the Gather wizard (answered here), adds from the PC (a plain disc
// dropped on Aether Online is offered Classic Online instead), one Ctrl+Z for each, and Save changes writing it all
// after the PC backup -- nothing on the card changes before Save changes.
using VibeMenuCardManager.Core.Backup;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Tests.Card;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.UI;

[Collection("CardBackup (static RootOverrideForTests)")]
public class OnlineBucketsUiTests
{
    static byte[] Ip(string product, string area) =>
        SystemIdReader.Make(new Dictionary<string, string> { ["product"] = product, ["area"] = area, ["title"] = "T", ["device"] = "CD-1/1" });

    static string Cue(string folder, string stem, bool payload, string product, string area)
    {
        string cue = OnlineDiscFixture.Make(folder, stem, 0x55AA0001, "SATURN BOMBERMAN", payload: payload, ip: Ip(product, area));
        File.WriteAllBytes(Path.Combine(folder, stem + " (Track 02).bin"), new byte[2352]);
        return cue;
    }

    static void PlainIso(string folder, string name, string product, string area)
    {
        Directory.CreateDirectory(folder);
        File.WriteAllBytes(Path.Combine(folder, name), [.. Ip(product, area), .. new byte[2048 * 20]]);
    }

    /// <summary>A card with: an online disc in the bucket, one outside it, an Aether Online disc outside its bucket, the
    /// user's homebrew NetLink folder and a plain game.</summary>
    static void MakeCard(string root)
    {
        Directory.CreateDirectory(Path.Combine(root, "aether"));
        File.WriteAllBytes(Path.Combine(root, "aether", "GAMES.DB"), GamesDb.Write([], [], new Dictionary<string, string>(), 20261202));
        Cue(Path.Combine(root, "Classic Online", "USA", "Virtual-On"), "VO", payload: false, "MK-81072", "U");
        Cue(Path.Combine(root, "Duke Nukem 3D (USA)"), "Duke", payload: false, "MK-81071", "U");
        Cue(Path.Combine(root, "Bomb Online"), "Bomb", payload: true, "MK-81070", "U");
        PlainIso(Path.Combine(root, "!_NETLINK COUP TEST", "Coup 1.0"), "game.iso", "", "U");
        PlainIso(Path.Combine(root, "Daytona USA"), "Daytona.iso", "MK-81200", "U");
    }

    static MainWindow Window(string dir)
    {
        var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(true) };
        w.AllowFixedVolumeForTests(VolumeResolver.Resolve(dir).Id!);
        return w;
    }

    static int Count(MainWindow w, MainWindow.LibraryView v) =>
        ((IEnumerable<object>)w.ViewsList.ItemsSource!).OfType<MainWindow.NavViewItem>().Single(i => i.Kind == v).Count;

    [Fact]
    public async Task The_sidebar_counts_the_buckets_and_the_check_finds_online_discs_outside_them()
    {
        using var card = new TempCard();
        MakeCard(card.Dir);
        MainWindow.LeavePathOverrideForTests = Path.Combine(card.Dir, "..", $"vmcm-leave-{Guid.NewGuid():N}.json");
        try
        {
            await HeadlessApp.Run(async () =>
            {
                var w = Window(card.Dir);
                w.Show();
                w.OpenCard(card.Dir);
                await w.OnlineScanTaskForTests!;
                Assert.Equal(1, Count(w, MainWindow.LibraryView.ClassicBucket));
                Assert.Equal(0, Count(w, MainWindow.LibraryView.AetherBucket));
                Assert.Equal(2, Count(w, MainWindow.LibraryView.OutsideBucket));     // Duke, the Aether disc; never Coup or Daytona
                var items = ((IEnumerable<object>)w.ViewsList.ItemsSource!).OfType<MainWindow.NavViewItem>().ToList();
                Assert.NotNull(items.Single(i => i.Kind == MainWindow.LibraryView.ClassicBucket).Logo);

                w.SelectViewForTests(MainWindow.LibraryView.ClassicBucket);
                Assert.True(w.BucketAddButton.IsVisible);
                Assert.False(w.BucketSetupOnlineButton.IsVisible);                 // only in Aether Online's own view
                w.SelectViewForTests(MainWindow.LibraryView.AetherBucket);
                Assert.True(w.BucketSetupOnlineButton.IsVisible);
                var setup = ((IEnumerable<object>)w.ViewsList.ItemsSource!).ToList();
                var homebrew = setup.OfType<MainWindow.NavViewItem>().Single(i => i.Kind == MainWindow.LibraryView.HomebrewBucket);
                Assert.Equal(MainWindow.LibraryView.OnlineSetup, ((MainWindow.NavViewItem)setup[setup.IndexOf(homebrew) + 1]).Kind);   // right after the buckets
                w.SelectViewForTests(MainWindow.LibraryView.ClassicBucket);
                Assert.Equal("Classic Online", w.LibraryTitle.Text);
                Assert.Equal("Classic Online/USA", Assert.IsType<MainWindow.FolderListRow>(w.LibraryItemsForTests[0]).Folder.Path);   // its subfolders
                Assert.Equal("Classic Online/USA/Virtual-On/VO.cue", Assert.Single(w.LibraryItemsForTests.OfType<GameRow>()).Path);

                // CHECK: move each to its own bucket, one Ctrl+Z
                w.SelectViewForTests(MainWindow.LibraryView.OutsideBucket);
                Assert.Equal(2, w.LibraryItemsForTests.Count);
                foreach (var i in w.LibraryItemsForTests) w.GameList.SelectedItems!.Add(i);
                w.MoveSelectedToOwnBucket();
                Assert.Equal(0, Count(w, MainWindow.LibraryView.OutsideBucket));
                Assert.Equal(2, Count(w, MainWindow.LibraryView.ClassicBucket));
                Assert.Equal(1, Count(w, MainWindow.LibraryView.AetherBucket));
                Assert.Contains(w.Load!.BucketMoves, m => m.From == "Bomb Online" && m.To == "AetherOnlineGames/Bomb Online" && m.Folder);
                Assert.True(Directory.Exists(Path.Combine(card.Dir, "Duke Nukem 3D (USA)")));      // nothing moved yet
                w.UndoLast();
                Assert.Empty(w.Load.BucketMoves);
                Assert.Equal(2, Count(w, MainWindow.LibraryView.OutsideBucket));

                // Leave it here: remembered for this card on this PC, not on the card
                var duke = w.Load.Rows.Single(r => r.Path.StartsWith("Duke", StringComparison.Ordinal));
                w.GameList.SelectedItems!.Clear();
                w.GameList.SelectedItem = duke;
                w.LeaveSelectedHere();
                Assert.Equal(1, Count(w, MainWindow.LibraryView.OutsideBucket));
                Assert.False(CardEditSession.HasChanges(w.Load));
                w.OpenCard(card.Dir);
                await w.OnlineScanTaskForTests!;
                Assert.Equal(1, Count(w, MainWindow.LibraryView.OutsideBucket));
                return 0;
            });
        }
        finally { try { File.Delete(MainWindow.LeavePathOverrideForTests!); } catch (IOException) { } MainWindow.LeavePathOverrideForTests = null; }
    }

    [Fact]
    public async Task Gather_adds_and_save_changes_write_the_buckets()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var backups = new TempCard();
        MakeCard(card.Dir);
        string plainOnPc = Path.Combine(pc.Dir, "Sega Rally Plus", "Rally.cue");
        Cue(Path.Combine(pc.Dir, "Sega Rally Plus"), "Rally", payload: false, "GS-9116", "J");
        PlainIso(Path.Combine(pc.Dir, "Plain"), "plain.iso", "MK-81200", "U");
        CardBackup.RootOverrideForTests = backups.Dir;
        MainWindow.LeavePathOverrideForTests = Path.Combine(pc.Dir, "leave.json");
        try
        {
            var status = await HeadlessApp.Run(async () =>
            {
                var w = Window(card.Dir);
                w.Show();
                w.OpenCard(card.Dir);
                await w.OnlineScanTaskForTests!;

                IReadOnlyList<GatherItem>? offered = null;
                w.GatherPrompt = (_, items) =>
                {
                    offered = items;
                    // the user keeps the defaults but leaves the Aether disc where it is
                    return Task.FromResult<IReadOnlyList<GatherItem>?>([.. items.Select(i => i.Target == BucketTarget.AetherOnline ? i with { Target = BucketTarget.Leave } : i)]);
                };
                await w.GatherFromMyFolders();
                Assert.NotNull(offered);
                Assert.Contains(offered!, i => i.From == "!_NETLINK COUP TEST" && i.Target == BucketTarget.Homebrew && i.Name == "NETLINK COUP TEST");
                Assert.Contains(offered!, i => i.From == "Duke Nukem 3D (USA)" && i.Target == BucketTarget.Usa);
                Assert.Contains(offered!, i => i.From == "Bomb Online" && i.Target == BucketTarget.AetherOnline);
                Assert.DoesNotContain(offered!, i => i.From.StartsWith("Daytona", StringComparison.Ordinal) || i.From.StartsWith("Classic Online", StringComparison.Ordinal));
                Assert.Equal(2, w.Load!.BucketMoves.Count);
                Assert.True(Directory.Exists(Path.Combine(card.Dir, "!_NETLINK COUP TEST")));

                // a plain disc dropped on Aether Online: no patch for it, the user says Classic Online instead
                w.SelectViewForTests(MainWindow.LibraryView.AetherBucket);
                var asked = new List<string>();
                w.YesNoPrompt = (_, title, _) => { asked.Add(title); return Task.FromResult(true); };
                w.AddGamesPrompt = _ => Task.FromResult<IReadOnlyList<string>?>([plainOnPc]);
                await w.AddGames();
                Assert.Equal(["Put it in Classic Online?"], asked);
                var add = Assert.Single(w.Load.PendingAdds);
                Assert.Equal("Classic Online/Japan/Sega Rally Plus", add.To);
                // Remove drops the staged add again; Ctrl+Z brings it back
                w.SelectViewForTests(MainWindow.LibraryView.ClassicBucket);
                w.GameList.SelectedItem = w.LibraryItemsForTests.OfType<MainWindow.PendingAddRow>().Single();
                w.RemoveSelectedFromBucket();
                Assert.Empty(w.Load.PendingAdds);
                w.UndoLast();
                Assert.Single(w.Load.PendingAdds);

                Assert.Contains(w.Load.Rows, r => r.Path.StartsWith("!_NETLINK", StringComparison.Ordinal));
                await w.SaveChanges();
                return w.Status.Text ?? "";
            });
            Assert.StartsWith("Saved:", status);
            Assert.NotEmpty(Directory.GetDirectories(backups.Dir));                         // the PC backup came first
            string x = Path.Combine(card.Dir, "Classic Online");
            Assert.True(File.Exists(Path.Combine(card.Dir, "Online Homebrew", "NETLINK COUP TEST", "Coup 1.0", "game.iso")));
            Assert.True(File.Exists(Path.Combine(card.Dir, "Online Homebrew", "FOLDER.PNG")));
            Assert.True(File.Exists(Path.Combine(x, "USA", "Duke Nukem 3D (USA)", "Duke.cue")));
            Assert.True(File.Exists(Path.Combine(x, "Japan", "Sega Rally Plus", "Rally.cue")));
            Assert.True(File.Exists(Path.Combine(x, "Japan", "Sega Rally Plus", "Rally (Track 02).bin")));
            Assert.True(File.Exists(Path.Combine(x, "FOLDER.PNG")));
            Assert.True(Directory.Exists(Path.Combine(card.Dir, "Bomb Online")));        // left where it is
            Assert.False(Directory.Exists(Path.Combine(card.Dir, "!_NETLINK COUP TEST")));
            var lib = LibraryIndex.Read(File.ReadAllBytes(Path.Combine(card.Dir, "aether", "LIBRARY.IDX"))).Entries.Select(e => e.Path).ToList();
            Assert.Contains("Classic Online/USA/Duke Nukem 3D (USA)/Duke.cue", lib);
            Assert.Contains("Classic Online/Japan/Sega Rally Plus/Rally.cue", lib);
        }
        finally { CardBackup.RootOverrideForTests = null; MainWindow.LeavePathOverrideForTests = null; }
    }

    [Fact]
    public async Task Make_Aether_Online_discs_picks_a_game_checks_the_image_and_stages_the_disc()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var work = new TempCard();
        using var backups = new TempCard();
        MakeCard(card.Dir);
        // the user's merged .bin of the game: Track 01 the patch's source, Track 02 audio
        var raw = new byte[2352 * 40];
        for (int s = 0; s < 40; s++) VibeMenuCardManager.Core.Disc.Mode1Sector.Build(s, new byte[2048].Select((_, i) => (byte)(i + s)).ToArray(), raw.AsSpan(s * 2352, 2352));
        Ip("MK-81070", "U").CopyTo(raw, 16);
        var audio = TempCard.DataBytes(5, 2352 * 160);
        string dir = Path.Combine(pc.Dir, "Saturn Bomberman (USA) (1S)");
        Directory.CreateDirectory(dir);
        File.WriteAllBytes(Path.Combine(dir, "SB.bin"), [.. raw, .. audio]);
        string cue = Path.Combine(dir, "SB.cue");
        File.WriteAllText(cue, "FILE \"SB.bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n  TRACK 02 AUDIO\r\n    INDEX 00 00:00:40\r\n    INDEX 01 00:02:40\r\n");
        string jp = Path.Combine(pc.Dir, "Saturn Bomberman (Japan).cue");
        var jpRaw = (byte[])raw.Clone();
        Ip("T-14305G", "J").CopyTo(jpRaw, 16);
        File.WriteAllBytes(Path.Combine(pc.Dir, "Saturn Bomberman (Japan).bin"), jpRaw[..(2352 * 39)]);
        File.WriteAllText(jp, "FILE \"Saturn Bomberman (Japan).bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n");
        var target = (byte[])raw.Clone();
        for (int i = 2352 * 2 + 16; i < 2352 * 2 + 300; i++) target[i] ^= 0x41;
        var patchBytes = VibeMenuCardManager.Tests.Online.BpsWriter.Simple(raw, target);
        string url = Core.Online.AetherFeed.Base + "patches/saturn-bomberman.bps";
        var patch = new Core.Online.OnlinePatch(url, Core.Online.Bps.Crc(patchBytes.AsSpan(0, patchBytes.Length - 4)), Core.Online.Bps.Crc(raw), raw.Length,
                                                Core.Online.Bps.Crc(target), target.Length, "Saturn Bomberman (USA) (Track 01).bin");
        List<Core.Online.OnlineGame> games = [VibeMenuCardManager.Tests.Online.ListFixture.Bomberman(patch, patchBytes)];
        var list = new Core.Online.OnlineGames { Games = games, Origin = "test" }.WithSwitchboard();   // the others coming soon
        CardBackup.RootOverrideForTests = backups.Dir;
        try
        {
            var (msgs, staged, status) = await HeadlessApp.Run(async () =>
            {
                var w = Window(card.Dir);
                w.Show();
                w.OpenCard(card.Dir);
                await w.OnlineScanTaskForTests!;
                w.SetOnlineListForTests(list);
                w.OnlineWorkDirForTests = work.Dir;
                w.UpdateHttpForTests = new VibeMenuCardManager.Tests.Update.FakeHttp(r => r.RequestUri!.ToString() == url
                    ? new System.Net.Http.HttpResponseMessage(System.Net.HttpStatusCode.OK) { Content = new System.Net.Http.ByteArrayContent(patchBytes) }
                    : new System.Net.Http.HttpResponseMessage(System.Net.HttpStatusCode.NotFound));
                var msgs = new List<string>();
                w.MakeOnlinePrompt = async (_, m) =>
                {
                    Assert.Equal("SATURN BOMBERMAN", Assert.IsType<Core.Online.OnlineGame>(((IEnumerable<object>)m.Games.ItemsSource!).First()).Title);   // makeable first
                    m.SelectGame("WINTER HEAT");
                    Assert.False(m.ChooseButton.IsVisible);                            // coming soon
                    m.SelectGame("SATURN BOMBERMAN");
                    await m.CheckImage(jp);
                    msgs.Add(m.Result.Text ?? "");
                    Assert.False(m.MakeButton.IsEnabled);
                    await m.CheckImage(Path.Combine(pc.Dir, "x.chd"));
                    msgs.Add(m.Result.Text ?? "");
                    await m.CheckImage(cue);
                    msgs.Add(m.Result.Text ?? "");
                    Assert.True(m.MakeButton.IsEnabled);
                    await m.Make();
                    msgs.Add(m.ResultTitle.Text ?? "");
                    Assert.True(m.Done);
                };
                File.WriteAllBytes(Path.Combine(work.Dir, "leftover.bin"), [1, 2, 3]);      // an earlier run's
                await w.MakeOnlineDiscs();
                int staged = w.Load!.PendingOnlineDiscs.Count;
                Assert.False(Directory.Exists(Path.Combine(card.Dir, "AetherOnlineGames")));     // nothing on the card yet
                Assert.Equal(2, Directory.GetFiles(work.Dir).Length);
                w.UndoLast();
                Assert.Empty(w.Load.PendingOnlineDiscs);
                Assert.Single(Directory.GetFiles(work.Dir));                                   // the leftover went; a redo still needs the made track
                w.RedoLast();
                Assert.Single(Directory.GetFiles(work.Dir));
                await w.SaveChanges();
                Assert.Empty(Directory.GetFiles(work.Dir));                                    // written: the work copy goes
                return (msgs, staged, w.Status.Text ?? "");
            });
            Assert.Contains("Japanese release", msgs[0]);
            Assert.Contains("needs the USA one", msgs[0]);
            Assert.Contains("CHD", msgs[1]);
            Assert.Equal("Matches Saturn Bomberman (USA) (1S) - Redump", msgs[2]);
            Assert.Equal("Saturn Bomberman is ready in Aether Online", msgs[3]);
            Assert.Equal(1, staged);
            Assert.StartsWith("Saved:", status);
            string made = Path.Combine(card.Dir, "AetherOnlineGames", "SATURN BOMBERMAN (Aether)");
            Assert.Equal(target, File.ReadAllBytes(Path.Combine(made, "SATURN BOMBERMAN (Aether) (Track 01).bin")));
            Assert.Equal(audio, File.ReadAllBytes(Path.Combine(made, "SATURN BOMBERMAN (Aether) (Track 02).bin")));
            Assert.Equal(raw, File.ReadAllBytes(Path.Combine(dir, "SB.bin"))[..raw.Length]);                    // the user's image: only read
            Assert.True(File.Exists(Path.Combine(card.Dir, "AetherOnlineGames", "FOLDER.PNG")));                  // the bucket's art came with it
            // (ONLINE.IDX lists a disc by its Aether payload, which this synthetic one has none of: OnlineIndexTests)
        }
        finally { CardBackup.RootOverrideForTests = null; }
    }

    [Fact]
    public async Task Check_for_new_games_shows_a_game_published_on_the_feed_and_keeps_the_list_when_offline()
    {
        using var card = new TempCard();
        using var data = new TempCard();
        MakeCard(card.Dir);
        // R11's feed (AetherFeed): one game, played on real Saturns, its patch next to games.json
        byte[] src = new byte[2352 * 2], tgt = new byte[2352 * 2]; tgt[100] = 7;
        byte[] bps = VibeMenuCardManager.Tests.Online.BpsWriter.Simple(src, tgt);
        string md5(byte[] x) => Convert.ToHexStringLower(System.Security.Cryptography.MD5.HashData(x));
        string feed = $$"""
            {"format":1,"games":[{"disc":"SBNEW","title":"NEW GAME 2P","match_id":"0BADF00D","seats":2,"min_players":2,"players_per_saturn":1,
             "aether_ready":true,"aether_compat":1,"played":"2026-12-12","source":{"release":"New Game (USA)","tracks":[{"track":1,"md5":"{{md5(src)}}","size":{{src.Length}}}]},
             "target":{"track01_md5":"{{md5(tgt)}}","bps":"patches/SBNEW.bps","bps_sha256":"{{Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(bps))}}"},
             "hardware":"untested","version":"v0.1","changes":"Initial Release"}]}
            """;
        bool online = true;
        var http = new VibeMenuCardManager.Tests.Update.FakeHttp(r => !online ? throw new System.Net.Http.HttpRequestException("offline")
            : r.RequestUri!.ToString() == Core.Online.AetherFeed.Url ? new System.Net.Http.HttpResponseMessage(System.Net.HttpStatusCode.OK) { Content = new System.Net.Http.StringContent(feed) }
            : r.RequestUri!.ToString() == Core.Online.AetherFeed.Base + "patches/SBNEW.bps" ? new System.Net.Http.HttpResponseMessage(System.Net.HttpStatusCode.OK) { Content = new System.Net.Http.ByteArrayContent(bps) }
            : new System.Net.Http.HttpResponseMessage(System.Net.HttpStatusCode.NotFound));
        var (titles, offlineTitles, texts) = await HeadlessApp.Run(async () =>
        {
            var w = Window(card.Dir);
            w.Show();
            w.OpenCard(card.Dir);
            w.OnlineDataDirForTests = data.Dir;
            w.UpdateHttpForTests = http;
            var m = w.NewMakeOnlineWindow();
            Assert.True(m.CheckNewButton.IsVisible);
            // switchboard's discs with no Aether patch yet: listed, coming soon, after the ones that can be made
            var shown = ((IEnumerable<Core.Online.OnlineGame>)m.Games.ItemsSource!).ToList();
            var lb = shown.Single(g => g.MatchId == 0xAE90C495);
            Assert.True(lb.ComingSoon && lb.Patches.Count == 0);
            Assert.Equal("Virtual-On (Aether)", w.OnlineName(lb));
            Assert.True(shown.IndexOf(lb) > shown.FindLastIndex(g => g.Patches.Count > 0));
            m.SelectGame(lb.Title);
            Assert.False(m.ChooseButton.IsVisible);
            Assert.False(m.MakeButton.IsVisible);
            Assert.DoesNotContain(((IEnumerable<Core.Online.OnlineGame>)m.Games.ItemsSource!), g => g.Title == "NEW GAME 2P");
            await m.CheckForNewGames();
            var t1 = ((IEnumerable<Core.Online.OnlineGame>)m.Games.ItemsSource!).Select(g => g.Title).ToList();
            string s1 = m.CheckNewText.Text ?? "";
            online = false;
            await m.CheckForNewGames();
            var t2 = ((IEnumerable<Core.Online.OnlineGame>)m.Games.ItemsSource!).Select(g => g.Title).ToList();
            Assert.Equal("fetched", w.OnlineList.Origin);                                         // the fetched list stays in use
            m.SelectGame("NEW GAME 2P");
            return (t1, t2, (s1, m.CheckNewText.Text ?? "", chips: m.ChipTexts.ToList()));
        });
        Assert.Contains("NEW GAME 2P", titles);
        Assert.Equal(titles, offlineTitles);
        Assert.Equal("1 new game(s) added.", texts.s1);
        Assert.StartsWith("Could not check right now", texts.Item2);
        Assert.Contains("Played on real Saturns", texts.chips);                                     // the feed's played date
        Assert.Contains(Core.Online.AetherFeed.LoadKept(data.Dir).Games, g => g.Title == "NEW GAME 2P"); // kept for the next start
    }

    [Fact]
    public async Task A_game_the_feed_says_is_not_ready_is_not_offered_and_once_ready_it_is_offered_as_not_yet_played()
    {
        using var card = new TempCard();
        using var data = new TempCard();
        MakeCard(card.Dir);
        byte[] src = new byte[2352 * 2], tgt = new byte[2352 * 2]; tgt[100] = 7;
        byte[] bps = VibeMenuCardManager.Tests.Online.BpsWriter.Simple(src, tgt);
        string md5(byte[] x) => Convert.ToHexStringLower(System.Security.Cryptography.MD5.HashData(x));
        // the feed's entry of a new port: no played date, hardware untested; only aether_ready changes between the two checks
        bool ready = false;
        string Feed() => $$"""
            {"format":1,"games":[{"disc":"SBNEW","title":"NEW GAME 2P","match_id":"0BADF00D","seats":2,"min_players":2,"players_per_saturn":1,
             "aether_ready":{{(ready ? "true" : "false")}},"aether_compat":1,"source":{"release":"New Game (USA)","tracks":[{"track":1,"md5":"{{md5(src)}}","size":{{src.Length}}}]},
             "target":{"track01_md5":"{{md5(tgt)}}","bps":"patches/SBNEW.bps","bps_sha256":"{{Convert.ToHexStringLower(System.Security.Cryptography.SHA256.HashData(bps))}}"},
             "hardware":"untested","version":"v0.1","changes":"Initial Release"}]}
            """;
        var http = new VibeMenuCardManager.Tests.Update.FakeHttp(r =>
            r.RequestUri!.ToString() == Core.Online.AetherFeed.Url ? new System.Net.Http.HttpResponseMessage(System.Net.HttpStatusCode.OK) { Content = new System.Net.Http.StringContent(Feed()) }
            : r.RequestUri!.ToString() == Core.Online.AetherFeed.Base + "patches/SBNEW.bps" ? new System.Net.Http.HttpResponseMessage(System.Net.HttpStatusCode.OK) { Content = new System.Net.Http.ByteArrayContent(bps) }
            : new System.Net.Http.HttpResponseMessage(System.Net.HttpStatusCode.NotFound));
        var (before, saidBefore, after, saidAfter, chips, canChoose) = await HeadlessApp.Run(async () =>
        {
            var w = Window(card.Dir);
            w.Show();
            w.OpenCard(card.Dir);
            w.OnlineDataDirForTests = data.Dir;
            w.UpdateHttpForTests = http;
            var m = w.NewMakeOnlineWindow();
            await m.CheckForNewGames();
            var t1 = ((IEnumerable<Core.Online.OnlineGame>)m.Games.ItemsSource!).Select(g => g.Title).ToList();
            string s1 = m.CheckNewText.Text ?? "";
            ready = true;
            await m.CheckForNewGames();
            var t2 = ((IEnumerable<Core.Online.OnlineGame>)m.Games.ItemsSource!).Select(g => g.Title).ToList();
            string s2 = m.CheckNewText.Text ?? "";
            m.SelectGame("NEW GAME 2P");
            return (t1, s1, t2, s2, m.ChipTexts.ToList(), m.ChooseButton.IsVisible);
        });
        Assert.DoesNotContain("NEW GAME 2P", before);                                               // not ready: not in the list at all
        Assert.DoesNotContain("SBNEW", saidBefore);                                                 // and no disc code on the screen about it
        Assert.Equal("You have the latest games.", saidBefore);
        Assert.Contains("NEW GAME 2P", after);                                                      // ready: offered at once
        Assert.Equal("1 new game(s) added.", saidAfter);
        Assert.True(canChoose, "no image can be chosen for it");                                    // (a coming-soon game has no such button)
        Assert.Contains("Not yet played on real Saturns", chips);                                   // and marked untested
        Assert.DoesNotContain("Played on real Saturns", chips);
    }
}

[Collection("CardBackup (static RootOverrideForTests)")]
public class OnlineBucketNamesAndWorkTests
{
    [Fact]
    public async Task Discs_in_the_online_buckets_show_their_GAMES_DB_names()
    {
        using var card = new TempCard();
        Directory.CreateDirectory(Path.Combine(card.Dir, "aether"));
        GameRecord R(string k, string t) => new() { Key = k, TitleEn = t, DiscCount = 1 };
        File.WriteAllBytes(Path.Combine(card.Dir, "aether", "GAMES.DB"),
            GamesDb.Write([R("T-00001", "Saturn Bomberman"), R("T-00002", "Daytona USA"), R("T-00003", "Panzer Dragoon")], [], new Dictionary<string, string>(), 20261202));
        void Iso(string dir, string product)
        {
            Directory.CreateDirectory(Path.Combine(card.Dir, dir));
            File.WriteAllBytes(Path.Combine(card.Dir, dir, "game.iso"),
                [.. SystemIdReader.Make(new Dictionary<string, string> { ["product"] = product, ["area"] = "U", ["title"] = "X", ["device"] = "CD-1/1" }), .. new byte[2048 * 20]]);
        }
        Iso("AetherOnlineGames/SBBOMB", "T-00001");
        Iso("Classic Online/USA/Daytona CCE Net Link Ed", "T-00002");
        Iso("Panzer (my copy)", "T-00003");
        await HeadlessApp.Run(async () =>
        {
            var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [] };
            w.Show();
            w.OpenCard(card.Dir);
            await w.OnlineScanTaskForTests!;
            GameRow Row(string start) => w.Load!.Rows.Single(r => r.Path.StartsWith(start, StringComparison.Ordinal));
            w.SelectViewForTests(MainWindow.LibraryView.AetherBucket);
            Assert.Equal("Saturn Bomberman", w.ListTitleForTests(Row("AetherOnlineGames")));
            w.SelectViewForTests(MainWindow.LibraryView.ClassicBucket);
            Assert.Equal("Daytona USA", w.ListTitleForTests(Row("Classic Online")));
            // the user's own rename still wins; outside the buckets the library's rule (the folder's name) is unchanged
            Row("Classic Online").TitleOverride = "My Daytona";
            Assert.Equal("My Daytona", w.ListTitleForTests(Row("Classic Online")));
            w.SelectViewForTests(MainWindow.LibraryView.All);
            Assert.Equal("SBBOMB", w.ListTitleForTests(Row("AetherOnlineGames")));
            Assert.Equal("Panzer (my copy)", w.ListTitleForTests(Row("Panzer")));
            return 0;
        });
    }

    [Fact]
    public async Task The_work_folder_keeps_only_what_a_save_or_an_undo_can_still_write()
    {
        using var work = new TempCard();
        string kept = Path.Combine(work.Dir, "kept.bin"), stray = Path.Combine(work.Dir, "stray.bin");
        File.WriteAllBytes(kept, [1]);
        File.WriteAllBytes(stray, [2]);
        Assert.Equal(1, Core.Online.OnlinePatcher.SweepWork(work.Dir, [kept]));
        Assert.True(File.Exists(kept));
        Assert.False(File.Exists(stray));
        Assert.Equal(0, Core.Online.OnlinePatcher.SweepWork(Path.Combine(work.Dir, "none"), []));
        // a window that is not the real app and has no test folder never sweeps (the per-user folder is left alone)
        await HeadlessApp.Run(() =>
        {
            var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [] };
            Assert.Equal(0, w.SweepOnlineWork());
            w.OnlineWorkDirForTests = work.Dir;
            Assert.Equal(1, w.SweepOnlineWork());                                             // nothing staged: all goes
            return Task.FromResult(0);
        });
        Assert.Empty(Directory.GetFiles(work.Dir));
    }

    [Fact]
    public async Task The_old_homebrew_folder_is_offered_once_and_moves_only_on_yes()
    {
        using var card = new TempCard();
        using var backups = new TempCard();
        Directory.CreateDirectory(Path.Combine(card.Dir, "aether"));
        File.WriteAllBytes(Path.Combine(card.Dir, "aether", "GAMES.DB"), GamesDb.Write([], [], new Dictionary<string, string>(), 20261203));
        string old = Path.Combine(card.Dir, OnlineBuckets.OldClassicFolder, "Homebrew", "Coup");
        Directory.CreateDirectory(old);
        File.WriteAllBytes(Path.Combine(old, "game.iso"), [.. SystemIdReader.Make(new Dictionary<string, string> { ["area"] = "U", ["title"] = "COUP" }), .. new byte[2048 * 20]]);
        MainWindow.LeavePathOverrideForTests = Path.Combine(backups.Dir, "leave.json");
        CardBackup.RootOverrideForTests = backups.Dir;
        try
        {
            await HeadlessApp.Run(async () =>
            {
                var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(true) };
                w.AllowFixedVolumeForTests(VolumeResolver.Resolve(card.Dir).Id!);
                int asked = 0;
                bool answer = false;
                w.YesNoPrompt = (_, title, _) => { asked++; return Task.FromResult(answer); };
                w.Show();
                w.OpenCard(card.Dir);
                await w.OnlineScanTaskForTests!;
                await w.OfferHomebrewMigration();          // (OpenCard's own offer may still be queued: either way, asked once)
                Assert.Equal(1, asked);
                Assert.Empty(w.Load!.BucketMoves);         // no: nothing staged, and not asked again for this card
                w.OpenCard(card.Dir);
                await w.OnlineScanTaskForTests!;
                await w.OfferHomebrewMigration();
                Assert.Equal(1, asked);

                File.Delete(MainWindow.LeavePathOverrideForTests!);
                answer = true;
                w.OpenCard(card.Dir);
                await w.OnlineScanTaskForTests!;
                await w.OfferHomebrewMigration();
                Assert.Equal([new BucketMove(OnlineBuckets.OldClassicFolder + "/Homebrew", "Online Homebrew", true)], w.Load!.BucketMoves);
                Assert.True(Directory.Exists(old));        // staged only
                w.SelectViewForTests(MainWindow.LibraryView.HomebrewBucket);
                Assert.Single(w.LibraryItemsForTests.OfType<GameRow>());
                await w.SaveChanges();
                return 0;
            });
            Assert.True(File.Exists(Path.Combine(card.Dir, "Online Homebrew", "Coup", "game.iso")));
            Assert.True(File.Exists(Path.Combine(card.Dir, "Online Homebrew", "FOLDER.PNG")));
        }
        finally { MainWindow.LeavePathOverrideForTests = null; CardBackup.RootOverrideForTests = null; }
    }

    // ---------------- the one-time offer to rename Aether Online discs to their names (OnlineRename) ----------------

    const string Gh = Online.OnlineRenameTests.GhName, Wh = Online.OnlineRenameTests.WhName;

    /// <summary>A card with Guardian Heroes under its code name (SBGH) and, when `skipped`, Winter Heat under its code
    /// name in a folder with a second .cue (skipped: "its folder holds more than one .cue").</summary>
    static string RenameCard(TempCard t, bool gh = true, bool skipped = true, bool ghNamed = false)
    {
        string root = Online.OnlineRenameTests.NewCard(t);
        if (gh) Online.OnlineRenameTests.Disc(root, ghNamed ? Gh : "SBGH", ghNamed ? Gh : "SBGH SWITCHBOARD", Online.OnlineRenameTests.Gh, "GUARDIAN HEROES");
        if (skipped)
        {
            Online.OnlineRenameTests.Disc(root, "SBWH", "SBWH SWITCHBOARD", Online.OnlineRenameTests.Wh, "WINTER HEAT 4P");
            File.WriteAllText(Path.Combine(root, "AetherOnlineGames", "SBWH", "other.cue"), "FILE \"x.bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n");
        }
        return root;
    }

    /// <summary>Opens `root` in a window with the feed, answering the offer with `answer`; returns (times asked, last title,
    /// last text) after `then` runs.</summary>
    static async Task<(int Asked, string? Title, string? Text)> OpenForRenames(string root, string leave, Func<bool> answer, Func<MainWindow, Task>? then = null, int opens = 1)
    {
        MainWindow.LeavePathOverrideForTests = leave;
        int asked = 0;
        string? title = null, text = null;
        try
        {
            await HeadlessApp.Run(async () =>
            {
                var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(true) };
                w.AllowFixedVolumeForTests(VolumeResolver.Resolve(root).Id!);
                w.SetOnlineListForTests(Online.OnlineRenameTests.Feed());
                w.YesNoPrompt = (_, ti, tx) => { asked++; title = ti; text = tx; return Task.FromResult(answer()); };
                w.Show();
                for (int i = 0; i < opens; i++)
                {
                    w.OpenCard(root);
                    await w.OnlineScanTaskForTests!;
                    await w.OfferOnlineRenames();      // (OpenCard's own offer may still be running: either way, asked once)
                }
                if (then != null) await then(w);
                return 0;
            });
        }
        finally { MainWindow.LeavePathOverrideForTests = null; }
        return (asked, title, text);
    }

    [Fact]
    public async Task Code_named_online_discs_are_offered_their_names_with_the_skipped_ones_and_why()
    {
        using var card = new TempCard();
        using var app = new TempCard();
        string root = RenameCard(card);
        var (asked, title, text) = await OpenForRenames(root, Path.Combine(app.Dir, "leave.json"), () => false);
        Assert.Equal(1, asked);
        Assert.Equal("Rename 1 online game to its new name?", title);
        Assert.Equal($"SBGH -> {Gh}\n\n" +
                     "Not renamed:\nSBWH: its folder holds more than one .cue\n\n" +
                     "Nothing is renamed until you click Save changes.", text);
    }

    [Fact]
    public async Task No_is_remembered_for_that_card_and_another_card_is_still_asked()
    {
        using var card = new TempCard();
        using var app = new TempCard();
        string root = RenameCard(card, skipped: false);
        string leave = Path.Combine(app.Dir, "leave.json");
        var (asked, _, _) = await OpenForRenames(root, leave, () => false, async w =>
        {
            Assert.Empty(w.Load!.OnlineRenames);
            await Task.CompletedTask;
        }, opens: 2);
        Assert.Equal(1, asked);                          // the second open did not ask
        (asked, _, _) = await OpenForRenames(root, leave, () => false);
        Assert.Equal(0, asked);                          // nor a new window (kept on this PC)
        // the same "no" under another card's key: this card is asked again
        var all = System.Text.Json.JsonSerializer.Deserialize<Dictionary<string, List<string>>>(File.ReadAllText(leave))!;
        var mine = Assert.Single(all);
        File.WriteAllText(leave, System.Text.Json.JsonSerializer.Serialize(new Dictionary<string, List<string>> { ["another card"] = mine.Value }));
        (asked, _, _) = await OpenForRenames(root, leave, () => false);
        Assert.Equal(1, asked);
        Assert.True(Directory.Exists(Path.Combine(root, "AetherOnlineGames", "SBGH")));
    }

    [Fact]
    public async Task Yes_stages_the_renames_and_nothing_is_written_before_Save_changes()
    {
        using var card = new TempCard();
        using var app = new TempCard();
        using var backups = new TempCard();
        string root = RenameCard(card);
        var before = card.Manifest();
        CardBackup.RootOverrideForTests = backups.Dir;
        try
        {
            var (asked, _, _) = await OpenForRenames(root, Path.Combine(app.Dir, "leave.json"), () => true, async w =>
            {
                Assert.Equal([new Core.Online.OnlineRenameItem("AetherOnlineGames/SBGH", "AetherOnlineGames/" + Gh, null)], w.Load!.OnlineRenames);
                Assert.Equal(before, card.Manifest());   // staged only
                w.UndoLast();
                Assert.Empty(w.Load!.OnlineRenames);     // one Ctrl+Z takes it back
                await w.OfferOnlineRenames();            // (a yes is not remembered: asked again, yes again)
                Assert.Single(w.Load!.OnlineRenames);
                Assert.Equal(before, card.Manifest());
                await w.SaveChanges();
            });
            Assert.Equal(2, asked);
        }
        finally { CardBackup.RootOverrideForTests = null; }
        Assert.True(File.Exists(Path.Combine(root, "AetherOnlineGames", Gh, Gh + ".cue")));
        Assert.False(Directory.Exists(Path.Combine(root, "AetherOnlineGames", "SBGH")));
        Assert.True(Directory.Exists(Path.Combine(root, "AetherOnlineGames", "SBWH")));    // skipped: left as it was
    }

    [Fact]
    public async Task A_card_with_nothing_to_rename_asks_nothing()
    {
        using var named = new TempCard();
        using var none = new TempCard();
        using var app = new TempCard();
        string leave = Path.Combine(app.Dir, "leave.json");
        Assert.Equal(0, (await OpenForRenames(RenameCard(named, skipped: false, ghNamed: true), leave, () => true)).Asked);
        Assert.Equal(0, (await OpenForRenames(RenameCard(none, gh: false, skipped: false), leave, () => true)).Asked);
    }

    [Fact]
    public async Task Only_skipped_games_ask_nothing()
    {
        using var card = new TempCard();
        using var app = new TempCard();
        var (asked, _, _) = await OpenForRenames(RenameCard(card, gh: false), Path.Combine(app.Dir, "leave.json"), () => true,
            w => { Assert.Empty(w.Load!.OnlineRenames); return Task.CompletedTask; });
        Assert.Equal(0, asked);
    }
}
