// Aether Card Manager, GPL-3.0-or-later.
// The Card Manager's own update (0.1): ask GitHub for the latest release of likeagfeld/Aether (public REST API, no
// token, short timeout -- offline, a 404 while the repo is private, or no release at all all read as "can't check",
// never an error), compare versions, download this platform's package (manager/release/package.ps1's asset names) and
// verify it against its size and the release's SHA256SUMS.txt, then hand the install to a small updater script that
// waits for the app to exit, replaces the Card Manager's own files one by one (the package's list of them; nothing else
// in the folder is touched, the folder itself never renamed) and relaunches it.
using System.IO.Compression;
using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Update;

public sealed record ReleaseAsset(string Name, string Url, long Size);

/// <param name="Prerelease">GitHub's own pre-release flag on the release.</param>
/// <param name="Build">the release's version.json, when it has one (null: compare by version alone).</param>
public sealed record ReleaseInfo(string Version, string Tag, string Notes, string HtmlUrl, IReadOnlyList<ReleaseAsset> Assets,
                                 bool Prerelease = false, BuildInfo? Build = null);

/// <param name="Newer">the build to offer, else null.</param>
/// <param name="Reached">GitHub answered at all (false: offline, a 404, no release -- "can't check").</param>
public sealed record UpdateCheck(ReleaseInfo? Newer, bool Reached);

public sealed class UpdateException(string message) : Exception(message);

public static partial class AppVersion
{
    [GeneratedRegex(@"\d+(\.\d+)*")] private static partial Regex Numbers();

    /// <summary>The dotted version in a tag or string ("v0.1.1", "cardmanager-0.2", "0.1"), else null.</summary>
    public static string? Parse(string s) => Numbers().Match(s) is { Success: true } m ? m.Value : null;

    /// <summary>Dotted numeric compare, missing parts as 0: 0.1 &lt; 0.1.1 &lt; 0.2 &lt; 0.10.</summary>
    public static int Compare(string a, string b)
    {
        var pa = (Parse(a) ?? "0").Split('.'); var pb = (Parse(b) ?? "0").Split('.');
        for (int i = 0; i < Math.Max(pa.Length, pb.Length); i++)
        {
            long x = i < pa.Length && long.TryParse(pa[i], out var u) ? u : 0, y = i < pb.Length && long.TryParse(pb[i], out var v) ? v : 0;
            if (x != y) return x.CompareTo(y);
        }
        return 0;
    }
}

public static class AppUpdate
{
    public const string LatestUrl = "https://api.github.com/repos/likeagfeld/Aether/releases/latest";
    /// <summary>Every release, pre-releases included, newest first (only a pre-release build asks for this).</summary>
    public const string ListUrl = "https://api.github.com/repos/likeagfeld/Aether/releases?per_page=20";
    public const string ReleasesPage = "https://github.com/likeagfeld/Aether/releases";
    public const string SumsName = "SHA256SUMS.txt";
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

    /// <summary>The package this platform installs in place (package.ps1: AetherCardManager-&lt;rid&gt;-&lt;ver&gt;[-beta&lt;N&gt;].zip
    /// on Windows, .tar.gz on Linux); null on macOS (the .app zip is installed by the user: the release page opens) or when
    /// the release lacks it. Up to 0.3 beta 6 the names were AetherCardManager-&lt;ver&gt;-&lt;rid&gt;: those versions find no
    /// package of theirs in a release with these names and open the release page, so their updater (which renames the
    /// whole folder, the player's files with it) never runs on one; and a release with the old names is not for this
    /// updater's layout.</summary>
    public static ReleaseAsset? AssetFor(ReleaseInfo r, string rid)
    {
        string? ext = rid.StartsWith("win-", StringComparison.Ordinal) ? ".zip"
                    : rid.StartsWith("linux-", StringComparison.Ordinal) ? ".tar.gz" : null;
        if (ext == null) return null;
        var name = new Regex("^AetherCardManager-" + Regex.Escape(rid) + "-" + Regex.Escape(r.Version) + "(?:-beta[1-9][0-9]?)?" + Regex.Escape(ext) + "$");
        return r.Assets.FirstOrDefault(a => name.IsMatch(a.Name));
    }

    /// <summary>SHA256SUMS.txt ("&lt;hex&gt;  &lt;name&gt;" lines, sha256sum's format): the hash for `name`, else null.</summary>
    public static string? SumFor(string sums, string name)
    {
        foreach (var line in sums.Replace("\r", "").Split('\n'))
        {
            var parts = line.Trim().Split((char[]?)null, 2, StringSplitOptions.RemoveEmptyEntries);
            if (parts.Length == 2 && parts[1].TrimStart('*') == name && parts[0].Length == 64) return parts[0].ToLowerInvariant();
        }
        return null;
    }

    /// <summary>How the package's download gives up: `Stall` with nothing arriving ends one try (never a limit on the
    /// whole download: 1.2 GB takes an hour on a slow line); after `Tries` tries in a row that brought nothing new it
    /// stops, each try `RetryWait` longer after the one before.</summary>
    public sealed record DownloadOptions(TimeSpan Stall, int Tries, TimeSpan RetryWait)
    {
        public static readonly DownloadOptions Default = new(TimeSpan.FromSeconds(60), 5, TimeSpan.FromSeconds(2));
    }

