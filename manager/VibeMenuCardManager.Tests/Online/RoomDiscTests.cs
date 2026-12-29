// Aether Card Manager, GPL-3.0-or-later.
// Another room program in a disc on the card, in place. The discs are made-up ones built at test time by the disc
// tools themselves (roomdisc_vectors.py: online/tools' own fixture and `mkdisc.py --room`), so "the same disc" here
// means byte for byte the one the reference tool writes, and every id is compared with what roomdisc.py says.
// The write order is the safety: stamp cleared and SB.BIN's size 0, the program, the real size, the stamp last; cut
// after any sector, the disc never carries a stamp that is not its own, and the journal finishes it.
using System.Text.Json;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Tests.Card;

namespace VibeMenuCardManager.Tests.Online;

/// <summary>The made-up discs, built once for the class: null Dir (with Why) where there is no Python to build them.</summary>
public sealed class RoomDiscVectors : IDisposable
{
    public string? Dir { get; }
    public string Why { get; } = "";
    public JsonElement Info { get; }

    public RoomDiscVectors()
    {
        string dir = Path.Combine(Path.GetTempPath(), "vmcm-roomdisc-" + Guid.NewGuid().ToString("N"));
        string script = Repo.P("manager/VibeMenuCardManager.Tests/Online/roomdisc_vectors.py"), tools = Repo.P("online/tools");
        System.Diagnostics.Process? p = null;
        foreach (string python in new[] { "python", "python3" })
            try
            {
                p ??= System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(python, ["-I", script, tools, dir])
                    { UseShellExecute = false, CreateNoWindow = true, RedirectStandardError = true, RedirectStandardOutput = true });
            }
            catch (System.ComponentModel.Win32Exception) { }
        if (p == null) { Why = "no python here"; return; }
        using (p)
        {
            var err = p.StandardError.ReadToEndAsync();
            p.StandardOutput.ReadToEnd();
            if (!p.WaitForExit(120_000)) { try { p.Kill(true); } catch (InvalidOperationException) { } Why = "the disc tools did not finish"; return; }
            if (p.ExitCode != 0) throw new InvalidOperationException("roomdisc_vectors.py failed: " + err.Result);
        }
        Dir = dir;
        Info = JsonDocument.Parse(File.ReadAllText(Path.Combine(dir, "info.json"))).RootElement.Clone();
    }

    public void Dispose()
    {
        try { if (Dir != null) Directory.Delete(Dir, true); } catch (IOException) { } catch (UnauthorizedAccessException) { }
    }
}

public class RoomDiscTests(RoomDiscVectors v) : IClassFixture<RoomDiscVectors>
{
    const string TrackName = "T SWITCHBOARD (Track 01).bin";

    void NeedsDiscs()
    {
        // on GitHub's runners the discs must be there: a skip would hide every case
        if (v.Dir == null && Environment.GetEnvironmentVariable("GITHUB_ACTIONS") == "true") Assert.Fail("the made-up discs were not built: " + v.Why);
        Skip.If(v.Dir == null, v.Why);
    }

    byte[] Disc(string name) => File.ReadAllBytes(Path.Combine(v.Dir!, name, TrackName));
    byte[] Bad(string name) => File.ReadAllBytes(Path.Combine(v.Dir!, "bad-" + name + ".track"));
    byte[] Program(string name) => File.ReadAllBytes(Path.Combine(v.Dir!, name + ".bin"));

    /// <summary>A copy of a made-up disc's Track 01 in a folder of its own; the journal beside it.</summary>
    static (string Track, string Journal) Copy(TempCard t, byte[] disc)
    {
        string track = Path.Combine(t.Dir, TrackName);
        File.WriteAllBytes(track, disc);
        return (track, Path.Combine(t.Dir, "ROOM.UPD"));
    }

