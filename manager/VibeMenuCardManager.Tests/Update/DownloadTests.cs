// Aether Card Manager, GPL-3.0-or-later.
// The update's download against a real local HTTP server that is slow, stalls, drops the connection or ignores a
// range: the 1.2 GB package must arrive on an ordinary line, be written to disk as it comes, go on from where a
// broken connection stopped, and end with a message (never an exception of another kind) when it cannot.
using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Update;

namespace VibeMenuCardManager.Tests.Update;

/// <summary>How the server answers one request for the package: `Chunk` bytes every `DelayMs`; after `CutAfter` bytes
/// of this answer (-1: never) it closes the connection, or with `Stall` holds it open and sends no more; `Gate`, when
/// set, is waited for at that point and the rest is then sent; `IgnoreRange` answers a range request with the whole
/// file; `Status` answers with that error and no body; `Page` answers 200 with that many bytes of something else (a
/// Wi-Fi login page).</summary>
sealed record Answer(int Chunk = 65536, int DelayMs = 0, long CutAfter = -1, bool Stall = false, bool IgnoreRange = false, Task? Gate = null, int Status = 0, int Page = 0);

/// <summary>A small HTTP/1.1 server on 127.0.0.1 (one answer per connection): /pkg serves `body` as `plan` says for
/// the n-th request (from 0), /sums serves `sums`.</summary>
sealed class SlowServer : IDisposable
{
    readonly TcpListener _l = new(IPAddress.Loopback, 0);
    readonly CancellationTokenSource _stop = new();
    readonly byte[] _body;
    readonly string _sums;
    readonly Func<int, Answer> _plan;
    int _n;
    /// <summary>The first byte each request for the package asked for (0: no Range header).</summary>
    public readonly List<long> RangeStarts = [];

    public SlowServer(byte[] body, string sums, Func<int, Answer> plan)
    {
        (_body, _sums, _plan) = (body, sums, plan);
        _l.Start();
        _ = Task.Run(Accept);
    }

    public string Url(string path) => $"http://127.0.0.1:{((IPEndPoint)_l.LocalEndpoint).Port}/{path}";

    async Task Accept()
    {
        try { while (true) { var c = await _l.AcceptTcpClientAsync(_stop.Token); _ = Task.Run(() => Serve(c)); } }
        catch (Exception e) when (e is OperationCanceledException or SocketException or ObjectDisposedException) { }
    }

