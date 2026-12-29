// Aether Card Manager, GPL-3.0-or-later.
// Reads online/channel.json on Aether's main, which names the branch and folders everything online is fetched from.
using System.Text.Json;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Online;

public sealed partial record Channel(int Format, string Branch, string Feed, string Patches, string Helper, string Games)
{
    public const string Repo = "likeagfeld/Aether";
    public const string Raw = "https://raw.githubusercontent.com/" + Repo + "/";
    public const string Url = Raw + "main/online/channel.json";
    public const string CacheName = "channel.json";
    public const string DefaultBranch = "AO";
    public const string DefaultFeed = "online/aether/games.json";
    public const string DefaultFeedFolder = "online/aether/";

    public static readonly Channel Default = new(1, DefaultBranch, DefaultFeed, DefaultFeedFolder + "patches/", "online/helper/sbhelper.py",
                                                 "online/games.json");

    public string FeedUrl => Raw + Branch + "/" + Feed;
    /// <summary>The list's folder; its patches are named relative to this.</summary>
    public string FeedBase => Raw + Branch + "/" + Feed[..(Feed.LastIndexOf('/') + 1)];
    /// <summary>The folder every patch must be in.</summary>
    public string PatchBase => Raw + Branch + "/" + Patches;

    [GeneratedRegex(@"^[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*$")] private static partial Regex BranchRe();
    [GeneratedRegex(@"^[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*/?$")] private static partial Regex PathRe();

    static bool Safe(string s, Regex re) => re.IsMatch(s) && !s.Split('/').Any(p => p is "." or "..");

    public static Channel? Parse(string json)
    {
        try
        {
            using var doc = JsonDocument.Parse(json);
            var r = doc.RootElement;
            if (r.ValueKind != JsonValueKind.Object) return null;
            string? S(string k) => r.TryGetProperty(k, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;
            if (!r.TryGetProperty("format", out var f) || f.ValueKind != JsonValueKind.Number || !f.TryGetInt32(out int format) || format != 1) return null;
            if (S("branch") is not { } branch || S("feed") is not { } feed || S("patches") is not { } patches || S("helper") is not { } helper
                || S("games") is not { } games) return null;
            if (!Safe(branch, BranchRe())) return null;
            foreach (var p in new[] { feed, patches, helper, games })
                if (!Safe(p, PathRe())) return null;
            if (!patches.EndsWith('/') || feed.EndsWith('/') || helper.EndsWith('/') || games.EndsWith('/')) return null;
            if (!patches.StartsWith(feed[..(feed.LastIndexOf('/') + 1)], StringComparison.Ordinal)) return null;
            return new Channel(format, branch, feed, patches, helper, games);
        }
        catch (JsonException) { return null; }
    }

    /// <summary>The channel kept in `dir`, or null.</summary>
    public static Channel? Kept(string dir)
    {
        try
        {
            string f = Path.Combine(dir, CacheName);
            return File.Exists(f) ? Parse(File.ReadAllText(f)) : null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>The channel from main, else the kept one, else the built-in one.</summary>
    public static async Task<Channel> LoadAsync(HttpClient? http, string dir, CancellationToken token = default)
    {
        if (http != null)
        {
            byte[]? body = await AetherFeed.Get(http, Url, token).ConfigureAwait(false);
            if (body != null && Parse(System.Text.Encoding.UTF8.GetString(body)) is { } c)
            {
                AetherFeed.Keep(Path.Combine(dir, CacheName), body);
                return c;
            }
        }
        return Kept(dir) ?? Default;
    }
}
