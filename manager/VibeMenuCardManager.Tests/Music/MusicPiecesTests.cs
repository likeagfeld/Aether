// Aether Card Manager, GPL-3.0-or-later.
// The menu music as it lies on main: pieces, each fetched, checked against its own SHA-256 and joined; then the whole
// file is checked. A local server stands in for main. A piece that is missing, wrong or cut off never leaves a music
// file: what was checked and joined is kept, and the next try goes on from there.
using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Music;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Music;

/// <summary>A small HTTP/1.1 server on 127.0.0.1 with a file per path (one answer per connection; Range from a byte on).
/// `Plan` says how the n-th request (from 0) for a path is answered: only Status and CutAfter are looked at.</summary>
sealed class MainServer : IDisposable
{
    readonly TcpListener _l = new(IPAddress.Loopback, 0);
    readonly CancellationTokenSource _stop = new();
    readonly Dictionary<string, byte[]> _files = [];
    public Func<string, int, Answer>? Plan;
    /// <summary>Every request: its path and the first byte it asked for.</summary>
    public readonly List<(string Path, long From)> Asked = [];

    public MainServer()
    {
        _l.Start();
        _ = Task.Run(Accept);
    }

    public string Url => $"http://127.0.0.1:{((IPEndPoint)_l.LocalEndpoint).Port}/";

    public void Put(string path, byte[]? body)
    {
        lock (_files)
        {
            if (body == null) _files.Remove(path);
            else _files[path] = body;
        }
    }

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
            string path = h.Split(' ')[1].TrimStart('/');
            var range = System.Text.RegularExpressions.Regex.Match(h, @"\r\nRange: bytes=(\d+)-\r\n", System.Text.RegularExpressions.RegexOptions.IgnoreCase);
            long from = range.Success ? long.Parse(range.Groups[1].Value) : 0;
            byte[]? body;
            int n;
            lock (_files)
            {
                n = Asked.Count(x => x.Path == path);
                Asked.Add((path, from));
                _files.TryGetValue(path, out body);
            }
            var a = Plan?.Invoke(path, n) ?? new Answer();
            if (body == null || a.Status != 0)
            {
                await s.WriteAsync(Encoding.ASCII.GetBytes($"HTTP/1.1 {(a.Status != 0 ? a.Status + " Later" : "404 Not Found")}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"), _stop.Token);
                return;
            }
            if (from > body.Length) from = body.Length;
            string status = from > 0 ? $"HTTP/1.1 206 Partial Content\r\nContent-Range: bytes {from}-{body.Length - 1}/{body.Length}\r\n" : "HTTP/1.1 200 OK\r\n";
            await s.WriteAsync(Encoding.ASCII.GetBytes($"{status}Content-Length: {body.Length - from}\r\nAccept-Ranges: bytes\r\nConnection: close\r\n\r\n"), _stop.Token);
            long send = a.CutAfter >= 0 ? Math.Min(a.CutAfter, body.Length - from) : body.Length - from;
            await s.WriteAsync(body.AsMemory((int)from, (int)send), _stop.Token);
            await s.FlushAsync(_stop.Token);
        }
        catch (Exception e) when (e is OperationCanceledException or IOException or SocketException or ObjectDisposedException) { }
    }

    public void Dispose() { _stop.Cancel(); _l.Stop(); }
}

public class MusicPiecesTests
{
    const int PieceSize = 1_000_000;

    sealed class Told(List<(long Done, long Total)> to) : IProgress<(long Done, long Total)>
    {
        public void Report((long Done, long Total) value) { lock (to) to.Add(value); }
    }

    /// <summary>`m`'s file cut into pieces of 1,000,000 B (3 of them, or 4 with a rest), on a server, and the manifest that names them.</summary>
    static (MainServer Server, MusicManifest Manifest, List<byte[]> Cut) OnMain(Made m, MainServer? server = null)
    {
        server ??= new MainServer();
        var cut = new List<byte[]>();
        var pieces = new List<MusicPiece>();
        for (int at = 0; at < m.Body.Length; at += PieceSize)
        {
            byte[] b = m.Body[at..Math.Min(m.Body.Length, at + PieceSize)];
            string name = $"BGM.MUS.{cut.Count + 1:D3}";
            cut.Add(b);
            pieces.Add(new MusicPiece(name, b.Length, Convert.ToHexStringLower(SHA256.HashData(b))));
            server.Put(name, b);
        }
        return (server, new MusicManifest(server.Url, m.File) { Pieces = pieces }, cut);
    }

