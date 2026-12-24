// Aether Card Manager, GPL-3.0-or-later.
// The menu music's download against a local server: it lands in the cache only when its SHA-256 is the pinned one; a
// cut connection and an earlier run's part are gone on from; a wrong, short or unreachable file ends with a line for
// the player and nothing under the file's name; room is checked on the PC and on the card before a byte is asked for.
using VibeMenuCardManager.Core.Music;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Music;

public class MusicDownloadTests
{
    [Fact]
    public async Task The_file_lands_in_the_cache_under_its_hash_and_no_part_is_left()
    {
        using var m = new Made();
        var (server, manifest) = m.Serve();
        using var http = new HttpClient();
        string path = await MusicDownload.FetchAsync(http, manifest, m.Cache, options: Made.Fast);
        Assert.Equal(Path.Combine(m.Cache.Root, m.File.Sha256, "BGM.MUS"), path);
        Assert.Equal(m.Body, File.ReadAllBytes(path));
        Assert.False(File.Exists(m.Cache.PartOf(m.File)));
        Assert.Equal([0L], server.RangeStarts);
    }

    [Fact]
    public async Task A_cut_connection_is_gone_on_from_the_byte_it_stopped_at()
    {
        using var m = new Made();
        var (server, manifest) = m.Serve(n => n == 0 ? new Answer(CutAfter: 1_000_000) : new Answer());
        using var http = new HttpClient();
        string path = await MusicDownload.FetchAsync(http, manifest, m.Cache, options: Made.Fast);
        Assert.Equal(m.Body, File.ReadAllBytes(path));
        Assert.Equal([0L, 1_000_000L], server.RangeStarts);
    }

    [Fact]
    public async Task An_earlier_runs_part_is_gone_on_from()
    {
        using var m = new Made();
        m.Part(m.Body[..700_000]);
        var (server, manifest) = m.Serve();
        using var http = new HttpClient();
        string path = await MusicDownload.FetchAsync(http, manifest, m.Cache, options: Made.Fast);
        Assert.Equal(m.Body, File.ReadAllBytes(path));
        Assert.Equal([700_000L], server.RangeStarts);
    }

    [Fact]
    public async Task A_file_with_the_wrong_hash_never_gets_its_name()
    {
        using var m = new Made();
        byte[] other = TempCard.DataBytes(99, m.Body.Length);            // the right size, other bytes
        var (_, manifest) = m.Serve(body: other);
        using var http = new HttpClient();
        var log = new List<string>();
        var e = await Assert.ThrowsAsync<MusicException>(() => MusicDownload.FetchAsync(http, manifest, m.Cache, options: Made.Fast, log: log.Add));
        Assert.Equal(MusicText.Damaged, e.Message);
        Assert.False(File.Exists(m.Cache.PathOf(m.File)));
        Assert.False(File.Exists(m.Cache.PartOf(m.File)));
        Assert.Null(m.Cache.Find(m.File));
        Assert.Contains(log, l => l.Contains("SHA-256") && l.Contains(m.File.Sha256));
    }

    [Fact]
    public async Task A_stale_part_that_spoils_the_hash_is_dropped_and_the_file_fetched_once_more()
    {
        using var m = new Made();
        m.Part(TempCard.DataBytes(5, 400_000));                          // an earlier part of something else
        var (server, manifest) = m.Serve();
        using var http = new HttpClient();
        string path = await MusicDownload.FetchAsync(http, manifest, m.Cache, options: Made.Fast);
        Assert.Equal(m.Body, File.ReadAllBytes(path));
        Assert.Equal([400_000L, 0L], server.RangeStarts);
    }

    [Fact]
    public async Task A_truncated_file_is_not_taken()
    {
        using var m = new Made();
        var (_, manifest) = m.Serve(body: m.Body[..2_000_000]);          // the server only has two thirds of it
        using var http = new HttpClient();
        var e = await Assert.ThrowsAsync<MusicException>(() => MusicDownload.FetchAsync(http, manifest, m.Cache, options: Made.Fast));
        Assert.Equal(MusicText.DidNotFinish, e.Message);
        Assert.Null(m.Cache.Find(m.File));
        Assert.False(File.Exists(m.Cache.PathOf(m.File)));
    }

    [Fact]
    public async Task A_server_that_is_gone_ends_with_a_line_and_keeps_what_arrived()
    {
        using var m = new Made();
        m.Part(m.Body[..700_000]);
        using var http = new HttpClient();
        var e = await Assert.ThrowsAsync<MusicException>(() => MusicDownload.FetchAsync(http, m.Gone(), m.Cache, options: Made.Fast));
        Assert.Equal(MusicText.DidNotFinish, e.Message);
        Assert.Equal(700_000, m.Cache.PartBytes(m.File));                // the next try goes on from there
        Assert.False(File.Exists(m.Cache.PathOf(m.File)));
    }