    /// <summary>The user data of a sector changed and the sector built anew (as a tool that rewrites it would).</summary>
    static byte[] Rewritten(byte[] disc, int lba, Action<byte[]> change)
    {
        var d = (byte[])disc.Clone();
        var user = d.AsSpan(lba * 2352 + 16, 2048).ToArray();
        change(user);
        Mode1Sector.Build(lba, user).CopyTo(d, lba * 2352);
        return d;
    }

    [SkippableTheory]
    [InlineData("A")]
    [InlineData("B")]
    [InlineData("N")]
    [InlineData("NB")]
    [InlineData("S")]           // FDP4
    [InlineData("D")]           // FDP5
    [InlineData("P")]           // two blocks in the game's data
    [InlineData("PB")]
    [InlineData("Q")]           // a module in pieces
    [InlineData("QB")]
    public void A_disc_is_read_as_the_disc_tool_reads_it(string name)
    {
        NeedsDiscs();
        var want = v.Info.GetProperty(name);
        byte[] disc = Disc(name);
        var room = RoomDisc.ReadRoom(disc);
        Assert.Equal((want.GetProperty("lba").GetInt32(), want.GetProperty("area").GetInt32(), want.GetProperty("rec_sector").GetInt32(), want.GetProperty("rec_off").GetInt32(),
                      want.GetProperty("program").GetInt32(), want.GetProperty("data").GetInt32()),
                     (room.Lba, room.Area, room.RecSector, room.RecOff, room.Program.Length, room.Data.Length));
        Assert.Equal(want.GetProperty("room_id").GetString(), RoomDisc.ProgramId(room.Program).ToString("X8"));
        Assert.Equal(want.GetProperty("body_md5").GetString(), RoomDisc.BodyMd5(disc, room));
        Assert.Equal(want.GetProperty("build_id").GetString(), RoomDisc.BuildId(room.Data));
        Assert.Equal(want.GetProperty("data_md5").GetString(), Convert.ToHexStringLower(System.Security.Cryptography.MD5.HashData(room.Data)));
        var (checkedRoom, body) = RoomDisc.CheckDisc(disc);                    // its build id and its stamp are its own
        Assert.Equal(want.GetProperty("body_md5").GetString(), body);
        using var t = new TempCard();
        var (track, _) = Copy(t, disc);
        string? stamp = want.GetProperty("stamp").GetString();
        Assert.Equal(stamp, DiscStamp.Read(track) is { } f ? Convert.ToHexStringLower(f) : null);
        if (stamp == null) return;
        Assert.Equal(stamp, Convert.ToHexStringLower(RoomDisc.MakeStamp(checkedRoom, body)));      // and the Card Manager would write the same 64 bytes
        var ids = DiscStamp.Parse(Convert.FromHexString(stamp))!;
        Assert.Equal((want.GetProperty("room_id").GetString(), want.GetProperty("body_md5").GetString()), (ids.RoomId.ToString("X8"), ids.BodyMd5));
    }

    [SkippableFact]
    public void A_module_in_pieces_is_kept_byte_for_byte()
    {
        NeedsDiscs();
        byte[] pieces = Program("pieces"), was = RoomDisc.ReadRoom(Disc("Q")).Data;
        int at = was.AsSpan().IndexOf(pieces);
        Assert.Equal("P2A2", System.Text.Encoding.ASCII.GetString(was, at - 16, 4));
        using var t = new TempCard();
        var (track, journal) = Copy(t, Disc("Q"));
        Assert.True(RoomDisc.Update(track, Program("b"), journal));
        var now = RoomDisc.ReadRoom(File.ReadAllBytes(track));
        Assert.NotEqual(RoomDisc.ReadRoom(Disc("Q")).Program, now.Program);
        Assert.Equal(was, now.Data);
    }