    async Task Serve(TcpClient c)
    {
        try
        {
            using var _ = c;
            var s = c.GetStream();
            var head = new StringBuilder();
            var one = new byte[1];
            while (!head.ToString().EndsWith("\r\n\r\n", StringComparison.Ordinal))
            {
                if (await s.ReadAsync(one, _stop.Token) == 0) return;
                head.Append((char)one[0]);
            }
            string h = head.ToString();
            if (h.StartsWith("GET /sums", StringComparison.Ordinal))
            {
                byte[] t = Encoding.ASCII.GetBytes(_sums);
                await s.WriteAsync(Encoding.ASCII.GetBytes($"HTTP/1.1 200 OK\r\nContent-Length: {t.Length}\r\nConnection: close\r\n\r\n"), _stop.Token);
                await s.WriteAsync(t, _stop.Token);
                return;
            }
            Answer a;
            long from = 0;
            var m = System.Text.RegularExpressions.Regex.Match(h, @"\r\nRange: bytes=(\d+)-\r\n", System.Text.RegularExpressions.RegexOptions.IgnoreCase);
            lock (RangeStarts)
            {
                a = _plan(_n++);
                if (m.Success) from = long.Parse(m.Groups[1].Value);
                RangeStarts.Add(from);
            }
            if (a.Status != 0 || a.Page != 0)
            {
                byte[] page = Encoding.ASCII.GetBytes(new string('x', a.Page));
                await s.WriteAsync(Encoding.ASCII.GetBytes($"HTTP/1.1 {(a.Status != 0 ? a.Status + " Later" : "200 OK")}\r\nContent-Length: {page.Length}\r\nConnection: close\r\n\r\n"), _stop.Token);
                await s.WriteAsync(page, _stop.Token);
                return;
            }
            if (a.IgnoreRange) from = 0;
            if (from > _body.Length) from = _body.Length;
            string status = from > 0 ? $"HTTP/1.1 206 Partial Content\r\nContent-Range: bytes {from}-{_body.Length - 1}/{_body.Length}\r\n" : "HTTP/1.1 200 OK\r\n";
            await s.WriteAsync(Encoding.ASCII.GetBytes($"{status}Content-Length: {_body.Length - from}\r\nAccept-Ranges: bytes\r\nConnection: close\r\n\r\n"), _stop.Token);
            long sent = 0;
            while (from + sent < _body.Length)
            {
                if (a.CutAfter >= 0 && sent >= a.CutAfter)
                {
                    await s.FlushAsync(_stop.Token);
                    if (a.Gate != null) { await a.Gate.WaitAsync(_stop.Token); a = a with { CutAfter = -1 }; continue; }
                    if (a.Stall) await Task.Delay(Timeout.Infinite, _stop.Token);
                    return;                                                     // the connection drops mid-file
                }
                long left = _body.Length - from - sent;
                int n = (int)Math.Min(a.Chunk, a.CutAfter >= 0 ? Math.Min(left, a.CutAfter - sent) : left);
                await s.WriteAsync(_body.AsMemory((int)(from + sent), n), _stop.Token);
                sent += n;
                if (a.DelayMs > 0) await Task.Delay(a.DelayMs, _stop.Token);
            }
        }
        catch (Exception e) when (e is OperationCanceledException or IOException or SocketException or ObjectDisposedException) { }
    }

    public void Dispose() { _stop.Cancel(); _l.Stop(); }
}

public class DownloadTests
{
    const string Name = "AetherCardManager-win-x64-0.3.zip";

    static (SlowServer Server, ReleaseInfo R, byte[] Body) Serve(int size, Func<int, Answer> plan, bool sums = true)
    {
        byte[] body = TempCard.DataBytes(7, size);
        var server = new SlowServer(body, $"{Convert.ToHexStringLower(SHA256.HashData(body))}  {Name}\n", plan);
        var assets = new List<ReleaseAsset> { new(Name, server.Url("pkg"), size) };
        if (sums) assets.Add(new(AppUpdate.SumsName, server.Url("sums"), 80));
        return (server, new ReleaseInfo("0.3", "v0.3", "", AppUpdate.ReleasesPage, assets), body);
    }