    static Task<string> Fetch(Made m, MusicManifest manifest, List<string>? log = null)
    {
        var http = new HttpClient();
        return MusicDownload.FetchAsync(http, manifest, m.Cache, options: Made.Fast, log: log == null ? null : log.Add);
    }

    static void NothingIsNamed(Made m)
    {
        Assert.False(File.Exists(m.Cache.PathOf(m.File)));
        Assert.Null(m.Cache.Find(m.File));
    }

    static string[] Left(Made m) => Directory.Exists(Path.Combine(m.Cache.Root, m.File.Sha256))
        ? [.. Directory.GetFiles(Path.Combine(m.Cache.Root, m.File.Sha256)).Select(f => Path.GetFileName(f)!).Order(StringComparer.Ordinal)] : [];

    [Fact]
    public async Task The_pieces_are_fetched_in_order_joined_and_the_file_lands_under_its_hash()
    {
        using var m = new Made(3_400_000);
        var (server, manifest, _) = OnMain(m);
        using var stop = server;
        var told = new List<(long Done, long Total)>();
        string path = await MusicDownload.FetchAsync(new HttpClient(), manifest, m.Cache, new Told(told), options: Made.Fast);
        Assert.Equal(m.Cache.PathOf(m.File), path);
        Assert.Equal(m.Body, File.ReadAllBytes(path));
        Assert.Equal(new (string, long)[] { ("BGM.MUS.001", 0), ("BGM.MUS.002", 0), ("BGM.MUS.003", 0), ("BGM.MUS.004", 0) }, server.Asked);
        Assert.Equal(["BGM.MUS", "BGM.MUS.ok"], Left(m));                // no part, no piece, nothing else
        Assert.Equal(path, m.Cache.Find(m.File));
        // the progress is of the whole file and never goes back
        Assert.All(told, t => Assert.Equal(3_400_000, t.Total));
        Assert.Equal(told.Select(t => t.Done).Order(), told.Select(t => t.Done));
        Assert.Equal(3_400_000, told[^1].Done);
    }

    [Fact]
    public async Task A_missing_piece_ends_with_no_music_file_and_the_next_try_goes_on_after_the_pieces_it_has()
    {
        using var m = new Made();
        var (server, manifest, cut) = OnMain(m);
        using var stop = server;
        server.Put("BGM.MUS.002", null);                                 // main has the manifest, not yet this piece
        var log = new List<string>();
        var e = await Assert.ThrowsAsync<MusicException>(() => Fetch(m, manifest, log));
        Assert.Equal(MusicText.DidNotFinish, e.Message);
        NothingIsNamed(m);
        Assert.Equal(cut[0], File.ReadAllBytes(m.Cache.PartOf(m.File))); // the checked first piece is kept
        Assert.Contains(log, l => l.Contains("BGM.MUS.002") && l.Contains("404"));
        server.Put("BGM.MUS.002", cut[1]);
        server.Asked.Clear();
        string path = await Fetch(m, manifest);
        Assert.Equal(m.Body, File.ReadAllBytes(path));
        Assert.Equal(new (string, long)[] { ("BGM.MUS.002", 0), ("BGM.MUS.003", 0) }, server.Asked);   // the first piece is not asked for again
    }

    [Fact]
    public async Task A_piece_with_the_wrong_checksum_is_never_joined_and_no_music_file_is_left()
    {
        using var m = new Made();
        var (server, manifest, cut) = OnMain(m);
        using var stop = server;
        server.Put("BGM.MUS.002", TempCard.DataBytes(99, PieceSize));    // the right size, other bytes
        var log = new List<string>();
        var e = await Assert.ThrowsAsync<MusicException>(() => Fetch(m, manifest, log));
        Assert.Equal(MusicText.Damaged, e.Message);
        NothingIsNamed(m);
        Assert.Equal(cut[0], File.ReadAllBytes(m.Cache.PartOf(m.File)));
        Assert.False(File.Exists(m.Cache.PieceOf(m.File)));
        Assert.Contains(log, l => l.Contains("BGM.MUS.002") && l.Contains(manifest.Pieces[1].Sha256));
        Assert.DoesNotContain(server.Asked, a => a.Path == "BGM.MUS.003");   // nothing after it is fetched
        server.Put("BGM.MUS.002", cut[1]);
        Assert.Equal(m.Body, File.ReadAllBytes(await Fetch(m, manifest)));
    }

