// Aether Card Manager, GPL-3.0-or-later.
// The room program of the discs on a card, updated from the feed's released one: which discs are offered (by their
// own stamp), the update through the card guard with its journal at /aether/ROOM.UPD, and a cut-off update finished
// before any list is written, so its disc (SB.BIN of no size meanwhile) is never un-listed. The discs are the made-up
// ones the disc tools build (RoomDiscVectors).
using System.Net;
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Core.Saves;
using VibeMenuCardManager.Tests.Card;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Online;

public class RoomUpdatesTests(RoomDiscVectors v) : IClassFixture<RoomDiscVectors>
{
    const string Folder = "AetherOnlineGames/Made-up Game (Aether)", TrackName = "T SWITCHBOARD (Track 01).bin";

    void NeedsDiscs()
    {
        if (v.Dir == null && Environment.GetEnvironmentVariable("GITHUB_ACTIONS") == "true") Assert.Fail("the made-up discs were not built: " + v.Why);
        Skip.If(v.Dir == null, v.Why);
    }

    byte[] Disc(string name) => File.ReadAllBytes(Path.Combine(v.Dir!, name, TrackName));
    byte[] Program(string name) => File.ReadAllBytes(Path.Combine(v.Dir!, name + ".bin"));
    uint RoomId(string name) => Convert.ToUInt32(v.Info.GetProperty(name).GetProperty("room_id").GetString(), 16);
    DiscIds Ids(string name) => DiscStamp.Parse(Convert.FromHexString(v.Info.GetProperty(name).GetProperty("stamp").GetString()!))!;
    uint MatchId => Ids("A").MatchId;
    RoomRow Row(string name, string state) => new(RoomId(name), "v0.1", Ids(name).DataCrc, Ids(name).WholeCrc, state);
    RoomProgram ProgramB => new(RoomId("B"), "1.2", "rooms/room-b.bin", Convert.ToHexStringLower(SHA256.HashData(Program("b"))));

    /// <summary>The app's list as the feed gives it: the made-up game with its two discs (A fine, B newest) and room program B.</summary>
    OnlineGames List(params RoomRow[] rows) => new()
    {
        Games = [],
        Origin = "test",
        RoomPrograms = [ProgramB],
        RoomGames = [new RoomGame(MatchId, "Made-up Game", rows.Length > 0 ? rows : new[] { Row("A", "fine"), Row("B", "newest") })],
    };

    /// <summary>The update Find offers for the card's disc.</summary>
    RoomUpdate Offered(string card) => Assert.Single(RoomUpdates.Find(List(), card));

    /// <summary>A card with one ordinary game and a made-up online disc (its cue, Track 01 and audio track) in Folder.</summary>
    string Card(TempCard t, string disc = "A")
    {
        OnlineSaveTests.BuildCard(t.Dir);
        string dir = Path.Combine(t.Dir, Folder.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(dir);
        foreach (var f in Directory.GetFiles(Path.Combine(v.Dir!, disc)))
            if (Path.GetFileName(f) != "out.desc") File.Copy(f, Path.Combine(dir, Path.GetFileName(f)));
        return t.Dir;
    }

    static string Track(string card) => Path.Combine(card, Folder.Replace('/', Path.DirectorySeparatorChar), TrackName);
    static string Journal(string card) => Path.Combine(card, "aether", "ROOM.UPD");
    static string Idx(string card) => Path.Combine(card, "aether", OnlineIndex.Name);

    static ApplyReport Save(string card)
    {
        var load = CardEditSession.Load(card, 20261223);
        var row = load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso");
        row.Favorite = !row.Favorite;
        return CardEditSession.Apply(new CardFs(card), load, 20261223, null, CancellationToken.None);
    }

    /// <summary>An update of the card's disc to B, cut after `sectors` sectors.</summary>
    void CutOff(string card, int sectors) =>
        Assert.Throws<IOException>(() => RoomUpdates.Update(new CardFs(card), RoomUpdates.Find(List(), card).Single(u => u.Folder == Folder), Program("b"), n => { if (n == sectors) throw new IOException("the card was pulled"); }));

    [SkippableFact]
    public void A_disc_is_offered_its_games_newest_room_program_only_when_its_own_stamp_is_a_row_of_the_game()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        var found = Offered(card);
        Assert.Equal((Folder, "Made-up Game", RoomId("A"), RoomId("B"), "1.2"), (found.Folder, found.Title, found.Now.Id, found.Newest.Id, found.Program.Version));
        // never offered: a disc the game's rows do not name, a newest row with other game data, a program that was
        // not fetched and checked, a game with no rows
        Assert.Empty(RoomUpdates.Find(List(Row("B", "newest")), card));
        Assert.Empty(RoomUpdates.Find(List(Row("A", "fine") with { Build = 0x12345678 }, Row("B", "newest")), card));
        Assert.Empty(RoomUpdates.Find(List(Row("A", "fine"), Row("B", "newest") with { Data = 0x12345678 }), card));
        Assert.Empty(RoomUpdates.Find(new OnlineGames { Games = [], Origin = "test", RoomGames = List().RoomGames }, card));
        Assert.Empty(RoomUpdates.Find(new OnlineGames { Games = [], Origin = "test", RoomPrograms = [ProgramB] }, card));
        Assert.Single(RoomUpdates.Find(List().WithSwitchboard(), card));                         // the list as the window holds it
        Assert.Single(RoomUpdates.Find(List(Row("A", "retired"), Row("B", "newest")), card));    // one that no longer plays too
        using var done = new TempCard();
        Assert.Empty(RoomUpdates.Find(List(), Card(done, "B")));                                 // it is the newest already
        using var plain = new TempCard();
        Assert.Empty(RoomUpdates.Find(List(), Card(plain, "N")));                                // no stamp: which disc it is is unknown
        using var older = new TempCard();
        OnlineSaveTests.BuildCard(older.Dir);
        OnlineDiscFixture.Make(Path.Combine(older.Dir, "AetherOnlineGames", "Old"), "Old", MatchId, "MADE-UP GAME");
        Assert.Empty(RoomUpdates.Find(List(), older.Dir));                                       // the older layout has no stamp
    }