    // 0.2: GetByteArrayAsync under HttpClient's whole-request time limit (100 s by default) -- 1.2 GB needs 100 Mbit/s.
    // Here the limit is 1 s and the file takes 3 s at a steady pace.
    [Fact]
    public async Task A_download_that_takes_longer_than_the_clients_time_limit_still_arrives()
    {
        using var t = new TempCard();
        var (server, r, body) = Serve(300_000, _ => new Answer(Chunk: 20_000, DelayMs: 200));
        using var _ = server;
        using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(1) };
        string path = await AppUpdate.DownloadVerifiedAsync(http, r, r.Assets[0], t.Dir);
        Assert.Equal(body, File.ReadAllBytes(path));
    }

    // 0.2 held the whole package in memory until its last byte: with half of it sent, nothing was on disk; and a
    // response larger than the client's buffer limit could not be taken at all.
    [Fact]
    public async Task The_package_is_written_to_disk_as_it_arrives()
    {
        using var t = new TempCard();
        var gate = new TaskCompletionSource();
        var (server, r, body) = Serve(400_000, _ => new Answer(CutAfter: 200_000, Gate: gate.Task));
        using var _ = server;
        using var http = new HttpClient { MaxResponseContentBufferSize = 65536 };
        var download = AppUpdate.DownloadVerifiedAsync(http, r, r.Assets[0], t.Dir);
        long onDisk = 0;
        for (int i = 0; i < 100 && onDisk < 100_000 && !download.IsCompleted; i++)
        {
            await Task.Delay(100);
            onDisk = Directory.GetFiles(t.Dir).Sum(f => { try { return new FileInfo(f).Length; } catch (IOException) { return 0; } });
        }
        gate.SetResult();
        Assert.True(onDisk >= 100_000, $"with half of the package sent, {onDisk} B of it were on disk");
        Assert.Equal(body, File.ReadAllBytes(await download));
    }

    [Fact]
    public async Task A_dropped_connection_goes_on_from_where_it_stopped()
    {
        using var t = new TempCard();
        var (server, r, body) = Serve(400_000, n => n == 0 ? new Answer(CutAfter: 150_000) : new Answer());
        using var _ = server;
        using var http = new HttpClient();
        string path = await AppUpdate.DownloadVerifiedAsync(http, r, r.Assets[0], t.Dir);
        Assert.Equal(body, File.ReadAllBytes(path));
        Assert.Equal(2, server.RangeStarts.Count);
        Assert.Equal(0, server.RangeStarts[0]);
        Assert.InRange(server.RangeStarts[1], 1, 150_000);          // the second request asked only for the rest
    }

    static readonly AppUpdate.DownloadOptions Quick = new(TimeSpan.FromSeconds(2), 2, TimeSpan.FromMilliseconds(50));

    // The limit is on silence, never on the whole download: 6 s of steady arrival under a 2 s limit.
    [Fact]
    public async Task A_slow_steady_download_outlasts_the_limit_on_silence()
    {
        using var t = new TempCard();
        var (server, r, body) = Serve(400_000, _ => new Answer(Chunk: 20_000, DelayMs: 300));
        using var _ = server;
        using var http = new HttpClient();
        Assert.Equal(body, File.ReadAllBytes(await AppUpdate.DownloadVerifiedAsync(http, r, r.Assets[0], t.Dir, options: Quick)));
        Assert.Equal([0L], server.RangeStarts);
    }

    // A connection that goes silent: 0.2 waited out its 100 s and then threw a TaskCanceledException nothing caught.
    [Fact]
    public async Task A_stalled_download_ends_with_a_message_and_what_arrived_is_kept_for_the_next_try()
    {
        using var t = new TempCard();
        bool stalls = true;
        var (server, r, body) = Serve(400_000, n => stalls ? new Answer(CutAfter: n == 0 ? 100_000 : 0, Stall: true) : new Answer());
        using var _ = server;
        using var http = new HttpClient { Timeout = Timeout.InfiniteTimeSpan };
        var log = new List<string>();
        var clock = System.Diagnostics.Stopwatch.StartNew();
        var e = await Assert.ThrowsAsync<UpdateException>(() => AppUpdate.DownloadVerifiedAsync(http, r, r.Assets[0], t.Dir, options: Quick, log: log.Add));
        Assert.InRange(clock.Elapsed.TotalSeconds, 3, 60);                          // two tries of 2 s of silence, not one long wait
        Assert.Contains("nothing arrived for 2 s", e.Message);
        Assert.Contains("100,000 B of the 400,000 B", e.Message);
        Assert.Contains(log, l => l.Contains("nothing arrived", StringComparison.Ordinal));
        Assert.False(File.Exists(Path.Combine(t.Dir, Name)));
        Assert.Equal(100_000, new FileInfo(Path.Combine(t.Dir, Name + ".part")).Length);

        stalls = false;                                                             // the player clicks again later
        int before = server.RangeStarts.Count;
        Assert.Equal(body, File.ReadAllBytes(await AppUpdate.DownloadVerifiedAsync(http, r, r.Assets[0], t.Dir, options: Quick)));
        Assert.Equal(100_000, server.RangeStarts[before]);
        Assert.False(File.Exists(Path.Combine(t.Dir, Name + ".part")));
    }

    // The folder is named for the version alone, and a release can be cut again under the same names: a part left by an
    // earlier download may be of another build. The finished file then fails its check and is fetched once more, whole.
    [Fact]
    public async Task A_part_of_another_build_left_by_an_earlier_run_is_thrown_away_and_the_file_fetched_whole()
    {
        using var t = new TempCard();
        var (server, r, body) = Serve(400_000, _ => new Answer());
        using var _ = server;
        File.WriteAllBytes(Path.Combine(t.Dir, Name + ".part"), new byte[150_000]);
        var log = new List<string>();
        using var http = new HttpClient();
        Assert.Equal(body, File.ReadAllBytes(await AppUpdate.DownloadVerifiedAsync(http, r, r.Assets[0], t.Dir, options: Quick, log: log.Add)));
        Assert.Equal([150_000L, 0L], server.RangeStarts);
        Assert.Contains(log, l => l.Contains("again from the start", StringComparison.Ordinal));

        File.WriteAllBytes(Path.Combine(t.Dir, Name + ".part"), new byte[500_000]);     // and one longer than the file is not gone on from
        Assert.Equal(body, File.ReadAllBytes(await AppUpdate.DownloadVerifiedAsync(http, r, r.Assets[0], t.Dir, options: Quick)));
        Assert.Equal(0, server.RangeStarts[^1]);
    }

    [Fact]
    public async Task A_server_that_answers_a_range_with_the_whole_file_does_not_get_it_written_twice()
    {
        using var t = new TempCard();
        var (server, r, body) = Serve(400_000, n => n == 0 ? new Answer(CutAfter: 150_000) : new Answer(IgnoreRange: true));
        using var _ = server;
        using var http = new HttpClient();
        Assert.Equal(body, File.ReadAllBytes(await AppUpdate.DownloadVerifiedAsync(http, r, r.Assets[0], t.Dir, options: Quick)));
    }

    [Fact]
    public async Task Progress_is_told_and_a_cancel_ends_the_download_as_a_cancel()
    {
        using var t = new TempCard();
        var (server, r, body) = Serve(3_000_000, _ => new Answer(Chunk: 100_000, DelayMs: 20));
        using var _ = server;
        using var http = new HttpClient();
        var told = new List<(long Done, long Total)>();
        await AppUpdate.DownloadVerifiedAsync(http, r, r.Assets[0], t.Dir, progress: new Immediate(told.Add));
        Assert.True(told.Count >= 2 && told[^1] == (3_000_000, 3_000_000) && told.Select(x => x.Done).SequenceEqual(told.Select(x => x.Done).Order()), string.Join(" ", told));

        using var cancel = new CancellationTokenSource(300);
        await Assert.ThrowsAnyAsync<OperationCanceledException>(() => AppUpdate.DownloadVerifiedAsync(http, r, r.Assets[0], Path.Combine(t.Dir, "2"), cancel.Token));
    }