    [Fact]
    public async Task A_piece_cut_off_on_the_way_is_gone_on_from_the_byte_it_stopped_at()
    {
        using var m = new Made();
        var (server, manifest, _) = OnMain(m);
        using var stop = server;
        server.Plan = (path, n) => path == "BGM.MUS.002" && n == 0 ? new Answer(CutAfter: 400_000) : new Answer();
        string path = await Fetch(m, manifest);
        Assert.Equal(m.Body, File.ReadAllBytes(path));
        Assert.Equal(new (string, long)[] { ("BGM.MUS.001", 0), ("BGM.MUS.002", 0), ("BGM.MUS.002", 400_000), ("BGM.MUS.003", 0) }, server.Asked);
    }

    [Fact]
    public async Task A_piece_an_earlier_run_left_half_fetched_is_gone_on_from_and_one_that_spoils_the_checksum_is_fetched_once_more()
    {
        using var m = new Made();
        var (server, manifest, cut) = OnMain(m);
        using var stop = server;
        Directory.CreateDirectory(Path.GetDirectoryName(m.Cache.PieceOf(m.File))!);
        File.WriteAllBytes(m.Cache.PieceOf(m.File), cut[0][..300_000]);
        Assert.Equal(300_000, m.Cache.PartBytes(m.File));
        Assert.Equal(m.Body, File.ReadAllBytes(await Fetch(m, manifest)));
        Assert.Equal(("BGM.MUS.001", 300_000L), server.Asked[0]);
        // and a stale half of something else: the piece does not match, is dropped and fetched whole, once
        using var m2 = new Made(seed: 12);
        var (server2, manifest2, _) = OnMain(m2);
        using var stop2 = server2;
        Directory.CreateDirectory(Path.GetDirectoryName(m2.Cache.PieceOf(m2.File))!);
        File.WriteAllBytes(m2.Cache.PieceOf(m2.File), TempCard.DataBytes(5, 300_000));
        Assert.Equal(m2.Body, File.ReadAllBytes(await Fetch(m2, manifest2)));
        Assert.Equal(new (string, long)[] { ("BGM.MUS.001", 300_000), ("BGM.MUS.001", 0) }, server2.Asked.Take(2));
    }

    [Fact]
    public async Task What_an_earlier_run_joined_is_kept_only_as_far_as_its_pieces_check_out()
    {
        using var m = new Made();
        var (server, manifest, cut) = OnMain(m);
        using var stop = server;
        // a part with the first piece, then a second piece that is not the manifest's, then half of a third
        m.Part([.. cut[0], .. TempCard.DataBytes(5, PieceSize), .. cut[2][..500_000]]);
        Assert.Equal(m.Body, File.ReadAllBytes(await Fetch(m, manifest)));
        Assert.Equal(new (string, long)[] { ("BGM.MUS.002", 0), ("BGM.MUS.003", 0) }, server.Asked);
    }

    [Fact]
    public async Task A_join_cut_off_half_way_loses_nothing_and_asks_for_nothing_again()
    {
        using var m = new Made();
        var (server, manifest, cut) = OnMain(m);
        using var stop = server;
        m.Part([.. cut[0], .. cut[1][..500_000]]);                      // the run ended while the second piece was being joined
        File.WriteAllBytes(m.Cache.PieceOf(m.File), cut[1]);             // the piece itself is still there, whole
        Assert.Equal(m.Body, File.ReadAllBytes(await Fetch(m, manifest)));
        Assert.Equal(new (string, long)[] { ("BGM.MUS.003", 0) }, server.Asked);
    }

    [Fact]
    public async Task A_manifest_newer_than_the_pieces_on_the_server_ends_with_try_again_and_never_a_mixed_file()
    {
        // main's manifest already names the new music, the pieces a cache still serves are the old one's
        using var old = new Made(seed: 11);
        using var m = new Made(seed: 12);
        var (server, _, _) = OnMain(old);
        using var stop = server;
        var (unused, manifest, cut) = OnMain(m, new MainServer());
        unused.Dispose();
        manifest = manifest with { BaseUrl = server.Url };              // the new manifest, the old server
        var e = await Assert.ThrowsAsync<MusicException>(() => Fetch(m, manifest));
        Assert.Equal(MusicText.Damaged, e.Message);
        NothingIsNamed(m);
        Assert.DoesNotContain(Left(m), f => f != "BGM.MUS.part.ok");     // not one old byte is kept
        // in its own folder (music/<music version>/) the new pieces are simply not there yet: "did not finish", the same end
        for (int i = 0; i < cut.Count; i++) server.Put($"BGM.MUS.{i + 1:D3}", null);
        Assert.Equal(MusicText.DidNotFinish, (await Assert.ThrowsAsync<MusicException>(() => Fetch(m, manifest))).Message);
        NothingIsNamed(m);
        // once main serves them, the same manifest brings the new music
        for (int i = 0; i < cut.Count; i++) server.Put($"BGM.MUS.{i + 1:D3}", cut[i]);
        Assert.Equal(m.Body, File.ReadAllBytes(await Fetch(m, manifest)));
    }