    [SkippableFact]
    public void The_update_writes_the_newest_program_into_the_disc_and_leaves_no_journal()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        var update = Offered(card);
        Assert.True(RoomUpdates.Update(new CardFs(card), update, Program("b")));
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))), "not the disc the disc tool writes");
        Assert.False(File.Exists(Journal(card)));
        Assert.Empty(RoomUpdates.Find(List(), card));
        Assert.False(RoomUpdates.Update(new CardFs(card), update, Program("b")));                 // nothing left to do
        // refused before anything is written: a file that is not the feed's; a disc that would not be the one the row names
        using var other = new TempCard();
        string card2 = Card(other);
        var e = Assert.Throws<RoomDiscException>(() => RoomUpdates.Update(new CardFs(card2), Offered(card2), Program("a")));
        Assert.Contains("not the one the feed names", e.Message);
        var wrong = Offered(card2) with { Newest = Row("B", "newest") with { Build = 0x0BADF00D } };
        Assert.Contains("would not be the disc the feed names", Assert.Throws<RoomDiscException>(() => RoomUpdates.Update(new CardFs(card2), wrong, Program("b"))).Message);
        Assert.Contains("no online disc in", Assert.Throws<RoomDiscException>(() => RoomUpdates.Update(new CardFs(card2), Offered(card2) with { Folder = "AetherOnlineGames/Nothing" }, Program("b"))).Message);
        Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card2))));
        Assert.False(File.Exists(Journal(card2)));
    }

    [SkippableTheory]
    [InlineData(1)]         // the stamp cleared
    [InlineData(2)]         // SB.BIN of no size: the disc reads as no online disc
    [InlineData(9)]         // half the program in
    [InlineData(17)]        // all but the stamp
    public void Save_finishes_a_cut_off_update_before_it_writes_the_lists_and_the_disc_stays_listed(int sectors)
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        string listed = File.ReadAllText(Idx(card), Encoding.ASCII);
        Assert.Contains($"{MatchId:X8} ", listed);
        Assert.Contains(Folder + "/", listed);

        CutOff(card, sectors);
        Assert.True(File.Exists(Journal(card)));
        Assert.Equal(Folder, RoomUpdates.Pending(card));
        var load = CardEditSession.Load(card, 20261223);
        Assert.Equal(Folder, load.PendingRoomUpdate);                                            // Load says it and writes nothing
        Assert.True(File.Exists(Journal(card)));
        Assert.Equal(listed, File.ReadAllText(Idx(card), Encoding.ASCII));
        // finishing it is work for Save changes by itself: Save is offered, and says what it will do
        Assert.True(CardEditSession.HasChanges(load), "Save changes is not offered though an update waits to be finished");
        Assert.Contains(RoomUpdateText.Plan("Made-up Game"), CardEditSession.Describe(load));

        var r = Save(card);
        Assert.Contains(RoomUpdateText.Finished("Made-up Game"), r.Steps);
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))), "the disc is not the finished one after Save");
        Assert.False(File.Exists(Journal(card)));
        Assert.True(File.Exists(Idx(card)), "Save removed ONLINE.IDX");
        Assert.Equal(listed, File.ReadAllText(Idx(card), Encoding.ASCII));                       // still listed, the same line
        var after = CardEditSession.Load(card, 20261223);
        Assert.Null(after.PendingRoomUpdate);
        Assert.False(CardEditSession.HasChanges(after));
    }

    // a card that starts Aether from another menu: the update goes into the disc and the lists, the other menu's
    // /autoboot.iso and Aether's /aether/Aether.iso are the same files afterwards
    [SkippableFact]
    public void On_a_card_that_starts_Aether_from_another_menu_the_update_leaves_both_menus_as_they_were()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        MenuImages.Put(card, "autoboot.iso", MenuImages.Kai());
        MenuImages.Put(card, "aether/Aether.iso", MenuImages.Aether());
        var written = new DateTime(2021, 3, 4, 5, 6, 8, DateTimeKind.Utc);
        foreach (var f in new[] { "autoboot.iso", "aether/Aether.iso" }) File.SetLastWriteTimeUtc(Path.Combine(card, f), written);
        var run = RoomUpdates.Run(new CardFs(card), List(), _ => Program("b"));
        Assert.Equal(1, run.Updated);
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
        Assert.Contains(Folder + "/", File.ReadAllText(Idx(card), Encoding.ASCII));
        Assert.Equal(MenuImages.Kai(), File.ReadAllBytes(Path.Combine(card, "autoboot.iso")));
        Assert.Equal(MenuImages.Aether(), File.ReadAllBytes(Path.Combine(card, "aether", "Aether.iso")));
        foreach (var f in new[] { "autoboot.iso", "aether/Aether.iso" }) Assert.Equal(written, File.GetLastWriteTimeUtc(Path.Combine(card, f)));
        Assert.DoesNotContain(Directory.EnumerateFiles(card, "autoboot*"), f => Path.GetFileName(f) != "autoboot.iso");
        Assert.Equal(MenuMode.OtherMenu, MenuImage.Mode(card));
    }

    [SkippableFact]
    public void Every_game_is_updated_in_turn_and_the_lists_are_written_again()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        string second = "AetherOnlineGames/Second (Aether)", dir2 = Path.Combine(card, second.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(dir2);
        foreach (var f in Directory.GetFiles(Path.Combine(v.Dir!, "A")))
            if (Path.GetFileName(f) != "out.desc") File.Copy(f, Path.Combine(dir2, Path.GetFileName(f)));
        // the second disc was changed since it was made: it cannot take the update, the first still does
        byte[] changed = File.ReadAllBytes(Path.Combine(dir2, TrackName));
        var user = changed.AsSpan(30 * 2352 + 16, 2048).ToArray();
        user[100] ^= 1;
        VibeMenuCardManager.Core.Disc.Mode1Sector.Build(30, user).CopyTo(changed, 30 * 2352);
        File.WriteAllBytes(Path.Combine(dir2, TrackName), changed);
        // the card's lists as they were written before the update: ONLINE.MAN has the first disc's md5 as it was
        string md5 = Convert.ToHexStringLower(MD5.HashData(File.ReadAllBytes(Track(card))));
        string man = Path.Combine(card, "aether", OnlineManifest.Name);
        OnlineManifest.Write(card, null, DateTime.UtcNow, OnlineManifestTests.Games(("SBMADE", $"{MatchId:X8}", md5)));
        Assert.Contains(md5, File.ReadAllText(man));
        File.Delete(Idx(card));

        var said = new List<string>();
        var run = RoomUpdates.Run(new CardFs(card), List(), _ => Program("b"), (game, i, n) => said.Add(RoomUpdateText.Progress(game, i, n)));
        Assert.Equal(1, run.Updated);
        Assert.Equal(["Made-up Game"], run.Refused);
        Assert.Equal(["Updating the lobby in Made-up Game (1 of 2)...", "Updating the lobby in Made-up Game (2 of 2)..."], said);
        Assert.Equal(["AetherOnlineGames/Second (Aether)"], run.RefusedFolders);
        Assert.Contains(run.Log, l => l.Contains("changed outside its room program"));           // why, kept for a log, not for the player
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
        Assert.True(changed.AsSpan().SequenceEqual(File.ReadAllBytes(Path.Combine(dir2, TrackName))));
        // the lists were written again: the disc is listed, and no list still names the md5 it had before
        Assert.True(File.Exists(Idx(card)), "ONLINE.IDX was not written after the update");
        Assert.Contains(Folder + "/", File.ReadAllText(Idx(card), Encoding.ASCII));
        Assert.False(File.Exists(man) && File.ReadAllText(man).Contains(md5), "ONLINE.MAN still names the Track 01 the disc had before the update");
        // a game whose file is not on this computer is named, not updated
        using var t2 = new TempCard();
        var none = RoomUpdates.Run(new CardFs(Card(t2)), List(), _ => null);
        Assert.Equal(0, none.Updated);
        Assert.Equal(["Made-up Game"], none.Refused);
    }

    [SkippableFact]
    public void The_list_a_card_build_writes_finishes_a_cut_off_update_first()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        var before = OnlineIndex.Write(card);
        Assert.Single(before);
        CutOff(card, 9);
        Assert.Equal(before, OnlineIndex.Write(card));                                           // the disc is still listed
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
        Assert.False(File.Exists(Journal(card)));
    }

    [SkippableFact]
    public void A_journal_cut_short_or_of_a_disc_no_longer_on_the_card_is_cleared_and_changes_nothing()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        CutOff(card, 9);
        byte[] whole = File.ReadAllBytes(Journal(card)), half = File.ReadAllBytes(Track(card));
        // cut while it was written: nothing waits, and the resume clears it
        File.WriteAllBytes(Journal(card), whole[..(whole.Length / 2)]);
        Assert.Null(RoomUpdates.Pending(card));
        Assert.Null(RoomUpdates.ResumePending(new CardFs(card)));
        Assert.False(File.Exists(Journal(card)));
        Assert.True(half.AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
        // the disc's folder gone from the card: said, cleared
        File.WriteAllBytes(Journal(card), whole);
        Directory.Delete(Path.GetDirectoryName(Track(card))!, true);
        Assert.Contains("no longer on the card", RoomUpdates.ResumePending(new CardFs(card)));
        Assert.False(File.Exists(Journal(card)));
        Assert.Null(RoomUpdates.ResumePending(new CardFs(card)));                                // and nothing waits now
    }

    [SkippableFact]
    public void An_update_of_another_disc_finishes_the_cut_off_one_first()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        string second = "AetherOnlineGames/Second (Aether)", dir2 = Path.Combine(card, second.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(dir2);
        foreach (var f in Directory.GetFiles(Path.Combine(v.Dir!, "A")))
            if (Path.GetFileName(f) != "out.desc") File.Copy(f, Path.Combine(dir2, Path.GetFileName(f)));
        var forSecond = RoomUpdates.Find(List(), card).Single(u => u.Folder == second);
        CutOff(card, 9);
        Assert.True(RoomUpdates.Update(new CardFs(card), forSecond, Program("b")));
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))), "the cut-off disc was not finished first");
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Path.Combine(dir2, TrackName))));
        Assert.False(File.Exists(Journal(card)));
    }

    [SkippableFact]
    public void A_cut_off_updates_journal_never_reaches_another_disc_and_another_file_in_its_place_holds_no_other_update_up()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        string second = "AetherOnlineGames/Second (Aether)", dir2 = Path.Combine(card, second.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(dir2);
        foreach (var f in Directory.GetFiles(Path.Combine(v.Dir!, "A")))
            if (Path.GetFileName(f) != "out.desc") File.Copy(f, Path.Combine(dir2, Path.GetFileName(f)));
        var forSecond = RoomUpdates.Find(List(), card).Single(u => u.Folder == second);
        CutOff(card, 9);
        // the cut-off disc's file is another one now (another size): its journal is not written to it
        byte[] other = [.. File.ReadAllBytes(Track(card)), .. new byte[2352]];
        File.WriteAllBytes(Track(card), other);
        // and the journal of one disc is never taken for another's, whoever calls
        var kept = File.ReadAllBytes(Journal(card));
        var direct = Assert.Throws<RoomDiscException>(() => RoomDisc.Update(Path.Combine(dir2, TrackName), Program("b"), Journal(card), null, second));
        Assert.Contains("has to be finished first", direct.Message);
        Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(Path.Combine(dir2, TrackName))));
        // finishing: the other file is left alone, the game is named once, and what was kept is set aside whole
        Assert.Equal(RoomUpdateText.Refused("Made-up Game"), RoomUpdates.ResumePending(new CardFs(card)));
        Assert.False(File.Exists(Journal(card)));
        Assert.True(kept.AsSpan().SequenceEqual(File.ReadAllBytes(Path.Combine(card, "aether", "ROOM.OLD"))));
        Assert.True(other.AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
        Assert.Null(RoomUpdates.ResumePending(new CardFs(card)));
        // so the second disc's update is no longer held up
        Assert.True(RoomUpdates.Update(new CardFs(card), forSecond, Program("b")));
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Path.Combine(dir2, TrackName))));
        Assert.True(other.AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
    }

    // ---- the feed's entries (online/tools/mkrooms.py's list) ----

    string Hex(string name, Func<DiscIds, uint> f) => f(Ids(name)).ToString("X8");

    /// <summary>A feed with the made-up game (its patch is not fetched here: the game is noted and left out of Games, its
    /// rows still say which program is newest) and the room programs' list.</summary>
    string Feed(string? programs = null, string? rooms = null, string file = "rooms/room-b.bin", string? sha = null, string? id = null)
    {
        byte[] b = Program("b");
        rooms ??= $"[{{\"id\":\"{RoomId("A"):X8}\",\"game\":\"v0.1\",\"data\":\"{Hex("A", i => i.DataCrc)}\",\"build\":\"{Hex("A", i => i.WholeCrc)}\",\"state\":\"fine\"}}," +
                  $"{{\"id\":\"{RoomId("B"):X8}\",\"game\":\"v0.1\",\"data\":\"{Hex("B", i => i.DataCrc)}\",\"build\":\"{Hex("B", i => i.WholeCrc)}\",\"state\":\"newest\"}}]";
        programs ??= $"[{{\"id\":\"{id ?? RoomId("B").ToString("X8")}\",\"version\":\"1.2\",\"file\":\"{file}\",\"sha256\":\"{sha ?? Convert.ToHexStringLower(SHA256.HashData(b))}\"}}]";
        return "{\"format\":1,\"room_programs\":" + programs + ",\"games\":[{\"disc\":\"SBMADE\",\"title\":\"MADE-UP GAME\",\"display_name\":\"Made-up Game (Aether)\"," +
               $"\"match_id\":\"{MatchId:X8}\",\"seats\":4,\"min_players\":2,\"players_per_saturn\":1,\"aether_ready\":true,\"aether_compat\":2," +
               "\"source\":{\"release\":\"Made-up Game (USA)\",\"tracks\":[{\"track\":1,\"md5\":\"" + new string('a', 32) + "\",\"size\":2352}]}," +
               "\"target\":{\"track01_md5\":\"" + new string('b', 32) + "\",\"bps\":\"patches/SBMADE.bps\",\"bps_sha256\":\"" + new string('c', 64) + "\"}," +
               "\"hardware\":\"untested\",\"version\":\"v0.1\",\"changes\":\"First.\",\"rooms\":" + rooms + "}]}";
    }

    static FakeHttp Web(string feed, byte[] program) => new(r => r.RequestUri!.ToString() switch
    {
        AetherFeed.Url => new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(feed) },
        "https://raw.githubusercontent.com/likeagfeld/Aether/AO/online/aether/rooms/room-b.bin" => new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(program) },
        _ => new HttpResponseMessage(HttpStatusCode.NotFound),
    });

    [SkippableFact]
    public async Task The_feeds_room_programs_and_a_games_rows_are_read_and_the_newest_program_is_fetched_checked_and_kept()
    {
        NeedsDiscs();
        byte[] b = Program("b");
        var parsed = AetherFeed.Parse(Feed())!;
        Assert.Equal(new RoomProgram(RoomId("B"), "1.2", "rooms/room-b.bin", Convert.ToHexStringLower(SHA256.HashData(b))), Assert.Single(parsed.RoomPrograms!));
        Assert.Equal(new[] { Row("A", "fine"), Row("B", "newest") }, Assert.Single(parsed.Offered).Rooms);
        // rows that do not read (mkrooms.py feed_problems' cases): the game stays, with no rows and a note
        string one = $"{{\"id\":\"{RoomId("B"):X8}\",\"game\":\"v0.1\",\"data\":\"{Hex("B", i => i.DataCrc)}\",\"build\":\"{Hex("B", i => i.WholeCrc)}\",\"state\":\"newest\"}}";
        foreach (string bad in new[] { "[]", "7", "[" + one + "," + one + "]", "[" + one.Replace("newest", "fine") + "]", "[" + one.Replace("newest", "best") + "]",
                                       "[" + one.Replace("\"data\":\"" + Hex("B", i => i.DataCrc), "\"data\":\"00000000") + "]", "[" + one.Replace("v0.1", "") + "]" })
        {
            var p = AetherFeed.Parse(Feed(rooms: bad))!;
            Assert.True(Assert.Single(p.Offered).Rooms == null && p.Notes.Any(n => n.Contains("room programs' rows do not read")), bad);
        }
        foreach (string bad in new[] { Feed(sha: "abc"), Feed(id: "31b44adc"), Feed(file: "") })
            Assert.True(AetherFeed.Parse(bad)!.RoomPrograms!.Count == 0 && AetherFeed.Parse(bad)!.Notes.Any(n => n.StartsWith("room program", StringComparison.Ordinal)), bad);
        Assert.Empty(AetherFeed.Parse("{\"format\":1,\"games\":[]}")!.RoomPrograms!);          // a feed without the list: none, no note
        Assert.Empty(AetherFeed.Parse("{\"format\":1,\"games\":[]}")!.Notes);

        using var t = new TempCard();
        var got = await AetherFeed.LoadAsync(new HttpClient(Web(Feed(), b)), t.Dir);
        var room = Assert.Single(got.RoomPrograms);
        Assert.Equal(RoomId("B"), room.Id);
        Assert.Equal(b, AetherFeed.KeptRoom(t.Dir, room));
        Assert.Equal(RoomId("B"), Assert.Single(AetherFeed.LoadKept(t.Dir).RoomPrograms).Id);    // offline: the kept feed and file
        Assert.True(AetherFeed.LoadKept(t.Dir).Any, "a kept list with a game's rows and no patch on this computer counts as empty at the start");
        Assert.False(new OnlineGames { Games = [], Origin = "none" }.Any);
        // the game's own patch could not be fetched here, so it cannot be made: its disc on a card is updated all the same
        Assert.Empty(got.Games);
        Assert.Equal((MatchId, "Made-up Game (Aether)"), (Assert.Single(got.RoomGames).MatchId, got.RoomGames[0].Title));
        using var withDisc = new TempCard();
        Assert.Equal(RoomId("B"), Assert.Single(RoomUpdates.Find(got.WithSwitchboard(), Card(withDisc))).Newest.Id);
        // not offered, with the reason: a file that is not the feed's, an id that is not the file's, a file outside the
        // feed's folder, a file that is no room program, a newest row whose program the list does not have
        byte[] junk = new byte[6000];
        foreach (var (feed, file, why) in new[]
        {
            (Feed(), Program("a"), "sha256 is not the feed's"),
            (Feed(id: "0BADF00D", rooms: "[" + one.Replace(RoomId("B").ToString("X8"), "0BADF00D") + "]"), b, "not the program its id names"),
            (Feed(file: "../room-b.bin"), b, "could not be fetched"),
            (Feed(sha: Convert.ToHexStringLower(SHA256.HashData(junk)), id: RoomDisc.ProgramId(junk).ToString("X8"),
                  rooms: "[" + one.Replace(RoomId("B").ToString("X8"), RoomDisc.ProgramId(junk).ToString("X8")) + "]"), junk, "not a room program"),
            (Feed(programs: "[]"), b, "not in the feed's room_programs"),
        })
        {
            using var d = new TempCard();
            var o = await AetherFeed.LoadAsync(new HttpClient(Web(feed, file)), d.Dir);
            Assert.True(o.RoomPrograms.Count == 0 && o.Notes.Any(n => n.StartsWith("room program", StringComparison.Ordinal) && n.Contains(why)), why + " | " + string.Join(" | ", o.Notes));
        }
    }

    // ---- the safety points of the review (W:\aether_notes\roomupd REPORT F3, F5, N4) ----

    string Body(string name) => v.Info.GetProperty(name).GetProperty("body_md5").GetString()!;

    [SkippableFact]
    public void A_rows_body_md5_is_read_from_a_list_that_has_it_and_a_list_without_it_reads_as_before()
    {
        NeedsDiscs();
        string row = $"{{\"id\":\"{RoomId("B"):X8}\",\"game\":\"v0.1\",\"data\":\"{Hex("B", i => i.DataCrc)}\",\"build\":\"{Hex("B", i => i.WholeCrc)}\",\"state\":\"newest\"";
        var with = AetherFeed.Parse(Feed(rooms: "[" + row + ",\"body\":\"" + Body("B").ToUpperInvariant() + "\"}]"))!;
        Assert.Equal(Body("B"), Assert.Single(Assert.Single(with.Offered).Rooms!).Body);
        Assert.Null(Assert.Single(Assert.Single(AetherFeed.Parse(Feed(rooms: "[" + row + "}]"))!.Offered).Rooms!).Body);
        foreach (string bad in new[] { "\"abc\"", "7", "\"" + new string('g', 32) + "\"", "null" })
        {
            var p = AetherFeed.Parse(Feed(rooms: "[" + row + ",\"body\":" + bad + "}]"))!;
            Assert.True(Assert.Single(p.Offered).Rooms == null && p.Notes.Any(n => n.Contains("room programs' rows do not read")), bad);
        }
    }

    [SkippableFact]
    public void A_disc_whose_body_is_not_the_lists_is_never_offered_and_never_written()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Assert.Equal(Body("A"), Body("B"));                                     // a room update leaves the body as it was
        string other = new('5', 32);
        // offered with the list's body; not offered when the list's body is not what the stamp says, or the newest
        // row is another build of the game
        Assert.Single(RoomUpdates.Find(List(Row("A", "fine") with { Body = Body("A") }, Row("B", "newest") with { Body = Body("A") }), card));
        Assert.Empty(RoomUpdates.Find(List(Row("A", "fine") with { Body = other }, Row("B", "newest") with { Body = other }), card));
        Assert.Empty(RoomUpdates.Find(List(Row("A", "fine") with { Body = Body("A") }, Row("B", "newest") with { Body = other }), card));
        // the write computes the body from Track 01 and compares it with the list's: an offer that names another body
        // (whatever the stamp says) is refused, nothing written, no journal
        var wrong = Offered(card) with { Now = Row("A", "fine") with { Body = other } };
        var e = Assert.Throws<RoomDiscException>(() => RoomUpdates.Update(new CardFs(card), wrong, Program("b")));
        Assert.Contains("not the one the games list names", e.Message);
        Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
        Assert.False(File.Exists(Journal(card)));
        // and with the disc's own body it goes in
        Assert.True(RoomUpdates.Update(new CardFs(card), Offered(card) with { Now = Row("A", "fine") with { Body = Body("A") } }, Program("b")));
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
    }

    [SkippableFact]
    public void An_update_whose_sectors_do_not_read_back_as_written_is_not_finished_and_the_next_save_writes_it_again()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        // every sector is in and flushed; one then reads back wrong (a card that lost a write)
        var room = RoomDisc.ReadRoom(Disc("A"));
        var e = Assert.Throws<IOException>(() => RoomUpdates.Update(new CardFs(card), Offered(card), Program("b"), n =>
        {
            if (n != 0) return;
            using var f = new FileStream(Track(card), FileMode.Open, FileAccess.Write, FileShare.Read);
            f.Position = (long)(room.Lba + 3) * 2352 + 100;
            f.WriteByte(0xEE);
        }));
        Assert.Contains("did not read back", e.Message);
        Assert.True(File.Exists(Journal(card)), "the journal went although the disc is not as it was written");
        Assert.Equal(Folder, RoomUpdates.Pending(card));
        Assert.Contains("Made-up Game updated", Save(card).Steps);
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
        Assert.False(File.Exists(Journal(card)));
    }

    [SkippableFact]
    public void The_md5_kept_for_an_updated_disc_is_read_again_even_when_its_size_and_time_are_the_same()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        string before = Convert.ToHexStringLower(MD5.HashData(Disc("A"))), after = Convert.ToHexStringLower(MD5.HashData(Disc("B")));
        string man = Path.Combine(card, "aether", OnlineManifest.Name), cache = Path.Combine(card, "aether", OnlineManifest.CacheName);
        OnlineManifest.Write(card, null, DateTime.UtcNow, OnlineManifestTests.Games(("SBMADE", $"{MatchId:X8}", before)));
        Assert.Contains(before, File.ReadAllText(cache));
        var time = File.GetLastWriteTimeUtc(Track(card));
        Assert.True(RoomUpdates.Update(new CardFs(card), Offered(card), Program("b")));
        File.SetLastWriteTimeUtc(Track(card), time);                            // a card whose clock did not move: same size, same time
        Assert.DoesNotContain(before, File.Exists(cache) ? File.ReadAllText(cache) : "");
        OnlineManifest.Write(card, null, DateTime.UtcNow, OnlineManifestTests.Games(("SBMADE", $"{MatchId:X8}", after)));
        Assert.Contains(after, File.ReadAllText(man));
        Assert.DoesNotContain(before, File.ReadAllText(man));
        // a cut-off update forgets it too, when it is finished
        using var t2 = new TempCard();
        string card2 = Card(t2);
        OnlineManifest.Write(card2, null, DateTime.UtcNow, OnlineManifestTests.Games(("SBMADE", $"{MatchId:X8}", before)));
        CutOff(card2, 9);
        Assert.Contains(before, File.ReadAllText(Path.Combine(card2, "aether", OnlineManifest.CacheName)));
        Assert.NotNull(RoomUpdates.ResumePending(new CardFs(card2)));
        string kept = Path.Combine(card2, "aether", OnlineManifest.CacheName);
        Assert.DoesNotContain(before, File.Exists(kept) ? File.ReadAllText(kept) : "");
    }

    // ---- the tick box at Save changes: "Update the lobby on N discs" (user decision 2026-12-23) ----

    /// <summary>A second disc in its own folder, changed since it was made (a byte of another file on it).</summary>
    string Changed(string card)
    {
        string second = "AetherOnlineGames/Second (Aether)", dir2 = Path.Combine(card, second.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(dir2);
        foreach (var f in Directory.GetFiles(Path.Combine(v.Dir!, "A")))
            if (Path.GetFileName(f) != "out.desc") File.Copy(f, Path.Combine(dir2, Path.GetFileName(f)));
        byte[] changed = File.ReadAllBytes(Path.Combine(dir2, TrackName));
        var user = changed.AsSpan(30 * 2352 + 16, 2048).ToArray();
        user[100] ^= 1;
        VibeMenuCardManager.Core.Disc.Mode1Sector.Build(30, user).CopyTo(changed, 30 * 2352);
        File.WriteAllBytes(Path.Combine(dir2, TrackName), changed);
        return second;
    }

    /// <summary>The card as the window holds it once the games list is there: the discs that can take the update found.</summary>
    CardLoad Loaded(string card)
    {
        var load = CardEditSession.Load(card, 20261223);
        load.LobbyUpdates = RoomUpdates.Find(List(), card);
        return load;
    }

    ApplyReport SaveWith(string card, CardLoad load, Func<RoomProgram, byte[]?>? file = null) =>
        CardEditSession.Apply(new CardFs(card), load, 20261223, null, CancellationToken.None, onlineGames: List(), roomFile: file ?? (_ => Program("b")));

    [SkippableFact]
    public void Save_changes_updates_the_lobby_with_the_box_ticked_which_it_is_by_default()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);                                                             // the card as a save leaves it: nothing else to do
        var load = Loaded(card);
        Assert.True(load.UpdateLobby, "the box is not ticked by default");
        Assert.Equal(1, CardEditSession.LobbyToUpdate(load));
        Assert.True(CardEditSession.HasChanges(load), "Save changes is not offered for the lobby update alone");
        Assert.Contains("update the lobby on 1 online disc: Made-up Game", CardEditSession.Describe(load));     // which game, not only how many
        var said = new List<string>();
        var report = CardEditSession.Apply(new CardFs(card), load, 20261223, said.Add, CancellationToken.None, onlineGames: List(), roomFile: _ => Program("b"));
        Assert.Contains("lobby updated on 1 disc", report.Steps);
        Assert.Contains("Updating the lobby in Made-up Game (1 of 1)...", said);
        Assert.Equal(1, report.Lobby!.Updated);
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))), "not the disc the disc tool writes");
        Assert.False(File.Exists(Journal(card)));
        Assert.Contains(Folder + "/", File.ReadAllText(Idx(card), Encoding.ASCII));
        // nothing left: the next card open offers no save for it
        Assert.False(CardEditSession.HasChanges(Loaded(card)));
    }

    [SkippableFact]
    public void With_the_box_unticked_Save_changes_leaves_every_disc_as_it_is()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        var load = Loaded(card);
        load.UpdateLobby = false;
        Assert.Equal(0, CardEditSession.LobbyToUpdate(load));
        Assert.False(CardEditSession.HasChanges(load), "Save changes is offered though the box is unticked and nothing else changed");
        Assert.DoesNotContain(CardEditSession.Describe(load), l => l.Contains("lobby"));
        load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
        var report = SaveWith(card, load);
        Assert.Null(report.Lobby);
        Assert.DoesNotContain(report.Steps, l => l.Contains("lobby"));
        Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
        // and a save without a games list or a place for the lobby's file (the command line) updates nothing either
        var again = Loaded(card);
        Assert.Null(CardEditSession.Apply(new CardFs(card), again, 20261223, null, CancellationToken.None).Lobby);
        Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
    }

    [SkippableFact]
    public void A_disc_that_cannot_take_it_fails_neither_the_save_nor_the_other_discs_and_is_not_counted_again()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        string second = Changed(card);
        Save(card);
        var load = Loaded(card);
        Assert.Equal(2, CardEditSession.LobbyToUpdate(load));
        Assert.Contains("update the lobby on 2 online discs: Made-up Game, Made-up Game", CardEditSession.Describe(load));
        // many games: the first eight by name, then how many more
        var many = Loaded(card);
        many.LobbyUpdates = [.. Enumerable.Range(1, 11).Select(i => many.LobbyUpdates[0] with { Folder = $"AetherOnlineGames/Game {i} (Aether)", Title = $"Game {i}" })];
        Assert.Contains("update the lobby on 11 online discs: Game 1, Game 2, Game 3, Game 4, Game 5, Game 6, Game 7, Game 8, and 3 more", CardEditSession.Describe(many));
        var row = load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso");
        bool favorite = row.Favorite ^= true;
        var report = SaveWith(card, load);
        Assert.Equal(["lobby updated on 1 disc", "Made-up Game could not be updated. Make it again from your game image."], report.Steps.TakeLast(2));
        Assert.Equal([second], report.Lobby!.RefusedFolders);
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
        Assert.Equal(favorite, CardEditSession.Load(card, 20261223).Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite);     // the player's own change is saved
        // the refused disc, once it is known as one: not counted, no save offered for it, not tried again
        var next = Loaded(card);
        Assert.Equal(1, CardEditSession.LobbyToUpdate(next));
        next.LobbyRefused = [second];
        Assert.Equal(0, CardEditSession.LobbyToUpdate(next));
        Assert.False(CardEditSession.HasChanges(next));
    }

    [SkippableFact]
    public void A_lobby_update_that_stops_part_way_never_undoes_what_the_save_wrote()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        var load = Loaded(card);
        var row = load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso");
        bool favorite = row.Favorite ^= true;
        var report = SaveWith(card, load, _ => throw new IOException("the card was pulled"));
        Assert.True(report.Lobby!.Stopped);
        // nothing waits to be finished here (no disc was written to), and the line does not say that anything does
        Assert.False(File.Exists(Journal(card)));
        Assert.Equal("The lobby update stopped before it was done. Click Save changes again.", report.Steps[^1]);
        Assert.Empty(report.Stranded);
        Assert.Equal(favorite, CardEditSession.Load(card, 20261223).Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite);
        Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
        // whatever goes wrong in it, not only the card: the save that was made stays made
        var odd = Loaded(card);
        bool again = odd.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
        Assert.True(SaveWith(card, odd, _ => throw new InvalidOperationException("anything at all")).Lobby!.Stopped);
        Assert.Equal(again, CardEditSession.Load(card, 20261223).Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite);
        // the lobby updates come after everything else: a save that is cancelled or fails never reaches them
        var cancelled = Loaded(card);
        cancelled.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
        using var cts = new CancellationTokenSource();
        cts.Cancel();
        Assert.Throws<OperationCanceledException>(() => CardEditSession.Apply(new CardFs(card), cancelled, 20261223, null, cts.Token, onlineGames: List(), roomFile: _ => Program("b")));
        Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
    }

    // ---- a Track 01 that cannot be written: read-only, or open in another program (the review's D1) ----

    [SkippableTheory]
    [InlineData(true)]      // the file has its Read-only box ticked (a disc copied by hand keeps it)
    [InlineData(false)]     // another program has the file open (an emulator, a scanner)
    public void A_disc_file_that_cannot_be_written_is_named_left_alone_and_blocks_no_save(bool readOnly)
    {
        NeedsDiscs();
        Skip.IfNot(readOnly || OperatingSystem.IsWindows(), "a file another program holds open refuses a writer on Windows only");
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        FileStream? held = null;
        if (readOnly) File.SetAttributes(Track(card), File.GetAttributes(Track(card)) | FileAttributes.ReadOnly);
        else held = new FileStream(Track(card), FileMode.Open, FileAccess.Read, FileShare.Read);
        try
        {
            var load = Loaded(card);
            var row = load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso");
            bool favorite = row.Favorite ^= true;
            var report = SaveWith(card, load);
            Assert.False(File.Exists(Journal(card)), "a journal was left for a disc nothing was written to");
            string why = readOnly ? "read-only" : "open in another program";
            Assert.Contains(report.Steps, l => l.StartsWith("Made-up Game was not updated", StringComparison.Ordinal) && l.Contains(why) && l.EndsWith("then save again.", StringComparison.Ordinal));
            Assert.DoesNotContain(report.Steps, l => l.Contains("Make it again") || l.Contains("stopped"));
            Assert.Empty(report.Lobby!.RefusedFolders);                         // not given up: the next save tries it again
            Assert.Equal(favorite, CardEditSession.Load(card, 20261223).Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite);
            // every later save saves
            var next = Loaded(card);
            Assert.Equal(1, CardEditSession.LobbyToUpdate(next));
            bool second = next.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
            SaveWith(card, next);
            Assert.Equal(second, CardEditSession.Load(card, 20261223).Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite);
            Assert.False(File.Exists(Journal(card)));
            // and the box the player ticked on the file is theirs: never cleared for them
            if (readOnly) Assert.True((File.GetAttributes(Track(card)) & FileAttributes.ReadOnly) != 0, "the file's Read-only box was cleared");
        }
        finally
        {
            held?.Dispose();
            File.SetAttributes(Track(card), FileAttributes.Normal);
        }
        Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))), "the disc was written to");
        // freed, the next save updates it
        Assert.Contains("lobby updated on 1 disc", SaveWith(card, Loaded(card)).Steps);
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
    }

    [SkippableFact]
    public void A_cut_off_update_whose_file_cannot_be_written_waits_and_the_rest_of_the_save_goes_on()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        CutOff(card, 9);
        byte[] half = File.ReadAllBytes(Track(card));
        File.SetAttributes(Track(card), File.GetAttributes(Track(card)) | FileAttributes.ReadOnly);
        try
        {
            var load = Loaded(card);
            var row = load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso");
            bool favorite = row.Favorite ^= true;
            var report = SaveWith(card, load);                                  // it used to stop here, at every save
            Assert.Contains(report.Steps, l => l.StartsWith("Made-up Game's update is not finished", StringComparison.Ordinal) && l.Contains("read-only") && l.EndsWith("then save again.", StringComparison.Ordinal));
            Assert.True(File.Exists(Journal(card)), "the journal of an unfinished update was removed");
            Assert.Equal(favorite, CardEditSession.Load(card, 20261223).Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite);
            Assert.True(half.AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))), "the disc was written to");
            Assert.True((File.GetAttributes(Track(card)) & FileAttributes.ReadOnly) != 0, "the file's Read-only box was cleared");
        }
        finally { File.SetAttributes(Track(card), FileAttributes.Normal); }
        // freed, the next save finishes it
        Assert.Contains(RoomUpdateText.Finished("Made-up Game"), Save(card).Steps);
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
        Assert.False(File.Exists(Journal(card)));
    }

    // ---- "Update available" after a lobby update in place (the review's S6: the md5 compares) ----

    OnlineGame Made(string md5) => new(MatchId, "MADE-UP GAME", [], 4, 2, 1, "patch", "SBMADE", [], [], TargetMd5: md5, Disc: "SBMADE", Version: "v0.1", Changes: "First.");

    [SkippableFact]
    public void A_disc_whose_lobby_was_updated_in_place_shows_no_update_although_its_md5_is_no_longer_the_feeds()
    {
        NeedsDiscs();
        string made = Convert.ToHexStringLower(MD5.HashData(Disc("A")));        // the feed's target: the disc as it is made from the game's image
        OnlineGames Feed(params RoomRow[] rows) => new() { Games = [Made(made)], Origin = "test", RoomPrograms = [ProgramB], RoomGames = List(rows).RoomGames };
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        string after = Convert.ToHexStringLower(MD5.HashData(Disc("B"))), man = Path.Combine(card, "aether", OnlineManifest.Name);
        OnlineManifest.Write(card, null, DateTime.UtcNow, OnlineManifestTests.Games(("SBMADE", $"{MatchId:X8}", made)));
        Assert.Empty(OnlineUpdates.Find(Feed(), card));                         // as made: the feed's md5
        Assert.True(RoomUpdates.Update(new CardFs(card), Offered(card), Program("b")));
        OnlineManifest.Write(card, null, DateTime.UtcNow, OnlineManifestTests.Games(("SBMADE", $"{MatchId:X8}", after)));   // the lists after it, as a run writes them
        Assert.Contains(after, File.ReadAllText(man));
        var plain = new OnlineGames { Games = [Made(made)], Origin = "test" };  // a list without the game's rows
        foreach (bool byManifest in new[] { true, false })
        {
            if (!byManifest) File.Delete(man);                                  // then the md5 is ONLINE.MD5's
            // by md5 alone it is "Update available", for ever
            Assert.Single(OnlineUpdates.Find(plain, card));
            Assert.False(OnlineUpdates.Check(Made(made), card).UpToDate);
            // its own stamp is the game's newest row: no update, on the badge and in Make's check
            Assert.Empty(OnlineUpdates.Find(Feed(), card));
            Assert.Equal((null, true), OnlineUpdates.Check(Made(made), card, Feed().RoomGames));
        }
        // a stamp that is a row of the game but not its newest, or a newest row with another body: still an update
        Assert.Single(OnlineUpdates.Find(Feed(Row("B", "fine"), Row("A", "newest") with { Build = 0x0BADF00D }), card));
        Assert.Single(OnlineUpdates.Find(Feed(Row("A", "fine"), Row("B", "newest") with { Body = new string('5', 32) }), card));
        Assert.Empty(OnlineUpdates.Find(Feed(Row("A", "fine"), Row("B", "newest") with { Body = Body("B") }), card));
    }

    // ---- the card stops responding in a lobby update: what the line may say, and the way out ----

    const string Second = "AetherOnlineGames/Second (Aether)";

    /// <summary>The card with a second copy of disc A beside the first, saved once.</summary>
    string TwoDiscs(TempCard t)
    {
        string card = Card(t), dir2 = Path.Combine(card, Second.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(dir2);
        foreach (var f in Directory.GetFiles(Path.Combine(v.Dir!, "A")))
            if (Path.GetFileName(f) != "out.desc") File.Copy(f, Path.Combine(dir2, Path.GetFileName(f)));
        Save(card);
        return card;
    }

    // A disc being written is, for a while, neither the old one nor the new one. ROOM.UPD keeps its old sectors too, so
    // when the card stops in an update the disc is put back to the old one before anything is said, and "Your discs
    // are unchanged" is true.
    [SkippableTheory]
    [InlineData(-2)]        // before anything of the disc is read
    [InlineData(-1)]        // what is to be written is kept on the card, no sector written yet
    [InlineData(1)]         // the stamp cleared
    [InlineData(2)]
    [InlineData(9)]
    [InlineData(17)]        // all but the stamp
    [InlineData(0)]         // every sector in, not yet read back
    public void When_the_card_stops_in_a_lobby_update_the_disc_is_put_back_and_the_line_says_unchanged(int step)
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = TwoDiscs(t);
        string[] tracks = [Track(card), Path.Combine(card, Second.Replace('/', Path.DirectorySeparatorChar), TrackName)];
        string listed = File.ReadAllText(Idx(card), Encoding.ASCII);
        var run = step == -2
            ? RoomUpdates.Run(new CardFs(card), List(), _ => throw new IOException("the card was pulled"))
            : RoomUpdates.Run(new CardFs(card), List(), _ => Program("b"), null, null, n => { if (n == step) throw new IOException("the card was pulled"); });
        Assert.True(run.Stopped, "the run did not stop");
        Assert.Equal(0, run.Updated);
        Assert.All(tracks, f => Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(f)), "a disc is not the old one, byte for byte"));
        Assert.False(File.Exists(Journal(card)), "ROOM.UPD is still there after the disc was put back");
        Assert.Null(run.Unfinished);
        string line = RoomUpdateText.StoppedLine(run.Updated, run.Unfinished);
        Assert.Equal("The card stopped responding. Your discs are unchanged. Check the card and try again.", line);
        Assert.DoesNotContain("pulled", line + string.Join("\n", RoomUpdates.Lines(run)));        // the raw error: the log only
        Assert.Equal(listed, File.ReadAllText(Idx(card), Encoding.ASCII));
        // both discs are offered the update again, and "Try again" on a card that answers gives both the new lobby
        var load = Loaded(card);
        Assert.Null(load.PendingRoomUpdate);
        Assert.Equal(2, CardEditSession.LobbyToUpdate(load));
        Assert.Contains("lobby updated on 2 discs", SaveWith(card, load).Steps);
        Assert.All(tracks, f => Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(f)), "a disc is not the finished one"));
        Assert.False(File.Exists(Journal(card)));
    }

    // Only a card that takes no write at all leaves a disc that is neither: the put-back stops too. Then the line names
    // the game and never says "unchanged" of it, ROOM.UPD is kept as it is, and whichever save comes next ends with the
    // disc wholly new (it finishes the update) or, with lobby updates skipped, wholly old (it puts the disc back).
    [SkippableTheory]
    [InlineData(-1)]
    [InlineData(9)]
    [InlineData(0)]
    public void When_the_put_back_stops_too_the_line_names_the_game_and_the_next_save_leaves_the_disc_wholly_old_or_wholly_new(int step)
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        int sectors = RoomDisc.Plan(Disc("A"), Program("b"))!.Count;
        foreach (int back in Enumerable.Range(1, sectors).Append(0))
            foreach (bool skip in new[] { false, true })
            {
                string at = $"update cut {step}, put-back cut {back}, {(skip ? "skipped" : "tried again")}";
                File.WriteAllBytes(Track(card), Disc("A"));
                Assert.False(File.Exists(Journal(card)), at);
                RoomUpdates.PutBackHookForTests.Value = n => { if (n == back) throw new IOException("the device is not ready"); };
                RoomRun run;
                try { run = RoomUpdates.Run(new CardFs(card), List(), _ => Program("b"), null, null, n => { if (n == step) throw new IOException("the card was pulled"); }); }
                finally { RoomUpdates.PutBackHookForTests.Value = null; }
                Assert.True(run.Stopped, at);
                Assert.Equal("Made-up Game", run.Unfinished);
                string line = RoomUpdateText.StoppedLine(run.Updated, run.Unfinished);
                Assert.Equal("The card stopped responding. Made-up Game's update did not finish, and Made-up Game will not start until it does. " +
                             "Your other discs are unchanged. Check the card and try again.", line);
                Assert.DoesNotContain("not ready", line + string.Join("\n", RoomUpdates.Lines(run)));
                Assert.True(File.Exists(Journal(card)), at + ": nothing is kept to finish the update or to put the disc back with");
                Assert.Equal(Folder, RoomUpdates.Pending(card));
                var load = Loaded(card);
                load.SkipLobby = skip;
                load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
                var report = SaveWith(card, load);
                Assert.False(File.Exists(Journal(card)), at + ": ROOM.UPD is still there after a save that went through");
                Assert.True(Disc(skip ? "A" : "B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))), at + ": the disc is not wholly " + (skip ? "the old one" : "the new one"));
                Assert.Contains(skip ? "Made-up Game is as it was before its update" : "Made-up Game updated", report.Steps);
            }
    }

    // An update that an earlier session left unfinished, and a card that stops again while it is finished: put back too.
    [SkippableFact]
    public void A_card_that_stops_while_an_earlier_update_is_finished_gets_that_disc_put_back()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = TwoDiscs(t);
        string[] tracks = [Track(card), Path.Combine(card, Second.Replace('/', Path.DirectorySeparatorChar), TrackName)];
        CutOff(card, 9);
        RoomUpdates.ResumeHookForTests.Value = n => { if (n == 3) throw new IOException("the device is not ready"); };
        try
        {
            // the lobby step by itself (the other disc is offered, so it is reached)
            var run = RoomUpdates.Run(new CardFs(card), List(), _ => Program("b"));
            Assert.True(run.Stopped);
            Assert.Null(run.Unfinished);
            Assert.Equal(0, run.Updated);
            Assert.All(tracks, f => Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(f)), "a disc is not the old one"));
            Assert.False(File.Exists(Journal(card)));
            // and when the put-back stops as well: the game is named
            CutOff(card, 9);
            RoomUpdates.PutBackHookForTests.Value = n => { if (n == 2) throw new IOException("the device is not ready"); };
            run = RoomUpdates.Run(new CardFs(card), List(), _ => Program("b"));
            Assert.True(run.Stopped);
            Assert.Equal("Made-up Game", run.Unfinished);
            Assert.True(File.Exists(Journal(card)));
        }
        finally { RoomUpdates.ResumeHookForTests.Value = null; RoomUpdates.PutBackHookForTests.Value = null; }
        // whatever ends the run while a disc is written, not only the card: put back as well, and the save stays made
        Assert.Contains(RoomUpdateText.Finished("Made-up Game"), Save(card).Steps);
        File.WriteAllBytes(tracks[0], Disc("A"));
        var odd = RoomUpdates.RunWithSave(new CardFs(card), List(), _ => Program("b"), null, null, n => { if (n == 9) throw new InvalidOperationException("anything at all"); });
        Assert.True(odd.Stopped);
        Assert.Null(odd.Unfinished);
        Assert.All(tracks, f => Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(f)), "a disc is not the old one"));
        Assert.False(File.Exists(Journal(card)));
    }

    [SkippableFact]
    public void Discs_updated_before_the_card_stopped_are_counted_and_the_line_says_so()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = TwoDiscs(t);
        int asked = 0;
        var run = RoomUpdates.Run(new CardFs(card), List(), _ => ++asked == 1 ? Program("b") : throw new IOException("the card was pulled"));
        Assert.True(run.Stopped);
        Assert.Equal(1, run.Updated);
        Assert.Null(run.Unfinished);
        Assert.Equal("The card stopped responding. The lobby was updated on 1 disc; your other discs are unchanged. Check the card and try again.",
                     RoomUpdateText.StoppedLine(run.Updated, run.Unfinished));
        Assert.Equal("The card stopped responding. The lobby was updated on 3 discs; your other discs are unchanged. Check the card and try again.",
                     RoomUpdateText.StoppedLine(3, null));
        Assert.Contains("An online game's update did not finish", RoomUpdateText.StoppedLine(0, ""));
        Assert.DoesNotContain("Your discs are unchanged", RoomUpdateText.StoppedLine(0, ""));
    }

    // "Put back" is said only of a disc that WAS put back. A card that has just failed may also not list the disc's
    // folder or give ROOM.UPD back: neither may read as "nothing waits", and ROOM.UPD is never removed for it.
    [SkippableTheory]
    [InlineData(false)]     // the disc's .cue is not found when the disc is to be put back
    [InlineData(true)]      // ROOM.UPD itself is not found then
    public void A_disc_that_was_being_written_is_never_called_unchanged_because_the_card_did_not_show_its_files(bool journalGone)
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        string cue = Directory.GetFiles(Path.GetDirectoryName(Track(card))!, "*.cue").Single();
        byte[]? kept = null;
        var run = RoomUpdates.Run(new CardFs(card), List(), _ => Program("b"), null, null, n =>
        {
            if (n != 9) return;
            kept = File.ReadAllBytes(Journal(card));
            if (journalGone) File.Delete(Journal(card)); else File.Move(cue, cue + ".away");
            throw new IOException("the card was pulled");
        });
        Assert.True(run.Stopped);
        Assert.False(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));              // the disc is part-way
        Assert.Equal("Made-up Game", run.Unfinished);
        Assert.DoesNotContain("Your discs are unchanged", RoomUpdateText.StoppedLine(run.Updated, run.Unfinished));
        if (journalGone) return;
        Assert.True(File.Exists(Journal(card)), "ROOM.UPD was removed from a disc that is part-way");
        Assert.True(kept.AsSpan().SequenceEqual(File.ReadAllBytes(Journal(card))));
        // skipped, the same: not put back, and what is kept stays
        Assert.False(RoomUpdates.PutBackPending(new CardFs(card)));
        Assert.True(kept.AsSpan().SequenceEqual(File.ReadAllBytes(Journal(card))));
        // the card shows the disc again: a save finishes it
        File.Move(cue + ".away", cue);
        Assert.Contains(RoomUpdateText.Finished("Made-up Game"), Save(card).Steps);
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
        Assert.False(File.Exists(Journal(card)));
    }

    // The same when an update is to be finished: a folder the card does not list right now is not "the disc is no longer
    // on the card" (ROOM.UPD was removed for that, and the disc could never be finished).
    [SkippableFact]
    public void What_is_kept_to_finish_an_update_with_is_never_removed_because_the_card_did_not_list_the_discs_folder()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        CutOff(card, 9);
        byte[] kept = File.ReadAllBytes(Journal(card));
        RoomUpdates.CuesForTests.Value = _ => throw new IOException("the device is not ready");
        try
        {
            Assert.Throws<IOException>(() => RoomUpdates.ResumePending(new CardFs(card)));
            Assert.True(File.Exists(Journal(card)), "the file was removed: nothing can finish the disc now");
            Assert.False(RoomUpdates.PutBackPending(new CardFs(card)));
            var load = Loaded(card);
            load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
            var e = Assert.Throws<ApplyStoppedException>(() => SaveWith(card, load));
            Assert.Contains("Made-up Game's update did not finish", e.LobbyStop);
            Assert.DoesNotContain("Your discs are unchanged", e.LobbyStop);
            Assert.True(kept.AsSpan().SequenceEqual(File.ReadAllBytes(Journal(card))));
        }
        finally { RoomUpdates.CuesForTests.Value = null; }
        Assert.Contains(RoomUpdateText.Finished("Made-up Game"), Save(card).Steps);
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
        // a disc that is really gone (its folder is not there) is still cleared, as before
        CutOffAgain();
        void CutOffAgain()
        {
            using var t2 = new TempCard();
            string card2 = Card(t2);
            Save(card2);
            CutOff(card2, 9);
            Directory.Delete(Path.GetDirectoryName(Track(card2))!, true);
            Assert.Equal(RoomUpdateText.Gone("Made-up Game"), RoomUpdates.ResumePending(new CardFs(card2)));
            Assert.False(File.Exists(Journal(card2)));
        }
    }

    // The way out. A card that keeps failing while an update is finished stopped every save (the only exit was to close
    // the Card Manager). Now the disc is put back and the stop carries the line for "Try again" / "Skip lobby updates";
    // nothing of the save was written by then.
    [SkippableFact]
    public void A_save_that_cannot_finish_an_earlier_update_puts_the_disc_back_and_stops_with_the_line_that_says_unchanged()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        CutOff(card, 9);
        bool was = CardEditSession.Load(card, 20261223).Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite;
        RoomUpdates.ResumeHookForTests.Value = n => { if (n == 3) throw new IOException("the device is not ready"); };
        try
        {
            var load = Loaded(card);
            load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
            var e = Assert.Throws<ApplyStoppedException>(() => SaveWith(card, load));
            Assert.Equal("The card stopped responding. Your discs are unchanged. Check the card and try again.", e.LobbyStop);
            Assert.DoesNotContain("not ready", e.Message + e.LobbyStop);        // the raw error: the log only
            Assert.DoesNotContain("could not be finished", e.Message);
            Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))), "the disc is not the old one, byte for byte");
            Assert.False(File.Exists(Journal(card)));
            Assert.Equal(was, CardEditSession.Load(card, 20261223).Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite);
            // "Try again": nothing waits any more, the disc is offered its update as before, and the save goes through
            var again = Loaded(card);
            Assert.Null(again.PendingRoomUpdate);
            Assert.Equal(1, CardEditSession.LobbyToUpdate(again));
            Assert.Contains("lobby updated on 1 disc", SaveWith(card, again).Steps);
        }
        finally { RoomUpdates.ResumeHookForTests.Value = null; }
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
        Assert.False(File.Exists(Journal(card)));
    }

    // The card takes no write at all: neither the finish nor the put-back goes in. The stop names the game; "Skip lobby
    // updates" lets the save through with what is kept left as it is, and puts the disc back as soon as the card
    // takes writes again.
    [SkippableFact]
    public void A_card_that_takes_no_write_at_all_stops_the_save_naming_the_game_and_Skip_lets_the_save_through()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        CutOff(card, 9);
        byte[] kept = File.ReadAllBytes(Journal(card));
        RoomUpdates.ResumeHookForTests.Value = n => { if (n == 3) throw new IOException("the device is not ready"); };
        RoomUpdates.PutBackHookForTests.Value = n => { if (n == 2) throw new IOException("the device is not ready"); };
        try
        {
            for (int again = 0; again < 2; again++)                             // "Try again" on a card that still fails: the same stop
            {
                var load = Loaded(card);
                load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
                var e = Assert.Throws<ApplyStoppedException>(() => SaveWith(card, load));
                Assert.Equal("The card stopped responding. Made-up Game's update did not finish, and Made-up Game will not start until it does. " +
                             "Your other discs are unchanged. Check the card and try again.", e.LobbyStop);
                Assert.DoesNotContain("not ready", e.Message + e.LobbyStop);    // the raw error: the log only
                Assert.True(kept.AsSpan().SequenceEqual(File.ReadAllBytes(Journal(card))), "what is kept for the disc was changed");
            }
            var skip = Loaded(card);
            skip.SkipLobby = true;
            Assert.Equal(0, CardEditSession.LobbyToUpdate(skip));
            Assert.False(CardEditSession.HasChanges(skip), "with lobby updates skipped the unfinished update still asks for a save");
            Assert.DoesNotContain(RoomUpdateText.Plan("Made-up Game"), CardEditSession.Describe(skip));
            Assert.Contains("put Made-up Game back as it was before its update", CardEditSession.Describe(skip));      // the save tries it: named
            bool favorite = skip.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
            var report = SaveWith(card, skip);                                  // it used to stop here, at every save
            Assert.Null(report.Lobby);
            Assert.Contains("Made-up Game's update is still not finished", report.Steps);
            Assert.Equal(favorite, CardEditSession.Load(card, 20261223).Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite);
            Assert.True(kept.AsSpan().SequenceEqual(File.ReadAllBytes(Journal(card))), "what is kept for the disc was changed");
            Assert.Null(DiscStamp.Read(Track(card)) is { } f ? DiscStamp.Parse(f) : null);          // the disc says no ids meanwhile
            // the card takes writes again, lobby updates still skipped: the next save puts the disc back
            RoomUpdates.PutBackHookForTests.Value = null;
            var back = Loaded(card);
            back.SkipLobby = true;
            back.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
            Assert.Contains("Made-up Game is as it was before its update", SaveWith(card, back).Steps);
            Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))), "the disc is not the old one, byte for byte");
            Assert.False(File.Exists(Journal(card)));
        }
        finally { RoomUpdates.ResumeHookForTests.Value = null; RoomUpdates.PutBackHookForTests.Value = null; }
        // the next start (nothing skipped): the disc is offered its update as before
        Assert.Contains("lobby updated on 1 disc", SaveWith(card, Loaded(card)).Steps);
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
        Assert.False(File.Exists(Journal(card)));
    }

    // What is kept to finish an update with names the disc's folder: while it waits and lobby updates are skipped, a
    // save that moves or renames games is refused before anything is written (moved, that disc could never be finished).
    [SkippableFact]
    public void While_an_update_is_unfinished_and_lobby_updates_are_skipped_nothing_is_moved_on_the_card()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        CutOff(card, 9);
        var load = Loaded(card);
        load.SkipLobby = true;
        Assert.DoesNotContain(PreSaveChecks.Run(card, load, null, long.MaxValue), p => p.Contains("not finished", StringComparison.Ordinal));
        load.BucketMoves.Add(new BucketMove(Folder, "Games/Made-up Game (Aether)", Folder: true));
        Assert.Contains("Made-up Game's update is not finished: games cannot be moved or renamed until it is.", PreSaveChecks.Run(card, load, null, long.MaxValue));
    }

    [SkippableFact]
    public void With_lobby_updates_skipped_no_lobby_is_updated_and_the_save_is_otherwise_the_same()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        var load = Loaded(card);
        Assert.Equal(1, CardEditSession.LobbyToUpdate(load));
        load.SkipLobby = true;
        Assert.Equal(0, CardEditSession.LobbyToUpdate(load));
        Assert.False(CardEditSession.HasChanges(load));
        bool favorite = load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
        var report = SaveWith(card, load);
        Assert.Null(report.Lobby);
        Assert.Equal(favorite, CardEditSession.Load(card, 20261223).Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite);
        Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
        Assert.False(File.Exists(Journal(card)));
    }

    // What is kept to finish an update with is the only way to finish it: a card that does not give that file back
    // right now must not have it removed (it was: the file read as "not one", and the disc stayed unfinished for good).
    [SkippableFact]
    public void What_is_kept_to_finish_an_update_with_is_never_removed_because_the_card_did_not_give_it_back()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        CutOff(card, 9);
        byte[] kept = File.ReadAllBytes(Journal(card));
        RoomDisc.ReadJournalForTests.Value = _ => throw new IOException("the device is not ready");
        try
        {
            Assert.Throws<IOException>(() => RoomUpdates.ResumePending(new CardFs(card)));
            Assert.True(File.Exists(Journal(card)), "the file was removed: nothing can finish the disc now");
            var load = Loaded(card);
            load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
            var e = Assert.Throws<ApplyStoppedException>(() => SaveWith(card, load));
            Assert.Contains("An online game's update did not finish", e.LobbyStop);
            Assert.DoesNotContain("Your discs are unchanged", e.LobbyStop);
            Assert.True(File.Exists(Journal(card)));
        }
        finally { RoomDisc.ReadJournalForTests.Value = null; }
        Assert.True(kept.AsSpan().SequenceEqual(File.ReadAllBytes(Journal(card))));
        Assert.Contains(RoomUpdateText.Finished("Made-up Game"), Save(card).Steps);
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
    }
}