    [SkippableTheory]
    [InlineData("A", "b", "B")]         // a longer program: the game's data moves, the stamp is written anew
    [InlineData("B", "a", "A")]         // and back: the first disc again
    [InlineData("N", "b", "NB")]        // a disc without a stamp gets none
    [InlineData("P", "b", "PB")]        // blocks are kept as they are, also one nobody knows
    [InlineData("PB", "a", "P")]
    [InlineData("Q", "b", "QB")]
    [InlineData("QB", "a", "Q")]
    public void An_update_in_place_gives_the_disc_the_disc_tool_writes(string from, string program, string to)
    {
        NeedsDiscs();
        using var t = new TempCard();
        var (track, journal) = Copy(t, Disc(from));
        Assert.True(RoomDisc.Update(track, Program(program), journal));
        Assert.True(Disc(to).AsSpan().SequenceEqual(File.ReadAllBytes(track)), "the updated disc is not the one mkdisc.py --room writes");
        Assert.False(File.Exists(journal));
        Assert.False(RoomDisc.Update(track, Program(program), journal));                          // it has this program already: nothing written
        Assert.True(Disc(to).AsSpan().SequenceEqual(File.ReadAllBytes(track)));
        Assert.False(File.Exists(journal));
    }

    [SkippableTheory]
    [InlineData("A", "B")]
    [InlineData("N", "NB")]
    [InlineData("P", "PB")]
    public void Cut_after_any_sector_the_disc_never_says_ids_that_are_not_its_own_and_the_journal_finishes_it(string from, string to)
    {
        NeedsDiscs();
        byte[] before = Disc(from), after = Disc(to), b = Program("b");
        var plan = RoomDisc.Plan(before, b)!;
        // the order: the stamp cleared and the size 0, then the area, then the size, then the stamp
        Assert.Equal(plan.Select(w => w.Step), plan.Select(w => w.Step).Order());
        Assert.Equal(from != "N" ? new[] { 1, 2, 3, 4 } : new[] { 1, 2, 3 }, plan.Select(w => w.Step).Distinct());
        var room = RoomDisc.ReadRoom(before);
        Assert.Equal(room.Area / 2048, plan.Count(w => w.Step == 2));
        if (from != "N") Assert.Equal((DiscStamp.Lba, DiscStamp.Lba), (plan[0].Lba, plan[^1].Lba));
        for (int cut = 1; cut <= plan.Count; cut++)
        {
            using var t = new TempCard();
            var (track, journal) = Copy(t, before);
            Assert.Throws<IOException>(() => RoomDisc.Update(track, b, journal, n => { if (n == cut) throw new IOException("the card was pulled"); }));
            byte[] now = File.ReadAllBytes(track);
            Assert.True(File.Exists(journal), $"cut after sector {cut}: no journal");
            // a stamp only on a whole disc: the new one, once its last sector is in
            bool whole = now.AsSpan().SequenceEqual(after);
            var said = DiscStamp.Read(track) is { } f ? DiscStamp.Parse(f) : null;
            Assert.True(said == null || whole, $"cut after sector {cut} of {plan.Count}: the disc says ids ({said}) and is not the finished disc");
            if (cut < plan.Count) Assert.False(whole, $"cut after sector {cut}");
            if (from != "N" && cut < plan.Count) Assert.True(said == null, $"cut after sector {cut}: a stamp is on a disc that is not finished");
            // SB.BIN has no size from the first step's end to the third: nothing reads half a program as a disc
            if (cut >= plan.Count(w => w.Step == 1) && cut < plan.Count(w => w.Step <= 2) + 1)
                Assert.Throws<RoomDiscException>(() => RoomDisc.ReadRoom(now));
            // taken up again: the finished disc, byte for byte, and the journal gone
            if (cut % 2 == 0) Assert.True(RoomDisc.Resume(track, journal));
            else Assert.False(RoomDisc.Update(track, b, journal));                                 // an update resumes first, then has nothing left to do
            Assert.True(after.AsSpan().SequenceEqual(File.ReadAllBytes(track)), $"cut after sector {cut}: not the finished disc after the resume");
            Assert.False(File.Exists(journal));
        }
    }

