// Aether Card Manager, GPL-3.0-or-later.
// Which menu music belongs to this build: its size, checksum and pieces (manager/release/music_manifest.py writes the file).
using System.Reflection;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Music;

public sealed class MusicException(string message, Exception? inner = null) : Exception(message, inner);

/// <param name="Sha256">In small hex letters.</param>
public sealed record MusicFile(string Name, long Size, string Sha256);

/// <summary>One piece of the file; joined in the manifest's order they are the whole.</summary>
public sealed record MusicPiece(string Name, long Size, string Sha256);

/// <param name="BaseUrl">Ends in '/'; the pieces' names follow it.</param>
public sealed partial record MusicManifest(string BaseUrl, MusicFile File)
{
    /// <summary>The pieces in order; none means that the file is fetched whole.</summary>
    public IReadOnlyList<MusicPiece> Pieces { get; init; } = [];
    /// <summary>Counted up with each new music: main's manifest replaces this build's when it is higher.</summary>
    public int MusicVersion { get; init; } = 1;

    /// <summary>GitHub warns above 50 MiB and refuses files over 100 MiB.</summary>
    public const long MaxPiece = 50L * 1024 * 1024;
    /// <summary>The manifest on main, read before a download.</summary>
    public const string OnMain = "https://raw.githubusercontent.com/likeagfeld/Aether/main/manager/VibeMenuCardManager.Core/Music/music-manifest.json";
    /// <summary>Where the menu looks for its music (menu/app/audio.h, OM_PATH_MUSIC).</summary>
    public const string CardPath = "aether/MUSIC/BGM.MUS";
    public const string FileName = "BGM.MUS";
    public const string ResourceName = "music-manifest.json";
    /// <summary>Names another place to fetch from; size and sha256 must be right all the same.</summary>
    public const string UrlVariable = "AETHER_MUSIC_URL";

    [GeneratedRegex("^https://raw\\.githubusercontent\\.com/likeagfeld/Aether/main/music/([1-9][0-9]*)/$")]
    private static partial Regex MainUrl();
    [GeneratedRegex("^[0-9a-f]{64}$")]
    private static partial Regex Hex64();

    static string? Elsewhere => Environment.GetEnvironmentVariable(UrlVariable) is { Length: > 0 } o ? (o.EndsWith('/') ? o : o + "/") : null;

    public string Url => (Elsewhere ?? BaseUrl) + File.Name;
    public string PieceUrl(MusicPiece p) => (Elsewhere ?? BaseUrl) + p.Name;
    /// <summary>Where the newest manifest is read from.</summary>
    public static string ManifestUrl => Elsewhere is string o ? o + ResourceName : OnMain;

    public string SizeText => MusicText.Mb(File.Size);

    /// <summary>What is wrong with a manifest; empty when it is good. The same rules as in Music.targets and
    /// music_manifest.py --check.</summary>
    public static IReadOnlyList<string> Problems(string json)
    {
        var o = new List<string>();
        JsonElement root;
        try { root = JsonDocument.Parse(json).RootElement; }
        catch (JsonException e) { return [$"not JSON: {e.Message}"]; }
        if (root.ValueKind != JsonValueKind.Object) return ["not a JSON object"];
        if (!root.TryGetProperty("version", out var v) || v.ValueKind != JsonValueKind.Number || !v.TryGetInt32(out int ver) || ver != 2) o.Add("version is not 2");
        int music = root.TryGetProperty("music_version", out var mv) && mv.ValueKind == JsonValueKind.Number && mv.TryGetInt32(out int mvn) ? mvn : 0;
        if (music < 1) o.Add("music_version is not a number from 1 up");
        if (!root.TryGetProperty("base_url", out var u) || u.ValueKind != JsonValueKind.String || MainUrl().Match(u.GetString()!) is not { Success: true } at ||
            at.Groups[1].Value != music.ToString(System.Globalization.CultureInfo.InvariantCulture))
            o.Add("base_url is not https://raw.githubusercontent.com/likeagfeld/Aether/main/music/<music_version>/");
        if (!root.TryGetProperty("files", out var files) || files.ValueKind != JsonValueKind.Array) { o.Add("no files list"); return o; }
        if (files.GetArrayLength() == 0) { o.Add("no file is listed (the release cut fills it in: manager/release/music_manifest.py)"); return o; }
        if (files.GetArrayLength() != 1) o.Add($"{files.GetArrayLength()} files are listed: the menu reads one, {FileName}");
        foreach (var f in files.EnumerateArray())
        {
            string name = f.ValueKind == JsonValueKind.Object && f.TryGetProperty("name", out var n) && n.ValueKind == JsonValueKind.String ? n.GetString()! : "";
            if (name != FileName) o.Add($"a file is named '{name}', not {FileName}");
            if (f.ValueKind != JsonValueKind.Object) continue;
            if (!f.TryGetProperty("card_path", out var c) || c.ValueKind != JsonValueKind.String || c.GetString() != CardPath) o.Add($"{name}: card_path is not {CardPath}");
            if (!f.TryGetProperty("size", out var s) || s.ValueKind != JsonValueKind.Number || !s.TryGetInt64(out long size) || size <= 0) o.Add($"{name}: no size");
            if (!f.TryGetProperty("sha256", out var h) || h.ValueKind != JsonValueKind.String || !Hex64().IsMatch(h.GetString()!)) o.Add($"{name}: no sha256 (64 lower-case hex digits)");
        }
        if (!root.TryGetProperty("pieces", out var pieces) || pieces.ValueKind != JsonValueKind.Array || pieces.GetArrayLength() == 0) { o.Add("no pieces are listed"); return o; }
        long sum = 0;
        int i = 0;
        foreach (var p in pieces.EnumerateArray())
        {
            string want = FormattableString.Invariant($"{FileName}.{++i:D3}");
            if (p.ValueKind != JsonValueKind.Object || !p.TryGetProperty("piece", out var pn) || pn.ValueKind != JsonValueKind.String || pn.GetString() != want) { o.Add($"piece {i} is not named {want}"); continue; }
            if (!p.TryGetProperty("bytes", out var pb) || pb.ValueKind != JsonValueKind.Number || !pb.TryGetInt64(out long bytes) || bytes <= 0 || bytes > MaxPiece) o.Add($"{want}: its bytes are not from 1 to {MaxPiece}");
            else sum += bytes;
            if (!p.TryGetProperty("piece_sha256", out var ph) || ph.ValueKind != JsonValueKind.String || !Hex64().IsMatch(ph.GetString()!)) o.Add($"{want}: no piece_sha256 (64 lower-case hex digits)");
        }
        if (o.Count == 0 && files[0].GetProperty("size").GetInt64() != sum) o.Add($"the pieces are {sum} B together, not the file's size");
        return o;
    }

