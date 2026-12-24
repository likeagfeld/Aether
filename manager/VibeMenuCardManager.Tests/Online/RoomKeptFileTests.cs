// Aether Card Manager, GPL-3.0-or-later.
// What is kept to finish a lobby update or to put its disc back with (/aether/ROOM.UPD) is the only way to do either:
// when it may be removed, which file it may be written into, and what a save may say of a disc it did not put back.
// The first six cases are the independent review's probes of 2026-12-24, each stating the safe behaviour.
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Core.Saves;
using VibeMenuCardManager.Tests.Card;
using System.Security.Cryptography;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Online;

public class RoomKeptFileTests(RoomDiscVectors v) : IClassFixture<RoomDiscVectors>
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
    RoomRow Row(string name, string state) => new(RoomId(name), "v0.1", Ids(name).DataCrc, Ids(name).WholeCrc, state);
    RoomProgram ProgramB => new(RoomId("B"), "1.2", "rooms/room-b.bin", Convert.ToHexStringLower(SHA256.HashData(Program("b"))));
    OnlineGames List() => new()
    {
        Games = [], Origin = "test", RoomPrograms = [ProgramB],
        RoomGames = [new RoomGame(Ids("A").MatchId, "Made-up Game", new[] { Row("A", "fine"), Row("B", "newest") })],
    };

    string Card(TempCard t)
    {
        OnlineSaveTests.BuildCard(t.Dir);
        string dir = Path.Combine(t.Dir, Folder.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(dir);
        foreach (var f in Directory.GetFiles(Path.Combine(v.Dir!, "A")))
            if (Path.GetFileName(f) != "out.desc") File.Copy(f, Path.Combine(dir, Path.GetFileName(f)));
        return t.Dir;
    }

    static string Track(string card) => Path.Combine(card, Folder.Replace('/', Path.DirectorySeparatorChar), TrackName);
    static string Journal(string card) => Path.Combine(card, "aether", "ROOM.UPD");

    static ApplyReport Save(string card)
    {
        var load = CardEditSession.Load(card, 20261223);
        var row = load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso");
        row.Favorite = !row.Favorite;
        return CardEditSession.Apply(new CardFs(card), load, 20261223, null, CancellationToken.None);
    }

    CardLoad Loaded(string card)
    {
        var load = CardEditSession.Load(card, 20261223);
        load.LobbyUpdates = RoomUpdates.Find(List(), card);
        return load;
    }

    ApplyReport SaveWith(string card, CardLoad load) =>
        CardEditSession.Apply(new CardFs(card), load, 20261223, null, CancellationToken.None, onlineGames: List(), roomFile: _ => Program("b"));

    void CutOff(string card, int sectors) =>
        Assert.Throws<IOException>(() => RoomUpdates.Update(new CardFs(card), RoomUpdates.Find(List(), card).Single(u => u.Folder == Folder), Program("b"), n => { if (n == sectors) throw new IOException("the card was pulled"); }));

    bool Is(string card, string name) => Disc(name).AsSpan().SequenceEqual(File.ReadAllBytes(Track(card)));

    // ---- the .cue does not read right now (no hook: the file is held open by another program) ----
    [SkippableFact]
    public void A_cue_that_does_not_read_right_now_must_not_cost_ROOM_UPD_while_the_disc_is_half_written()
    {
        NeedsDiscs();
        Skip.IfNot(OperatingSystem.IsWindows(), "a file another program holds open refuses a reader on Windows only");
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        CutOff(card, 9);
        Assert.False(Is(card, "A") || Is(card, "B"));                           // the disc is part-way
        string cue = Directory.GetFiles(Path.GetDirectoryName(Track(card))!, "*.cue").Single();
        string? said = null;
        Exception? threw = null;
        using (new FileStream(cue, FileMode.Open, FileAccess.Read, FileShare.None))      // every other read of it is an IOException
        {
            try { said = RoomUpdates.ResumePending(new CardFs(card)); }
            catch (IOException e) { threw = e; }
        }
        Assert.True(File.Exists(Journal(card)),
            $"ROOM.UPD was removed while the disc is neither old nor new (said: \"{said}\", threw: {threw?.GetType().Name}); disc old={Is(card, "A")} new={Is(card, "B")}");
    }

    // ---- Track 01 is not found under the name the .cue gives (renamed by hand, or not shown right now) ----
    [SkippableFact]
    public void A_track_that_is_not_found_must_not_cost_ROOM_UPD_while_the_folder_and_cue_are_there()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        CutOff(card, 9);
        File.Move(Track(card), Track(card) + ".x");
        string? said = RoomUpdates.ResumePending(new CardFs(card));
        Assert.True(File.Exists(Journal(card)), $"ROOM.UPD was removed (said: \"{said}\") although the disc's folder and .cue are on the card and its Track 01 is half-written");
    }

    // ---- a WHOLE journal that later reads wrong (one byte) is taken for "cut while it was written" ----
    [SkippableFact]
    public void A_ROOM_UPD_that_reads_wrong_must_not_be_removed_nor_the_disc_called_as_it_was()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        CutOff(card, 9);
        byte[] j = File.ReadAllBytes(Journal(card));
        j[j.Length / 2] ^= 0x01;
        File.WriteAllBytes(Journal(card), j);
        var load = Loaded(card);
        load.SkipLobby = true;
        load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
        var report = SaveWith(card, load);
        bool old = Is(card, "A");
        Assert.True(old || File.Exists(Journal(card)), "ROOM.UPD is gone and the disc is still part-way; the save said: " + string.Join(" | ", report.Steps));
        if (!old) Assert.DoesNotContain(report.Steps, s => s.Contains("as it was before its update"));
    }

    // ---- ROOM.UPD of one disc, another file of the same size in its place ----
    [SkippableFact]
    public void A_put_back_must_not_write_into_another_disc_of_the_same_size()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        CutOff(card, 9);
        // another disc in the same folder under the same names, the same size (a remake from the same game image is)
        byte[] other = Disc("A");
        for (int i = 0; i < other.Length; i += 7) other[i] ^= 0x5A;
        File.WriteAllBytes(Track(card), other);
        bool back = RoomUpdates.PutBackPending(new CardFs(card));
        byte[] now = File.ReadAllBytes(Track(card));
        int changed = 0;
        for (int s = 0; s < now.Length / 2352; s++) if (!now.AsSpan(s * 2352, 2352).SequenceEqual(other.AsSpan(s * 2352, 2352))) changed++;
        Assert.True(changed == 0, $"{changed} sectors of a file that is not the journal's disc were overwritten; PutBackPending said {back}, ROOM.UPD left: {File.Exists(Journal(card))}");
    }

    [SkippableFact]
    public void Finishing_an_update_must_not_write_into_another_disc_of_the_same_size()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        CutOff(card, 9);
        byte[] other = Disc("A");
        for (int i = 0; i < other.Length; i += 7) other[i] ^= 0x5A;
        File.WriteAllBytes(Track(card), other);
        string? said = RoomUpdates.ResumePending(new CardFs(card));
        byte[] now = File.ReadAllBytes(Track(card));
        int changed = 0;
        for (int s = 0; s < now.Length / 2352; s++) if (!now.AsSpan(s * 2352, 2352).SequenceEqual(other.AsSpan(s * 2352, 2352))) changed++;
        Assert.True(changed == 0, $"{changed} sectors of a file that is not the journal's disc were overwritten; said \"{said}\"");
    }

    // ---- with lobby updates skipped, a save writes a put-back its own list does not name ----
    [SkippableFact]
    public void A_save_that_puts_a_disc_back_must_say_so_in_what_it_will_do()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        CutOff(card, 9);
        byte[] half = File.ReadAllBytes(Track(card));
        var load = Loaded(card);
        load.SkipLobby = true;
        load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
        var will = CardEditSession.Describe(load);
        SaveWith(card, load);
        bool wrote = !half.AsSpan().SequenceEqual(File.ReadAllBytes(Track(card)));
        Assert.True(!wrote || will.Any(l => l.Contains("Made-up Game")), "the save wrote into Made-up Game's disc; its list said only: " + string.Join(" | ", will));
    }

    // ---- the hook cuts where the tests say: after k writes the file is the old disc with exactly the first k writes in ----
    [SkippableFact]
    public void A_cut_after_k_sectors_leaves_exactly_the_first_k_writes_in_the_file_both_ways()
    {
        NeedsDiscs();
        byte[] before = Disc("A"), b = Program("b");
        var plan = RoomDisc.Plan(before, b)!;
        using var t = new TempCard();
        string track = Path.Combine(t.Dir, TrackName), journal = Path.Combine(t.Dir, "ROOM.UPD");
        for (int k = 1; k <= plan.Count; k++)
        {
            File.WriteAllBytes(track, before);
            File.Delete(journal);
            Assert.Throws<IOException>(() => RoomDisc.Update(track, b, journal, n => { if (n == k) throw new IOException("cut"); }));
            byte[] want = (byte[])before.Clone();
            foreach (var w in plan.Take(k)) w.Sector.CopyTo(want, w.Lba * 2352);
            Assert.True(want.AsSpan().SequenceEqual(File.ReadAllBytes(track)), $"forward cut {k}: the file is not the old disc with the first {k} writes");
            if (k != 9) continue;
            byte[] half = File.ReadAllBytes(track), kept = File.ReadAllBytes(journal);
            var back = RoomDisc.PutBackWrites(journal)!;
            for (int p = 1; p <= back.Count; p++)
            {
                File.WriteAllBytes(track, half);
                File.WriteAllBytes(journal, kept);
                Assert.Throws<IOException>(() => RoomDisc.PutBack(track, journal, n => { if (n == p) throw new IOException("cut"); }));
                want = (byte[])half.Clone();
                foreach (var w in back.Take(p)) w.Sector.CopyTo(want, w.Lba * 2352);
                Assert.True(want.AsSpan().SequenceEqual(File.ReadAllBytes(track)), $"put-back cut {p}: the file is not the half disc with the first {p} put-back writes");
            }
        }
    }

    // ---- which ROOM.UPD may be removed as "cut while it was written": only one shorter than it says it is ----
    [SkippableFact]
    public void A_whole_ROOM_UPD_with_a_wrong_byte_is_kept_by_both_ways_and_only_one_cut_short_is_removed()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string track = Path.Combine(t.Dir, TrackName), journal = Path.Combine(t.Dir, "ROOM.UPD");
        File.WriteAllBytes(track, Disc("A"));
        Assert.Throws<IOException>(() => RoomDisc.Update(track, Program("b"), journal, n => { if (n == 9) throw new IOException("cut"); }, "the disc"));
        byte[] half = File.ReadAllBytes(track), whole = File.ReadAllBytes(journal);
        foreach (int at in new[] { 0, 19, whole.Length / 2, whole.Length - 40, whole.Length - 1 })     // its first line, a sector, the end
        {
            byte[] bad = (byte[])whole.Clone();
            bad[at] ^= 0x01;
            File.WriteAllBytes(journal, bad);
            Assert.Throws<RoomRecordException>(() => RoomDisc.Resume(track, journal));
            Assert.Throws<RoomRecordException>(() => RoomDisc.PutBack(track, journal));
            Assert.Null(RoomDisc.PutBackWrites(journal));
            Assert.True(File.Exists(journal) && bad.AsSpan().SequenceEqual(File.ReadAllBytes(journal)), $"byte {at} wrong: ROOM.UPD was removed or changed");
            Assert.True(half.AsSpan().SequenceEqual(File.ReadAllBytes(track)), $"byte {at} wrong: the disc was written to");
        }
        // longer than it says, too
        File.WriteAllBytes(journal, [.. whole, 0]);
        Assert.Throws<RoomRecordException>(() => RoomDisc.Resume(track, journal));
        Assert.True(File.Exists(journal));
        // cut while it was written (shorter than it says): removed, by either way
        foreach (int keep in new[] { 0, 10, 40, whole.Length / 2, whole.Length - 1 })
            foreach (bool back in new[] { false, true })
            {
                File.WriteAllBytes(journal, whole[..keep]);
                Assert.False(back ? RoomDisc.PutBack(track, journal) : RoomDisc.Resume(track, journal));
                Assert.False(File.Exists(journal), $"{keep} bytes of ROOM.UPD were kept");
            }
        Assert.True(half.AsSpan().SequenceEqual(File.ReadAllBytes(track)));
    }

    // ---- ROOM.UPD names the disc's folder: only a folder of the card's online games is ever written from it ----
    [SkippableTheory]
    [InlineData("Games/Elsewhere")]
    [InlineData("AetherOnlineGames/../Games/Elsewhere")]
    public void A_ROOM_UPD_that_names_a_folder_outside_the_online_games_is_never_written_from(string named)
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        string dir = Path.Combine(card, "Games", "Elsewhere");
        Directory.CreateDirectory(dir);
        foreach (var f in Directory.GetFiles(Path.GetDirectoryName(Track(card))!)) File.Copy(f, Path.Combine(dir, Path.GetFileName(f)));
        string track = Path.Combine(dir, TrackName);
        Directory.CreateDirectory(Path.GetDirectoryName(Journal(card))!);
        Assert.Throws<IOException>(() => RoomDisc.Update(track, Program("b"), Journal(card), n => { if (n == 9) throw new IOException("cut"); }, named));
        byte[] half = File.ReadAllBytes(track), kept = File.ReadAllBytes(Journal(card));
        Assert.Throws<RoomRecordException>(() => RoomUpdates.ResumePending(new CardFs(card)));
        Assert.True(RoomUpdates.Unreadable(card));                              // the player is offered to clear it
        Assert.True(half.AsSpan().SequenceEqual(File.ReadAllBytes(track)), "a file outside the online games was written to (finish)");
        Assert.False(RoomUpdates.PutBackPending(new CardFs(card)));
        Assert.True(half.AsSpan().SequenceEqual(File.ReadAllBytes(track)), "a file outside the online games was written to (put-back)");
        Assert.True(File.Exists(Journal(card)) && kept.AsSpan().SequenceEqual(File.ReadAllBytes(Journal(card))));
    }

    // ================= the second review's cases (2026-12-24) =================
    const string Second = "AetherOnlineGames/Second (Aether)";

    string TwoDiscs(TempCard t)
    {
        string card = Card(t), dir2 = Path.Combine(card, Second.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(dir2);
        foreach (var f in Directory.GetFiles(Path.Combine(v.Dir!, "A")))
            if (Path.GetFileName(f) != "out.desc") File.Copy(f, Path.Combine(dir2, Path.GetFileName(f)));
        Save(card);
        return card;
    }

    static string Track2(string card) => Path.Combine(card, Second.Replace('/', Path.DirectorySeparatorChar), TrackName);
    static string Aside(string card) => Path.Combine(card, "aether", "ROOM.OLD");

    // ---- a wrong byte in what ROOM.UPD says of its own lengths must not make it read as "cut short" (the review's N1,
    // over every byte of its first 120 instead of one) ----
    [SkippableFact]
    public void A_whole_ROOM_UPD_with_a_wrong_byte_in_a_length_field_must_not_be_removed()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = Card(t);
        Save(card);
        CutOff(card, 9);
        byte[] whole = File.ReadAllBytes(Journal(card)), half = File.ReadAllBytes(Track(card));
        var removed = new List<string>();
        foreach (byte mask in new byte[] { 0x01, 0x80 })
            for (int at = 0; at < 120; at++)
            {
                byte[] j = (byte[])whole.Clone();
                j[at] ^= mask;
                File.WriteAllBytes(Journal(card), j);
                try { RoomUpdates.ResumePending(new CardFs(card)); } catch (IOException) { }
                if (!File.Exists(Journal(card))) { removed.Add($"byte {at} ^ {mask:X2} (finish)"); continue; }
                RoomUpdates.PutBackPending(new CardFs(card));
                if (!File.Exists(Journal(card))) removed.Add($"byte {at} ^ {mask:X2} (put-back)");
            }
        Assert.True(half.AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))), "the part-way disc was written to");
        Assert.True(removed.Count == 0, $"ROOM.UPD was removed while its disc is part-way, for {removed.Count} wrong bytes: " + string.Join(", ", removed.Take(12)));
    }

    // ---- a full-length ROOM.UPD that reads wrong is kept, nothing is written and nothing is called unchanged (the
    // review's N2: the lobby step, a normal save and a skipped save) ----
    [SkippableFact]
    public void A_full_length_ROOM_UPD_that_reads_wrong_is_kept_and_nothing_is_called_unchanged()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = TwoDiscs(t);
        CutOff(card, 9);
        byte[] half = File.ReadAllBytes(Track(card));
        byte[] j = File.ReadAllBytes(Journal(card));
        j[j.Length / 2] ^= 0x01;
        File.WriteAllBytes(Journal(card), j);
        var run = RoomUpdates.Run(new CardFs(card), List(), _ => Program("b"));
        string line = RoomUpdateText.StoppedLine(run.Updated, run.Unfinished);
        Assert.True(run.Stopped && run.Unfinished != null && run.Updated == 0, $"lobby step: stopped={run.Stopped} unfinished={run.Unfinished ?? "null"} updated={run.Updated} waiting={run.Waiting}");
        Assert.DoesNotContain("Your discs are unchanged", line);
        var load = Loaded(card);
        load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
        var e = Assert.Throws<ApplyStoppedException>(() => SaveWith(card, load));
        Assert.DoesNotContain("Your discs are unchanged", e.LobbyStop ?? "");
        var skip = Loaded(card);
        skip.SkipLobby = true;
        skip.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
        var report = SaveWith(card, skip);
        Assert.DoesNotContain(report.Steps, s => s.Contains("as it was before its update"));
        Assert.Contains(report.Steps, s => s.Contains("still not finished"));
        Assert.True(j.AsSpan().SequenceEqual(File.ReadAllBytes(Journal(card))), "ROOM.UPD changed or removed");
        Assert.True(half.AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))), "the part-way disc was written to");
        Assert.True(Disc("A").AsSpan().SequenceEqual(File.ReadAllBytes(Track2(card))), "the other disc was written to");
    }

    // ---- ... and it is cleared when the player says so, never by itself; after that nothing on the card is held up ----
    [SkippableFact]
    public void A_ROOM_UPD_that_cannot_be_read_is_cleared_only_when_the_player_says_so_and_then_holds_nothing_up()
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = TwoDiscs(t);
        Assert.False(RoomUpdates.Unreadable(card));                             // none
        CutOff(card, 9);
        byte[] whole = File.ReadAllBytes(Journal(card)), half = File.ReadAllBytes(Track(card));
        // one that reads: nothing to clear, and "Clear the record" does not remove it
        Assert.False(RoomUpdates.Unreadable(card));
        Assert.False(RoomUpdates.ClearUnreadable(new CardFs(card)));
        Assert.True(whole.AsSpan().SequenceEqual(File.ReadAllBytes(Journal(card))));
        // one the card does not give back right now: not "cannot be read", and never cleared for it
        RoomDisc.ReadJournalForTests.Value = _ => throw new IOException("the device is not ready");
        try
        {
            Assert.False(RoomUpdates.Unreadable(card));
            Assert.False(RoomUpdates.ClearUnreadable(new CardFs(card)));
        }
        finally { RoomDisc.ReadJournalForTests.Value = null; }
        Assert.True(whole.AsSpan().SequenceEqual(File.ReadAllBytes(Journal(card))));
        // one of full length with a wrong byte: said, kept run after run, cleared on the player's word
        byte[] bad = (byte[])whole.Clone();
        bad[bad.Length / 2] ^= 0x01;
        File.WriteAllBytes(Journal(card), bad);
        Assert.True(RoomUpdates.Unreadable(card), "a full-length ROOM.UPD with a wrong byte is not said to be unreadable");
        for (int again = 0; again < 2; again++)
        {
            var stopped = RoomUpdates.Run(new CardFs(card), List(), _ => Program("b"));
            Assert.True(stopped.Stopped && stopped.Updated == 0);
            Assert.True(bad.AsSpan().SequenceEqual(File.ReadAllBytes(Journal(card))), "ROOM.UPD was cleared or changed by itself");
        }
        Assert.ThrowsAny<IOException>(() => OnlineIndex.Write(card, null, List()));                // what a card build and "make online discs" call
        Assert.True(RoomUpdates.ClearUnreadable(new CardFs(card)));
        Assert.False(File.Exists(Journal(card)));
        Assert.False(RoomUpdates.Unreadable(card));
        Assert.True(half.AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))), "clearing the record wrote to the disc");
        OnlineIndex.Write(card, null, List());                                                  // no longer held up
        var run = RoomUpdates.Run(new CardFs(card), List(), _ => Program("b"));
        Assert.True(!run.Stopped && !run.Waiting && run.Updated == 1, $"after the record was cleared: stopped={run.Stopped} waiting={run.Waiting} updated={run.Updated}");
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track2(card))), "the other disc did not get its lobby update");
    }

    // ---- another disc where the unfinished one was: left alone, and the card's other lobby updates go on (the review's
    // N3 recorded that they did not) ----
    [SkippableTheory]
    [InlineData(false)]
    [InlineData(true)]
    public void Another_disc_in_the_place_of_an_unfinished_update_is_left_alone_and_holds_no_other_lobby_update_up(bool anotherSize)
    {
        NeedsDiscs();
        using var t = new TempCard();
        string card = TwoDiscs(t);
        CutOff(card, 9);
        byte[] kept = File.ReadAllBytes(Journal(card));
        byte[] other = Disc("A");
        for (int i = 0; i < other.Length; i += 7) other[i] ^= 0x5A;
        if (anotherSize) other = [.. other, .. new byte[2352]];
        File.WriteAllBytes(Track(card), other);
        var run = RoomUpdates.Run(new CardFs(card), List(), _ => Program("b"));
        Assert.True(!run.Waiting && !run.Stopped && run.Updated == 1, $"waiting={run.Waiting} stopped={run.Stopped} updated={run.Updated}: " + string.Join(" | ", run.Log));
        Assert.Contains(RoomUpdateText.Refused("Made-up Game"), run.Log);                       // said once
        Assert.True(other.AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))), "the other file was written to");
        Assert.True(Disc("B").AsSpan().SequenceEqual(File.ReadAllBytes(Track2(card))), "the second disc did not get its lobby update");
        // what was kept is set aside whole, not removed: it no longer waits
        Assert.False(File.Exists(Journal(card)));
        Assert.True(File.Exists(Aside(card)) && kept.AsSpan().SequenceEqual(File.ReadAllBytes(Aside(card))), "what was kept for the unfinished update is not set aside as it was");
        Assert.Null(RoomUpdates.Pending(card));
        var later = RoomUpdates.Run(new CardFs(card), List(), _ => Program("b"));
        Assert.True(!later.Waiting && !later.Stopped && later.Updated == 0);
        Assert.DoesNotContain(RoomUpdateText.Refused("Made-up Game"), later.Log);
        var load = Loaded(card);
        load.Rows.First(r => r.Path == "Games/Alpha/Alpha.iso").Favorite ^= true;
        Assert.DoesNotContain(RoomUpdateText.Refused("Made-up Game"), SaveWith(card, load).Steps);
        Assert.True(other.AsSpan().SequenceEqual(File.ReadAllBytes(Track(card))), "the other file was written to");
    }
}