    [Fact]
    public async Task Pieces_that_each_match_but_are_not_the_file_together_leave_nothing()
    {
        using var m = new Made();
        var (server, manifest, _) = OnMain(m);
        using var stop = server;
        manifest = manifest with { File = m.File with { Sha256 = new string('0', 64) } };   // a manifest that contradicts itself
        var wrong = manifest.File;
        var e = await Assert.ThrowsAsync<MusicException>(() => Fetch(m, manifest));
        Assert.Equal(MusicText.Damaged, e.Message);
        Assert.False(File.Exists(m.Cache.PathOf(wrong)));
        Assert.False(File.Exists(m.Cache.PartOf(wrong)));
    }

    /// <summary>Requests for main's raw files go to the local server instead (the last part of the path is the file).</summary>
    sealed class ToLocal(string local) : DelegatingHandler(new HttpClientHandler())
    {
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
        {
            if (request.RequestUri!.Host == "raw.githubusercontent.com") request.RequestUri = new Uri(local + request.RequestUri.Segments[^1]);
            return base.SendAsync(request, cancellationToken);
        }
    }

    [Fact]
    public async Task The_model_asks_main_before_a_download_and_brings_the_newer_music()
    {
        // a build that pins music version 1, when main has moved on to version 2 (and no longer has version 1's pieces)
        using var old = new Made(seed: 11);
        using var m = new Made(seed: 12);
        var (server, v2, _) = OnMain(m);
        using var stop = server;
        const string Main = "https://raw.githubusercontent.com/likeagfeld/Aether/main/music/";
        string json = "{\"version\": 2, \"music_version\": 2, \"base_url\": \"" + Main + "2/\", \"files\": [{ \"name\": \"BGM.MUS\", \"card_path\": \"aether/MUSIC/BGM.MUS\", \"size\": "
                      + m.File.Size + ", \"sha256\": \"" + m.File.Sha256 + "\" }], \"pieces\": ["
                      + string.Join(", ", v2.Pieces.Select(p => $"{{ \"piece\": \"{p.Name}\", \"bytes\": {p.Size}, \"piece_sha256\": \"{p.Sha256}\" }}")) + "]}\n";
        Assert.Empty(MusicManifest.Problems(json));
        server.Put("music-manifest.json", Encoding.UTF8.GetBytes(json));
        var v1 = new MusicManifest(Main + "1/", old.File) { Pieces = [new MusicPiece("BGM.MUS.001", old.File.Size, old.File.Sha256)] };
        var model = new MusicModel(v1, m.Cache, () => new HttpClient(new ToLocal(server.Url)), null, Made.Fast) { MainManifestUrl = server.Url + "music-manifest.json" };
        string? path = await model.EnsureAsync();
        Assert.Equal(MusicStep.Ready, model.Step);
        Assert.Equal(2, model.Manifest.MusicVersion);
        Assert.Equal(m.Cache.PathOf(m.File), path);
        Assert.Equal(m.Body, File.ReadAllBytes(path!));
        Assert.Equal("music-manifest.json", server.Asked[0].Path);       // main is asked first
        Assert.Equal(2, m.Cache.Manifest()?.MusicVersion);               // and its answer is kept on this PC
    }

    [Fact]
    public void Room_is_asked_for_the_file_and_one_piece_beside_it()
    {
        using var m = new Made();
        var (server, manifest, _) = OnMain(m);
        using var stop = server;
        long whole = 3_000_000 + PieceSize, need = whole + Math.Max(1_000_000, whole / 20);
        Assert.Null(MusicDownload.SpaceProblem(manifest, m.Cache, null, _ => need));
        Assert.Equal(MusicText.NoRoomOnPc(need, need - 1), MusicDownload.SpaceProblem(manifest, m.Cache, null, _ => need - 1));
    }
}
