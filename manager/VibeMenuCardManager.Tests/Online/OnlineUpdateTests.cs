// Aether Card Manager, GPL-3.0-or-later.
// Per-game updates (the user, 2026-12-11): a game whose disc on the card (its ONLINE.MAN md5) is not the feed's target is
// an update, shown as "Update available: <version> - <changes>" in the Aether Online sidebar item and the Make window, with
// a quiet "N online games have updates" at start-up; Update remakes it from the retail image the Card Manager remembers
// for that game (asking again when the file is gone), through the same staged write and Save changes; the old disc is
// replaced only after the new one verifies. The feed's version and changes are mandatory.
using System.Security.Cryptography;
using System.Text;
using Avalonia.Controls;
using VibeMenuCardManager.Core.Backup;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Core.Saves;
using VibeMenuCardManager.Tests.Card;
using VibeMenuCardManager.Tests.UI;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.Online;

[Collection("CardBackup (static RootOverrideForTests)")]
public class OnlineUpdateTests
{
    const string Old = "Saturn Bomberman (USA)";

    static string Md5(byte[] b) => Convert.ToHexStringLower(MD5.HashData(b));

    /// <summary>A card with Saturn Bomberman's old online disc and its ONLINE.MAN; the user's retail image on the PC; the
    /// feed's newer patch (version v0.2) for it.</summary>
    sealed record Setup(string Card, string Cue, byte[] Target, OnlineGames List, VibeMenuCardManager.Tests.Update.FakeHttp Http);

    static Setup Make(TempCard card, TempCard pc, string version = "v0.2", bool manifest = true)
    {
        Directory.CreateDirectory(Path.Combine(card.Dir, "aether"));
        File.WriteAllBytes(Path.Combine(card.Dir, "aether", "GAMES.DB"), GamesDb.Write([], [], new Dictionary<string, string>(), 20261211));
        string oldDir = Path.Combine(card.Dir, "AetherOnlineGames", Old);
        OnlineDiscFixture.Make(oldDir, Old, 0x20EB4DDD, "SATURN BOMBERMAN");
        string oldT1 = Directory.GetFiles(oldDir, "*(Track 01).bin").Single();
        if (manifest) File.WriteAllText(Path.Combine(card.Dir, "aether", OnlineManifest.Name),
            $$"""{"format":1,"discs":[{"disc":"SBBOMB","match_id":"20EB4DDD","track01":"AetherOnlineGames/{{Old}}/{{Path.GetFileName(oldT1)}}","track01_md5":"{{Md5(File.ReadAllBytes(oldT1))}}"}]}""");
        var raw = new byte[2352 * 40];
        for (int s = 0; s < 40; s++) Mode1Sector.Build(s, new byte[2048].Select((_, i) => (byte)(i + s)).ToArray(), raw.AsSpan(s * 2352, 2352));
        string dir = Path.Combine(pc.Dir, "Saturn Bomberman (USA) (1S)");
        Directory.CreateDirectory(dir);
        File.WriteAllBytes(Path.Combine(dir, "SB.bin"), raw);
        string cue = Path.Combine(dir, "SB.cue");
        File.WriteAllText(cue, "FILE \"SB.bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n");
        var target = (byte[])raw.Clone();
        for (int i = 2352 * 2 + 16; i < 2352 * 2 + 300; i++) target[i] ^= 0x41;
        var bps = BpsWriter.Simple(raw, target);
        string url = AetherFeed.Base + "patches/SBBOMB.bps";
        var patch = new OnlinePatch(url, Bps.Crc(bps.AsSpan(0, bps.Length - 4)), Bps.Crc(raw), raw.Length, Bps.Crc(target), target.Length,
                                    Old + " (Track 01).bin");
        var game = ListFixture.Bomberman(patch, bps) with { Disc = "SBBOMB", TargetMd5 = Md5(target), Version = version, Changes = "Faster start" };
        var http = new VibeMenuCardManager.Tests.Update.FakeHttp(r => r.RequestUri!.ToString() == url
            ? new System.Net.Http.HttpResponseMessage(System.Net.HttpStatusCode.OK) { Content = new System.Net.Http.ByteArrayContent(bps) }
            : new System.Net.Http.HttpResponseMessage(System.Net.HttpStatusCode.NotFound));
        return new Setup(card.Dir, cue, target, new OnlineGames { Games = [game], Origin = "test" }, http);
    }

