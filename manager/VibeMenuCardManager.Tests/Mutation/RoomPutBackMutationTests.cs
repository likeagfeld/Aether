// Aether Card Manager, GPL-3.0-or-later.
// Mutation demos for the put-back of a lobby update (RoomDisc.PutBack): a put-back that writes the wrong sectors, in
// the wrong order, or lets go of ROOM.UPD too early must make the real cut check (RoomCutCheck, the one RoomDiscTests
// runs on the real put-back) go RED, each for its own rule.
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Tests.Online;

namespace VibeMenuCardManager.Tests.Mutation;

public class RoomPutBackMutationTests(RoomDiscVectors v) : IClassFixture<RoomDiscVectors>
{
    // the update cut with the lobby half in, and with all of it in (the new stamp too); the put-back not cut, and cut
    // after its first, second, fifth and last sector
    static readonly int[] Forward = [9, 0], Back = [RoomCutCheck.None, 1, 2, 5, 0];

    byte[] Bytes(string name) => File.ReadAllBytes(Path.Combine(v.Dir!, name));

    List<string> RunAgainst(RoomCutCheck.PutBackFn putBack)
    {
        if (v.Dir == null && Environment.GetEnvironmentVariable("GITHUB_ACTIONS") == "true") Assert.Fail("the made-up discs were not built: " + v.Why);
        Skip.If(v.Dir == null, v.Why);
        return RoomCutCheck.Violations(Bytes(Path.Combine("A", RoomCutCheck.TrackName)), Bytes(Path.Combine("B", RoomCutCheck.TrackName)), Bytes("b.bin"), putBack, Forward, Back);
    }

    [SkippableFact]
    public void Unmutated_is_green() => Assert.Empty(RunAgainst(RoomCutCheck.Real));

    // the old stamp first (each place's oldest bytes, in the order the update wrote them): a disc that says the old
    // ids while its lobby is still the new one
    [SkippableFact]
    public void A_put_back_that_writes_the_old_stamp_first_is_caught()
    {
        var bad = RunAgainst(RoomCutCheck.Doctored(w => [.. w.AsEnumerable().Reverse().DistinctBy(x => x.Lba)]));
        Assert.Contains("forward cut 0, put-back cut 1: the disc says ids and is neither the old disc nor the new one", bad);
    }

    // the stamp never cleared on the way: the new ids stay on a disc whose lobby is being taken out
    [SkippableFact]
    public void A_put_back_that_does_not_clear_the_stamp_first_is_caught()
    {
        var bad = RunAgainst(RoomCutCheck.Doctored(w => [.. w.Skip(1)]));
        Assert.Contains("forward cut 0, put-back cut 5: the disc says ids and is neither the old disc nor the new one", bad);
    }

    // the first sector of the lobby (the update had written it) never put back
    [SkippableFact]
    public void A_put_back_that_leaves_one_sector_out_is_caught()
    {
        var bad = RunAgainst(RoomCutCheck.Doctored(w => [.. w.Where((_, i) => i != w.Count - 3)]));
        Assert.Contains("forward cut 9, put-back cut none: not the old disc", bad);
    }

    // the right places in the right order, with the bytes of the new disc: what is "put back" is the new lobby
    [SkippableFact]
    public void A_put_back_that_writes_the_new_bytes_is_caught()
    {
        byte[] after = v.Dir == null ? [] : Bytes(Path.Combine("B", RoomCutCheck.TrackName));
        var bad = RunAgainst(RoomCutCheck.Doctored(w => [.. w.Select(x => x with { Sector = after.AsSpan(x.Lba * 2352, 2352).ToArray() })]));
        Assert.Contains("forward cut 9, put-back cut none: not the old disc", bad);
    }

    [SkippableFact]
    public void A_put_back_that_removes_ROOM_UPD_before_the_disc_is_whole_is_caught()
    {
        var bad = RunAgainst(RoomCutCheck.Doctored(w => w, removeFirst: true));
        Assert.Contains("forward cut 9, put-back cut 2: ROOM.UPD removed before the disc was whole", bad);
        Assert.DoesNotContain(bad, b => b.Contains("put-back cut none"));       // not cut, it looks right: only the cuts show it
    }
}
