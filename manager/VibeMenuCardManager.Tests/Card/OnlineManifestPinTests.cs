// Aether Card Manager, GPL-3.0-or-later.
// Which disc ONLINE.MAN counts as "at the pin" once a disc's room program can be changed in place (agreed
// 2026-12-23): a disc with a stamp is at the pin when its body md5, computed from Track 01, its game data's checksum
// and a room program id that is not retired are all one row of its game in the games list ("rooms" with "body").
// A disc without a stamp, and every disc while the list has no body md5, is judged by its Track 01 md5 as before.
// The discs are the made-up ones the disc tools build (RoomDiscVectors): A, and B = A after a room update.
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Tests.Online;

namespace VibeMenuCardManager.Tests.Card;

public class OnlineManifestPinTests(RoomDiscVectors v) : IClassFixture<RoomDiscVectors>
{
    const string Folder = "AetherOnlineGames/Made-up Game (Aether)", TrackName = "T SWITCHBOARD (Track 01).bin";

    void NeedsDiscs()
    {
        if (v.Dir == null && Environment.GetEnvironmentVariable("GITHUB_ACTIONS") == "true") Assert.Fail("the made-up discs were not built: " + v.Why);
        Skip.If(v.Dir == null, v.Why);
    }

    DiscIds Ids(string name) => DiscStamp.Parse(Convert.FromHexString(v.Info.GetProperty(name).GetProperty("stamp").GetString()!))!;
    string Body(string name) => v.Info.GetProperty(name).GetProperty("body_md5").GetString()!;
    string Md5(string name) => Convert.ToHexStringLower(MD5.HashData(File.ReadAllBytes(Path.Combine(v.Dir!, name, TrackName))));
    string Id => $"{Ids("A").MatchId:X8}";
    RoomRow Row(string name, string state, bool body = true) => new(Ids(name).RoomId, "v0.1", Ids(name).DataCrc, Ids(name).WholeCrc, state, body ? Body(name) : null);
    IReadOnlyList<RoomGame> Rooms(params RoomRow[] rows) => [new RoomGame(Ids("A").MatchId, "Made-up Game", rows)];