    [Fact]
    public void A_feed_entry_without_its_version_or_changes_is_hidden_and_logged()
    {
        static string E(string disc, string extra) => $$"""
            {"disc":"{{disc}}","title":"T","match_id":"00000001","seats":2,"min_players":2,"players_per_saturn":1,"aether_ready":true,"aether_compat":1,
             "source":{"release":"T (USA)","tracks":[{"track":1,"md5":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","size":2352}]},
             "target":{"track01_md5":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","bps":"patches/{{disc}}.bps","bps_sha256":"{{new string('e', 64)}}"},
             "hardware":"untested"{{extra}}}
            """;
        var f = AetherFeed.Parse("{\"format\":1,\"games\":[" + E("SBA", ",\"version\":\"v0.1\",\"changes\":\"Initial Release\"") + "," +
                                 E("SBB", ",\"changes\":\"Initial Release\"") + "," + E("SBC", ",\"version\":\"v0.1\"") + "]}")!;
        var a = Assert.Single(f.Offered);
        Assert.Equal(("SBA", "v0.1", "Initial Release"), (a.Disc, a.Version, a.Changes));
        Assert.Contains(f.Notes, n => n.StartsWith("SBB", StringComparison.Ordinal) && n.Contains("version", StringComparison.Ordinal));
        Assert.Contains(f.Notes, n => n.StartsWith("SBC", StringComparison.Ordinal) && n.Contains("changes", StringComparison.Ordinal));
    }

