// Aether Card Manager, GPL-3.0-or-later.
// The app's own update: which release is newer. No connection, no release or a 404 all read as "can't check", never as an error.
using System.Net.Http.Headers;
using System.Text.Json;

namespace VibeMenuCardManager.Core.Update;

public static partial class AppUpdate
{
    public const string LatestUrl = "https://api.github.com/repos/likeagfeld/Aether/releases/latest";
    /// <summary>Every release, pre-releases included, newest first (only a pre-release build asks for this).</summary>
    public const string ListUrl = "https://api.github.com/repos/likeagfeld/Aether/releases?per_page=20";
    public const string ReleasesPage = "https://github.com/likeagfeld/Aether/releases";
    public static readonly TimeSpan Timeout = TimeSpan.FromSeconds(6);

    /// <summary>The latest release, or null whenever it cannot be known (offline, timeout, 404, private repo, rate
    /// limit, a body that does not parse) -- the caller shows "up to date / can't check", never an error.</summary>
    public static async Task<ReleaseInfo?> LatestAsync(HttpClient http, CancellationToken token = default) =>
        await GetJsonAsync(http, LatestUrl, token).ConfigureAwait(false) is string json ? ParseOne(json) : null;

    /// <summary>Every published release (drafts skipped), pre-releases included; null when it cannot be known.</summary>
    public static async Task<List<ReleaseInfo>?> ListAsync(HttpClient http, CancellationToken token = default)
    {
        if (await GetJsonAsync(http, ListUrl, token).ConfigureAwait(false) is not string json) return null;
        try
        {
            using var doc = JsonDocument.Parse(json);
            if (doc.RootElement.ValueKind != JsonValueKind.Array) return null;
            return [.. doc.RootElement.EnumerateArray()
                        .Where(e => !(e.TryGetProperty("draft", out var d) && d.ValueKind == JsonValueKind.True))
                        .Select(Parse).OfType<ReleaseInfo>()];
        }
        catch (JsonException) { return null; }
    }

    static async Task<string?> GetJsonAsync(HttpClient http, string url, CancellationToken token)
    {
        try
        {
            using var cts = CancellationTokenSource.CreateLinkedTokenSource(token);
            cts.CancelAfter(Timeout);
            using var req = new HttpRequestMessage(HttpMethod.Get, url);
            req.Headers.UserAgent.Add(new ProductInfoHeaderValue("AetherCardManager", About.Credits.Version));
            req.Headers.Accept.Add(new MediaTypeWithQualityHeaderValue("application/vnd.github+json"));
            using var resp = await http.SendAsync(req, cts.Token).ConfigureAwait(false);
            if (!resp.IsSuccessStatusCode) return null;
            return await resp.Content.ReadAsStringAsync(cts.Token).ConfigureAwait(false);
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException or OperationCanceledException or InvalidOperationException)
        {
            return null;
        }
    }

    static ReleaseInfo? ParseOne(string json)
    {
        try { using var doc = JsonDocument.Parse(json); return Parse(doc.RootElement); }
        catch (JsonException) { return null; }
    }

    static ReleaseInfo? Parse(JsonElement r)
    {
        try
        {
            if (r.ValueKind != JsonValueKind.Object) return null;
            string tag = r.GetProperty("tag_name").GetString() ?? "";
            if (AppVersion.Parse(tag) is not string ver) return null;
            var assets = r.TryGetProperty("assets", out var a) && a.ValueKind == JsonValueKind.Array
                ? a.EnumerateArray().Select(x => new ReleaseAsset(x.GetProperty("name").GetString() ?? "", x.GetProperty("browser_download_url").GetString() ?? "",
                                                                  x.TryGetProperty("size", out var sz) ? sz.GetInt64() : -1)).ToList()
                : [];
            return new ReleaseInfo(ver, tag, r.TryGetProperty("body", out var b) ? b.GetString() ?? "" : "",
                                   r.TryGetProperty("html_url", out var h) ? h.GetString() ?? ReleasesPage : ReleasesPage, assets,
                                   r.TryGetProperty("prerelease", out var p) && p.ValueKind == JsonValueKind.True);
        }
        catch (Exception e) when (e is KeyNotFoundException or InvalidOperationException or FormatException) { return null; }
    }

    /// <summary>The release with its version.json read (its build), else unchanged (compared by version alone).</summary>
    static async Task<ReleaseInfo> WithBuildAsync(HttpClient http, ReleaseInfo r, CancellationToken token)
    {
        if (r.Assets.FirstOrDefault(a => a.Name == BuildInfo.AssetName) is not { } asset) return r;
        try
        {
            using var cts = CancellationTokenSource.CreateLinkedTokenSource(token);
            cts.CancelAfter(Timeout);
            using var resp = await http.GetAsync(asset.Url, cts.Token).ConfigureAwait(false);
            if (!resp.IsSuccessStatusCode) return r;
            string json = await resp.Content.ReadAsStringAsync(cts.Token).ConfigureAwait(false);
            return BuildInfo.FromJson(json) is { } b && AppVersion.Compare(b.Version, r.Version) == 0 ? r with { Build = b } : r;
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException or OperationCanceledException or InvalidOperationException)
        {
            return r;
        }
    }

    /// <summary>Whether `r` is a newer build than `current`: a higher version, or the same version built later (both
    /// build times known). A final build is only ever offered finals.</summary>
    public static bool IsNewer(ReleaseInfo r, BuildInfo current)
    {
        if (!current.Prerelease && (r.Prerelease || r.Build?.Prerelease == true)) return false;
        int c = AppVersion.Compare(r.Version, current.Version);
        if (c != 0) return c > 0;
        return r.Build?.Stamp is string remote && current.Stamp is string mine && string.CompareOrdinal(remote, mine) > 0;
    }

    /// <summary>The update check: /releases/latest (the newest final); a pre-release build also reads the release
    /// list, so it hears of a newer pre-release (and of the final when /latest has none yet). Each candidate's
    /// version.json gives its build, so the final 0.1 is offered to a pre-release 0.1 built before it; a release
    /// without one is compared by version alone.</summary>
    public static async Task<UpdateCheck> CheckAsync(HttpClient http, BuildInfo current, CancellationToken token = default)
    {
        var found = new List<ReleaseInfo>();
        bool reached = false;
        if (await LatestAsync(http, token).ConfigureAwait(false) is { } latest) { reached = true; found.Add(latest); }
        if (current.Prerelease && await ListAsync(http, token).ConfigureAwait(false) is { } list) { reached = true; found.AddRange(list); }
        ReleaseInfo? best = null;
        foreach (var r0 in found.DistinctBy(r => r.Tag).Where(r => AppVersion.Compare(r.Version, current.Version) >= 0))
        {
            var r = await WithBuildAsync(http, r0, token).ConfigureAwait(false);
            if (!IsNewer(r, current)) continue;
            int byVersion = best == null ? 1 : AppVersion.Compare(r.Version, best.Version);
            if (byVersion > 0 || (byVersion == 0 && string.CompareOrdinal(r.Build?.Stamp ?? "", best!.Build?.Stamp ?? "") > 0)) best = r;
        }
        return new UpdateCheck(best, reached);
    }

    /// <summary>A release newer than `current`, else null.</summary>
    public static ReleaseInfo? Newer(ReleaseInfo? latest, string current) =>
        latest != null && AppVersion.Compare(latest.Version, current) > 0 ? latest : null;
}