    /// <summary>Reads a manifest; null when anything is wrong with it.</summary>
    public static MusicManifest? Parse(string json)
    {
        if (Problems(json).Count > 0) return null;
        var root = JsonDocument.Parse(json).RootElement;
        var f = root.GetProperty("files")[0];
        return new MusicManifest(root.GetProperty("base_url").GetString()!,
                                 new MusicFile(f.GetProperty("name").GetString()!, f.GetProperty("size").GetInt64(), f.GetProperty("sha256").GetString()!))
        {
            MusicVersion = root.GetProperty("music_version").GetInt32(),
            Pieces = [.. root.GetProperty("pieces").EnumerateArray().Select(p =>
                new MusicPiece(p.GetProperty("piece").GetString()!, p.GetProperty("bytes").GetInt64(), p.GetProperty("piece_sha256").GetString()!))],
        };
    }

    /// <summary>The one built into this program, or null.</summary>
    public static string? EmbeddedText()
    {
        using var s = typeof(MusicManifest).GetTypeInfo().Assembly.GetManifestResourceStream(ResourceName);
        if (s == null) return null;
        using var r = new StreamReader(s);
        return r.ReadToEnd();
    }

    static readonly Lazy<MusicManifest?> Once = new(() => EmbeddedText() is string t ? Parse(t) : null);

    /// <summary>This build's music. Null in a developer's build without one: then nothing about music is shown.</summary>
    public static MusicManifest? Pinned => Once.Value;

    static readonly AsyncLocal<MusicManifest?> Override = new();
    /// <summary>Tests: a made file on a local server, for this flow only.</summary>
    public static MusicManifest? OverrideForTests { get => Override.Value; set => Override.Value = value; }

    /// <summary>The newer of this build's manifest and the one kept from main.</summary>
    public static MusicManifest? Newest(MusicManifest? pinned, MusicCache cache) =>
        pinned != null && cache.Manifest() is { } kept && kept.MusicVersion > pinned.MusicVersion ? kept : pinned;

    /// <summary>What to offer. A test run sets this to give none, so that no test downloads the real music.</summary>
    public static Func<MusicManifest?> Source { get; set; } = () => Newest(Pinned, MusicCache.Default);

    public static MusicManifest? Current => OverrideForTests ?? Source();

    /// <summary>Reads the manifest at `url`; null when that fails, and the caller goes on with what it has.</summary>
    public static async Task<(string Json, MusicManifest Manifest)?> ReadAsync(HttpClient http, string url, CancellationToken token = default)
    {
        try
        {
            using var cts = CancellationTokenSource.CreateLinkedTokenSource(token);
            cts.CancelAfter(Update.AppUpdate.Timeout);
            using var resp = await http.GetAsync(url, cts.Token).ConfigureAwait(false);
            if (!resp.IsSuccessStatusCode || resp.Content.Headers.ContentLength > 1 << 20) return null;
            string json = await resp.Content.ReadAsStringAsync(cts.Token).ConfigureAwait(false);
            return Parse(json) is { } m ? (json, m) : null;
        }
        catch (Exception e) when (e is HttpRequestException or OperationCanceledException or InvalidOperationException or IOException)
        {
            token.ThrowIfCancellationRequested();
            return null;
        }
    }

    /// <summary>Reads main's manifest before a download and keeps it when it is newer. Main has only the newest pieces, so
    /// a build must follow it.</summary>
    public static async Task<MusicManifest> FollowMainAsync(HttpClient http, MusicManifest have, MusicCache cache, string? url = null, Action<string>? log = null,
                                                            CancellationToken token = default)
    {
        // only main's own manifest is followed, not a test's or a mirror's
        if (have.Pieces.Count == 0 || (url == null && !MainUrl().IsMatch(have.BaseUrl))) return have;
        if (await ReadAsync(http, url ?? ManifestUrl, token).ConfigureAwait(false) is not { } main || main.Manifest.MusicVersion <= have.MusicVersion) return have;
        log?.Invoke($"main has music version {main.Manifest.MusicVersion} (this PC had {have.MusicVersion}): followed from now on");
        cache.StoreManifest(main.Json);
        return main.Manifest;
    }
}
