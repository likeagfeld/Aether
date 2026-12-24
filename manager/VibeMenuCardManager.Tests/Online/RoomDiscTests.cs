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

    [SkippableTheory]
    [InlineData("A", "b", "B")]         // a longer program: the game's data moves, the stamp is written anew
    [InlineData("B", "a", "A")]         // and back: the first disc again
    [InlineData("N", "b", "NB")]        // a disc without a stamp gets none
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
    public void Cut_after_any_sector_the_disc_never_says_ids_that_are_not_its_own_and_the_journal_finishes_it(string from, string to)
    {
        NeedsDiscs();
        byte[] before = Disc(from), after = Disc(to), b = Program("b");
        var plan = RoomDisc.Plan(before, b)!;
        // the order: the stamp cleared and the size 0, then the area, then the size, then the stamp
        Assert.Equal(plan.Select(w => w.Step), plan.Select(w => w.Step).Order());
        Assert.Equal(from == "A" ? new[] { 1, 2, 3, 4 } : new[] { 1, 2, 3 }, plan.Select(w => w.Step).Distinct());
        var room = RoomDisc.ReadRoom(before);
        Assert.Equal(room.Area / 2048, plan.Count(w => w.Step == 2));
        if (from == "A") Assert.Equal((DiscStamp.Lba, DiscStamp.Lba), (plan[0].Lba, plan[^1].Lba));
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
            if (from == "A" && cut < plan.Count) Assert.True(said == null, $"cut after sector {cut}: a stamp is on a disc that is not finished");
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
        Assert.Contains("not this disc's", Assert.Throws<RoomDiscException>(() => RoomDisc.Resume(track, journal)).Message);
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

    /// <summary>One data byte of a sector changed with its EDC/ECC left as they were.</summary>
    static byte[] Damaged(byte[] disc, int lba)
    {
        var d = (byte[])disc.Clone();
        d[lba * 2352 + 16 + 5] ^= 0x10;
        return d;
    }
}
