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
    const string New = "SATURN BOMBERMAN (Aether)";              // the game's name on the card (its title + " (Aether)")

    static string Md5(byte[] b) => Convert.ToHexStringLower(MD5.HashData(b));

    const string Product = "T-14302H";                          // the game's product number, in its IP (Track 01's first sector)

    static byte[] Ip(string product) => SystemIdReader.Make(new Dictionary<string, string> { ["product"] = product, ["title"] = "SATURN BOMBERMAN" });

    /// <summary>A card with Saturn Bomberman's old online disc and its ONLINE.MAN; the user's retail image on the PC; the
    /// feed's newer patch (version v0.2) for it.</summary>
    sealed record Setup(string Card, string Cue, byte[] Target, OnlineGames List, VibeMenuCardManager.Tests.Update.FakeHttp Http);

    static Setup Make(TempCard card, TempCard pc, string version = "v0.2", bool manifest = true, string oldName = Old)
    {
        Directory.CreateDirectory(Path.Combine(card.Dir, "aether"));
        File.WriteAllBytes(Path.Combine(card.Dir, "aether", "GAMES.DB"), GamesDb.Write([], [], new Dictionary<string, string>(), 20261211));
        string oldDir = Path.Combine(card.Dir, "AetherOnlineGames", oldName);
        OnlineDiscFixture.Make(oldDir, oldName, 0x20EB4DDD, "SATURN BOMBERMAN", ip: Ip(Product));
        string oldT1 = Directory.GetFiles(oldDir, "*(Track 01).bin").Single();
        if (manifest) File.WriteAllText(Path.Combine(card.Dir, "aether", OnlineManifest.Name),
            """{"format":2,"discs":1}""".PadRight(OnlineManifest.Head - 1) + "\n" +
            $$"""{"disc":"SBBOMB","match_id":"20EB4DDD","track01":"AetherOnlineGames/{{oldName}}/{{Path.GetFileName(oldT1)}}","track01_md5":"{{Md5(File.ReadAllBytes(oldT1))}}"}""".PadRight(OnlineManifest.Rec - 1) + "\n");
        var raw = new byte[2352 * 40];
        for (int s = 0; s < 40; s++) Mode1Sector.Build(s, new byte[2048].Select((_, i) => (byte)(i + s)).ToArray(), raw.AsSpan(s * 2352, 2352));
        var ip0 = new byte[2048];
        Ip(Product).CopyTo(ip0, 0);
        Mode1Sector.Build(0, ip0, raw.AsSpan(0, 2352));             // the retail disc's IP (its product number), kept by the patch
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
        // verified: the old disc is replaced by the new one under the game's name (the guard lets the update through)
        var written = new List<string>();
        string? aside = OnlinePatcher.WriteDisc(new CardFs(s.Card), d, written);
        Assert.Equal(s.Target, File.ReadAllBytes(Path.Combine(online, New, New + " (Track 01).bin")));     // under its name
        Assert.Equal(OnlinePatcher.ReplacedPrefix + Old, Path.GetFileName(aside));                        // the old disc, hidden,
        Assert.Equal(before, Directory.GetFiles(aside!).Where(f => Path.GetFileName(f) != OnlinePatcher.ReplacedMarker)   // until the save is done
                                                       .Select(File.ReadAllBytes).ToList());
        Assert.Equal(New, File.ReadAllText(Path.Combine(aside!, OnlinePatcher.ReplacedMarker)));            // with the new folder's name
        Directory.Delete(aside!, true);
        Assert.Equal([New], Directory.GetDirectories(online).Select(Path.GetFileName));
    }

    /// <summary>Every file on the card: its path from the card's root ('/'), its md5.</summary>
    static Dictionary<string, string> Snapshot(string root) =>
        Directory.EnumerateFiles(root, "*", SearchOption.AllDirectories)
                 .ToDictionary(f => Path.GetRelativePath(root, f).Replace('\\', '/'), f => Md5(File.ReadAllBytes(f)), StringComparer.Ordinal);

    // Display names (2026-12-13): an update writes the disc under the game's name; the old folder goes aside as before
    // (.replaced-, dropped once the save is done); its BOX.TGA and any other file that is not the disc come along, copied;
    // nothing else on the card changes.
    [Fact]
    public async Task An_update_writes_the_disc_under_the_games_name_with_the_old_folders_BOX_TGA_and_nothing_else_changes()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var work = new TempCard();
        var s = Make(card, pc);
        string online = Path.Combine(s.Card, "AetherOnlineGames");
        byte[] box = TempCard.DataBytes(7, 4096), notes = Encoding.ASCII.GetBytes("my notes");
        File.WriteAllBytes(Path.Combine(online, Old, "BOX.TGA"), box);
        File.WriteAllBytes(Path.Combine(online, Old, "notes.txt"), notes);
        OnlineDiscFixture.Make(Path.Combine(online, "Other Game"), "Other Game", 0x0BADF00D, "OTHER");      // another game: untouched
        var before = Snapshot(s.Card);
        var found = Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Cue)!));
        var d = await OnlinePatcher.PrepareAsync(new HttpClient(s.Http), found, work.Dir, default, null,
                                                 OnlinePatcher.CardNames(s.Card, "AetherOnlineGames/" + Old)) with { Replaces = "AetherOnlineGames/" + Old };
        Assert.Equal("AetherOnlineGames/" + New, d.To);
        var written = new List<string>();
        string aside = OnlinePatcher.WriteDisc(new CardFs(s.Card), d, written)!;
        // the new disc under the name, Track 01 the feed's, BOX.TGA and the other file copied (the old disc's own files not)
        string dir = Path.Combine(online, New);
        Assert.Equal(["BOX.TGA", New + " (Track 01).bin", New + ".cue", "notes.txt"],
                     Directory.GetFiles(dir).Select(f => Path.GetFileName(f)).Order(StringComparer.Ordinal).ToList());
        Assert.Equal(s.Target, File.ReadAllBytes(Path.Combine(dir, New + " (Track 01).bin")));
        Assert.Equal(box, File.ReadAllBytes(Path.Combine(dir, "BOX.TGA")));
        Assert.Equal(notes, File.ReadAllBytes(Path.Combine(dir, "notes.txt")));
        Assert.Contains(Path.Combine(dir, "BOX.TGA"), written);                               // the save's undo removes the copy
        // the card: the old folder as it was (set aside), the new one added, nothing else changed
        var after = Snapshot(s.Card).Where(kv => !kv.Key.StartsWith("AetherOnlineGames/" + New + "/", StringComparison.Ordinal) &&
                                                 !kv.Key.EndsWith("/" + OnlinePatcher.ReplacedMarker, StringComparison.Ordinal))
                                    .ToDictionary(kv => kv.Key.Replace("AetherOnlineGames/" + OnlinePatcher.ReplacedPrefix + Old + "/", "AetherOnlineGames/" + Old + "/"), kv => kv.Value);
        Assert.Equal(before.OrderBy(kv => kv.Key, StringComparer.Ordinal), after.OrderBy(kv => kv.Key, StringComparer.Ordinal));
        Assert.Equal(OnlinePatcher.ReplacedPrefix + Old, Path.GetFileName(aside));
    }

    // A disc already under its name (renamed before, or a second update) is replaced in its own folder, not beside it as "(2)".
    [Fact]
    public async Task An_update_of_a_disc_already_under_its_name_stays_in_its_folder()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var work = new TempCard();
        var s = Make(card, pc, oldName: New);
        string online = Path.Combine(s.Card, "AetherOnlineGames");
        File.WriteAllBytes(Path.Combine(online, New, "BOX.TGA"), TempCard.DataBytes(9, 512));
        var found = Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Cue)!));
        var d = await OnlinePatcher.PrepareAsync(new HttpClient(s.Http), found, work.Dir, default, null,
                                                 OnlinePatcher.CardNames(s.Card, "AetherOnlineGames/" + New)) with { Replaces = "AetherOnlineGames/" + New };
        Assert.Equal("AetherOnlineGames/" + New, d.To);                                       // RED before: "... (2)"
        string aside = OnlinePatcher.WriteDisc(new CardFs(s.Card), d, [])!;
        Assert.Equal(s.Target, File.ReadAllBytes(Path.Combine(online, New, New + " (Track 01).bin")));
        Assert.Equal(TempCard.DataBytes(9, 512), File.ReadAllBytes(Path.Combine(online, New, "BOX.TGA")));   // kept (was lost before)
        Assert.Equal(OnlinePatcher.ReplacedPrefix + New, Path.GetFileName(aside));
        Assert.Equal([New], Directory.GetDirectories(online).Select(Path.GetFileName).Where(n => !n!.StartsWith('.')));
    }

    [Fact]
    public async Task One_click_update_of_a_disc_already_under_its_name_stages_it_in_its_own_folder()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var work = new TempCard();
        using var backups = new TempCard();
        using var settings = new TempCard();
        var s = Make(card, pc, oldName: New);
        CardBackup.RootOverrideForTests = backups.Dir;
        UiSettings.PathOverrideForTests = Path.Combine(settings.Dir, "ui-settings.json");
        try
        {
            var (to, replaces) = await HeadlessApp.Run(async () =>
            {
                var w = Win(s, work);
                w.Show();
                w.OpenCard(s.Card);
                w.RememberImage(s.List.Games[0], s.Cue);
                w.MakeOnlinePrompt = async (_, m) => { m.SelectGame("SATURN BOMBERMAN"); await m.UpdateNow(); };
                await w.MakeOnlineDiscs();
                var staged = w.Load!.PendingOnlineDiscs.Single();
                return (staged.To, staged.Replaces);
            });
            Assert.Equal(("AetherOnlineGames/" + New, "AetherOnlineGames/" + New), (to, replaces));   // RED before: "... (2)"
        }
        finally { CardBackup.RootOverrideForTests = null; UiSettings.PathOverrideForTests = null; }
    }

    // Review of the display-names work (2026-12-13): an update to a new name whose save is cut after the new folder took its
    // name (old .replaced-Old, new New): the next write drops .replaced-Old (as the finished save would have), and never
    // moves it back beside New as a second copy of the game.
    [Fact]
    public async Task An_update_to_a_new_name_cut_before_the_save_ends_is_not_put_back_beside_the_new_disc()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var work = new TempCard();
        var s = Make(card, pc);
        string online = Path.Combine(s.Card, "AetherOnlineGames");
        var found = Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Cue)!));
        var d = await OnlinePatcher.PrepareAsync(new HttpClient(s.Http), found, work.Dir, default, null,
                                                 OnlinePatcher.CardNames(s.Card, "AetherOnlineGames/" + Old)) with { Replaces = "AetherOnlineGames/" + Old };
        Assert.Equal("AetherOnlineGames/" + New, d.To);
        string aside = OnlinePatcher.WriteDisc(new CardFs(s.Card), d, [])!;            // the cut: the save never drops it
        Assert.True(Directory.Exists(aside));
        var newDisc = Snapshot(Path.Combine(online, New));
        // the next write on the card (here one that stops at its md5 check, after the leftovers are seen to)
        var wrong = d with { Game = d.Game with { TargetMd5 = new string('0', 32) }, Replaces = "AetherOnlineGames/" + New };
        Assert.Throws<OnlinePatchException>(() => OnlinePatcher.WriteDisc(new CardFs(s.Card), wrong, []));
        Assert.Equal([New], Directory.GetDirectories(online).Select(Path.GetFileName).Where(n => !n!.StartsWith('.')));   // RED: Old back beside it
        Assert.False(Directory.Exists(aside));
        Assert.Equal(newDisc, Snapshot(Path.Combine(online, New)));
    }

    // Cut after the old folder is set aside (its marker written) but before the new folder takes its name: the old disc is
    // put back whole, the marker gone.
    [Fact]
    public async Task An_old_disc_set_aside_with_its_marker_but_no_new_folder_is_put_back_without_the_marker()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var work = new TempCard();
        var s = Make(card, pc);
        string online = Path.Combine(s.Card, "AetherOnlineGames");
        var before = Snapshot(Path.Combine(online, Old));
        string aside = Path.Combine(online, OnlinePatcher.ReplacedPrefix + Old);
        Directory.Move(Path.Combine(online, Old), aside);
        File.WriteAllText(Path.Combine(aside, OnlinePatcher.ReplacedMarker), New);          // the cut
        var found = Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Cue)!));
        var d = await OnlinePatcher.PrepareAsync(new HttpClient(s.Http), found, work.Dir) with { Replaces = "AetherOnlineGames/" + Old };
        var wrong = d with { Game = d.Game with { TargetMd5 = new string('0', 32) } };
        Assert.Throws<OnlinePatchException>(() => OnlinePatcher.WriteDisc(new CardFs(s.Card), wrong, []));
        Assert.Equal(before, Snapshot(Path.Combine(online, Old)));
        Assert.False(Directory.Exists(aside));
    }

    // A rename staged (the card-open offer) and then an update of the same game: the update wins (it writes the disc under
    // its name, BOX.TGA kept), the staged rename is dropped, and the save goes through.
    [Fact]
    public async Task An_update_staged_over_a_staged_rename_of_the_same_game_drops_the_rename()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var work = new TempCard();
        var s = Make(card, pc);
        string online = Path.Combine(s.Card, "AetherOnlineGames");
        File.WriteAllBytes(Path.Combine(online, Old, "BOX.TGA"), TempCard.DataBytes(4, 128));
        File.WriteAllBytes(Path.Combine(online, Old, Old + " (Track 02).bin"), TempCard.DataBytes(6, 2352));   // the track its cue names
        var load = CardEdits.Load(s.Card, 20261211);
        var rename = Assert.Single(OnlineRename.Plan(s.Card, s.List));
        Assert.Equal(("AetherOnlineGames/" + Old, "AetherOnlineGames/" + New, (string?)null), (rename.OldFolder, rename.NewFolder, rename.Skip));
        OnlineRename.Stage(load, [rename]);
        var found = Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Cue)!));
        var d = await OnlinePatcher.PrepareAsync(new HttpClient(s.Http), found, work.Dir, default, null,
                                                 OnlinePatcher.CardNames(s.Card, "AetherOnlineGames/" + Old)) with { Replaces = "AetherOnlineGames/" + Old };
        load.PendingOnlineDiscs.Add(d);
        CardEdits.Apply(new CardFs(s.Card), load, 20261211, null, CancellationToken.None, onlineGames: s.List);   // RED: refused
        Assert.Equal([New], Directory.GetDirectories(online).Select(Path.GetFileName));
        Assert.Equal(s.Target, File.ReadAllBytes(Path.Combine(online, New, New + " (Track 01).bin")));
        Assert.Equal(TempCard.DataBytes(4, 128), File.ReadAllBytes(Path.Combine(online, New, "BOX.TGA")));
        Assert.False(File.Exists(Path.Combine(s.Card, DiscSetOrganizer.Journal)));
    }

    // The marker cannot be written (here a folder holds its name): the old folder moved back as it was, nothing replaced.
    [Fact]
    public async Task A_marker_that_cannot_be_written_puts_the_old_disc_back()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var work = new TempCard();
        var s = Make(card, pc);
        string online = Path.Combine(s.Card, "AetherOnlineGames");
        Directory.CreateDirectory(Path.Combine(online, Old, OnlinePatcher.ReplacedMarker));
        var before = Snapshot(Path.Combine(online, Old));
        var found = Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Cue)!));
        var d = await OnlinePatcher.PrepareAsync(new HttpClient(s.Http), found, work.Dir, default, null,
                                                 OnlinePatcher.CardNames(s.Card, "AetherOnlineGames/" + Old)) with { Replaces = "AetherOnlineGames/" + Old };
        var written = new List<string>();
        Assert.ThrowsAny<Exception>(() => OnlinePatcher.WriteDisc(new CardFs(s.Card), d, written));
        OnlinePatcher.Unwrite(written);
        Assert.Equal([Old], Directory.GetDirectories(online).Select(Path.GetFileName).Where(n => !n!.StartsWith('.')));
        Assert.Equal(before, Snapshot(Path.Combine(online, Old)));
        Assert.True(Directory.Exists(Path.Combine(online, Old, OnlinePatcher.ReplacedMarker)));
    }

    // A save with an update undone (a write after it fails): the old disc back as it was, no marker left in it.
    [Theory]
    [InlineData(Old)]
    [InlineData(New)]                       // the update keeps the folder's name
    public async Task An_undone_update_puts_the_old_disc_back_as_it_was(string name)
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var work = new TempCard();
        var s = Make(card, pc, oldName: name);
        string online = Path.Combine(s.Card, "AetherOnlineGames");
        var before = Snapshot(Path.Combine(online, name));
        var found = Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Cue)!));
        var d = await OnlinePatcher.PrepareAsync(new HttpClient(s.Http), found, work.Dir, default, null,
                                                 OnlinePatcher.CardNames(s.Card, "AetherOnlineGames/" + name)) with { Replaces = "AetherOnlineGames/" + name };
        var load = CardEdits.Load(s.Card, 20261211);
        load.PendingOnlineDiscs.Add(d);
        var fs = new CardFs(s.Card) { FailWrite = "/aether/FAVS.TXT.NEW" };
        Assert.ThrowsAny<IOException>(() => CardEdits.Apply(fs, load, 20261211, null, CancellationToken.None, onlineGames: s.List));
        Assert.Equal([name], Directory.GetDirectories(online).Select(Path.GetFileName));
        Assert.Equal(before, Snapshot(Path.Combine(online, name)));
    }

    // An update copies the old folder's own files, never a renamed disc's set-aside .cue (.cue.bak) or a new .cue not moved in (.cue.tmp).
    [Fact]
    public async Task An_update_leaves_a_cue_bak_a_cue_tmp_and_a_marker_behind()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var work = new TempCard();
        var s = Make(card, pc);
        string online = Path.Combine(s.Card, "AetherOnlineGames");
        File.WriteAllText(Path.Combine(online, Old, "SBBOMB.cue.bak"), "FILE \"SBBOMB (Track 01).bin\" BINARY\r\n");
        File.WriteAllText(Path.Combine(online, Old, New + ".cue.tmp"), "FILE \"x.bin\" BINARY\r\n");
        File.WriteAllText(Path.Combine(online, Old, OnlinePatcher.ReplacedMarker), "Elsewhere");       // a marker a put-back left
        File.WriteAllBytes(Path.Combine(online, Old, "BOX.TGA"), TempCard.DataBytes(5, 64));
        var found = Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Cue)!));
        var d = await OnlinePatcher.PrepareAsync(new HttpClient(s.Http), found, work.Dir, default, null,
                                                 OnlinePatcher.CardNames(s.Card, "AetherOnlineGames/" + Old)) with { Replaces = "AetherOnlineGames/" + Old };
        OnlinePatcher.WriteDisc(new CardFs(s.Card), d, []);
        Assert.Equal(["BOX.TGA", New + " (Track 01).bin", New + ".cue"],
                     Directory.GetFiles(Path.Combine(online, New)).Select(f => Path.GetFileName(f)).Order(StringComparer.Ordinal).ToList());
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
            Assert.Equal(s.Target, File.ReadAllBytes(Path.Combine(s.Card, "AetherOnlineGames", New, New + " (Track 01).bin")));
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
            Assert.True(saved.StartsWith("Saved", StringComparison.Ordinal), saved);
            Assert.Equal(s.Target, File.ReadAllBytes(Path.Combine(s.Card, "AetherOnlineGames", New, New + " (Track 01).bin")));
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

    // Re-review of ac761223 (2026-12-13): a leftover .replaced-Old is dropped only when the folder that would hold the game
    // instead (its marker's new folder, or its own name back in place) holds a COMPLETE disc of the SAME game (one .cue, every
    // file it names there and whole, Track 01's product number the old disc's); any doubt keeps the old disc.

    /// <summary>The update to New cut after New took its name: .replaced-Old (marker New) and New on the card.</summary>
    static async Task<(Setup S, string Online, string Aside, PendingOnlineDisc D)> CutAfterNewTookItsName(TempCard card, TempCard pc, TempCard work)
    {
        var s = Make(card, pc);
        string online = Path.Combine(s.Card, "AetherOnlineGames");
        var found = Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Cue)!));
        var d = await OnlinePatcher.PrepareAsync(new HttpClient(s.Http), found, work.Dir, default, null,
                                                 OnlinePatcher.CardNames(s.Card, "AetherOnlineGames/" + Old)) with { Replaces = "AetherOnlineGames/" + Old };
        string aside = OnlinePatcher.WriteDisc(new CardFs(s.Card), d, [])!;
        Assert.True(Directory.Exists(Path.Combine(online, New)));
        return (s, online, aside, d);
    }

    /// <summary>The next write on the card: one that stops at its md5 check, after the leftovers are seen to.</summary>
    static List<string> NextWrite(Setup s, PendingOnlineDisc d, string? replaces = null)
    {
        var notes = new List<string>();
        var wrong = d with { Game = d.Game with { TargetMd5 = new string('0', 32) }, Replaces = replaces, To = "AetherOnlineGames/Elsewhere" };
        Assert.Throws<OnlinePatchException>(() => OnlinePatcher.WriteDisc(new CardFs(s.Card), wrong, [], default, notes.Add));
        return notes;
    }

    static Dictionary<string, string> OldDisc(string online) =>
        Snapshot(Path.Combine(online, OnlinePatcher.ReplacedPrefix + Old)).Where(kv => kv.Key != OnlinePatcher.ReplacedMarker)
                                                                           .ToDictionary(kv => kv.Key, kv => kv.Value, StringComparer.Ordinal);

    /// <summary>The old disc is on the card (put back as Old, or still in .replaced-Old), file for file.</summary>
    static void OldDiscKept(string online, Dictionary<string, string> before)
    {
        string home = Path.Combine(online, Old), aside = Path.Combine(online, OnlinePatcher.ReplacedPrefix + Old);
        string where = Directory.Exists(aside) ? aside : home;
        Assert.True(Directory.Exists(where), "the old disc was deleted");
        var now = Snapshot(where).Where(kv => kv.Key != OnlinePatcher.ReplacedMarker).ToDictionary(kv => kv.Key, kv => kv.Value, StringComparer.Ordinal);
        Assert.Equal(before, now);
    }

    [Fact]
    public async Task A_leftover_old_disc_is_kept_when_the_marked_new_folder_is_empty()
    {
        using var card = new TempCard(); using var pc = new TempCard(); using var work = new TempCard();
        var (s, online, _, d) = await CutAfterNewTookItsName(card, pc, work);
        var before = OldDisc(online);
        foreach (var f in Directory.GetFiles(Path.Combine(online, New))) File.Delete(f);     // e.g. emptied in Explorer
        NextWrite(s, d);
        OldDiscKept(online, before);                                                         // RED: deleted
    }

    [Fact]
    public async Task A_leftover_old_disc_is_kept_when_the_marked_new_folders_cue_names_missing_files()
    {
        using var card = new TempCard(); using var pc = new TempCard(); using var work = new TempCard();
        var (s, online, _, d) = await CutAfterNewTookItsName(card, pc, work);
        var before = OldDisc(online);
        File.Delete(Path.Combine(online, New, New + " (Track 01).bin"));
        NextWrite(s, d);
        OldDiscKept(online, before);                                                         // RED: deleted
    }

    [Fact]
    public async Task A_leftover_old_disc_is_kept_when_the_marked_new_folders_track_is_cut_short()
    {
        using var card = new TempCard(); using var pc = new TempCard(); using var work = new TempCard();
        var (s, online, _, d) = await CutAfterNewTookItsName(card, pc, work);
        var before = OldDisc(online);
        using (var f = File.OpenWrite(Path.Combine(online, New, New + " (Track 01).bin"))) f.SetLength(2352 * 3 + 100);
        NextWrite(s, d);
        OldDiscKept(online, before);                                                         // RED: deleted
    }

    [Fact]
    public async Task A_leftover_old_disc_is_kept_when_the_marked_new_folder_holds_another_game()
    {
        using var card = new TempCard(); using var pc = new TempCard(); using var work = new TempCard();
        var (s, online, _, d) = await CutAfterNewTookItsName(card, pc, work);
        var before = OldDisc(online);
        string t1 = Path.Combine(online, New, New + " (Track 01).bin");
        var b = File.ReadAllBytes(t1);
        Encoding.ASCII.GetBytes("T-99999H  ").CopyTo(b, 16 + 0x20);                           // another product number
        File.WriteAllBytes(t1, b);
        NextWrite(s, d);
        OldDiscKept(online, before);                                                         // RED: deleted
    }

    [Fact]
    public async Task A_leftover_old_disc_is_dropped_when_the_marked_new_folder_holds_the_complete_same_game()
    {
        using var card = new TempCard(); using var pc = new TempCard(); using var work = new TempCard();
        var (s, online, aside, d) = await CutAfterNewTookItsName(card, pc, work);
        var newDisc = Snapshot(Path.Combine(online, New));
        var notes = NextWrite(s, d);
        Assert.False(Directory.Exists(aside));
        Assert.False(Directory.Exists(Path.Combine(online, Old)));
        Assert.Equal(newDisc, Snapshot(Path.Combine(online, New)));
        Assert.Empty(notes);
    }

    [Fact]
    public async Task A_leftover_old_disc_is_left_untouched_and_reported_when_a_folder_of_its_name_is_not_its_complete_disc()
    {
        using var card = new TempCard(); using var pc = new TempCard(); using var work = new TempCard();
        var s = Make(card, pc);
        string online = Path.Combine(s.Card, "AetherOnlineGames");
        string aside = Path.Combine(online, OnlinePatcher.ReplacedPrefix + Old);
        Directory.Move(Path.Combine(online, Old), aside);
        var before = Snapshot(aside);
        Directory.CreateDirectory(Path.Combine(online, Old));                                // a folder of its name, made by hand
        File.WriteAllText(Path.Combine(online, Old, "notes.txt"), "mine");
        var found = Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Cue)!));
        var d = await OnlinePatcher.PrepareAsync(new HttpClient(s.Http), found, work.Dir);
        var notes = NextWrite(s, d);
        Assert.Equal(before, Snapshot(aside));                                               // RED: deleted
        Assert.Equal(["mine"], Directory.GetFiles(Path.Combine(online, Old)).Select(File.ReadAllText));
        Assert.Contains(OnlinePatcher.ReplacedPrefix + Old, Assert.Single(notes), StringComparison.Ordinal);
    }

    [Fact]
    public async Task A_leftover_old_disc_is_dropped_when_its_own_complete_disc_is_back_in_place()
    {
        using var card = new TempCard(); using var pc = new TempCard(); using var work = new TempCard();
        var s = Make(card, pc);
        string online = Path.Combine(s.Card, "AetherOnlineGames");
        File.WriteAllBytes(Path.Combine(online, Old, Old + " (Track 02).bin"), TempCard.DataBytes(6, 2352));   // the track its cue names
        string aside = Path.Combine(online, OnlinePatcher.ReplacedPrefix + Old);
        CopyDir(Path.Combine(online, Old), aside);                                           // an undo put the disc back; the copy stayed
        var home = Snapshot(Path.Combine(online, Old));
        var found = Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Cue)!));
        var d = await OnlinePatcher.PrepareAsync(new HttpClient(s.Http), found, work.Dir);
        var notes = NextWrite(s, d, "AetherOnlineGames/" + Old);                          // an update of it (the same game is on the card)
        Assert.False(Directory.Exists(aside));
        Assert.Equal(home, Snapshot(Path.Combine(online, Old)));
        Assert.Empty(notes);
    }

    [Fact]
    public async Task Make_now_reports_a_leftover_old_disc_it_leaves_untouched()
    {
        using var card = new TempCard(); using var pc = new TempCard();
        var s = Make(card, pc);
        string online = Path.Combine(s.Card, "AetherOnlineGames");
        string aside = Path.Combine(online, OnlinePatcher.ReplacedPrefix + Old);
        Directory.Move(Path.Combine(online, Old), aside);
        var before = Snapshot(aside);
        Directory.CreateDirectory(Path.Combine(online, Old));
        File.WriteAllText(Path.Combine(online, Old, "notes.txt"), "mine");
        var found = Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Cue)!));
        var notes = new List<string>();
        await OnlinePatcher.MakeAsync(new HttpClient(s.Http), new CardFs(s.Card), found, default, null, notes.Add);
        Assert.Equal(before, Snapshot(aside));
        Assert.Contains(OnlinePatcher.ReplacedPrefix + Old, Assert.Single(notes), StringComparison.Ordinal);   // RED: not passed on
    }

    static void CopyDir(string from, string to)
    {
        Directory.CreateDirectory(to);
        foreach (var f in Directory.GetFiles(from)) File.Copy(f, Path.Combine(to, Path.GetFileName(f)));
    }

    // 2026-12-22: Burning Rangers v0.5 (a new match id) was written beside the card's v0.4 as "Burning Rangers (Aether) (2)".
    const uint OldId = 0x12345678;

    static Setup Rebuilt(TempCard card, TempCard pc, string oldName)
    {
        var s = Make(card, pc, manifest: false, oldName: oldName);
        string dir = Path.Combine(s.Card, "AetherOnlineGames", oldName);
        Directory.Delete(dir, true);
        OnlineDiscFixture.Make(dir, oldName, OldId, "SATURN BOMBERMAN", ip: Ip(Product));
        return s with { List = new OnlineGames { Games = [s.List.Games[0] with { RetiredIds = [0x0BADF00D, OldId] }], Origin = "test" } };
    }

    [Theory]
    [InlineData(New)]       // the game's own name: updated in its folder
    [InlineData(Old)]       // the player's name for it: the title they gave it, its favourite and its cover come along
    public async Task A_disc_with_an_older_match_id_is_updated_in_place_never_added_as_a_second_one(string oldName)
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        using var work = new TempCard();
        using var backups = new TempCard();
        using var settings = new TempCard();
        var s = Rebuilt(card, pc, oldName);
        string online = Path.Combine(s.Card, "AetherOnlineGames"), was = $"AetherOnlineGames/{oldName}/{oldName}.cue", now = $"AetherOnlineGames/{New}/{New}.cue";
        File.WriteAllBytes(Path.Combine(online, oldName, "BOX.TGA"), TempCard.DataBytes(4, 128));
        OnlineDiscFixture.Make(Path.Combine(online, "My other build"), "My other build", 0x99999999, "SATURN BOMBERMAN");  // the same title, no id of ours
        var other = Snapshot(Path.Combine(online, "My other build"));
        File.WriteAllText(Path.Combine(s.Card, "aether", "RECENT.TXT"), was + "\n");
        Assert.Equal("AetherOnlineGames/" + oldName, Assert.Single(OnlineUpdates.Find(s.List, s.Card)).Folder);
        CardBackup.RootOverrideForTests = backups.Dir;
        UiSettings.PathOverrideForTests = Path.Combine(settings.Dir, "ui-settings.json");
        try
        {
            var saved = await HeadlessApp.Run(async () =>
            {
                var w = Win(s, work);
                w.Show();
                w.OpenCard(s.Card);
                var row = w.Load!.Rows.Single(r => r.Path == was);
                row.TitleOverride = "My Bomberman";
                row.Favorite = true;
                w.MakeOnlinePrompt = async (_, m) => { m.SelectGame("SATURN BOMBERMAN"); await m.CheckImage(s.Cue); await m.Make(); };
                await w.MakeOnlineDiscs();
                await w.SaveChanges();
                return w.Status.Text ?? "";
            });
            Assert.True(saved.StartsWith("Saved", StringComparison.Ordinal), saved);
        }
        finally { CardBackup.RootOverrideForTests = null; UiSettings.PathOverrideForTests = null; }
        Assert.Equal(new[] { "My other build", New }.Order(StringComparer.Ordinal), Directory.GetDirectories(online).Select(Path.GetFileName).Order(StringComparer.Ordinal)!);
        Assert.Equal(s.Target, File.ReadAllBytes(Path.Combine(online, New, New + " (Track 01).bin")));
        Assert.Equal(TempCard.DataBytes(4, 128), File.ReadAllBytes(Path.Combine(online, New, "BOX.TGA")));
        Assert.Equal(other, Snapshot(Path.Combine(online, "My other build")));
        Assert.Equal(now + "\n", File.ReadAllText(Path.Combine(s.Card, "aether", "FAVS.TXT")));
        Assert.Equal(now + "\n", File.ReadAllText(Path.Combine(s.Card, "aether", "RECENT.TXT")));
        Assert.Equal("My Bomberman", LibraryIndex.Read(File.ReadAllBytes(Path.Combine(s.Card, "aether", "LIBRARY.IDX"))).Entries.Single(e => e.Path == now).TitleOverride);
    }

    [Fact]
    public void With_the_newest_disc_on_the_card_too_an_older_one_is_left_alone()
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        var s = Rebuilt(card, pc, Old);
        string t1 = Path.Combine(s.Card, "AetherOnlineGames", New);
        OnlineDiscFixture.Make(t1, New, 0x20EB4DDD, "SATURN BOMBERMAN");
        var g = s.List.Games[0] with { TargetMd5 = Md5(File.ReadAllBytes(Directory.GetFiles(t1, "*(Track 01).bin").Single())) };
        Assert.Equal((null, true), OnlineUpdates.Check(g, s.Card));
    }

    // The release tree's run of 2026-12-24: the builder had retired four ids and the copy of its list kept here lacked
    // them ("Not found: 2300232357"). Now there is no copy: the list is read from mkonline.py, built into the program.
    [Fact]
    public void The_discs_older_ids_are_mkonline_s_own_list()
    {
        var py = OnlineRetired.Parse(File.ReadAllText(Repo.P("online/tools/mkonline.py")));
        static IEnumerable<string> Flat(IReadOnlyDictionary<string, uint[]> t) => t.SelectMany(d => d.Value.Select(i => $"{d.Key} {i:X8}")).Order();
        Assert.Equal(Flat(py), Flat(OnlineRetired.Table));                      // the program has this tree's file
        // an id players' cards hold never leaves the list (the list of 2026-12-23)
        string[] always = [
            "SBBATS 402C9A54", "SBBLAST 3444CE4A", "SBBOMB 20EB4DDD", "SBBOMB 5BF4342C", "SBBR F1B4D0BA", "SBBR 9CD26307",
            "SBBR D3F6BC28", "SBBR 91E8401E", "SBBR 2269DA27", "SBCHO 11659EE9", "SBCOTTON 1CD04323", "SBDDP A278D664",
            "SBDHL FE60B651", "SBFPS 427EBFAF", "SBFV 0C542E8C", "SBGAREG 3E7A892F", "SBGFORCE 0630E1E1", "SBGH E7558C56",
            "SBKER4 C1D6678E", "SBKER4 CBA4B7E8", "SBMEGA 99C1ECA1", "SBOASIS E4225CD8", "SBRSG D9B290D9", "SBSFA E074E35A",
            "SBTANK F3088D4F", "SBTDD3 9CC23CB8", "SBTDD3 A9F6DEF5", "SBVF2 6D6A0788", "SBWC2 0B92CDD7", "SBWC2 8548D934",
            "SBWH4 5AD43FB7", "SBWH4 06AAC79E"];
        Assert.Empty(always.Except(Flat(OnlineRetired.Table)));
        Assert.Equal([0xF1B4D0BAu, 0x9CD26307, 0xD3F6BC28, 0x91E8401E, 0x2269DA27, 0xFAEFA57E, 0x12799C81, 0xEF512B0B, 0xC0392131], OnlineRetired.Table["SBBR"]);       // oldest first
        Assert.Contains(0xD3F6BC28u, OnlineRetired.For("SBBR", 0x91E8401E, new Dictionary<string, List<uint>>()));      // the card of 2026-12-22
        Assert.DoesNotContain(0x91E8401Eu, OnlineRetired.For("SBBR", 0x91E8401E, new Dictionary<string, List<uint>>()));
    }

    // The ids real players' cards hold: every id the feed has published, added to here at each feed cut and never taken
    // out. Each is this build's own id for the disc or one of its older ids: a disc the builder gave a new id without
    // retiring the published one fails here, before a player's old disc goes unseen as an old copy.
    static readonly string[] EverPublished = [
        // the feed of 2026-12-24
        "SBBLAST 3444CE4A", "SBBOMB 20EB4DDD", "SBBR 91E8401E", "SBCHO 11659EE9", "SBCOTTON 1CD04323", "SBDAY 3E91E365",
        "SBDDP A278D664", "SBDEC 1A0BE2FF", "SBDHL FE60B651", "SBFPS 427EBFAF", "SBFV 0C542E8C", "SBGAREG 3E7A892F",
        "SBGFORCE 0630E1E1", "SBGH E7558C56", "SBKER4 C1D6678E", "SBMEGA 99C1ECA1", "SBOASIS E4225CD8", "SBPB3 F32C55BD",
        "SBPUYO 871472C4", "SBRALJ F78CFE65", "SBRSG D9B290D9", "SBSFA E074E35A", "SBTANK F3088D4F", "SBTDD3 9CC23CB8",
        "SBTUSK 708F32FA", "SBVF2 6D6A0788", "SBVFR 267FF9B3", "SBVON EFE3800B", "SBWC2 0B92CDD7", "SBWH4 5AD43FB7",
        "SBWWS A456ABB8",
        // the feed of 0.3 BETA 7
        "SBBLAST 51C94A11", "SBBOMB 3BA70E21", "SBBR 12799C81", "SBCHO 495F9E49", "SBCOTTON 89005BE5", "SBDDP 59DAEF15",
        "SBDHL 342BC13B", "SBFPS E80DA35D", "SBFV 3A4F6FA5", "SBGAREG FB60C5EE", "SBGFORCE 3B4B7757", "SBGH C3E6AFEA",
        "SBKER4 D02A72D3", "SBMEGA 39CE2DDA", "SBOASIS 0CF41175", "SBRSG 300E33BE", "SBSFA B6B75AE1", "SBTANK 038016A5",
        "SBTDD3 743F4586", "SBVF2 D919D43A", "SBWC2 AA8B266E", "SBWH4 C8377E6E",
        // the feed after it (2026-12-25)
        "SBBOMB 36E71D08", "SBDDP FB760DF2", "SBDEC 8008874B", "SBFV 56E4E852", "SBGH 3FCA5FFB",
        "SBMEGA FD74A9D3", "SBRALJ F9CEEDE8", "SBVF2 991AD689",
        // the feed with the new games (2026-12-26)
        "SBASTAL E793BA00", "SBBR C0392131", "SBDEC 057E7EEF", "SBDUKE AF9B9A41", "SBMANX 8F7C4442", "SBNIGHT F64DBC6E", "SBRALJ 4B57DD4E",
        "SBSONR 824C4DCA", "SBSTREET C38E1058", "SBTDD3 9E1A2E02", "SBVON E6B04577",
        // the feed of 0.3 BETA 8: the discs for both modems
        "SBASTAL EFFEF4D1", "SBBLAST D3886429", "SBBOMB A3215DBE", "SBBR A20FF819", "SBCHO C3C07C4B", "SBCOTTON 1D3B04CE",
        "SBDDP A22C6474", "SBDEC 14071EF0", "SBDHL 72081C65", "SBDUKE 44E8334D", "SBFPS 14478C47", "SBFV B2F55A26",
        "SBGAREG 300C1E27", "SBGFORCE 0DD9E9EB", "SBGH A154E673", "SBKER4 AA3A761B", "SBMANX 07EB393A", "SBMEGA 35D0E4A3",
        "SBNIGHT A4A436D2", "SBOASIS F38A5D3D", "SBRALJ D00E85D1", "SBRSG BA602E22", "SBSFA F82EA952", "SBSONR 5C4D407D",
        "SBTANK 1EC6F407", "SBTDD3 69E5D321", "SBVF2 C2596FFE", "SBVON FA6315FF", "SBWC2 BD880F64", "SBWH4 7D2AEB53",
        "SBBATS 6A53A0C3", "SBELEV 5DC721CE", "SBPARO 7A155013", "SBPUZZ 3A56EEB9", "SBSALA 4DBC011E",
        "SBSTREET 87D0D60E", "SBVRACE CCEC903A"];

    static string[] NotKnown(IEnumerable<string> published) =>
        [.. published.Where(p => p.Split(' ') is var x && Convert.ToUInt32(x[1], 16) is var id
                                 && !SwitchboardManifest.Embedded.Discs.Any(d => d.Disc == x[0] && d.MatchId == id)
                                 && !(OnlineRetired.Table.TryGetValue(x[0], out var t) && t.Contains(id)))];

    [Fact]
    public void Every_id_the_feed_ever_published_is_this_builds_own_or_an_older_id_of_its_disc()
    {
        Assert.Empty(NotKnown(EverPublished));
        // (the check does find one: an id nobody retired, and a retired id under another disc)
        Assert.Equal(["SBBOMB 0BADF00D", "SBSFA 20EB4DDD"], NotKnown([.. EverPublished, "SBBOMB 0BADF00D", "SBSFA 20EB4DDD"]));
    }

    [Fact]
    public void An_id_the_builder_retires_is_an_older_id_here_with_nothing_else_changed()
    {
        // (the four lines the release tree's mkonline.py got on 2026-12-24, as they stand there)
        var t = OnlineRetired.Parse("X = 1\nRETIRED_IDS = {\"SBBOMB v0.16\": \"20EB4DDD\",\n               \"SBWH4 active player test\": \"06AAC79E\",\n"
            + "               \"SBBOMB first test build\": \"891AC2A5\", \"SBSFA first test build\": \"651F877C\",\n"
            + "               \"SBOASIS first test build\": \"53E27A7C\", \"SBFPS first test build\": \"515AC1B2\"}\n\nNEXT_IDS = {\"SBBOMB\": \"3BA70E21\"}\n");
        Assert.Equal([0x20EB4DDDu, 0x891AC2A5], t["SBBOMB"]);
        Assert.Equal([0x651F877Cu], t["SBSFA"]);
        Assert.Equal([0x53E27A7Cu], t["SBOASIS"]);
        Assert.Equal([0x515AC1B2u], t["SBFPS"]);
        Assert.Equal(5, t.Count);                                               // and the next ids are not older ones
    }

    [Theory]
    [InlineData("RETIRED = {\"SBBOMB\": \"20EB4DDD\"}\n")]                                          // no list
    [InlineData("RETIRED_IDS = {}\n")]
    [InlineData("RETIRED_IDS = {\"SBBOMB\": \"20EB4DDD\",  # the first\n \"SBSFA\": \"E074E35A\"}\n")]   // a note between
    [InlineData("RETIRED_IDS = {\"SBBOMB\": \"20eb4ddd\"}\n")]
    [InlineData("RETIRED_IDS = {\"SBBOMB\": \"20EB4DDD\", 'SBSFA': 'E074E35A'}\n")]
    [InlineData("RETIRED_IDS = {\"SBBOMB\": \"20EB4DDD\", \"SBSFA\": 0xE074E35A}\n")]
    public void A_list_that_does_not_read_whole_is_an_error_never_a_list_read_in_part(string py)
        => Assert.Throws<InvalidOperationException>(() => OnlineRetired.Parse(py));

    // Windows refuses to rename a folder while a file in it is open ("Access to the path ... is denied"): the save tries again.
    [SkippableFact]
    public async Task A_disc_folder_something_reads_for_a_moment_is_still_replaced()
    {
        Skip.IfNot(OperatingSystem.IsWindows(), "only Windows refuses the rename");
        using var card = new TempCard();
        using var pc = new TempCard();
        using var work = new TempCard();
        var s = Make(card, pc);
        string online = Path.Combine(s.Card, "AetherOnlineGames");
        var found = Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Cue)!));
        var d = await OnlinePatcher.PrepareAsync(new HttpClient(s.Http), found, work.Dir) with { Replaces = "AetherOnlineGames/" + Old };
        var hold = File.OpenRead(Directory.GetFiles(Path.Combine(online, Old), "*(Track 01).bin").Single());
        var free = Task.Run(async () =>
        {
            string making = Path.Combine(online, OnlinePatcher.MakingPrefix + New, New + ".cue");
            while (!File.Exists(making)) await Task.Delay(5);           // the new disc is written: the rename is next
            await Task.Delay(700);
            hold.Dispose();
        });
        OnlinePatcher.WriteDisc(new CardFs(s.Card), d, []);
        await free;
        Assert.Equal(s.Target, File.ReadAllBytes(Path.Combine(online, New, New + " (Track 01).bin")));
    }

    // The card is still being looked through (its discs read, off the UI thread) as Save starts: a folder being read cannot
    // be set aside, and the save stopped now and then with "Access to the path ... is denied".
    [Fact]
    public async Task Save_waits_for_the_cards_own_scan_before_it_replaces_a_disc()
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
            var (early, status) = await HeadlessApp.Run(async () =>
            {
                var w = Win(s, work);
                w.Show();
                w.OpenCard(s.Card);
                w.RememberImage(s.List.Games[0], s.Cue);
                w.MakeOnlinePrompt = async (_, m) => { m.SelectGame("SATURN BOMBERMAN"); await m.UpdateNow(); };
                await w.MakeOnlineDiscs();
                var scan = new TaskCompletionSource();
                w.OnlineScanTaskForTests = scan.Task;
                var save = w.SaveChanges();
                bool done = await Task.WhenAny(save, Task.Delay(4000)) == save;
                scan.SetResult();
                await save;
                return (done, w.Status.Text ?? "");
            });
            Assert.False(early, "saved while the card was still being read");
            Assert.True(status.StartsWith("Saved", StringComparison.Ordinal), status);
        }
        finally { CardBackup.RootOverrideForTests = null; UiSettings.PathOverrideForTests = null; }
    }

    // The card of 2026-12-22 as Save left it: Burning Rangers v0.4, an ONLINE.MAN written by this app (which leaves out an id
    // its own list no longer has) and v0.5 in the feed. With an even older version beside it, only the newest is replaced.
    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void Burning_Rangers_of_an_older_version_is_found_with_the_ONLINE_MAN_a_save_wrote(bool older)
    {
        using var card = new TempCard();
        using var pc = new TempCard();
        var s = Make(card, pc, manifest: false);
        string online = Path.Combine(s.Card, "AetherOnlineGames");
        OnlineDiscFixture.Make(Path.Combine(online, "Burning Rangers (Aether)"), "Burning Rangers (Aether)", 0xD3F6BC28, "BURNING RANGERS");
        if (older) OnlineDiscFixture.Make(Path.Combine(online, "A first one"), "A first one", 0xF1B4D0BA, "BURNING RANGERS");
        // the app's list: the discs it was built with, Burning Rangers under another id than the card's
        Directory.Delete(Path.Combine(online, Old), true);
        OnlineDiscFixture.Make(Path.Combine(online, "Known"), "Known", 0x77, "KNOWN");
        string md5 = Md5(File.ReadAllBytes(Directory.GetFiles(Path.Combine(online, "Known"), "*(Track 01).bin").Single()));
        var list = new SwitchboardManifest { Schema = 2, BuiltFrom = "abcdef1", Discs = [
            new SwitchboardDisc("KNOWN", 0x77, "Known", "KNOWN", "lockstep", 2, 2, 1, md5),
            new SwitchboardDisc("SBBR", 0x91E8401E, "Burning Rangers", "BURNING RANGERS", "lockstep", 2, 2, 1, new string('a', 32))] };
        var man = OnlineManifest.Write(s.Card, manifest: list);
        Assert.NotNull(man);
        Assert.Contains(OnlineManifest.Records(man!)!, r => r.Track01!.Contains("/Known/"));
        var g = s.List.Games[0] with { Disc = "SBBR", MatchId = 0x91E8401E, RetiredIds = OnlineRetired.For("SBBR", 0x91E8401E, new Dictionary<string, List<uint>>()) };
        Assert.Equal("AetherOnlineGames/Burning Rangers (Aether)", OnlineUpdates.Check(g, s.Card).Update?.Folder);
    }
}
