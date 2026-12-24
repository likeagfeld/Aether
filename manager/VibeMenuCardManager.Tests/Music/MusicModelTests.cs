// Aether Card Manager, GPL-3.0-or-later.
// The music row's model, without a window: its lines and buttons through a download, a pause, a resume and a cancel;
// a copy already on this PC or on the card taken in place of a download; no room found before the download; and the
// music used offline once it is here.
using VibeMenuCardManager.Core.Music;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Music;

public class MusicModelTests
{
    static MusicModel Model(Made m, MusicManifest manifest, Func<string, long?>? free = null, IReadOnlyList<string>? elsewhere = null) =>
        new(manifest, m.Cache, () => new HttpClient(), free, Made.Fast) { Elsewhere = elsewhere ?? [] };

    static async Task Until(Func<bool> done, string what)
    {
        for (int i = 0; i < 400 && !done(); i++) await Task.Delay(25);
        Assert.True(done(), what);
    }

    [Fact]
    public void Before_anything_it_offers_the_music_in_the_players_words()
    {
        using var m = new Made();
        var model = Model(m, new MusicManifest("http://127.0.0.1:9/", new MusicFile("BGM.MUS", 991_250_432, new string('a', 64))));
        Assert.Equal(MusicStep.Idle, model.Step);
        Assert.Equal("Aether's menu music is a separate download (945 MB, one time). It is kept on this PC and used for every card you prepare.", model.Line);
        Assert.Equal("Add the menu music (945 MB, one time)", MusicText.Add(model.Manifest));
        Assert.False(model.CanPause || model.CanResume || model.CanCancel || model.Busy);
    }

    [Fact]
    public async Task A_download_shows_its_progress_and_ends_ready()
    {
        using var m = new Made();
        var (_, manifest) = m.Serve(_ => new Answer(Chunk: 300_000, DelayMs: 20));
        var model = Model(m, manifest);
        var lines = new List<string>();
        model.Changed += () => { lock (lines) lines.Add($"{model.Step}|{model.Line}|{model.CanPause}|{model.CanCancel}"); };
        string? path = await model.EnsureAsync();
        Assert.Equal(m.Cache.PathOf(m.File), path);
        Assert.Equal(m.Body, File.ReadAllBytes(path!));
        Assert.Equal(MusicStep.Ready, model.Step);
        Assert.Equal("The menu music is on this PC.", model.Line);
        Assert.Equal(model.Total, model.Done);
        Assert.Contains(lines, l => l.StartsWith("Downloading|Downloading the menu music: ", StringComparison.Ordinal) && l.EndsWith(" of 2 MB|True|True", StringComparison.Ordinal));
        Assert.Contains("Downloading|Downloading the menu music: 1 of 2 MB|True|True", lines);
        Assert.False(model.Busy);
    }

    [Fact]
    public async Task Pause_holds_it_and_Resume_goes_on_from_the_same_byte()
    {
        using var m = new Made();
        var gate = new TaskCompletionSource();
        var (server, manifest) = m.Serve(n => n == 0 ? new Answer(CutAfter: 1_500_000, Gate: gate.Task) : new Answer());
        var model = Model(m, manifest);
        var run = model.EnsureAsync();
        await Until(() => model.Step == MusicStep.Downloading && model.Done >= 1_000_000, "the download never got going");
        model.Pause();
        await Until(() => model.Step == MusicStep.Paused, "Pause did not pause");
        gate.SetResult();
        Assert.True(model.CanResume && model.CanCancel && !model.CanPause && model.Busy);
        long held = m.Cache.PartBytes(m.File);
        Assert.InRange(held, 1_000_000, m.File.Size - 1);
        Assert.Equal(MusicText.Paused(held, m.File.Size), model.Line);
        Assert.StartsWith("Paused at 1 of 2 MB", model.Line);
        await Task.Delay(150);
        Assert.Equal(held, m.Cache.PartBytes(m.File));                   // nothing arrives while it is paused
        Assert.False(run.IsCompleted);
        model.Resume();
        Assert.Equal(m.Cache.PathOf(m.File), await run);
        Assert.Equal(m.Body, File.ReadAllBytes(m.Cache.PathOf(m.File)));
        Assert.Equal([0L, held], server.RangeStarts);
    }

    [Fact]
    public async Task Cancel_ends_it_with_a_line_and_nothing_under_the_files_name()
    {
        using var m = new Made();
        var gate = new TaskCompletionSource();
        var (_, manifest) = m.Serve(_ => new Answer(CutAfter: 1_500_000, Gate: gate.Task));
        var model = Model(m, manifest);
        var run = model.EnsureAsync();
        await Until(() => model.Step == MusicStep.Downloading && model.Done >= 1_000_000, "the download never got going");
        model.Cancel();
        Assert.Null(await run);
        gate.SetResult();
        Assert.Equal(MusicStep.Failed, model.Step);
        Assert.Equal(MusicText.Cancelled, model.Problem);
        Assert.Equal("The download was cancelled.", model.Line);
        Assert.False(File.Exists(m.Cache.PathOf(m.File)));
        Assert.False(model.Busy);

    }