    [Fact]
    public void A_disc_whose_md5_is_not_the_feeds_target_is_an_update()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        var s = Make(card, pc);
        var u = Assert.Single(OnlineUpdates.Find(s.List, s.Card));
        Assert.Equal(("AetherOnlineGames/" + Old, "Update available: v0.2 - Faster start"), (u.Folder, u.Text));
        // the same md5: no update; a game not on the card: none either
        var same = new OnlineGames { Games = [s.List.Games[0] with { TargetMd5 = OnlineUpdates.CardMd5s(s.Card)["SBBOMB"].Md5 }], Origin = "test" };
        Assert.Empty(OnlineUpdates.Find(same, s.Card));
        Assert.Empty(OnlineUpdates.Find(new OnlineGames { Games = [s.List.Games[0] with { Disc = "SBWH4" }], Origin = "test" }, s.Card));
    }

    [Fact]
    public async Task An_update_replaces_the_old_disc_only_after_the_new_one_verifies()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var work = new TempCard();
        var s = Make(card, pc);
        var found = Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Cue)!));
        var d = await OnlinePatcher.PrepareAsync(new HttpClient(s.Http), found, work.Dir) with { Replaces = "AetherOnlineGames/" + Old };
        // a new disc that does not verify (not the feed's md5): refused, the old disc as it was, nothing new shown
        var wrong = d with { Game = d.Game with { TargetMd5 = new string('0', 32) } };
        string online = Path.Combine(s.Card, "AetherOnlineGames");
        var before = Directory.GetFiles(Path.Combine(online, Old)).Select(File.ReadAllBytes).ToList();
        Assert.Throws<OnlinePatchException>(() => OnlinePatcher.WriteDisc(new CardFs(s.Card), wrong, []));
        Assert.Equal(before, Directory.GetFiles(Path.Combine(online, Old)).Select(File.ReadAllBytes).ToList());
        Assert.Equal([Old], Directory.GetDirectories(online).Select(Path.GetFileName).Where(n => !n!.StartsWith('.')));
        // verified: the old disc is replaced in place (the guard lets the update through)
        var written = new List<string>();
        string? aside = OnlinePatcher.WriteDisc(new CardFs(s.Card), d, written);
        Assert.Equal(s.Target, File.ReadAllBytes(Path.Combine(online, Old, Old + " (Track 01).bin")));
        Assert.Equal(OnlinePatcher.ReplacedPrefix + Old, Path.GetFileName(aside));                        // the old disc, hidden,
        Assert.Equal(before, Directory.GetFiles(aside!).Select(File.ReadAllBytes).ToList());               // until the save is done
        Directory.Delete(aside!, true);
        Assert.Equal([Old], Directory.GetDirectories(online).Select(Path.GetFileName));
    }

    // A power cut between "old -> .replaced-X" and ".making-X -> X" leaves the old disc only in .replaced-X: the next write
    // puts it back (X absent), and deletes a .replaced-X only when X is there (the review of 31d9b6fe).
    [Fact]
    public async Task An_old_disc_left_aside_by_a_power_cut_is_put_back_not_deleted()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var work = new TempCard();
        var s = Make(card, pc);
        string online = Path.Combine(s.Card, "AetherOnlineGames");
        var before = Directory.GetFiles(Path.Combine(online, Old)).Select(File.ReadAllBytes).ToList();
        Directory.Move(Path.Combine(online, Old), Path.Combine(online, OnlinePatcher.ReplacedPrefix + Old));   // the cut
        var found = Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Cue)!));
        var d = await OnlinePatcher.PrepareAsync(new HttpClient(s.Http), found, work.Dir) with { Replaces = "AetherOnlineGames/" + Old };
        var wrong = d with { Game = d.Game with { TargetMd5 = new string('0', 32) } };       // this write stops; the old disc stays
        Assert.Throws<OnlinePatchException>(() => OnlinePatcher.WriteDisc(new CardFs(s.Card), wrong, []));
        Assert.Equal(before, Directory.GetFiles(Path.Combine(online, Old)).Select(File.ReadAllBytes).ToList());   // RED: deleted
        Assert.False(Directory.Exists(Path.Combine(online, OnlinePatcher.ReplacedPrefix + Old)));
    }

    [Fact]
    public async Task The_sidebar_the_start_notice_and_one_click_update_from_the_remembered_image()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var work = new TempCard();
        using var backups = new TempCard();
        using var settings = new TempCard();
        var s = Make(card, pc);
        CardBackup.RootOverrideForTests = backups.Dir;
        UiSettings.PathOverrideForTests = Path.Combine(settings.Dir, "ui-settings.json");
        try
        {
            var r = await HeadlessApp.Run(async () =>
            {
                var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(true) };
                w.AllowFixedVolumeForTests(VolumeResolver.Resolve(s.Card).Id!);
                w.SetOnlineListForTests(s.List);
                w.OnlineWorkDirForTests = work.Dir;
                w.UpdateHttpForTests = s.Http;
                w.Show();
                w.OpenCard(s.Card);
                var item = ((IEnumerable<object>)w.ViewsList.ItemsSource!).OfType<MainWindow.NavViewItem>().Single(i => i.Text == "Aether Online");
                string status = w.Status.Text ?? "";
                // the first update: no remembered image yet, so the window asks for it (Choose), as Make does
                (string Text, string Button, bool Remembered) first = default;
                w.MakeOnlinePrompt = async (_, m) =>
                {
                    m.SelectGame("SATURN BOMBERMAN");
                    Assert.False(await m.UpdateNow());                          // nothing remembered: asks
                    await m.CheckImage(s.Cue);
                    first = (m.UpdateText.Text ?? "", m.MakeButton.Content as string ?? "", false);
                    await m.Make();
                    Assert.True(m.Done);
                };
                await w.MakeOnlineDiscs();
                bool remembered = w.RememberedImage(s.List.Games[0]) == s.Cue;
                await w.SaveChanges();
                return (item.Badge, item.BadgeColor, status, first, remembered, Updates: OnlineUpdates.Find(s.List, s.Card).Count);
            });
            Assert.Equal(("1 update", "Warn"), (r.Badge, r.BadgeColor));
            Assert.Contains("1 online game has an update", r.status);
            Assert.Equal(("Update available: v0.2 - Faster start", "Update"), (r.first.Text, r.first.Button));
            Assert.True(r.remembered);                                          // kept for the next update
            Assert.Equal(s.Target, File.ReadAllBytes(Path.Combine(s.Card, "AetherOnlineGames", Old, Old + " (Track 01).bin")));
            Assert.Equal(0, r.Updates);                                         // the save rewrote ONLINE.MAN (here a fake disc: none)
        }
        finally { CardBackup.RootOverrideForTests = null; UiSettings.PathOverrideForTests = null; }
    }

    [Fact]
    public async Task One_click_update_uses_the_remembered_image_and_asks_again_when_it_is_gone()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var work = new TempCard();
        using var backups = new TempCard();
        using var settings = new TempCard();
        var s = Make(card, pc);
        CardBackup.RootOverrideForTests = backups.Dir;
        UiSettings.PathOverrideForTests = Path.Combine(settings.Dir, "ui-settings.json");
        try
        {
            var (staged, gone) = await HeadlessApp.Run(async () =>
            {
                var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(true) };
                w.AllowFixedVolumeForTests(VolumeResolver.Resolve(s.Card).Id!);
                w.SetOnlineListForTests(s.List);
                w.OnlineWorkDirForTests = work.Dir;
                w.UpdateHttpForTests = s.Http;
                w.Show();
                w.OpenCard(s.Card);
                w.RememberImage(s.List.Games[0], s.Cue);
                bool ok = false;
                w.MakeOnlinePrompt = async (_, m) => { m.SelectGame("SATURN BOMBERMAN"); ok = await m.UpdateNow(); };
                await w.MakeOnlineDiscs();
                int n = w.Load!.PendingOnlineDiscs.Count;
                w.RememberImage(s.List.Games[0], Path.Combine(pc.Dir, "moved.cue"));
                bool again = true;
                w.MakeOnlinePrompt = async (_, m) => { m.SelectGame("SATURN BOMBERMAN"); again = await m.UpdateNow(); };
                await w.MakeOnlineDiscs();
                return (ok && n == 1, !again);
            });
            Assert.True(staged);                                                // one click: checked and staged
            Assert.True(gone);                                                  // the file is gone: it asks again
        }
        finally { CardBackup.RootOverrideForTests = null; UiSettings.PathOverrideForTests = null; }
    }

    // The user's card (2026-12-11): no /aether/ONLINE.MAN (discs put there by earlier flows), so neither the badge nor the
    // update path knew the disc on the card, and Make refused it as a duplicate. Without ONLINE.MAN: the badge reads the
    // md5 ONLINE.MD5 kept for the disc's Track 01 (same size and time: no read); Make reads the disc's Track 01 once and
    // offers Update when it is not the feed's, or says it is up to date.
    static MainWindow Win(Setup s, TempCard work)
    {
        var w = new MainWindow(removableDriveListForTests: () => []) { SystemVolumes = [], Ask = (_, _, _) => Task.FromResult(true) };
        w.AllowFixedVolumeForTests(VolumeResolver.Resolve(s.Card).Id!);
        w.SetOnlineListForTests(s.List);
        w.OnlineWorkDirForTests = work.Dir;
        w.UpdateHttpForTests = s.Http;
        return w;
    }

    [Fact]
    public async Task Without_ONLINE_MAN_Make_updates_an_old_disc_of_the_game_and_says_when_it_is_up_to_date()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var work = new TempCard();
        using var backups = new TempCard();
        using var settings = new TempCard();
        var s = Make(card, pc, manifest: false);
        CardBackup.RootOverrideForTests = backups.Dir;
        UiSettings.PathOverrideForTests = Path.Combine(settings.Dir, "ui-settings.json");
        try
        {
            var (made, saved) = await HeadlessApp.Run(async () =>
            {
                var w = Win(s, work);
                w.Show();
                w.OpenCard(s.Card);
                string made = "";
                w.MakeOnlinePrompt = async (_, m) =>
                {
                    m.SelectGame("SATURN BOMBERMAN");
                    await m.CheckImage(s.Cue);
                    await m.Make();
                    made = m.ResultTitle.Text ?? "";
                };
                await w.MakeOnlineDiscs();
                var staged = w.Load!.PendingOnlineDiscs.Single();
                Assert.Equal("AetherOnlineGames/" + Old, staged.Replaces);                     // RED before: refused, a duplicate
                await w.SaveChanges();
                return (made, w.Status.Text ?? "");
            });
            Assert.StartsWith("Saved", saved);
            Assert.Equal(s.Target, File.ReadAllBytes(Path.Combine(s.Card, "AetherOnlineGames", Old, Old + " (Track 01).bin")));
        }
        finally { CardBackup.RootOverrideForTests = null; UiSettings.PathOverrideForTests = null; }

        // the disc on the card is the feed's already: nothing made, and it says so
        using var card2 = new TempCard();
        using var pc2 = new TempCard();
        using var work2 = new TempCard();
        using var backups2 = new TempCard();
        var s2 = Make(card2, pc2, manifest: false);
        string t1 = Directory.GetFiles(Path.Combine(s2.Card, "AetherOnlineGames", Old), "*(Track 01).bin").Single();
        var s3 = s2 with { List = new OnlineGames { Games = [s2.List.Games[0] with { TargetMd5 = Md5(File.ReadAllBytes(t1)) }], Origin = "test" } };
        CardBackup.RootOverrideForTests = backups2.Dir;
        try
        {
            var (text, n) = await HeadlessApp.Run(async () =>
            {
                var w = Win(s3, work2);
                w.Show();
                w.OpenCard(s3.Card);
                string text = "";
                w.MakeOnlinePrompt = async (_, m) =>
                {
                    m.SelectGame("SATURN BOMBERMAN");
                    await m.CheckImage(s3.Cue);
                    await m.Make();
                    text = m.Result.Text ?? "";
                };
                await w.MakeOnlineDiscs();
                return (text, w.Load!.PendingOnlineDiscs.Count);
            });
            Assert.Contains("up to date", text);
            Assert.Equal(0, n);
        }
        finally { CardBackup.RootOverrideForTests = null; }
    }

    [Fact]
    public void Without_ONLINE_MAN_the_badge_uses_ONLINE_MD5s_md5_and_reads_no_disc()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        var s = Make(card, pc, manifest: false);
        Assert.Empty(OnlineUpdates.Find(s.List, s.Card));                    // nothing known yet: no badge, no read
        string t1 = Directory.GetFiles(Path.Combine(s.Card, "AetherOnlineGames", Old), "*(Track 01).bin").Single();
        var fi = new FileInfo(t1);
        string cardPath = "/AetherOnlineGames/" + Old + "/" + fi.Name;
        File.WriteAllText(Path.Combine(s.Card, "aether", OnlineManifest.CacheName),
            OnlineManifest.Md5Cache.Head + "\n" + $"{Md5(File.ReadAllBytes(t1))} {fi.Length} {OnlineManifest.Md5Cache.MtimeOf(fi)} {cardPath}" + "\n");
        var u = Assert.Single(OnlineUpdates.Find(s.List, s.Card));          // RED before: ONLINE.MAN only
        Assert.Equal("AetherOnlineGames/" + Old, u.Folder);
        File.SetLastWriteTimeUtc(t1, fi.LastWriteTimeUtc.AddMinutes(1));     // the cache no longer describes it: not read, not shown
        Assert.Empty(OnlineUpdates.Find(s.List, s.Card));
    }
}