    [SkippableFact]
    public void A_journal_that_was_cut_while_it_was_written_leaves_the_disc_as_it_was()
    {
        NeedsDiscs();
        using var t = new TempCard();
        byte[] before = Disc("A");
        var (track, journal) = Copy(t, before);
        // a whole journal, from an update cut after its first sector on another copy
        using var other = new TempCard();
        var (track2, journal2) = Copy(other, before);
        Assert.Throws<IOException>(() => RoomDisc.Update(track2, Program("b"), journal2, n => throw new IOException("cut")));
        byte[] whole = File.ReadAllBytes(journal2);
        foreach (int keep in new[] { 0, 10, whole.Length / 2, whole.Length - 1 })
        {
            File.WriteAllBytes(journal, whole[..keep]);
            Assert.False(RoomDisc.Resume(track, journal));
            Assert.False(File.Exists(journal));
            Assert.True(before.AsSpan().SequenceEqual(File.ReadAllBytes(track)), $"a journal of {keep} bytes changed the disc");
        }
        // and a whole journal for a file of another size is not this disc's: nothing written, the journal kept
        File.WriteAllBytes(journal, whole);
        File.WriteAllBytes(track, [.. before, .. new byte[2352]]);
        Assert.Contains("not this disc's", Assert.ThrowsAny<RoomDiscException>(() => RoomDisc.Resume(track, journal)).Message);
        Assert.True(File.Exists(journal));
        Assert.Equal(before.Length + 2352, new FileInfo(track).Length);
    }

    [SkippableFact]
    public void A_disc_or_a_program_that_is_not_right_is_refused_with_the_reason_and_nothing_written()
    {
        NeedsDiscs();
        byte[] a = Disc("A"), b = Program("b");
        var room = RoomDisc.ReadRoom(a);
        using var old = new TempCard();
        OnlineDiscFixture.Make(old.Dir, "T SWITCHBOARD", 0x12345678, "OLD LAYOUT", magic: "FDP5");
        var cases = new (string Why, byte[] Disc, byte[] Program)[]
        {
            ("too big for this disc", a, Program("big")),
            ("not a room program", a, [.. Enumerable.Repeat((byte)0x55, 6000)]),
            ("not a bare room program", a, [.. room.Program, .. room.Data]),
            ("changed outside its room program", Rewritten(a, 30, u => u[100] ^= 1), b),                 // a byte of another file
            ("the ids in sector 16 are not this disc's", Rewritten(a, 16, u => { u[1024 + 21] ^= 1; var s = u.AsSpan(1024, 64);
                System.Buffers.Binary.BinaryPrimitives.WriteUInt32BigEndian(s[60..], VibeMenuCardManager.Core.Formats.CommonHeader.Crc32(s[..60])); }), b),
            ("is damaged", Damaged(a, room.Lba + room.Area / 2048 - 1), b),                                  // a sector of the area past the program
            ("not", File.ReadAllBytes(Path.Combine(old.Dir, "T SWITCHBOARD SWITCHBOARD (Track 01).bin")), b),   // the older layout
            ("not one of our online discs", new byte[2352 * 40], b),
            ("made by a newer version", Bad("long"), b),                                                     // blocks whose lengths do not add up
            ("made by a newer version", Bad("short"), b),
            ("made by a newer version", Bad("none"), b),
            ("made by a newer version", Bad("wrap"), b),
            ("the disc's own game data cannot be read", Bad("sum-long"), b),                                 // and the sum of them
            ("the disc's own game data cannot be read", Bad("sum-short"), b),
            ("the disc's own game data cannot be read", Bad("sum-wrap"), b),
            ("the disc's own game data cannot be read", Bad("sum-odd"), b),
            ("the disc's own game data cannot be read", Bad("bare"), b),
            ("is another game's", Bad("other"), b),
            ("this disc needs a newer room program", Disc("P"), Program("old")),                             // one from before the blocks
            ("too big for this disc", Disc("P"), [.. b, .. new byte[RoomDisc.ReadRoom(Disc("P")).Area]]),
        };
        foreach (var (why, disc, program) in cases)
        {
            using var t = new TempCard();
            var (track, journal) = Copy(t, disc);
            var e = Assert.Throws<RoomDiscException>(() => RoomDisc.Update(track, program, journal));
            Assert.Contains(why, e.Message);
            Assert.DoesNotContain("\n", e.Message);
            Assert.True(disc.AsSpan().SequenceEqual(File.ReadAllBytes(track)), why + ": the disc was written to");
            Assert.False(File.Exists(journal), why + ": a journal was left");
        }
    }