    [Fact]
    public async Task Cancel_while_it_is_paused_ends_it_too()
    {
        using var m = new Made();
        var gate = new TaskCompletionSource();
        var (_, manifest) = m.Serve(_ => new Answer(CutAfter: 1_500_000, Gate: gate.Task));
        var paused = Model(m, manifest);
        var run2 = paused.EnsureAsync();
        await Until(() => paused.Step == MusicStep.Downloading, "the second download never got going");
        paused.Pause();
        await Until(() => paused.Step == MusicStep.Paused, "Pause did not pause");
        paused.Cancel();
        Assert.Null(await run2);
        gate.SetResult();
        Assert.Equal(MusicText.Cancelled, paused.Problem);
        Assert.False(File.Exists(m.Cache.PathOf(m.File)));
    }

    [Fact]
    public async Task A_copy_left_by_an_older_version_or_on_the_card_is_taken_and_nothing_is_downloaded()
    {
        using var m = new Made();
        var (server, manifest) = m.Serve();
        string old = Path.Combine(m.Tmp.Dir, "app.old", "release", "BGM.MUS");
        Directory.CreateDirectory(Path.GetDirectoryName(old)!);
        File.WriteAllBytes(old, m.Body);
        var model = Model(m, manifest, elsewhere: [Path.Combine(m.Tmp.Dir, "app", "release", "BGM.MUS"), old]);
        Assert.Equal(m.Cache.PathOf(m.File), await model.TakeAsync());
        Assert.Equal(MusicStep.Ready, model.Step);
        Assert.Empty(server.RangeStarts);

        using var c = new Made(seed: 12);
        var (server2, manifest2) = c.Serve();
        string card = c.Card(), on = MusicCard.FileOn(card);
        Directory.CreateDirectory(Path.GetDirectoryName(on)!);
        File.WriteAllBytes(on, c.Body);
        var fromCard = Model(c, manifest2);
        Assert.Equal(c.Cache.PathOf(c.File), await fromCard.EnsureAsync(card));
        Assert.Empty(server2.RangeStarts);
        Assert.True(c.Cache.KnownOnCard(on, c.File));                    // and the card is known to have it

        using var w = new Made(seed: 13);
        var (server3, manifest3) = w.Serve();
        string card3 = w.Card(), on3 = MusicCard.FileOn(card3);
        Directory.CreateDirectory(Path.GetDirectoryName(on3)!);
        File.WriteAllBytes(on3, TempCard.DataBytes(99, w.Body.Length));  // some other music of the same size: not taken
        var other = Model(w, manifest3);
        Assert.Null(await other.TakeAsync(card3));
        Assert.Equal(MusicStep.Idle, other.Step);
        Assert.Empty(server3.RangeStarts);                               // and no download without a yes
    }

    [Fact]
    public async Task No_room_is_said_before_the_download_starts()
    {
        using var m = new Made();
        var (server, manifest) = m.Serve();
        string card = m.Card();
        var model = Model(m, manifest, free: d => d == card ? 500_000 : long.MaxValue);
        Assert.Null(await model.EnsureAsync(card));
        Assert.Equal(MusicStep.Failed, model.Step);
        Assert.Equal(MusicText.NoRoomOnCard(m.File.Size + 1_000_000, 500_000), model.Problem);
        Assert.Equal("Not enough free space on the card: the music needs 3 MB and 1 MB is free.", model.Line);
        var pc = Model(m, manifest, free: _ => 500_000);
        Assert.Null(await pc.EnsureAsync());
        Assert.Equal("Not enough free space on this PC: the music needs 3 MB and 1 MB is free.", pc.Line);
        Assert.Empty(server.RangeStarts);
        Assert.Equal(0, m.Cache.PartBytes(m.File));
    }

    [Fact]
    public async Task A_failed_download_says_why_and_the_next_try_goes_on()
    {
        using var m = new Made();
        m.Part(m.Body[..700_000]);
        var gone = Model(m, m.Gone());
        Assert.Null(await gone.EnsureAsync());
        Assert.Equal(MusicText.DidNotFinish, gone.Problem);
        Assert.Equal("The download did not finish. Check the connection and try again: it goes on from where it stopped.", gone.Line);
        var (server, manifest) = m.Serve();
        var again = Model(m, manifest);
        Assert.NotNull(await again.EnsureAsync());
        Assert.Equal([700_000L], server.RangeStarts);
        Assert.Contains("download of BGM.MUS", File.ReadAllText(Path.Combine(m.Cache.Root, "music.log")));
    }

    [Fact]
    public async Task Once_it_is_here_it_works_offline()
    {
        using var m = new Made();
        m.Cached();
        var model = new MusicModel(m.Gone(), m.Cache, () => throw new InvalidOperationException("the network was asked"), null, Made.Fast);
        Assert.Equal(m.Cache.PathOf(m.File), await model.EnsureAsync(m.Card()));
        Assert.Equal(MusicStep.Ready, model.Step);
    }
}