    /// <summary>A card with the made-up game's disc in Folder.</summary>
    string Card(TempCard t, string disc)
    {
        OnlineSaveTests.BuildCard(t.Dir);
        string dir = Path.Combine(t.Dir, Folder.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(dir);
        foreach (var f in Directory.GetFiles(Path.Combine(v.Dir!, disc)))
            if (Path.GetFileName(f) != "out.desc") File.Copy(f, Path.Combine(dir, Path.GetFileName(f)));
        return t.Dir;
    }

    static string Track(string card) => Path.Combine(card, Folder.Replace('/', Path.DirectorySeparatorChar), TrackName);

    /// <summary>The games list as this build bundles it: the made-up game with the Track 01 md5 of the disc as it was made (A).</summary>
    SwitchboardManifest Bundled() => OnlineManifestTests.Games(("SBMADE", Id, Md5("A")));

    string? Refusal(string card, IReadOnlyList<RoomGame>? rooms, BodyMd5s? bodies = null)
    {
        try { OnlineManifest.Build(card, DateTime.UtcNow, Bundled(), "0.3-test", rooms: rooms, bodies: bodies); return null; }
        catch (OnlineManifestException e) { return e.Message; }
    }

    [SkippableFact]
    public void A_disc_updated_in_place_is_at_the_pin_by_its_body_its_game_data_and_a_room_program_that_is_not_retired()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t, "B");                                             // the disc after the room update: another Track 01 md5
        Assert.NotEqual(Md5("A"), Md5("B"));
        // without the list's rows, and with rows that have no body md5 yet: by Track 01 md5, as before (refused here)
        Assert.Contains("no disc's Track 01", Refusal(card, null));
        Assert.Contains("no disc's Track 01", Refusal(card, Rooms(Row("A", "fine", body: false), Row("B", "newest", body: false))));
        using (var made = new TempCard())                                       // and the disc as made stays at the pin by it with such rows
            Assert.Null(Refusal(Card(made, "A"), Rooms(Row("A", "newest", body: false))));
        // with the body md5 in the rows: at the pin, and the record still carries the file's real md5
        var data = OnlineManifest.Build(card, DateTime.UtcNow, Bundled(), "0.3-test", rooms: Rooms(Row("A", "fine"), Row("B", "newest")), bodies: new BodyMd5s());
        Assert.Contains(Md5("B"), Encoding.ASCII.GetString(data!));
        Assert.Equal(OnlineManifest.Head + OnlineManifest.Rec, data!.Length);
        // each of the three must match a row that is not retired
        Assert.NotNull(Refusal(card, Rooms(Row("A", "fine"), Row("B", "retired"), Row("B", "newest") with { Build = 1, Id = 0x11111111 })));
        Assert.NotNull(Refusal(card, Rooms(Row("A", "fine"), Row("B", "newest") with { Body = new string('5', 32) })));
        Assert.NotNull(Refusal(card, Rooms(Row("A", "fine"), Row("B", "newest") with { Data = 0x12345678 })));
        Assert.NotNull(Refusal(card, Rooms(Row("A", "newest"))));               // the list does not have this disc's room program for the game
        // an older row that is not retired is at the pin too ("fine")
        using var older = new TempCard();
        Assert.Null(Refusal(Card(older, "A"), Rooms(Row("A", "fine"), Row("B", "newest"))));
    }

    [SkippableFact]
    public void The_body_md5_is_computed_from_Track_01_and_the_stamps_word_is_not_taken()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t, "B");
        // a byte of another file on the disc changed, its sector written anew; the stamp still says the listed body
        byte[] changed = File.ReadAllBytes(Track(card));
        var user = changed.AsSpan(30 * 2352 + 16, 2048).ToArray();
        user[100] ^= 1;
        Mode1Sector.Build(30, user).CopyTo(changed, 30 * 2352);
        File.WriteAllBytes(Track(card), changed);
        Assert.Equal(Body("B"), DiscStamp.Parse(DiscStamp.Read(Track(card))!)!.BodyMd5);
        Assert.Contains("no disc's Track 01", Refusal(card, Rooms(Row("A", "fine"), Row("B", "newest")), new BodyMd5s()));
    }

    [SkippableFact]
    public void A_disc_without_a_stamp_is_judged_by_its_Track_01_md5_as_before()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t, "N");                                             // as an older tool built it: no stamp
        var rows = Rooms(Row("A", "fine"), Row("B", "newest"));
        string n = Convert.ToHexStringLower(MD5.HashData(File.ReadAllBytes(Track(card))));
        Assert.Contains("no disc's Track 01", Refusal(card, rows));
        Assert.NotNull(OnlineManifest.Build(card, DateTime.UtcNow, OnlineManifestTests.Games(("SBMADE", Id, n)), "0.3-test", rooms: rows));
    }

    [SkippableFact]
    public void A_disc_is_read_whole_for_its_body_md5_once_and_the_kept_one_is_by_the_tracks_own_md5()
    {
        NeedsDiscs();
        using var t = new TempCard();
        using var data = new TempCard();
        string card = Card(t, "B"), file = Path.Combine(data.Dir, BodyMd5s.FileName);
        var rows = Rooms(Row("A", "fine"), Row("B", "newest"));
        var first = new BodyMd5s(file);
        Assert.Null(Refusal(card, rows, first));
        Assert.Single(first.Reads);
        Assert.Equal(Md5("B") + " " + Body("B") + "\n", File.ReadAllText(file));
        var second = new BodyMd5s(file);
        Assert.Null(Refusal(card, rows, second));
        Assert.Empty(second.Reads);                                             // kept: not read again
        // the file changed (another md5): read again, whatever is kept for the old bytes
        byte[] changed = File.ReadAllBytes(Track(card));
        var user = changed.AsSpan(30 * 2352 + 16, 2048).ToArray();
        user[100] ^= 1;
        Mode1Sector.Build(30, user).CopyTo(changed, 30 * 2352);
        File.WriteAllBytes(Track(card), changed);
        var third = new BodyMd5s(file);
        Assert.NotNull(Refusal(card, rows, third));
        Assert.Single(third.Reads);
        string no = " -" + AetherFeed.FeedCompat + "\n";
        Assert.Contains(no, File.ReadAllText(file));                            // kept as "not a whole disc of ours"
        var fourth = new BodyMd5s(file);
        Assert.NotNull(Refusal(card, rows, fourth));
        Assert.Empty(fourth.Reads);
        // the same from a Card Manager that read fewer layouts, or from Beta 7, which wrote "-": the disc is looked at again
        foreach (string old in new[] { " -\n", " -" + (AetherFeed.FeedCompat - 1) + "\n" })
        {
            File.WriteAllText(file, Md5("A") + old);
            var again = new BodyMd5s(file);
            Assert.Equal(Body("A"), again.Of(Md5("A"), Path.Combine(v.Dir!, "A", TrackName)));
            Assert.Single(again.Reads);
        }
        // a file that does not read counts as empty
        File.WriteAllText(file, "junk\n\n" + Md5("A") + " zz\n");
        Assert.NotNull(new BodyMd5s(file).Of(Md5("A"), Path.Combine(v.Dir!, "A", TrackName)));
    }

    [SkippableFact]
    public void Save_changes_keeps_ONLINE_MAN_for_a_card_whose_discs_took_a_room_update()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t, "A");
        var list = new OnlineGames
        {
            Games = [], Origin = "test",
            RoomPrograms = [new RoomProgram(Ids("B").RoomId, "1.2", "rooms/room-b.bin", Convert.ToHexStringLower(SHA256.HashData(File.ReadAllBytes(Path.Combine(v.Dir!, "b.bin")))))],
            RoomGames = Rooms(Row("A", "fine"), Row("B", "newest")),
        };
        string man = Path.Combine(card, "aether", OnlineManifest.Name);
        OnlineManifest.Write(card, null, DateTime.UtcNow, Bundled());
        Assert.Contains(Md5("A"), File.ReadAllText(man));
        var run = RoomUpdates.Run(new VibeMenuCardManager.Core.Saves.CardFs(card), list, _ => File.ReadAllBytes(Path.Combine(v.Dir!, "b.bin")));
        Assert.Equal(1, run.Updated);
        // the bundled games.json of a real build does not know the made-up game, so the file the run wrote is judged
        // here with the list that does: the updated disc is at the pin, with its new md5
        Assert.Null(Refusal(card, list.RoomGames, new BodyMd5s()));
        Assert.Contains(Md5("B"), Encoding.ASCII.GetString(OnlineManifest.Write(card, null, DateTime.UtcNow, Bundled(), rooms: list.RoomGames, bodies: new BodyMd5s())!));
        Assert.Contains(Md5("B"), File.ReadAllText(man));
    }

    /// <summary>Preparing or updating a card (CardPipeline.Run) judges its discs by the same rows: its manifest is this
    /// build's own list, so the made-up disc takes a listed game's match id, with its stamp written for it.</summary>
    [SkippableFact]
    public void Preparing_a_card_judges_an_updated_disc_by_the_lists_rows()
    {
        NeedsDiscs();
        uint listed = SwitchboardManifest.Embedded.Discs.First(d => d.Method == "lockstep").MatchId;
        byte[] disc = File.ReadAllBytes(Path.Combine(v.Dir!, "B", TrackName));
        var room = RoomDisc.ReadRoom(disc);
        int at = room.Lba * 2048 + room.Program.Length + 8;                      // the match id in the game's data
        void Put(int where, byte[] bytes)
        {
            for (int k = 0; k < bytes.Length; k++)
            {
                int lba = (where + k) / 2048;
                var user = disc.AsSpan(lba * 2352 + 16, 2048).ToArray();
                user[(where + k) % 2048] = bytes[k];
                Mode1Sector.Build(lba, user).CopyTo(disc, lba * 2352);
            }
        }
        Put(at, [(byte)(listed >> 24), (byte)(listed >> 16), (byte)(listed >> 8), (byte)listed]);
        room = RoomDisc.ReadRoom(disc);
        byte[] stamp = RoomDisc.MakeStamp(room, RoomDisc.BodyMd5(disc, room));
        Put(DiscStamp.Lba * 2048 + DiscStamp.At, stamp);
        var ids = DiscStamp.Parse(stamp)!;
        Assert.Equal((listed, Body("B")), (ids.MatchId, RoomDisc.CheckDisc(disc).Body));
        string md5 = Convert.ToHexStringLower(MD5.HashData(disc));

        string? Prepared(string state)
        {
            using var t = new TempCard();
            string card = Card(t, "B");
            File.WriteAllBytes(Track(card), disc);
            string release = ReleaseFixture.Make(Path.Combine(t.Dir, "..", Path.GetFileName(t.Dir) + "-release"));
            try
            {
                var row = new RoomRow(ids.RoomId, "v0.1", ids.DataCrc, ids.WholeCrc, state, ids.BodyMd5);
                var newer = row with { Id = 0x11111111, Build = 1, State = "newest" };
                var list = new OnlineGames { Games = [], Origin = "test", RoomGames = [new RoomGame(listed, "Made-up Game", state == "newest" ? [row] : [row, newer])] };
                CardPipeline.Run(card, new PipelineOptions(release, Compat: false, OnlineGames: list), 20261224, null, "s");
                string man = Path.Combine(card, "aether", OnlineManifest.Name);
                return File.Exists(man) ? File.ReadAllText(man) : null;
            }
            finally { Directory.Delete(release, recursive: true); }
        }
        Assert.Contains(md5, Prepared("newest") ?? "no ONLINE.MAN");             // not this build's Track 01 md5, and at the pin
        Assert.Contains(md5, Prepared("fine") ?? "no ONLINE.MAN");
        Assert.Null(Prepared("retired"));
    }
}
