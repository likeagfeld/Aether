// Aether Card Manager, GPL-3.0-or-later.
// The menu music is not in the Card Manager's package: it is one file on a release of its own, fetched once per PC.
// Which file that is, is pinned in the build: Music/music-manifest.json (embedded) names it, its size and its
// SHA-256, and where it is. The release cut fills that file in (manager/release/music_manifest.py makes it from a
// folder); a packaged build is refused while it is empty or unpinned (Music/Music.targets). Nothing downloaded is ever
// run, and nothing that does not match the pin reaches a card.
using System.Reflection;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Music;

/// <summary>RED RUN: the music switched off (nothing is fetched, taken or written).</summary>
static class MusicSwitch { internal static readonly bool On = false; }

public sealed class MusicException(string message, Exception? inner = null) : Exception(message, inner);

/// <param name="Sha256">lower-case hex.</param>
public sealed record MusicFile(string Name, long Size, string Sha256);

/// <param name="BaseUrl">ends in '/': the file is at BaseUrl + its name.</param>
public sealed partial record MusicManifest(string BaseUrl, MusicFile File)
{
    /// <summary>Where the menu reads its music (menu/app/audio.h OM_PATH_MUSIC), as the installer has always put it
    /// there (Install/Installer.cs, tools/omsat/install.py).</summary>
    public const string CardPath = "aether/MUSIC/BGM.MUS";
    public const string FileName = "BGM.MUS";
    public const string ResourceName = "music-manifest.json";
    /// <summary>Another place to fetch the same file from (a mirror, a test server): the pinned size and SHA-256
    /// still decide what is accepted.</summary>
    public const string UrlVariable = "AETHER_MUSIC_URL";

    [GeneratedRegex("^https://github\\.com/likeagfeld/Aether/releases/download/[A-Za-z0-9._-]+/$")]
    private static partial Regex ReleaseUrl();
    [GeneratedRegex("^[0-9a-f]{64}$")]
    private static partial Regex Hex64();

    public string Url => (Environment.GetEnvironmentVariable(UrlVariable) is { Length: > 0 } o ? (o.EndsWith('/') ? o : o + "/") : BaseUrl) + File.Name;

    /// <summary>The size as the player reads it: "945 MB".</summary>
    public string SizeText => MusicText.Mb(File.Size);

    /// <summary>Why this manifest text is not a pinned one (empty: it is). The same rules as Music.targets and
    /// music_manifest.py --check.</summary>
    public static IReadOnlyList<string> Problems(string json)
    {
        var o = new List<string>();
        JsonElement root;
        try { root = JsonDocument.Parse(json).RootElement; }
        catch (JsonException e) { return [$"not JSON: {e.Message}"]; }
        if (root.ValueKind != JsonValueKind.Object) return ["not a JSON object"];
        if (!root.TryGetProperty("version", out var v) || v.ValueKind != JsonValueKind.Number || v.GetInt32() != 1) o.Add("version is not 1");
        if (!root.TryGetProperty("base_url", out var u) || u.ValueKind != JsonValueKind.String || !ReleaseUrl().IsMatch(u.GetString()!))
            o.Add("base_url is not https://github.com/likeagfeld/Aether/releases/download/<tag>/");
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
        return o;
    }

    /// <summary>The manifest, or null when the text is not a pinned one.</summary>
    public static MusicManifest? Parse(string json)
    {
        if (Problems(json).Count > 0) return null;
        var root = JsonDocument.Parse(json).RootElement;
        var f = root.GetProperty("files")[0];
        return new MusicManifest(root.GetProperty("base_url").GetString()!,
                                 new MusicFile(f.GetProperty("name").GetString()!, f.GetProperty("size").GetInt64(), f.GetProperty("sha256").GetString()!));
    }

    /// <summary>The embedded manifest's text (null: this build carries none).</summary>
    public static string? EmbeddedText()
    {
        using var s = typeof(MusicManifest).GetTypeInfo().Assembly.GetManifestResourceStream(ResourceName);
        if (s == null) return null;
        using var r = new StreamReader(s);
        return r.ReadToEnd();
    }

    static readonly Lazy<MusicManifest?> Once = new(() => EmbeddedText() is string t ? Parse(t) : null);

    /// <summary>What this build pins; null in a build whose manifest is empty (a developer's build): then there is
    /// no menu music to offer and nothing about it is shown.</summary>
    public static MusicManifest? Pinned => Once.Value;

    static readonly AsyncLocal<MusicManifest?> Override = new();
    /// <summary>Tests: a made-up file on a local server, for this flow only.</summary>
    public static MusicManifest? OverrideForTests { get => Override.Value; set => Override.Value = value; }

    public static MusicManifest? Current => OverrideForTests ?? Pinned;
}
