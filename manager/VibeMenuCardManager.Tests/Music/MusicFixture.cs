// Aether Card Manager, GPL-3.0-or-later.
// The menu music's tests never see the real music: a made-up file (patterned bytes), a manifest that pins it, a local
// HTTP server that serves it (Update/DownloadTests.cs SlowServer: slow, cut, stalled, wrong) and a cache of the test's own.
using System.Security.Cryptography;
using VibeMenuCardManager.Core.Music;
using VibeMenuCardManager.Core.Update;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Music;

sealed class Made : IDisposable
{
    public readonly TempCard Tmp = new();
    public readonly byte[] Body;
    public readonly MusicFile File;
    public readonly MusicCache Cache;
    readonly List<IDisposable> _servers = [];

    /// <summary>Two tries, 20 ms apart, 5 s of silence: a failing download ends in well under a second.</summary>
    public static readonly AppUpdate.DownloadOptions Fast = new(TimeSpan.FromSeconds(5), 2, TimeSpan.FromMilliseconds(20));

    public Made(int size = 3_000_000, int seed = 11)
    {
        Body = TempCard.DataBytes(seed, size);
        File = new MusicFile(MusicManifest.FileName, size, Convert.ToHexStringLower(SHA256.HashData(Body)));
        Cache = new MusicCache(Path.Combine(Tmp.Dir, "app-data", "music"));
    }

    /// <summary>A server for the file (`body`: what it really sends, the pinned bytes by default) and the manifest that points at it.</summary>
    public (SlowServer Server, MusicManifest Manifest) Serve(Func<int, Answer>? plan = null, byte[]? body = null)
    {
        var s = new SlowServer(body ?? Body, "", plan ?? (_ => new Answer()));
        _servers.Add(s);
        return (s, new MusicManifest(s.Url(""), File));
    }

    /// <summary>A manifest whose server is not there (a port nothing listens on).</summary>
    public MusicManifest Gone()
    {
        var l = new System.Net.Sockets.TcpListener(System.Net.IPAddress.Loopback, 0);
        l.Start();
        int port = ((System.Net.IPEndPoint)l.LocalEndpoint).Port;
        l.Stop();
        return new MusicManifest($"http://127.0.0.1:{port}/", File);
    }

    /// <summary>The pinned bytes as a file (what a finished download leaves in the cache).</summary>
    public string Cached()
    {
        Directory.CreateDirectory(Path.GetDirectoryName(Cache.PathOf(File))!);
        System.IO.File.WriteAllBytes(Cache.PathOf(File), Body);
        return Cache.Find(File)!;
    }

    public void Part(byte[] bytes)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(Cache.PartOf(File))!);
        System.IO.File.WriteAllBytes(Cache.PartOf(File), bytes);
    }

    /// <summary>A card folder that has Aether on it (an /aether folder), under the test's own temp folder.</summary>
    public string Card(string name = "card")
    {
        string c = Path.Combine(Tmp.Dir, name);
        Directory.CreateDirectory(Path.Combine(c, "aether"));
        return c;
    }

    public void Dispose()
    {
        foreach (var s in _servers) s.Dispose();
        Tmp.Dispose();
    }
}
