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
    uint MatchId => DiscStamp.Parse(Convert.FromHexString(v.Info.GetProperty("A").GetProperty("stamp").GetString()!))!.MatchId;

    /// <summary>The released program B, which replaces A's.</summary>
    RoomProgram Released()
    {
        byte[] b = Program("b");
        return new RoomProgram("v0.21", "No flicker on the discs' own pages.", "patches/room-b.bin", b.Length, Convert.ToHexStringLower(SHA256.HashData(b)), RoomId("B"), [RoomId("A")]);
    }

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
        Assert.Throws<IOException>(() => RoomUpdates.Update(new CardFs(card), Folder, Released(), Program("b"), n => { if (n == sectors) throw new IOException("the card was pulled"); }));

    [SkippableFact]
    public void A_disc_is_offered_the_released_program_only_when_its_own_stamp_names_one_it_replaces()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        var found = Assert.Single(RoomUpdates.Find(Released(), card));
        Assert.Equal((Folder, RoomId("A")), (found.Folder, found.RoomId));
        Assert.Empty(RoomUpdates.Find(Released() with { Older = [0x12345678] }, card));          // a program the list does not name: never offered
        using var done = new TempCard();
        Assert.Empty(RoomUpdates.Find(Released(), Card(done, "B")));                             // it has the released one
        using var plain = new TempCard();
        Assert.Empty(RoomUpdates.Find(Released(), Card(plain, "N")));                            // no stamp: its program is unknown
        using var older = new TempCard();
        OnlineSaveTests.BuildCard(older.Dir);
        OnlineDiscFixture.Make(Path.Combine(older.Dir, "AetherOnlineGames", "Old"), "Old", 0x7CF192AF, "WINTER HEAT 4P");
        Assert.Empty(RoomUpdates.Find(Released(), older.Dir));                                   // the older layout has none
    }

    [SkippableFact]
    public void The_update_writes_the_released_program_into_the_disc_and_leaves_no_journal()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Assert.True(RoomUpdates.Update(new CardFs(card), Folder, Released(), Program("b")));
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))), "not the disc the disc tool writes");
        Assert.False(File.Exists(Journal(card)));
        Assert.Empty(RoomUpdates.Find(Released(), card));
        Assert.False(RoomUpdates.Update(new CardFs(card), Folder, Released(), Program("b")));     // nothing left to do
        // a file that is not the released one is refused before anything is written
        using var other = new TempCard();
        string card2 = Card(other);
        var e = Assert.Throws<RoomDiscException>(() => RoomUpdates.Update(new CardFs(card2), Folder, Released(), Program("a")));
        Assert.Contains("not the released one", e.Message);
        Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card2))));
        Assert.False(File.Exists(Journal(card2)));
        Assert.Contains("no online disc in", Assert.Throws<RoomDiscException>(() => RoomUpdates.Update(new CardFs(card2), "AetherOnlineGames/Nothing", Released(), Program("b"))).Message);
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

        var r = Save(card);
        Assert.Contains(r.Steps, s => s.Contains("that was cut off is finished"));
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))), "the disc is not the finished one after Save");
        Assert.False(File.Exists(Journal(card)));
        Assert.True(File.Exists(Idx(card)), "Save removed ONLINE.IDX");
        Assert.Equal(listed, File.ReadAllText(Idx(card), Encoding.ASCII));                       // still listed, the same line
        Assert.Null(CardEditSession.Load(card, 20261223).PendingRoomUpdate);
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
        CutOff(card, 9);
        Assert.True(RoomUpdates.Update(new CardFs(card), second, Released(), Program("b")));
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))), "the cut-off disc was not finished first");
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Path.Combine(dir2, TrackName))));
        Assert.False(File.Exists(Journal(card)));
    }

    [SkippableFact]
    public void A_cut_off_update_that_cannot_be_finished_stops_every_other_one_and_its_journal_never_reaches_another_disc()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        string second = "AetherOnlineGames/Second (Aether)", dir2 = Path.Combine(card, second.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(dir2);
        foreach (var f in Directory.GetFiles(Path.Combine(v.Dir!, "A")))
            if (Path.GetFileName(f) != "out.desc") File.Copy(f, Path.Combine(dir2, Path.GetFileName(f)));
        CutOff(card, 9);
        // the cut-off disc's file is another one now (another size): its journal is not written to it
        byte[] other = [.. File.ReadAllBytes(Track(card)), .. new byte[2352]];
        File.WriteAllBytes(Track(card), other);
        Assert.Contains("could not be finished", RoomUpdates.ResumePending(new CardFs(card)));
        Assert.True(File.Exists(Journal(card)));
        var e = Assert.Throws<RoomDiscException>(() => RoomUpdates.Update(new CardFs(card), second, Released(), Program("b")));
        Assert.Contains("Nothing written", e.Message);
        Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(Path.Combine(dir2, TrackName))), "the second disc was written to");
        Assert.True(other.AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))));
        // and the journal of one disc is never taken for another's, whoever calls
        var direct = Assert.Throws<RoomDiscException>(() => RoomDisc.Update(Path.Combine(dir2, TrackName), Program("b"), Journal(card), null, second));
        Assert.Contains("has to be finished first", direct.Message);
        Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(Path.Combine(dir2, TrackName))));
    }

    // ---- the feed's entry ----

    string FeedWith(string room) => "{\"format\":1,\"games\":[]," + room + "}";

    string RoomJson(string? sha = null, string? id = null, string program = "patches/room-b.bin", string? older = null, long? size = null)
    {
        byte[] b = Program("b");
        return $"\"room\":{{\"version\":\"v0.21\",\"changes\":\"No flicker on the discs' own pages.\",\"program\":\"{program}\",\"size\":{size ?? b.Length}," +
               $"\"sha256\":\"{sha ?? Convert.ToHexStringLower(SHA256.HashData(b))}\",\"room_id\":\"{id ?? RoomId("B").ToString("X8")}\",\"older\":[{older ?? "\"" + RoomId("A").ToString("X8") + "\""}]}}";
    }

    static FakeHttp Web(string feed, byte[] program) => new(r => r.RequestUri!.ToString() switch
    {
        AetherFeed.Url => new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(feed) },
        "https://raw.githubusercontent.com/likeagfeld/Aether/AO/online/aether/patches/room-b.bin" => new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(program) },
        _ => new HttpResponseMessage(HttpStatusCode.NotFound),
    });

    [SkippableFact]
    public async Task The_feeds_room_entry_is_read_fetched_checked_and_kept()
    {
        NeedsDiscs();
        byte[] b = Program("b");
        var parsed = AetherFeed.Parse(FeedWith(RoomJson()))!;
        Assert.Equal(new { Version = "v0.21", Path = "patches/room-b.bin", Size = (long)b.Length, RoomId = RoomId("B") },
                     new { parsed.Room!.Version, parsed.Room.Path, parsed.Room.Size, parsed.Room.RoomId });
        Assert.Equal(new[] { RoomId("A") }, parsed.Room.Older);
        Assert.Null(AetherFeed.Parse("{\"format\":1,\"games\":[]}")!.Room);                        // a feed without one: none, no note
        Assert.Empty(AetherFeed.Parse("{\"format\":1,\"games\":[]}")!.Notes);
        foreach (string bad in new[] { RoomJson(sha: "abc"), RoomJson(id: "31b44adc"), RoomJson(older: "6"), RoomJson(size: 0),
                                       RoomJson(older: "\"" + RoomId("B").ToString("X8") + "\""), "\"room\":7" })
        {
            var p = AetherFeed.Parse(FeedWith(bad))!;
            Assert.True(p.Room == null && p.Notes.Any(n => n.StartsWith("room program:", StringComparison.Ordinal)), bad);
        }

        using var t = new TempCard();
        var got = await AetherFeed.LoadAsync(new HttpClient(Web(FeedWith(RoomJson()), b)), t.Dir);
        Assert.Equal(RoomId("B"), got.Room!.RoomId);
        Assert.Equal(b, AetherFeed.KeptRoom(t.Dir, got.Room));
        Assert.Equal(RoomId("B"), AetherFeed.LoadKept(t.Dir).Room!.RoomId);                      // offline: the kept feed and file
        // a file that is not the feed's, an id that is not the file's, a path outside the patches folder, not a program
        foreach (var (feed, file, why) in new[]
        {
            (FeedWith(RoomJson()), Program("a"), "size or sha256"),
            (FeedWith(RoomJson(id: "0BADF00D")), b, "room_id"),
            (FeedWith(RoomJson(program: "../room-b.bin")), b, "could not be fetched"),
            (FeedWith(RoomJson(sha: Convert.ToHexStringLower(SHA256.HashData(new byte[6000])), id: RoomDisc.ProgramId(new byte[6000]).ToString("X8"), size: 6000)), new byte[6000], "not a room program"),
        })
        {
            using var d = new TempCard();
            var o = await AetherFeed.LoadAsync(new HttpClient(Web(feed, file)), d.Dir);
            Assert.True(o.Room == null && o.Notes.Any(n => n.StartsWith("room program:", StringComparison.Ordinal) && n.Contains(why)), why + " | " + string.Join(" | ", o.Notes));
        }
    }
}