    /// <summary>One line into the update's log (the app's part and the updater script's go to the same file).</summary>
    public static void Log(string path, string text)
    {
        try { File.AppendAllText(path, DateTime.Now.ToString("s") + " " + text.ReplaceLineEndings(" ") + Environment.NewLine); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    /// <summary>Downloads `asset` into `dir` and checks it: its size against the release's, and its SHA-256 against
    /// the release's SHA256SUMS.txt when the release has one. It is written to &lt;name&gt;.part as it arrives (never
    /// held in memory) and renamed once it checks out. A connection that drops or stalls is taken up again from the
    /// byte it stopped at, and what arrived is kept for the next try when it gives up; a .part left by an earlier run
    /// that then fails the check is deleted and the file fetched once more from the start. Every failure is an
    /// UpdateException (but `token`'s own cancel).</summary>
    public static async Task<string> DownloadVerifiedAsync(HttpClient http, ReleaseInfo r, ReleaseAsset asset, string dir, CancellationToken token = default,
                                                           IProgress<(long Done, long Total)>? progress = null, DownloadOptions? options = null, Action<string>? log = null)
    {
        var o = options ?? DownloadOptions.Default;
        Directory.CreateDirectory(dir);
        string path = Path.Combine(dir, asset.Name), part = path + ".part";
        string? want = null;
        if (r.Assets.FirstOrDefault(a => a.Name == SumsName) is { } sumsAsset)
        {
            string sums;
            try
            {
                using var cts = CancellationTokenSource.CreateLinkedTokenSource(token);
                cts.CancelAfter(o.Stall);
                using var resp = await http.GetAsync(sumsAsset.Url, cts.Token).ConfigureAwait(false);
                resp.EnsureSuccessStatusCode();
                sums = await resp.Content.ReadAsStringAsync(cts.Token).ConfigureAwait(false);
            }
            catch (Exception e) when (e is HttpRequestException or IOException || (e is OperationCanceledException && !token.IsCancellationRequested))
            {
                throw new UpdateException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the download could not be checked: {e.Message}", $"{SumsName} could not be read: {e.Message}"));
            }
            want = SumFor(sums, asset.Name) ?? throw new UpdateException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the download could not be checked: not installed", $"{SumsName} has no line for {asset.Name}: not installed"));
        }
        if (File.Exists(path))
        {
            // an earlier try's finished download (the install was refused or failed): checked like a new one, used again
            if (await MismatchAsync(path, asset, want, token).ConfigureAwait(false) == null)
            {
                log?.Invoke($"{asset.Name} is already downloaded and checks out: used again");
                progress?.Report((asset.Size, asset.Size));
                return path;
            }
            File.Delete(path);
        }
        for (bool again = false; ; again = true)
        {
            bool earlier = await FetchAsync(http, asset, part, token, progress, o, log).ConfigureAwait(false);
            string? bad = await MismatchAsync(part, asset, want, token).ConfigureAwait(false);
            if (bad == null) break;
            try { File.Delete(part); } catch (IOException) { }
            if (!earlier || again) throw new UpdateException(bad);
            log?.Invoke($"{bad} (it went on from an earlier download's part): downloading it again from the start");
        }
        try { File.Move(part, path, overwrite: true); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { throw new UpdateException($"{path} could not be written: {e.Message}"); }
        return path;
    }

    /// <summary>Refuses (UpdateException) an update there is no room for, before anything is downloaded: the package
    /// goes to `tmpDir` (less what is already there) and is unpacked into the app's folder (about 1.3 times its size).
    /// `free`: the free bytes of a volume by its root, null when it cannot be told (then it is not refused).</summary>
    public static void CheckSpace(string appDir, string tmpDir, long package, long downloaded, Func<string, long?>? free = null)
    {
        if (package <= 0) return;
        free ??= root => { try { return new DriveInfo(root).AvailableFreeSpace; } catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException) { return null; } };
        var need = new Dictionary<string, long>(Names);
        void Add(string dir, long bytes)
        {
            string root = Path.GetPathRoot(Path.GetFullPath(dir)) ?? "";
            need[root] = need.GetValueOrDefault(root) + bytes;
        }
        Add(tmpDir, Math.Max(0, package - downloaded));
        Add(appDir, package + package * 3 / 10);
        foreach (var (root, bytes) in need)
            if (root != "" && free(root) is long have && have < bytes)
                throw new UpdateException(FormattableString.Invariant($"not enough free space on {root}: the update needs about {bytes / 1073741824.0:0.0} GB there and {have / 1073741824.0:0.0} GB is free. Free some space and update again"));
    }

    static string N(long n) => n.ToString("N0", System.Globalization.CultureInfo.InvariantCulture);

    /// <summary>What is wrong with the downloaded file (its size, its SHA-256), else null.</summary>
    static async Task<string?> MismatchAsync(string file, ReleaseAsset asset, string? want, CancellationToken token)
    {
        long size = new FileInfo(file).Length;
        if (asset.Size >= 0 && size != asset.Size) return global::VibeMenuCardManager.Core.About.AppLog.Say($"the download is incomplete: not installed", $"{asset.Name} is {size} B, the release says {asset.Size} B: not installed");
        if (want == null) return null;
        string got;
        await using (var f = new FileStream(file, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20, useAsync: true))
            got = Convert.ToHexStringLower(await SHA256.HashDataAsync(f, token).ConfigureAwait(false));
        return want == got ? null : global::VibeMenuCardManager.Core.About.AppLog.Say($"the download is damaged: not installed", $"{asset.Name}'s SHA-256 is {got}, {SumsName} says {want}: not installed");
    }

    /// <summary>Brings `part` to the asset's full size, however many connections that takes. True when it went on from
    /// a part that was there before this call (one from an earlier run, which may be of another build).</summary>
    internal static async Task<bool> FetchAsync(HttpClient http, ReleaseAsset asset, string part, CancellationToken token,
                                       IProgress<(long Done, long Total)>? progress, DownloadOptions o, Action<string>? log)
    {
        static long Size(string f) => File.Exists(f) ? new FileInfo(f).Length : 0;
        if (asset.Size >= 0 && Size(part) > asset.Size) File.Delete(part);
        bool earlier = Size(part) > 0;
        long best = Size(part), told = 0;
        string why = "";
        for (int idle = 0; ;)
        {
            long have = Size(part);
            if (asset.Size >= 0 && have == asset.Size) return earlier;
            if (idle >= o.Tries)
                throw new UpdateException($"the download stopped. " +
                                          "What arrived is kept: trying again goes on from there");
            if (idle > 0) await Task.Delay(o.RetryWait * idle, token).ConfigureAwait(false);
            try
            {
                using var stall = CancellationTokenSource.CreateLinkedTokenSource(token);
                stall.CancelAfter(o.Stall);
                using var req = new HttpRequestMessage(HttpMethod.Get, asset.Url);
                if (have > 0) req.Headers.Range = new RangeHeaderValue(have, null);
                using var resp = await http.SendAsync(req, HttpCompletionOption.ResponseHeadersRead, stall.Token).ConfigureAwait(false);
                bool rest = have > 0 && resp.StatusCode == System.Net.HttpStatusCode.PartialContent && resp.Content.Headers.ContentRange is { } cr &&
                            cr.From == have && (asset.Size < 0 || cr.Length == asset.Size);
                if (!rest)
                {
                    // The part is deleted only when the answer says it cannot be gone on from: 416, or a 206 for another
                    // range or another file. Any other error passes (a 503, a proxy): the part stays for the next try.
                    if (have > 0 && resp.StatusCode is System.Net.HttpStatusCode.RequestedRangeNotSatisfiable or System.Net.HttpStatusCode.PartialContent) { File.Delete(part); earlier = false; }
                    if (resp.StatusCode != System.Net.HttpStatusCode.OK) throw new HttpRequestException($"the server answered {(int)resp.StatusCode}");
                    // 200: the whole file (a server that knows no ranges) replaces the part -- when it is the package. A
                    // 200 of another length is something else (a Wi-Fi login page) and replaces nothing.
                    if (asset.Size >= 0 && resp.Content.Headers.ContentLength != asset.Size && (have > 0 || resp.Content.Headers.ContentLength != null))
                        throw new HttpRequestException(resp.Content.Headers.ContentLength is long sent ? $"the server sent {N(sent)} B that are not the package"
                                                                                                         : "the server sent something that is not the package");
                    have = 0;
                    earlier = false;
                }
                await using var body = await resp.Content.ReadAsStreamAsync(stall.Token).ConfigureAwait(false);
                FileStream file;
                try { file = new FileStream(part, rest ? FileMode.Append : FileMode.Create, FileAccess.Write, FileShare.Read, 1 << 16, useAsync: true); }
                catch (Exception e) when (e is IOException or UnauthorizedAccessException) { throw new UpdateException($"{part} could not be written: {e.Message}"); }
                await using (file)
                {
                    var buf = new byte[1 << 16];
                    while (asset.Size < 0 || have <= asset.Size)
                    {
                        stall.CancelAfter(o.Stall);                 // the limit is on silence, not on the whole download
                        int n = await body.ReadAsync(buf, stall.Token).ConfigureAwait(false);
                        if (n == 0) break;
                        try { await file.WriteAsync(buf.AsMemory(0, n), CancellationToken.None).ConfigureAwait(false); }
                        catch (IOException e) { throw new UpdateException($"{part} could not be written: {e.Message}"); }
                        have += n;
                        if (have - told >= 1 << 20 || have == asset.Size) { told = have; progress?.Report((have, asset.Size)); }
                    }
                }
                if (asset.Size < 0 || have >= asset.Size) return earlier;
                why = "the connection closed";
            }
            catch (OperationCanceledException) when (!token.IsCancellationRequested) { why = $"nothing arrived for {o.Stall.TotalSeconds:0} s"; }
            catch (Exception e) when (e is HttpRequestException or IOException) { why = e.GetBaseException().Message; }
            long now = Size(part);
            if (now > best) { best = now; idle = 1; } else idle++;
            log?.Invoke($"download of {asset.Name}: {why} at {N(now)} of {N(asset.Size)} B");
        }
    }

    /// <summary>The package's own list of its files, at its top: a line a file, "&lt;sha256&gt;  &lt;path&gt;" ('/' between
    /// folders, LF, sha256sum's format; the list itself is not in it; manager/release/unixpack.py writes it). An
    /// installed copy keeps it, so the next update knows which files in the folder are the Card Manager's and whether
    /// the player has changed one; everything else there is the player's and is never touched.</summary>
    public const string ManifestName = "aether-files.txt";
    /// <summary>The updater's own folder inside the app's folder: the new version is unpacked into its "new", the old
    /// version's files step aside into its "old" as the new ones go in, and the plan and the updater script are in it,
    /// so a cut-off update can be finished from there. The one folder the updater deletes whole, and only when it no
    /// longer holds the only copy of an old file.</summary>
    public const string WorkName = ".aether-update";

    /// <summary>File names as the file system here tells them apart.</summary>
    static StringComparer Names => OperatingSystem.IsLinux() ? StringComparer.Ordinal : StringComparer.OrdinalIgnoreCase;

    /// <summary>A manifest line the updater may act on: a relative path that stays inside the folder and outside the
    /// updater's own.</summary>
    static bool Listable(string rel) =>
        rel.Length > 0 && !rel.Any(c => char.IsControl(c) || c is '\\' or ':') && !rel.StartsWith('/') &&
        rel.Split('/') is var parts && parts.All(p => p is not ("" or "." or "..") && p.Trim() == p) && !Names.Equals(parts[0], WorkName);

    /// <summary>Every file under `dir`, '/'-separated, sorted.</summary>
    public static List<string> Files(string dir) =>
        [.. Directory.EnumerateFiles(dir, "*", SearchOption.AllDirectories).Select(f => Path.GetRelativePath(dir, f).Replace(Path.DirectorySeparatorChar, '/'))
                     .Order(StringComparer.Ordinal)];

    /// <summary>A file's SHA-256, lower-case hex.</summary>
    public static string Sha(string file)
    {
        using var f = new FileStream(file, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20);
        return Convert.ToHexStringLower(SHA256.HashData(f));
    }

    /// <summary>`dir`'s list of the Card Manager's own files, each with its SHA-256; null when there is none, it cannot
    /// be read, or a line is not "&lt;sha256&gt;  &lt;path&gt;" with a path the updater may act on: then nothing in the
    /// folder can be told from the player's files.</summary>
    public static Dictionary<string, string>? Manifest(string dir)
    {
        try
        {
            string file = Path.Combine(dir, ManifestName);
            if (!File.Exists(file)) return null;
            var list = new Dictionary<string, string>(Names);
            foreach (string line in File.ReadAllText(file).Replace("\r", "").Split('\n', StringSplitOptions.RemoveEmptyEntries))
            {
                if (line.Length < 67 || line[64] != ' ' || line[65] != ' ' || !line.AsSpan(0, 64).ToString().All(char.IsAsciiHexDigit) || !Listable(line[66..])) return null;
                list[line[66..]] = line[..64].ToLowerInvariant();
            }
            return list.Count > 0 ? list : null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    static string Work(string appDir) => Path.Combine(appDir.TrimEnd(Path.DirectorySeparatorChar, '/'), WorkName);

    /// <summary>Why the updater's folder in `appDir` may not be cleared, else null: an updater script is at work in it
    /// right now, or an update was cut off and its "old" holds the only copy of files of the installed version.</summary>
    public static string? Blocked(string appDir)
    {
        string work = Work(appDir), old = Path.Combine(work, "old");
        try
        {
            // the Windows script holds "lock" open; the sh one keeps its process id in lock.d
            if (File.Exists(Path.Combine(work, "lock")))
                try { using var probe = new FileStream(Path.Combine(work, "lock"), FileMode.Open, FileAccess.ReadWrite, FileShare.None); }
                catch (IOException) { return "an update is being installed right now"; }
            if (File.Exists(Path.Combine(work, "lock.d", "pid")) && int.TryParse(File.ReadAllText(Path.Combine(work, "lock.d", "pid")).Trim(), out int pid))
                try
                {
                    // (after a power cut that number can be any process's: only an updater script counts)
                    using var p = System.Diagnostics.Process.GetProcessById(pid);
                    string line = $"/proc/{pid}/cmdline";
                    if (!p.HasExited && (!File.Exists(line) || File.ReadAllText(line).Contains(ScriptName(false), StringComparison.Ordinal))) return "an update is being installed right now";
                }
                catch (Exception e) when (e is ArgumentException or InvalidOperationException or IOException or UnauthorizedAccessException) { }
            // ("clear": the script was clearing the folder, nothing in it is needed any more)
            if (!File.Exists(Path.Combine(work, "clear")) && Directory.Exists(old) && Directory.EnumerateFiles(old, "*", SearchOption.AllDirectories).Any())
                return global::VibeMenuCardManager.Core.About.AppLog.Say($"an earlier update was cut off half way. Update again: that finishes it first", $"an earlier update was cut off half way, and files of the installed version are in {old}. Update again: that finishes it or puts them back first");
            return null;
        }
        catch (UnauthorizedAccessException e) { return e.Message; }
    }

    /// <summary>Unpacks a verified package into the updater's folder inside the app's (same volume: each file then
    /// goes in with one rename), a single top folder in the package lifted away, and checks that the package's list
    /// names exactly its files. Returns that folder. Refused (Blocked) while the updater's folder may not be cleared.</summary>
    /// <summary>Tests: run on the unpacking thread once the package is unpacked, before its folder is renamed.</summary>
    [ThreadStatic] internal static Action? AfterUnpackForTests;

    public static string Stage(string package, string appDir)
    {
        string work = Work(appDir), staged = Path.Combine(work, "new");
        if (Blocked(appDir) is string why) throw new UpdateException(why);
        Clear(appDir.TrimEnd(Path.DirectorySeparatorChar, '/'));
        Directory.CreateDirectory(staged);
        if (package.EndsWith(".zip", StringComparison.OrdinalIgnoreCase)) ZipFile.ExtractToDirectory(package, staged);
        else if (package.EndsWith(".tar.gz", StringComparison.OrdinalIgnoreCase))
        {
            using var gz = new GZipStream(File.OpenRead(package), CompressionMode.Decompress);
            System.Formats.Tar.TarFile.ExtractToDirectory(gz, staged, overwriteFiles: true);
        }
        else throw new UpdateException($"{Path.GetFileName(package)}: not a package this updater unpacks");
        // package.ps1 packs one folder (AetherCardManager/, <rid>/): its contents are the app's folder
        var subs = Directory.GetDirectories(staged);
        if (subs.Length == 1 && Directory.GetFiles(staged).Length == 0)
        {
            AfterUnpackForTests?.Invoke();
            // Windows renames no folder while a file in it is open, and a virus scan or the indexer opens freshly
            // unpacked programs for a moment: tried again, as the updater does for its own moves
            string lifted = Path.Combine(work, "lift");
            Patiently(() => Directory.Move(subs[0], lifted));
            Patiently(() => Directory.Delete(staged));
            Patiently(() => Directory.Move(lifted, staged));
        }
        if (Manifest(staged) is not { } list) throw new UpdateException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the downloaded update is incomplete: not installed", $"the package has no list of its files ({ManifestName}): not installed"));
        var files = Files(staged).Where(f => !Names.Equals(f, ManifestName)).ToList();
        if (files.FirstOrDefault(f => !list.ContainsKey(f)) is string extra) throw new UpdateException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the downloaded update is incomplete: not installed", $"the package holds a file its list does not name ({extra}): not installed"));
        if (list.Keys.FirstOrDefault(f => !File.Exists(Path.Combine(staged, f.Replace('/', Path.DirectorySeparatorChar)))) is string missing)
            throw new UpdateException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the downloaded update is incomplete: not installed", $"the package's list names a file it does not hold ({missing}): not installed"));
        return staged;
    }

    static void Patiently(Action move)
    {
        for (int i = 0; ; i++)
        {
            try { move(); return; }
            catch (Exception e) when ((e is IOException or UnauthorizedAccessException) && i < Waits.Length) { Thread.Sleep(Waits[i]); }
        }
    }

    /// <summary>Removes the updater's own folder from the app's (a staged version that will not be installed); left
    /// alone while it may not be cleared (Blocked).</summary>
    public static void Unstage(string appDir)
    {
        try { if (Blocked(appDir) == null) Clear(appDir.TrimEnd(Path.DirectorySeparatorChar, '/')); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    /// <summary>The installed version's list of its own files. An UpdateException when the folder has none, or when
    /// the updater's own folder cannot be made in it (an AppImage's read-only mount, a folder the player may not write
    /// to): the update is refused before anything is downloaded.</summary>
    public static Dictionary<string, string> Installed(string appDir)
    {
        const string page = "Download the new version from the release page and unpack it into a new, empty folder";
        var mine = Manifest(appDir) ?? throw new UpdateException(global::VibeMenuCardManager.Core.About.AppLog.Say($"this copy cannot update itself. {page}", $"this copy has no list of its own files ({ManifestName}), so they cannot be told from other files in {appDir}. {page}"));
        string work = Work(appDir);
        if (Directory.Exists(work)) return mine;
        try { Directory.CreateDirectory(work); Directory.Delete(work); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { throw new UpdateException($"{appDir} cannot be written to ({e.Message.TrimEnd('.')}). {page}"); }
        return mine;
    }

    /// <param name="Swap">files both versions have, with other contents: the installed one steps aside, the new one goes in.</param>
    /// <param name="Put">files only the new version has.</param>
    /// <param name="Drop">files of the installed version that the new one no longer has: removed.</param>
    /// <param name="Keep">files of the installed version the player has changed (not the bytes its list names) that the
    /// new version replaces: the player's copy is kept in the folder under `Kept`.</param>
    /// <param name="Same">files that are the same in both versions: not touched at all.</param>
    public sealed record UpdatePlan(IReadOnlyList<string> Swap, IReadOnlyList<string> Put, IReadOnlyList<string> Drop,
                                    IReadOnlyList<(string Path, string Kept)> Keep, int Same);

    /// <summary>The order files go in: the program itself last (and back first when an update is undone), so the app
    /// that is there starts, and can finish or undo a cut-off update, for as much of the update as possible.</summary>
    static int Rank(string rel) =>
        rel.Contains('/') || !rel.StartsWith("AetherCardManager", StringComparison.OrdinalIgnoreCase) ? 0
        : rel.Equals("AetherCardManager", StringComparison.OrdinalIgnoreCase) || rel.Equals("AetherCardManager.exe", StringComparison.OrdinalIgnoreCase) ? 2 : 1;

    /// <summary>What installing the staged version does to the app's folder, file by file, written to the updater's
    /// folder for the script (swap.txt, put.txt, drop.txt, keep.txt). Only files in the installed version's list or
    /// the new one's are in it: the folder itself is never renamed or deleted, and a file that is in neither list is
    /// never moved, replaced or removed. A file both lists name with the same SHA-256 is not touched (so a file the
    /// player changed stays as it is while the shipped one does not change); one the player changed and the new version
    /// replaces is kept beside it under another name; one they changed and the new version drops stays where it is.
    /// Where a player's file would be touched the update is refused (UpdateException) with nothing changed: no list of
    /// the installed version's files, or a file or folder of the player's with the name of a new file.</summary>
    public static UpdatePlan Plan(string appDir, string staged)
    {
        appDir = appDir.TrimEnd(Path.DirectorySeparatorChar, '/');
        const string elsewhere = "Move it somewhere else and update again, or download the new version from the release page into a new, empty folder";
        var mine = Installed(appDir);
        var theirs = Manifest(staged) ?? throw new UpdateException(global::VibeMenuCardManager.Core.About.AppLog.Say($"the downloaded update is incomplete: not installed", $"the package has no list of its files ({ManifestName}): not installed"));
        string At(string rel) => Path.Combine(appDir, rel.Replace('/', Path.DirectorySeparatorChar));
        var swap = new List<string>();
        var put = new List<string>();
        var keep = new List<(string Path, string Kept)>();
        int same = 0;
        var taken = new HashSet<string>(theirs.Keys, Names) { ManifestName };
        foreach (var (rel, sha) in theirs.OrderBy(f => Rank(f.Key)).ThenBy(f => f.Key, StringComparer.Ordinal))
        {
            if (Directory.Exists(At(rel)))
                throw new UpdateException($"{At(rel)} is a folder, and the new version has a file of that name. {elsewhere}");
            if (File.Exists(At(rel)) && !mine.ContainsKey(rel))
                throw new UpdateException($"{At(rel)} is not a file the Card Manager put there, and the new version has a file of that name. {elsewhere}");
            for (int i = rel.IndexOf('/'); i >= 0; i = rel.IndexOf('/', i + 1))
                if (File.Exists(At(rel[..i])) && !(mine.ContainsKey(rel[..i]) && !theirs.ContainsKey(rel[..i])))
                    throw new UpdateException($"{At(rel[..i])} is a file, and the new version has a folder of that name. {elsewhere}");
            if (!File.Exists(At(rel))) { put.Add(rel); continue; }
            if (mine[rel] == sha) { same++; continue; }             // the shipped file did not change: whatever is there stays
            string have = Sha(At(rel));
            if (have == sha) { same++; continue; }
            swap.Add(rel);
            if (have != mine[rel]) keep.Add((rel, KeptName(appDir, rel, taken)));
        }
        // the list goes in first: from then on the folder says which version's files it is getting
        if (Sha(At(ManifestName)) != Sha(Path.Combine(staged, ManifestName))) swap.Insert(0, ManifestName);
        // a dropped file the player changed is theirs now: it stays (it is in no list any more)
        var drop = mine.Keys.Where(rel => !theirs.ContainsKey(rel) && File.Exists(At(rel)) && Sha(At(rel)) == mine[rel]).Order(StringComparer.Ordinal).ToList();
        string work = Path.GetDirectoryName(staged)!;
        string Sum(string rel) => (Names.Equals(rel, ManifestName) ? Sha(Path.Combine(staged, ManifestName)) : theirs[rel]) + "  " + rel;
        WriteList(Path.Combine(work, "sums.txt"), swap.Concat(put).Select(Sum));
        WriteList(Path.Combine(work, "put.txt"), put);
        WriteList(Path.Combine(work, "drop.txt"), drop);
        WriteList(Path.Combine(work, "keep.txt"), keep.Select(k => k.Path + "\t" + k.Kept));
        WriteList(Path.Combine(work, "swap.txt"), swap);        // last: the script does nothing without it
        return new UpdatePlan(swap, put, drop, keep, same);
    }

    /// <summary>The last line of each of the plan's lists (no file's name: a listed path never starts with '/'). The
    /// script requires it: a list that a power cut left empty or cut short has none, and is not trusted.</summary>
    public const string ListEnd = "/end";

    /// <summary>A list of the plan, on the disk before this returns: the script moves files moments later, and after a
    /// power cut those moves must not be there without the list that says what they were.</summary>
    static void WriteList(string path, IEnumerable<string> lines) => WriteDurable(path, Encoding.UTF8.GetBytes(string.Concat(lines.Select(l => l + "\n")) + ListEnd + "\n"));

    static void WriteDurable(string path, byte[] bytes)
    {
        using var f = new FileStream(path, FileMode.Create, FileAccess.Write, FileShare.None);
        f.Write(bytes);
        f.Flush(flushToDisk: true);
    }

    /// <summary>The name a player's changed copy of a shipped file is kept under, beside it: "BGM (your changed
    /// copy).MUS", with a number when that is taken.</summary>
    static string KeptName(string appDir, string rel, HashSet<string> taken)
    {
        string dir = rel.Contains('/') ? rel[..(rel.LastIndexOf('/') + 1)] : "", name = rel[dir.Length..];
        string ext = Path.GetExtension(name), stem = name[..(name.Length - ext.Length)];
        for (int i = 1; ; i++)
        {
            string kept = $"{dir}{stem} (your changed copy{(i == 1 ? "" : " " + i)}){ext}";
            string full = Path.Combine(appDir, kept.Replace('/', Path.DirectorySeparatorChar));
            if (!File.Exists(full) && !Directory.Exists(full) && taken.Add(kept)) return kept;
        }
    }

    /// <summary>What to tell the player about a &lt;folder&gt;.old beside the app's folder, else null (none there, or
    /// not a Card Manager's). 0.1, 0.2 and the 0.3 betas renamed the whole folder to that at an update, the player's
    /// own files with it. This version never deletes or changes it: it says where it is and what in it is not one of
    /// this version's own files (the old version left no list of its own, so a file only it had counts too).</summary>
    public static string? OldFolderNotice(string appDir)
    {
        try
        {
            appDir = appDir.TrimEnd(Path.DirectorySeparatorChar, '/');
            string old = appDir + ".old";
            if (!Directory.Exists(Path.Combine(old, "release")) || !File.Exists(Path.Combine(old, "NOTICE.txt")) || Manifest(appDir) is not { } mine) return null;
            var others = Files(old).Where(f => !mine.ContainsKey(f) && !Names.Equals(f, ManifestName)).ToList();
            if (others.Count == 0)
                return $"An earlier update left the previous version in {old}. It holds only the Card Manager's own files: you can delete that folder.";
            return $"An earlier update moved everything that was in this folder to {old}. {others.Count} " + (others.Count == 1 ? "file there is" : "files there are") +
                   $" not the Card Manager's own (for example {others[0]}): if they are yours, move them back." +
                   "";
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>The waits between the tries of a file's rename: a scan or an indexer lets go of a file in seconds.</summary>
    static readonly int[] Waits = [250, 500, 1000, 2000, 4000, 8000];

    /// <summary>The file the updater puts into the app's folder while it is between two versions (and takes away at
    /// the end): started by hand, it finishes the update when the app itself no longer starts.</summary>
    const string FinishMark = "An update of the Aether Card Manager was cut off.";

    /// <summary>The updater's folder and its finish file (told from a file of the player's by its own first words)
    /// removed from the app's folder.</summary>
    static void Clear(string appDir)
    {
        foreach (string finish in new[] { FinishName(true), FinishName(false) }.Select(n => Path.Combine(appDir, n)))
            if (File.Exists(finish) && new FileInfo(finish).Length < 4096 && File.ReadAllText(finish).Contains(FinishMark)) File.Delete(finish);
        if (Directory.Exists(Work(appDir))) Directory.Delete(Work(appDir), recursive: true);
    }

    public static string FinishName(bool windows) => windows ? "Finish the Card Manager update.cmd" : "finish-the-card-manager-update.sh";

    /// <summary>An update was cut off in `appDir` (the updater was killed, the PC went off): files of the installed
    /// version are in the updater's "old", or its last tidying is not done.</summary>
    public static bool CutOff(string appDir, bool? windows = null)
    {
        try
        {
            // (whatever has become of the lists: the script says what it finds)
            string work = Work(appDir), old = Path.Combine(work, "old");
            return File.Exists(Path.Combine(work, ScriptName(windows ?? OperatingSystem.IsWindows()))) &&
                   (File.Exists(Path.Combine(work, "done")) || File.Exists(Path.Combine(work, "clear")) ||
                    (Directory.Exists(old) && Directory.EnumerateFiles(old, "*", SearchOption.AllDirectories).Any()));
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
    }

    /// <summary>At the app's start, before anything else: when an update was cut off in `appDir` and no updater is at
    /// work there, the updater script is started again (it finishes the update, or puts the old version back, and
    /// starts the app) and true is returned: the caller exits at once. Once only on its own: a second cut-off start
    /// leaves it to the player (the Update button, or the finish file in the folder), so a start can never loop.
    /// `windows`: tests, the other OS's script (else this OS's).</summary>
    public static bool Recover(string appDir, int pid, Action<System.Diagnostics.ProcessStartInfo> start, bool? windows = null)
    {
        try
        {
            appDir = appDir.TrimEnd(Path.DirectorySeparatorChar, '/');
            if (!CutOff(appDir, windows)) return false;
            string tried = Path.Combine(Work(appDir), "resumed");
            if (File.Exists(tried) || !ScriptWhole(appDir, windows) || Blocked(appDir) == "an update is being installed right now") return false;
            File.WriteAllText(tried, "");
            start(StartInfo(windows ?? OperatingSystem.IsWindows(), appDir, pid, resume: true));
            return true;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.ComponentModel.Win32Exception or InvalidOperationException) { return false; }
    }

    /// <summary>The updater script's name in the updater's folder.</summary>
    public static string ScriptName(bool windows) => windows ? "update.ps1" : "update.sh";

    /// <summary>How the updater script in `appDir`'s updater folder is started: it waits for process `pid` to exit
    /// first. Never in the app's working folder (that is the app's own folder when Explorer started it).</summary>
    public static System.Diagnostics.ProcessStartInfo StartInfo(bool windows, string appDir, int pid, bool resume = false)
    {
        string script = Path.Combine(Work(appDir), ScriptName(windows));
        var start = windows ? new System.Diagnostics.ProcessStartInfo("powershell.exe", ["-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", script, pid.ToString()])
                            : new System.Diagnostics.ProcessStartInfo("/bin/sh", [script, pid.ToString()]);
        if (resume) start.ArgumentList.Add("resume");
        start.UseShellExecute = false;
        start.CreateNoWindow = true;
        start.WorkingDirectory = Path.GetTempPath();
        return start;
    }

    /// <summary>The updater script for this OS. It lives in the updater's folder (it finds the app's folder from its own
    /// place) and carries out Plan's lists there once the process whose id it is given has exited:
    /// - one updater at a time (a lock in the folder); nothing to do without swap.txt;
    /// - a file with the name of a new-only file that is there now, though it was not when the plan was made: refused;
    /// - each changed file: the installed one into "old", the new one in, the program itself last; new-only files in;
    ///   dropped files into "old"; then "done" is written. Every rename is tried again while something holds the file;
    /// - when one cannot be done, all of it is undone by moves alone (new files back into "new", old ones back in, the
    ///   program first), so nothing is deleted before the end and an undo can be cut off and run again too;
    /// - after "done": the player's changed copies go to their kept names, emptied folders and the package go, a note
    ///   for the app is written when the update was resumed or kept a file, and the updater's folder is deleted;
    /// - then `exe` is started again, updated or not. A failure goes to `log` and `failed` (TakeFailure).
    /// Run again with "resume" (the app does at its start when it finds a half-done update), it goes on from whatever
    /// state the files are in. It renames nothing that is not in the lists and never the app's folder. PowerShell on
    /// Windows, sh elsewhere.</summary>
    public static string Script(bool windows, string appDir, string exe, string log, string failed, string finished, string package, int[]? waits = null)
    {
        appDir = appDir.TrimEnd('\\', '/');
        waits ??= Waits;
        // inside the app's folder the program is named from there: the folder may have moved since
        if (exe.StartsWith(appDir + (windows ? "\\" : "/"), windows ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal)) exe = exe[(appDir.Length + 1)..];
        if (windows)
        {
            static string Q(string s) => "'" + s.Replace("'", "''") + "'";
            return $$"""
                param([int]$AppPid = 0, [string]$Mode = '')
                $ErrorActionPreference = 'Stop'
                $work = $PSScriptRoot; $app = [IO.Path]::GetDirectoryName($work)
                [Environment]::CurrentDirectory = [IO.Path]::GetTempPath()
                Set-Location -LiteralPath ([IO.Path]::GetTempPath())
                $exe = {{Q(exe)}}; if (-not [IO.Path]::IsPathRooted($exe)) { $exe = [IO.Path]::Combine($app, $exe) }
                $log = {{Q(log)}}; $failed = {{Q(failed)}}; $finished = {{Q(finished)}}; $pkg = {{Q(package)}}; $waits = @({{string.Join(", ", waits)}})
                $new = [IO.Path]::Combine($work, 'new'); $old = [IO.Path]::Combine($work, 'old'); $done = [IO.Path]::Combine($work, 'done'); $clear = [IO.Path]::Combine($work, 'clear')
                function Write-Step($text) { try { [IO.File]::AppendAllText($log, (Get-Date -Format s) + ' ' + $text + "`r`n") } catch { } }
                function Get-Names($file) {
                  $f = [IO.Path]::Combine($work, $file)
                  if (-not [IO.File]::Exists($f)) { return @() }
                  @([IO.File]::ReadAllLines($f, [Text.Encoding]::UTF8) | Where-Object { $_ })
                }
                # a list of the plan: whole only with its end line (a power cut can leave one empty or cut short)
                function Get-List($file) {
                  $l = @(Get-Names $file)
                  if (-not $l.Count -or $l[-1] -cne {{Q(ListEnd)}}) { throw "$file is missing or incomplete" }
                  @($l | Select-Object -First ($l.Count - 1))
                }
                # the files the update put in that are not the bytes the plan names (a power cut can leave one empty)
                function Get-Damaged {
                  $sha = [Security.Cryptography.SHA256]::Create()
                  foreach ($line in $sums) {
                    $n = $line.Substring(66); $have = ''
                    try { $s = [IO.File]::OpenRead((Join-Name $app $n)); try { $have = -join ($sha.ComputeHash($s) | ForEach-Object { $_.ToString('x2') }) } finally { $s.Dispose() } } catch { }
                    if ($have -ne $line.Substring(0, 64)) { $n }
                  }
                }
                function Clear-Work {
                  try { if ((Test-File $finish) -and [IO.File]::ReadAllText($finish).Contains({{Q(FinishMark)}})) { [IO.File]::Delete($finish) } } catch { }
                  try { [IO.Directory]::Delete($work, $true) } catch { Write-Step "remove $work`: $($_.Exception.GetBaseException().Message)" }
                }
                function Join-Name($root, $name) { [IO.Path]::Combine($root, $name.Replace('/', '\')) }
                function Test-File($path) { [IO.File]::Exists($path) }
                function Test-Any($path) { [IO.File]::Exists($path) -or [IO.Directory]::Exists($path) }
                function Move-File($from, $to) {
                  [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($to))
                  for ($i = 0; ; $i++) {
                    try { [IO.File]::Move($from, $to); return }
                    catch {
                      Write-Step "move $from to $to`: $($_.Exception.GetBaseException().Message)"
                      if ($i -ge $waits.Count) { throw }
                      Start-Sleep -Milliseconds $waits[$i]
                    }
                  }
                }
                # the folders a moved file leaves empty, up to the app's own (never one that holds anything)
                function Remove-Empty($file) {
                  $d = [IO.Path]::GetDirectoryName($file)
                  while ($d.Length -gt $app.Length) { try { [IO.Directory]::Delete($d) } catch { break }; $d = [IO.Path]::GetDirectoryName($d) }
                }
                function Start-App {
                  try {
                    $start = New-Object Diagnostics.ProcessStartInfo $exe
                    $start.WorkingDirectory = [IO.Path]::GetDirectoryName($exe)
                    [void][Diagnostics.Process]::Start($start)
                    Write-Step "started $exe"
                  } catch { Write-Step "could not start $exe`: $($_.Exception.GetBaseException().Message)"; $script:code = 1 }
                }
                if ($AppPid -gt 0) { try { Wait-Process -Id $AppPid -ErrorAction SilentlyContinue } catch { } }
                $code = 0; $left = $false; $lock = $null; $damaged = @()
                # while the folder is between two versions, a file in it says how to finish should the app not start
                $finish = [IO.Path]::Combine($app, {{Q(FinishName(true))}})
                $aside = @(); if ([IO.Directory]::Exists($old)) { $aside = @([IO.Directory]::EnumerateFiles($old, '*', 'AllDirectories') | ForEach-Object { $_.Substring($old.Length + 1).Replace('\', '/') }) }
                if (-not (Test-File ([IO.Path]::Combine($work, 'swap.txt'))) -and -not $aside.Count -and -not (Test-File $done) -and -not (Test-File $clear)) {
                  Write-Step "nothing to install in $work"; if ($Mode) { Start-App }; exit $code
                }
                try { $lock = [IO.File]::Open([IO.Path]::Combine($work, 'lock'), 'OpenOrCreate', 'ReadWrite', 'None') }
                catch { Write-Step "another updater is at work in $work`: nothing done"; exit 0 }
                # ended while it cleared its folder: nothing in it is needed any more
                if (Test-File $clear) { $lock.Dispose(); Clear-Work; Write-Step "cleared $work"; if ($Mode) { Start-App }; exit $code }
                # Nothing is touched unless the plan is whole: every list with its end line, and every file that is
                # aside in "old" named by one. (The lists are flushed to the disk before the first move, so this is
                # for a disk that did not keep them all the same.)
                $bad = ''
                try {
                  $swap = Get-List 'swap.txt'; $put = Get-List 'put.txt'; $drop = Get-List 'drop.txt'; $keep = Get-List 'keep.txt'; $sums = Get-List 'sums.txt'
                  $named = New-Object 'Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
                  foreach ($n in @($swap) + @($drop)) { [void]$named.Add($n) }
                  $stray = @($aside | Where-Object { -not $named.Contains($_) })
                  if ($stray.Count) { $bad = "its lists do not name $(@($stray | Select-Object -First 3) -join ', ') in $old" }
                } catch { $bad = "its list $($_.Exception.GetBaseException().Message)" }
                if ($bad) {
                  $text = "The update was cut off and cannot be finished (was the PC switched off in the middle of it?). Nothing was touched. " +
                          "Download the new version from the release page into a new, empty folder."
                  Write-Step "not updated: $bad; the old version's files that were moved aside are in $old and the new ones in $new"
                  try { [IO.File]::WriteAllText($failed, "$app`n$text`n`n$log`n") } catch { }
                  try { [Console]::Error.WriteLine($text) } catch { }
                  $lock.Dispose(); Start-App; exit 1
                }
                try {
                  if (Test-File $done) { if ($Mode) { $damaged = @(Get-Damaged) } }
                  else {
                    try {
                      foreach ($n in $put) {
                        if ((Test-File (Join-Name $new $n)) -and (Test-Any (Join-Name $app $n))) { throw "$(Join-Name $app $n) appeared after the update was prepared, and the new version has a file of that name. Move it somewhere else and update again" }
                      }
                      if (-not (Test-Any $finish)) {
                        [IO.File]::WriteAllText($finish, "@echo off`r`nrem {{FinishMark}} This finishes it, or puts the old version back.`r`nrem (the updater deletes this file at its end: (goto) ends the batch first, the rest of the line still runs)`r`n(goto) 2>nul & powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"%~dp0{{WorkName}}\{{ScriptName(true)}}`" 0 resume || pause`r`n", [Text.Encoding]::ASCII)
                      }
                      foreach ($n in $swap) {
                        $f = Join-Name $app $n; $s = Join-Name $new $n; $o = Join-Name $old $n
                        if (Test-File $s) {
                          if (Test-File $f) { if (Test-File $o) { throw "$f is there twice: it was moved aside already" }; Move-File $f $o }
                          Move-File $s $f
                        }
                      }
                      foreach ($n in $put) { $s = Join-Name $new $n; if (Test-File $s) { Move-File $s (Join-Name $app $n) } }
                      foreach ($n in $drop) { $f = Join-Name $app $n; $o = Join-Name $old $n; if ((Test-File $f) -and -not (Test-File $o)) { Move-File $f $o } }
                      foreach ($n in @($swap) + @($put)) { if (-not (Test-File (Join-Name $app $n))) { throw "$n is not in place" } }
                      # taken up again after a cut: are the files that went in the plan's, byte for byte?
                      if ($Mode) { $lost = @(Get-Damaged); if ($lost.Count) { throw "the new version's $($lost -join ', ') did not come through whole (was the PC switched off in the middle of the update?)" } }
                      [IO.File]::WriteAllText($done, '')
                    }
                    catch {
                      $why = $_
                      Write-Step "undoing: $($_.Exception.GetBaseException().Message)"
                      # back to the old version, the program first, by moves alone: an undo that is cut off can be run again
                      $back = @($put); [array]::Reverse($back)
                      foreach ($n in $back) {
                        $f = Join-Name $app $n
                        try { if ((Test-File $f) -and -not (Test-File (Join-Name $new $n))) { Move-File $f (Join-Name $new $n); Remove-Empty $f } }
                        catch { Write-Step "take out $n`: $($_.Exception.GetBaseException().Message)" }
                      }
                      $back = @($swap); [array]::Reverse($back)
                      foreach ($n in $back) {
                        $f = Join-Name $app $n; $s = Join-Name $new $n; $o = Join-Name $old $n
                        try {
                          if (Test-File $o) {
                            if ((Test-File $f) -and -not (Test-File $s)) { Move-File $f $s }
                            if (-not (Test-File $f)) { Move-File $o $f }
                          }
                        }
                        catch { Write-Step "put back $n`: $($_.Exception.GetBaseException().Message)" }
                      }
                      foreach ($n in $drop) {
                        $f = Join-Name $app $n; $o = Join-Name $old $n
                        try { if ((Test-File $o) -and -not (Test-File $f)) { Move-File $o $f } } catch { Write-Step "put back $n`: $($_.Exception.GetBaseException().Message)" }
                      }
                      if ([IO.Directory]::Exists($old)) { $left = @([IO.Directory]::EnumerateFiles($old, '*', 'AllDirectories')).Count -gt 0 }
                      throw $why
                    }
                  }
                  # done: the old version's files in "old" are no longer needed; only the tidying is left
                  foreach ($line in $keep) {
                    $n, $k = $line.Split("`t")
                    $o = Join-Name $old $n
                    if (Test-File $o) {
                      # never over a file that has taken that name since
                      $to = $k; for ($i = 2; Test-Any (Join-Name $app $to); $i++) { $to = "$k.$i" }
                      try {
                        Move-File $o (Join-Name $app $to)
                        [IO.File]::AppendAllText([IO.Path]::Combine($work, 'kept.txt'), "$n`t$to`n")
                      } catch { Write-Step "keep $n`: $($_.Exception.GetBaseException().Message)" }
                    }
                  }
                  $kept = @(Get-Names 'kept.txt')
                  foreach ($n in $drop) { Remove-Empty (Join-Name $app $n) }
                  Write-Step "updated $app`: $($swap.Count) files replaced, $($put.Count) new, $($drop.Count) of the old version's removed, $($kept.Count) changed by you kept"
                  if ($Mode -or $kept.Count) { try { [IO.File]::WriteAllText($finished, (@($(if ($Mode) { 'resumed' } else { 'updated' })) + $kept -join "`n") + "`n") } catch { } }
                  try { if ($pkg -and (Test-File $pkg)) { [IO.File]::Delete($pkg) } } catch { }
                  # found after "done" (the old files may be half deleted by now: no way back): the file is named
                  if ($damaged.Count) { throw "the update is in, but $($damaged -join ', ') did not come through whole (was the PC switched off in the middle of it?). Download the new version from the release page again" }
                }
                catch {
                  $code = 1
                  $text = $_.Exception.GetBaseException().Message -replace '\s+', ' '
                  if ($left) { $text += " (some of the old version's files could not be put back: they are in $old)" }
                  $users = ''
                  try { $users = @(Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith($app + '\', 'OrdinalIgnoreCase') } | ForEach-Object { $_.ProcessName } | Sort-Object -Unique) -join ', ' } catch { }
                  Write-Step "not updated: $text (running from the folder: $users)"
                  try { [IO.File]::WriteAllText($failed, "$app`n$text`n$users`n$log`n") } catch { }
                }
                # a copy the player changed that could not be moved to its kept name is still in "old": nothing is cleared
                # (the next start runs this again); it is theirs and the only one
                $waiting = @()
                try { $waiting = @($keep | ForEach-Object { $_.Split("`t")[0] } | Where-Object { Test-File (Join-Name $old $_) }) } catch { $waiting = @('?') }
                if ($waiting.Count) { $code = 1; Write-Step "your changed copy of $($waiting -join ', ') is still in $old`: it is put beside the new file at the next start" }
                if (-not $left -and -not $waiting.Count) {
                  # from here on nothing in the folder is needed: noted first, so a cut inside the clearing is taken up again
                  try {
                    [IO.File]::WriteAllText($clear, '')
                    foreach ($d in @($old, $new)) { if ([IO.Directory]::Exists($d)) { [IO.Directory]::Delete($d, $true) } }
                  } catch { Write-Step "clear $work`: $($_.Exception.GetBaseException().Message)" }
                  $lock.Dispose()
                  Clear-Work
                } else { $lock.Dispose() }
                Start-App
                exit $code
                {{ScriptEnd}}

                """.ReplaceLineEndings("\r\n");
        }
        static string S(string s) => "'" + s.Replace("'", "'\\''") + "'";
        return $$"""
            #!/bin/sh
            work=$(cd "$(dirname "$0")" && pwd); app=$(dirname "$work")
            cd /
            pid=${1:-0}; mode=${2:-}
            if [ "$pid" -gt 0 ] 2>/dev/null; then while kill -0 "$pid" 2>/dev/null; do sleep 0.5; done; fi
            exe={{S(exe)}}; case "$exe" in /*|?:/*) ;; *) exe="$app/$exe";; esac
            log={{S(log)}}; failed={{S(failed)}}; finished={{S(finished)}}; pkg={{S(package)}}; code=0
            new="$work/new"; old="$work/old"
            tab=$(printf '\t')
            step() { echo "$(date '+%Y-%m-%dT%H:%M:%S') $*" >>"$log"; }
            start_app() { "$exe" >/dev/null 2>&1 & }
            there() { [ -e "$1" ] || [ -L "$1" ]; }
            move() { mkdir -p "$(dirname "$2")" && mv -f "$1" "$2"; }
            # the folders a moved file leaves empty, up to the app's own (never one that holds anything)
            emptied() { d=$(dirname "$1"); [ "$d" = . ] || (cd "$app" && rmdir -p "$d" 2>/dev/null); }
            finish="$app/"{{S(FinishName(false))}}
            wipe() { if grep -q {{S(FinishMark)}} "$finish" 2>/dev/null; then rm -f "$finish"; fi; case "$work" in */{{WorkName}}) rm -rf "$work";; esac; }
            # from "clear" on nothing in the folder is needed: noted first, so a cut inside the clearing is taken up again
            clean() { : >"$work/clear"; rm -rf "$old" "$new"; wipe; }
            aside() { [ -d "$old" ] && (cd "$old" && find . -type f | sed 's|^\./||'); }
            if [ ! -f "$work/swap.txt" ] && [ -z "$(aside | head -n 1)" ] && [ ! -f "$work/done" ] && [ ! -f "$work/clear" ]; then
              step "nothing to install in $work"; [ -z "$mode" ] || start_app; exit 0
            fi
            # one updater at a time; a lock whose updater is gone is taken over (after a power cut its number can be
            # any process's: only an updater script counts)
            if ! mkdir "$work/lock.d" 2>/dev/null; then
              i=0; while [ ! -s "$work/lock.d/pid" ] && [ $i -lt 20 ]; do sleep 0.1; i=$((i + 1)); done     # the other is just writing it
              other=$(cat "$work/lock.d/pid" 2>/dev/null)
              if [ -n "$other" ] && kill -0 "$other" 2>/dev/null && { [ ! -r "/proc/$other/cmdline" ] || grep -qa {{S(ScriptName(false))}} "/proc/$other/cmdline"; }; then step "another updater is at work in $work: nothing done"; exit 0; fi
            fi
            { echo $$ >"$work/lock.d/pid"; } 2>/dev/null
            # the other updater finished and cleared the folder while this one waited for its lock: nothing is left to
            # do, and nothing is wrong (the lists are gone because the update is in, not because a power cut took them)
            if [ ! -f "$work/swap.txt" ] && [ -z "$(aside | head -n 1)" ] && [ ! -f "$work/done" ] && [ ! -f "$work/clear" ]; then
              step "nothing to install in $work: another updater finished it"
              rm -rf "$work/lock.d"; rmdir "$work" 2>/dev/null; exit 0
            fi
            # ended while it cleared its folder: nothing in it is needed any more
            if [ -f "$work/clear" ]; then wipe; step "cleared $work"; [ -z "$mode" ] || start_app; exit 0; fi
            # Nothing is touched unless the plan is whole: every list with its end line, and every file that is aside
            # in "old" named by one. (The lists are flushed to the disk before the first move, so this is for a disk
            # that did not keep them all the same.)
            bad=
            for list in swap put drop keep sums; do
              if [ "$(tail -n 1 "$work/$list.txt" 2>/dev/null)" != {{S(ListEnd)}} ]; then bad="its list $list.txt is missing or incomplete"; break; fi
            done
            if [ -z "$bad" ]; then
              stray=$(aside | while IFS= read -r f; do grep -qxF -e "$f" "$work/swap.txt" "$work/drop.txt" || echo "$f"; done | head -n 3 | tr '\n' ' ')
              [ -z "$stray" ] || bad="its lists do not name ${stray% } in $old"
            fi
            if [ -n "$bad" ]; then
              text="The update was cut off and cannot be finished (was the PC switched off in the middle of it?). Nothing was touched. Download the new version from the release page into a new, empty folder."
              step "not updated: $bad; the old version's files that were moved aside are in $old and the new ones in $new"
              printf '%s\n%s\n\n%s\n' "$app" "$text" "$log" >"$failed"
              echo "$text" >&2
              rm -rf "$work/lock.d"; start_app; exit 1
            fi
            # the files the update put in that are not the bytes the plan names (a power cut can leave one empty)
            damaged() {
              if ! command -v sha256sum >/dev/null 2>&1; then step "no sha256sum here: the new files were not checked"; return 0; fi
              grep -v '^/end$' "$work/sums.txt" | (cd "$app" && LC_ALL=C sha256sum -c - 2>/dev/null) | sed -n 's/: FAILED.*$//p' | tr '\n' ' '
            }
            forward() {
              while IFS= read -r n; do
                case "$n" in ''|/end) continue;; esac
                if [ -f "$new/$n" ] && there "$app/$n"; then
                  echo "$app/$n appeared after the update was prepared, and the new version has a file of that name. Move it somewhere else and update again" >&2; return 1
                fi
              done <"$work/put.txt"
              # while the folder is between two versions, a file in it says how to finish should the app not start
              if ! there "$finish"; then
                printf '%s\n' '#!/bin/sh' '# {{FinishMark}} This finishes it, or puts the old version back.' 'exec /bin/sh "$(dirname "$0")/{{WorkName}}/{{ScriptName(false)}}" 0 resume' >"$finish"
                chmod +x "$finish"
              fi
              while IFS= read -r n; do
                case "$n" in ''|/end) continue;; esac
                if [ -f "$new/$n" ]; then
                  if [ -f "$app/$n" ]; then
                    if [ -f "$old/$n" ]; then echo "$app/$n is there twice: it was moved aside already" >&2; return 1; fi
                    move "$app/$n" "$old/$n" || return 1
                  fi
                  move "$new/$n" "$app/$n" || return 1
                fi
              done <"$work/swap.txt"
              while IFS= read -r n; do
                case "$n" in ''|/end) continue;; esac
                if [ -f "$new/$n" ]; then move "$new/$n" "$app/$n" || return 1; fi
              done <"$work/put.txt"
              while IFS= read -r n; do
                case "$n" in ''|/end) continue;; esac
                if [ -f "$app/$n" ] && [ ! -f "$old/$n" ]; then move "$app/$n" "$old/$n" || return 1; fi
              done <"$work/drop.txt"
              for list in swap put; do
                while IFS= read -r n; do
                  case "$n" in ''|/end) continue;; esac
                  [ -f "$app/$n" ] || { echo "$n is not in place" >&2; return 1; }
                done <"$work/$list.txt"
              done
              # taken up again after a cut: are the files that went in the plan's, byte for byte?
              if [ -n "$mode" ]; then
                lost=$(damaged)
                if [ -n "$lost" ]; then echo "the new version's ${lost% } did not come through whole (was the PC switched off in the middle of the update?)" >&2; return 1; fi
              fi
              : >"$work/done"
            }
            # back to the old version, the program first, by moves alone: an undo that is cut off can be run again
            undo() {
              sed '1!G;h;$!d' "$work/put.txt" >"$work/back-put.txt"
              sed '1!G;h;$!d' "$work/swap.txt" >"$work/back-swap.txt"
              while IFS= read -r n; do
                case "$n" in ''|/end) continue;; esac
                if [ -f "$app/$n" ] && [ ! -f "$new/$n" ]; then move "$app/$n" "$new/$n" && emptied "$n"; fi
              done <"$work/back-put.txt"
              while IFS= read -r n; do
                case "$n" in ''|/end) continue;; esac
                if [ -f "$old/$n" ]; then
                  if [ -f "$app/$n" ] && [ ! -f "$new/$n" ]; then move "$app/$n" "$new/$n"; fi
                  [ -f "$app/$n" ] || move "$old/$n" "$app/$n"
                fi
              done <"$work/back-swap.txt"
              while IFS= read -r n; do
                case "$n" in ''|/end) continue;; esac
                if [ -f "$old/$n" ] && [ ! -f "$app/$n" ]; then move "$old/$n" "$app/$n"; fi
              done <"$work/drop.txt"
              [ -z "$(find "$old" -type f 2>/dev/null | head -n 1)" ]
            }
            lost=
            if [ -f "$work/done" ] && [ -n "$mode" ]; then lost=$(damaged); fi
            if [ -f "$work/done" ] || forward 2>>"$log"; then
              # done: the old version's files in "old" are no longer needed; only the tidying is left
              while IFS="$tab" read -r n k; do
                case "$n" in ''|/end) continue;; esac
                if [ -f "$old/$n" ]; then
                  # never over a file that has taken that name since
                  to=$k; i=2; while there "$app/$to"; do to="$k.$i"; i=$((i + 1)); done
                  move "$old/$n" "$app/$to" && printf '%s\t%s\n' "$n" "$to" >>"$work/kept.txt"
                fi
              done <"$work/keep.txt"
              waiting=
              while IFS="$tab" read -r n k; do
                case "$n" in ''|/end) continue;; esac
                if [ -f "$old/$n" ]; then waiting="$waiting $n"; fi
              done <"$work/keep.txt"
              while IFS= read -r n; do
                case "$n" in ''|/end) continue;; esac
                emptied "$n"
              done <"$work/drop.txt"
              step "updated $app"
              # found after "done" (the old files may be half deleted by now: no way back): the file is named
              if [ -n "$lost" ]; then
                code=1; why="the update is in, but ${lost% } did not come through whole (was the PC switched off in the middle of it?). Download the new version from the release page again"
                step "$why"; printf '%s\n%s\n\n%s\n' "$app" "$why" "$log" >"$failed"
              fi
              if [ -n "$mode" ] || [ -s "$work/kept.txt" ]; then
                { if [ -n "$mode" ]; then echo resumed; else echo updated; fi; cat "$work/kept.txt" 2>/dev/null; } >"$finished"
              fi
              [ -z "$pkg" ] || rm -f "$pkg"
              # a copy the player changed that could not be moved to its kept name is still in "old": nothing is
              # cleared (the next start runs this again); it is theirs and the only one
              if [ -n "$waiting" ]; then code=1; step "your changed copy of$waiting is still in $old: it is put beside the new file at the next start"; rm -rf "$work/lock.d"
              else clean; fi
            else
              code=1; why=$(tail -n 1 "$log" 2>/dev/null)
              step "undoing: $why"
              if undo 2>>"$log"; then clean
              else why="$why (some of the old version's files could not be put back: they are in $old)"; rm -rf "$work/lock.d"; fi
              step "not updated: $app"
              printf '%s\n%s\n\n%s\n' "$app" "$why" "$log" >"$failed"
            fi
            start_app
            exit $code
            {{ScriptEnd}}

            """.ReplaceLineEndings("\n");
    }

    /// <summary>The name of the finished-update note in the app-data folder.</summary>
    public const string FinishedName = "update-finished.txt";

    /// <summary>What the updater's note says for the user (null: nothing to say); the file is removed, so it is said
    /// once. The updater writes it when it finished an update that had been cut off, or kept a file the player had
    /// changed ("&lt;path&gt;&lt;tab&gt;&lt;kept path&gt;" lines after the first).</summary>
    public static string? TakeFinished(string path)
    {
        try
        {
            if (!File.Exists(path)) return null;
            var l = File.ReadAllText(path).Replace("\r", "").Split('\n', StringSplitOptions.RemoveEmptyEntries);
            File.Delete(path);
            var kept = l.Skip(1).Select(x => x.Split('\t')).Where(x => x.Length == 2).ToList();
            string said = l.Length > 0 && l[0] == "resumed" ? "An update that was cut off has now been finished: this is the new version. " : "";
            if (kept.Count > 0)
                said += (kept.Count == 1 ? "You had changed a file the update replaces. Your copy was kept: "
                                         : $"You had changed {kept.Count} files the update replaces. Your copies were kept: ") +
                        string.Join("; ", kept.Select(k => $"{k[0]} is now the new version's, yours is {k[1]}")) + ".";
            return said == "" ? null : said.Trim();
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>The updater script written to `path`: with a byte order mark on Windows (Windows PowerShell reads a file
    /// without one in the system's code page, and a folder named "José" would not be found).</summary>
    public static void WriteScript(string path, string script, bool windows)
    {
        var utf8 = new UTF8Encoding(encoderShouldEmitUTF8Identifier: windows);
        WriteDurable(path, [.. utf8.GetPreamble(), .. utf8.GetBytes(script)]);
    }

    /// <summary>The last line of the updater script.</summary>
    const string ScriptEnd = "# " + ListEnd;

    /// <summary>The updater script in `appDir`'s updater folder is all there (a power cut can leave it empty or cut
    /// short: started so, it would do nothing, or half of it).</summary>
    public static bool ScriptWhole(string appDir, bool? windows = null)
    {
        try { return File.ReadAllText(Path.Combine(Work(appDir), ScriptName(windows ?? OperatingSystem.IsWindows()))).TrimEnd().EndsWith(ScriptEnd, StringComparison.Ordinal); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return false; }
    }

    /// <summary>The name of the failure file in the app-data folder.</summary>
    public const string FailedName = "update-failed.txt";

    /// <summary>What the last update's failure file says, for the user (null: none); the file is removed, so it is said
    /// once.</summary>
    public static string? TakeFailure(string path)
    {
        try
        {
            if (!File.Exists(path)) return null;
            var l = File.ReadAllText(path).Split('\n').Select(x => x.Trim()).ToArray();
            File.Delete(path);
            string At(int i) => i < l.Length ? l[i] : "";
            return $"The update was not installed; this is still the old version. {At(0)} could not be replaced: {At(1).TrimEnd('.')}. " +
                   (At(2) != "" ? $"Still running from that folder: {At(2)}. " : "") +
                   "Close every window and program that uses that folder, then try again." +
                   (At(3) != "" ? $" Details: {At(3)}" : "");
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }
}