    // ---- the other direction: the disc put back to the old one from what ROOM.UPD keeps of it ----

    [SkippableTheory]
    [InlineData("A", "B")]
    [InlineData("N", "NB")]
    [InlineData("P", "PB")]
    public void Cut_at_any_sector_of_the_update_and_of_the_put_back_the_disc_can_still_be_finished_either_way(string from, string to)
    {
        NeedsDiscs();
        Assert.Empty(RoomCutCheck.Violations(Disc(from), Disc(to), Program("b"), RoomCutCheck.Real));
    }

    /// <summary>The sectors of an update's plan before each of its writes, last write first: worked out here from the
    /// plan and the old disc alone.</summary>
    static List<(int Lba, byte[] Sector)> Undo(byte[] before, List<RoomDisc.Write> plan)
    {
        var o = new List<(int, byte[])>();
        for (int i = plan.Count - 1; i >= 0; i--)
        {
            int earlier = i - 1;
            while (earlier >= 0 && plan[earlier].Lba != plan[i].Lba) earlier--;
            o.Add((plan[i].Lba, earlier >= 0 ? plan[earlier].Sector : before.AsSpan(plan[i].Lba * 2352, 2352).ToArray()));
        }
        return o;
    }

    [SkippableTheory]
    [InlineData("A")]
    [InlineData("N")]
    public void A_put_back_undoes_the_updates_writes_last_first_so_the_old_ids_come_back_last(string from)
    {
        NeedsDiscs();
        byte[] before = Disc(from), b = Program("b");
        var plan = RoomDisc.Plan(before, b)!;
        using var t = new TempCard();
        var (track, journal) = Copy(t, before);
        Assert.Throws<IOException>(() => RoomDisc.Update(track, b, journal, n => { if (n == 9) throw new IOException("the card was pulled"); }));
        var back = RoomDisc.PutBackWrites(journal) ?? [];
        Assert.NotEmpty(back);
        var want = Undo(before, plan);
        Assert.Equal(want.Select(w => w.Lba), back.Select(w => w.Lba));
        for (int i = 0; i < want.Count; i++) Assert.True(want[i].Sector.AsSpan().SequenceEqual(back[i].Sector), $"write {i + 1} of the put-back is not what was there before write {plan.Count - i} of the update");
        Assert.Equal(back.Select(w => w.Step).OrderDescending(), back.Select(w => w.Step));        // flushed where the step changes (the old size and the old stamp go together, as the update's first two writes do)
        if (from != "A") return;
        // a stamped disc: the stamp is cleared first and the old one written last, with every other sector old by then
        Assert.Equal((DiscStamp.Lba, DiscStamp.Lba), (back[0].Lba, back[^1].Lba));
        Assert.True(back[0].Sector.AsSpan(16 + DiscStamp.At, DiscStamp.Size).IndexOfAnyExcept((byte)0) < 0, "the put-back does not clear the stamp first");
        Assert.True(before.AsSpan(DiscStamp.Lba * 2352, 2352).SequenceEqual(back[^1].Sector));
    }

    static readonly byte[] Magic1 = "AETHER ROOM UPDATE 1\n"u8.ToArray(), Magic2 = "AETHER ROOM UPDATE 3\n"u8.ToArray();