// Rudger's review (2026-12-23): a 503 while resuming deleted a 2,000,000 B part while the message said "What arrived
    // is kept". Only an answer that says the part cannot be gone on from (416, a range that does not fit) may delete it.
    [Theory]
    [InlineData(503, 0)]        // a server error that passes
    [InlineData(0, 5000)]       // 200 with something that is not the package: a Wi-Fi login page
    public async Task A_passing_error_while_resuming_keeps_the_part(int status, int page)
    {
        using var t = new TempCard();
        bool broken = true;
        var (server, r, body) = Serve(400_000, _ => broken ? new Answer(Status: status, Page: page) : new Answer());
        using var _ = server;
        using var http = new HttpClient();
        string part = Path.Combine(t.Dir, Name + ".part");
        File.WriteAllBytes(part, body[..200_000]);
        var e = await Assert.ThrowsAsync<UpdateException>(() => AppUpdate.DownloadVerifiedAsync(http, r, r.Assets[0], t.Dir, options: Quick));
        Assert.Contains("What arrived is kept", e.Message);
        Assert.Equal(body[..200_000], File.ReadAllBytes(part));
        broken = false;
        Assert.Equal(body, File.ReadAllBytes(await AppUpdate.DownloadVerifiedAsync(http, r, r.Assets[0], t.Dir, options: Quick)));
        Assert.Equal(200_000, server.RangeStarts[^1]);
    }

    [Fact]
    public async Task A_login_page_is_not_taken_for_the_package_when_nothing_has_arrived_yet()
    {
        using var t = new TempCard();
        var (server, r, _) = Serve(400_000, _ => new Answer(Page: 5000));
        using var __ = server;
        using var http = new HttpClient();
        var e = await Assert.ThrowsAsync<UpdateException>(() => AppUpdate.DownloadVerifiedAsync(http, r, r.Assets[0], t.Dir, options: Quick));
        Assert.Contains("not the package", e.Message);
        Assert.False(File.Exists(Path.Combine(t.Dir, Name + ".part")) && new FileInfo(Path.Combine(t.Dir, Name + ".part")).Length > 0);
    }

    // A refused or failed install must not cost another 1.2 GB: the finished file is checked and used again.
    [Fact]
    public async Task A_finished_download_is_used_again_and_a_damaged_one_fetched_again()
    {
        using var t = new TempCard();
        var (server, r, body) = Serve(400_000, _ => new Answer());
        using var _ = server;
        using var http = new HttpClient();
        string path = await AppUpdate.DownloadVerifiedAsync(http, r, r.Assets[0], t.Dir, options: Quick);
        Assert.Single(server.RangeStarts);
        var told = new List<(long Done, long Total)>();
        Assert.Equal(path, await AppUpdate.DownloadVerifiedAsync(http, r, r.Assets[0], t.Dir, progress: new Immediate(told.Add), options: Quick));
        Assert.Single(server.RangeStarts);                                  // not asked for again
        Assert.Equal((400_000, 400_000), told[^1]);
        File.WriteAllBytes(path, new byte[400_000]);                        // the right size, the wrong bytes
        Assert.Equal(body, File.ReadAllBytes(await AppUpdate.DownloadVerifiedAsync(http, r, r.Assets[0], t.Dir, options: Quick)));
        Assert.Equal(2, server.RangeStarts.Count);
    }

    // 1.2 GB into the temp folder and 1.4 GB unpacked into the app's: said before the download, not as "disk full" after.
    [Fact]
    public void Too_little_free_space_is_said_before_the_download()
    {
        long gb = 1L << 30;
        string app = OperatingSystem.IsWindows() ? @"D:\Saturn\app" : "/mnt/d/app", tmp = OperatingSystem.IsWindows() ? @"C:\Temp\u" : "/tmp/u";
        string d = Path.GetPathRoot(app)!, c = Path.GetPathRoot(tmp)!;
        long? Free(string root, long onC, long onD) => OperatingSystem.IsWindows() ? (root == c ? onC : onD) : onC;
        AppUpdate.CheckSpace(app, tmp, gb, 0, root => Free(root, 4 * gb, 4 * gb));
        AppUpdate.CheckSpace(app, tmp, gb, 0, _ => null);                    // a volume that cannot be asked is not refused
        var e = Assert.Throws<UpdateException>(() => AppUpdate.CheckSpace(app, tmp, gb, 0, root => Free(root, gb / 2, gb / 2)));
        Assert.Contains("free space", e.Message);
        Assert.Contains("0.5 GB", e.Message);
        // one volume holds both the download and the unpacked version: about 2.3 times the package
        e = Assert.Throws<UpdateException>(() => AppUpdate.CheckSpace(tmp, tmp, gb, 0, _ => 2 * gb));
        Assert.Contains("2.3 GB", e.Message);
        AppUpdate.CheckSpace(tmp, tmp, gb, gb, _ => 3 * gb / 2);             // the package is already downloaded: only the unpacking counts
    }

    sealed class Immediate(Action<(long, long)> to) : IProgress<(long, long)> { public void Report((long, long) value) => to(value); }
}