    [Fact]
    public async Task A_PC_that_cannot_take_the_file_says_so()
    {
        using var m = new Made();
        Directory.CreateDirectory(m.Cache.PartOf(m.File));               // the part's name is taken by a folder: it cannot be written
        var (_, manifest) = m.Serve();
        using var http = new HttpClient();
        var e = await Assert.ThrowsAsync<MusicException>(() => MusicDownload.FetchAsync(http, manifest, m.Cache, options: Made.Fast));
        Assert.Equal(MusicText.PcWriteFailed, e.Message);
    }

    [Fact]
    public void No_room_on_the_PC_is_found_before_anything_is_asked_for()
    {
        using var m = new Made();
        var (server, manifest) = m.Serve();
        long need = m.File.Size + 1_000_000;
        Assert.Equal(MusicText.NoRoomOnPc(need, 2_000_000), MusicDownload.SpaceProblem(manifest, m.Cache, null, _ => 2_000_000));
        Assert.Null(MusicDownload.SpaceProblem(manifest, m.Cache, null, _ => need));
        Assert.Null(MusicDownload.SpaceProblem(manifest, m.Cache, null, _ => null));        // cannot be told: not refused
        m.Part(m.Body[..2_500_000]);                                                        // most of it is here already
        Assert.Null(MusicDownload.SpaceProblem(manifest, m.Cache, null, _ => 2_000_000));
        Assert.Empty(server.RangeStarts);
    }

    [Fact]
    public void No_room_on_the_card_is_found_before_anything_is_asked_for()
    {
        using var m = new Made();
        var (server, manifest) = m.Serve();
        string card = m.Card();
        long need = m.File.Size + 1_000_000;
        Assert.Equal(MusicText.NoRoomOnCard(need, 1_500_000), MusicDownload.SpaceProblem(manifest, m.Cache, card, d => d == card ? 1_500_000 : long.MaxValue));
        Assert.Null(MusicDownload.SpaceProblem(manifest, m.Cache, card, d => d == card ? need : long.MaxValue));
        m.Cached();                                                                          // on this PC already: the card is still checked
        Assert.Equal(MusicText.NoRoomOnCard(need, 1_500_000), MusicDownload.SpaceProblem(manifest, m.Cache, card, d => d == card ? 1_500_000 : 0));
        Assert.Empty(server.RangeStarts);
    }

    [Fact]
    public async Task A_cancel_stops_it_and_what_arrived_stays_for_the_next_try()
    {
        using var m = new Made();
        var gate = new TaskCompletionSource();
        var (server, manifest) = m.Serve(n => n == 0 ? new Answer(CutAfter: 1_500_000, Gate: gate.Task) : new Answer());
        using var http = new HttpClient();
        using var cts = new CancellationTokenSource();
        var got = new Progress(v => { if (v.Done >= 1_000_000) cts.Cancel(); });
        await Assert.ThrowsAnyAsync<OperationCanceledException>(() => MusicDownload.FetchAsync(http, manifest, m.Cache, got, cts.Token, Made.Fast));
        gate.SetResult();
        Assert.False(File.Exists(m.Cache.PathOf(m.File)));
        long part = m.Cache.PartBytes(m.File);
        Assert.InRange(part, 1, m.File.Size - 1);
        string path = await MusicDownload.FetchAsync(http, manifest, m.Cache, options: Made.Fast);      // the next try
        Assert.Equal(m.Body, File.ReadAllBytes(path));
        Assert.Equal(part, server.RangeStarts[^1]);
    }

    sealed class Progress(Action<(long Done, long Total)> a) : IProgress<(long Done, long Total)>
    {
        public void Report((long Done, long Total) v) => a(v);
    }

    [Fact]
    public async Task The_cached_file_is_used_again_without_the_network()
    {
        using var m = new Made();
        var (server, manifest) = m.Serve();
        using var http = new HttpClient();
        string first = await MusicDownload.FetchAsync(http, manifest, m.Cache, options: Made.Fast);
        server.Dispose();                                                                    // offline from here on
        string again = await MusicDownload.FetchAsync(http, m.Gone(), m.Cache, options: Made.Fast);
        Assert.Equal(first, again);
        Assert.Single(server.RangeStarts);
    }

    [Fact]
    public void A_folders_free_space_can_be_told_on_this_system_also_for_a_folder_not_made_yet()
    {
        // null would mean "cannot be told", and then nothing is refused: on Windows, a Mac and Linux alike it is a number
        using var m = new Made();
        Assert.True(MusicDownload.Free(m.Tmp.Dir) > 0);
        Assert.True(MusicDownload.Free(Path.Combine(m.Tmp.Dir, "not", "made", "yet")) > 0);
    }
}