    /// <summary>ROOM.UPD as the Card Manager wrote it before it kept old bytes: built here by hand from the plan.</summary>
    static byte[] Journal1(string disc, long trackLength, List<RoomDisc.Write> plan)
    {
        using var m = new MemoryStream();
        var w = new BinaryWriter(m);
        void Be32(int x) { var s = new byte[4]; System.Buffers.Binary.BinaryPrimitives.WriteInt32BigEndian(s, x); w.Write(s); }
        w.Write(Magic1);
        byte[] name = System.Text.Encoding.UTF8.GetBytes(disc);
        Be32(name.Length);
        w.Write(name);
        Be32((int)(trackLength >> 32));
        Be32((int)trackLength);
        Be32(plan.Count);
        foreach (var p in plan) { w.Write((byte)p.Step); Be32(p.Lba); w.Write(p.Sector); }
        w.Flush();
        Be32(unchecked((int)VibeMenuCardManager.Core.Formats.CommonHeader.Crc32(m.ToArray())));
        w.Flush();
        return m.ToArray();
    }

    [SkippableFact]
    public void ROOM_UPD_now_keeps_the_old_sectors_too_and_one_written_without_them_still_finishes_forward_but_is_never_put_back()
    {
        NeedsDiscs();
        byte[] before = Disc("A"), after = Disc("B"), b = Program("b");
        var plan = RoomDisc.Plan(before, b)!;
        using var t = new TempCard();
        var (track, journal) = Copy(t, before);
        Assert.Throws<IOException>(() => RoomDisc.Update(track, b, journal, n => { if (n == 9) throw new IOException("the card was pulled"); }, "the disc"));
        byte[] half = File.ReadAllBytes(track), now = File.ReadAllBytes(journal), old = Journal1("the disc", before.Length, plan);
        // today's file: another first line, then its own length twice; after the sectors to write one old sector for
        // each place written to, then 32 bytes that say which disc it is (a hash of all the update does not write)
        Assert.True(now.AsSpan(0, Magic2.Length).SequenceEqual(Magic2), "ROOM.UPD does not start with today's first line");
        Assert.Equal(old.Length + 16 + 4 + plan.Select(w => w.Lba).Distinct().Count() * (4 + 2352) + 32, now.Length);
        Assert.Equal(now.Length, System.Buffers.Binary.BinaryPrimitives.ReadInt64BigEndian(now.AsSpan(Magic2.Length)));
        Assert.Equal(now.Length, System.Buffers.Binary.BinaryPrimitives.ReadInt64BigEndian(now.AsSpan(Magic2.Length + 8)));
        // the earlier file, as a build without old bytes left it
        Assert.True(old.AsSpan(0, Magic1.Length).SequenceEqual(Magic1));
        File.WriteAllBytes(journal, old);
        Assert.Equal("the disc", RoomDisc.Pending(journal));
        Assert.Null(RoomDisc.PutBackWrites(journal));
        Assert.Contains("cannot be put back", Assert.Throws<RoomDiscException>(() => RoomDisc.PutBack(track, journal)).Message);
        Assert.True(half.AsSpan().SequenceEqual(File.ReadAllBytes(track)), "a disc that cannot be put back was written to");
        Assert.True(old.AsSpan().SequenceEqual(File.ReadAllBytes(journal)), "the earlier ROOM.UPD was changed or removed");
        Assert.True(RoomDisc.Resume(track, journal));
        Assert.True(after.AsSpan().SequenceEqual(File.ReadAllBytes(track)), "the earlier ROOM.UPD did not finish the disc");
        Assert.False(File.Exists(journal));
    }

    // A sector number in ROOM.UPD that lies outside the track file (a made-up or damaged file): nothing is written.
    [SkippableFact]
    public void A_ROOM_UPD_with_a_sector_outside_the_track_is_refused_and_the_file_keeps_its_size()
    {
        NeedsDiscs();
        byte[] before = Disc("A");
        var plan = RoomDisc.Plan(before, Program("b"))!;
        using var t = new TempCard();
        var (track, journal) = Copy(t, before);
        foreach (int lba in new[] { before.Length / 2352, before.Length / 2352 + 100, -1 })
        {
            List<RoomDisc.Write> made = [.. plan, new RoomDisc.Write(4, lba, new byte[2352])];
            byte[] j = Journal1("the disc", before.Length, made);
            File.WriteAllBytes(journal, j);
            Assert.Contains("outside", Assert.Throws<RoomRecordException>(() => RoomDisc.Resume(track, journal)).Why);
            Assert.True(before.AsSpan().SequenceEqual(File.ReadAllBytes(track)), $"sector {lba}: the file was written to");
            Assert.True(j.AsSpan().SequenceEqual(File.ReadAllBytes(journal)));
        }
    }

    [SkippableFact]
    public void A_put_back_removes_ROOM_UPD_only_when_the_old_sectors_read_back_and_writes_nothing_it_cannot()
    {
        NeedsDiscs();
        byte[] before = Disc("A"), b = Program("b");
        using var t = new TempCard();
        var (track, journal) = Copy(t, before);
        Assert.False(RoomDisc.PutBack(track, journal));                                             // nothing waits
        Assert.Throws<IOException>(() => RoomDisc.Update(track, b, journal, n => { if (n == 9) throw new IOException("the card was pulled"); }));
        byte[] half = File.ReadAllBytes(track), kept = File.ReadAllBytes(journal);
        var room = RoomDisc.ReadRoom(before);
        // every sector written, one of them not on the card as it was written: not put back, ROOM.UPD stays
        var e = Assert.Throws<IOException>(() => RoomDisc.PutBack(track, journal, n =>
        {
            if (n != 0) return;
            using var f = new FileStream(track, FileMode.Open, FileAccess.Write, FileShare.Read);
            f.Position = (long)(room.Lba + 2) * 2352 + 100;
            f.WriteByte(0x5A);
        }));
        Assert.Contains("did not read back", e.Message);
        Assert.True(kept.AsSpan().SequenceEqual(File.ReadAllBytes(journal)), "ROOM.UPD went although the disc is not the old one");
        // a file that cannot be written now: nothing written, ROOM.UPD kept
        File.WriteAllBytes(track, half);
        File.SetAttributes(track, File.GetAttributes(track) | FileAttributes.ReadOnly);
        try { Assert.Throws<RoomDiscBlockedException>(() => RoomDisc.PutBack(track, journal)); }
        finally { File.SetAttributes(track, FileAttributes.Normal); }
        Assert.True(half.AsSpan().SequenceEqual(File.ReadAllBytes(track)));
        Assert.True(kept.AsSpan().SequenceEqual(File.ReadAllBytes(journal)));
        // a ROOM.UPD of another file (another size): nothing written, kept
        File.WriteAllBytes(track, [.. half, .. new byte[2352]]);
        Assert.Contains("not this disc's", Assert.ThrowsAny<RoomDiscException>(() => RoomDisc.PutBack(track, journal)).Message);
        Assert.True(File.Exists(journal));
        // freed: the old disc, byte for byte
        File.WriteAllBytes(track, half);
        Assert.True(RoomDisc.PutBack(track, journal));
        Assert.True(before.AsSpan().SequenceEqual(File.ReadAllBytes(track)), "not the old disc after the put-back");
        Assert.False(File.Exists(journal));
        // one that was cut while it was written: removed, the disc as it was
        File.WriteAllBytes(journal, kept[..(kept.Length / 2)]);
        Assert.False(RoomDisc.PutBack(track, journal));
        Assert.False(File.Exists(journal));
        Assert.True(before.AsSpan().SequenceEqual(File.ReadAllBytes(track)));
    }

    /// <summary>One data byte of a sector changed with its EDC/ECC left as they were.</summary>
    static byte[] Damaged(byte[] disc, int lba)
    {
        var d = (byte[])disc.Clone();
        d[lba * 2352 + 16 + 5] ^= 0x10;
        return d;
    }
}
