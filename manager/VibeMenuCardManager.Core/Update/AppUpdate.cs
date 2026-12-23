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
                throw new UpdateException($"{SumsName} could not be read: {e.Message}");
            }
            want = SumFor(sums, asset.Name) ?? throw new UpdateException($"{SumsName} has no line for {asset.Name}: not installed");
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
        if (asset.Size >= 0 && size != asset.Size) return $"{asset.Name} is {size} B, the release says {asset.Size} B: not installed";
        if (want == null) return null;
        string got;
        await using (var f = new FileStream(file, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20, useAsync: true))
            got = Convert.ToHexStringLower(await SHA256.HashDataAsync(f, token).ConfigureAwait(false));
        return want == got ? null : $"{asset.Name}'s SHA-256 is {got}, {SumsName} says {want}: not installed";
    }

    /// <summary>Brings `part` to the asset's full size, however many connections that takes. True when it went on from
    /// a part that was there before this call (one from an earlier run, which may be of another build).</summary>
    static async Task<bool> FetchAsync(HttpClient http, ReleaseAsset asset, string part, CancellationToken token,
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
                throw new UpdateException($"the download stopped: {N(have)} B of the {N(asset.Size)} B the release says arrived ({why}). " +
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

    /// <summary>The package's own list of its files, at its top: one path a line, '/' between folders, LF
    /// (manager/release/unixpack.py writes it). An installed copy keeps it, so the next update knows which files in
    /// the folder are the Card Manager's; everything else there is the player's and is never touched.</summary>
    public const string ManifestName = "aether-files.txt";
    /// <summary>The updater's own folder inside the app's folder: the new version is unpacked into its "new", the old
    /// version's files step aside into its "old" while the new ones go in. The one folder the updater deletes whole.</summary>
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

    /// <summary>`dir`'s list of the Card Manager's own files, else null (none, unreadable, or a line the updater may
    /// not act on: then nothing in the folder can be told from the player's files).</summary>
    public static HashSet<string>? Manifest(string dir)
    {
        try
        {
            string file = Path.Combine(dir, ManifestName);
            if (!File.Exists(file)) return null;
            var lines = File.ReadAllText(file).Replace("\r", "").Split('\n', StringSplitOptions.RemoveEmptyEntries);
            return lines.Length > 0 && lines.All(Listable) ? new HashSet<string>(lines, Names) : null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>Unpacks a verified package into the updater's folder inside the app's (same volume: each file then
    /// goes in with one rename), a single top folder in the package lifted away, and lists its files in its
    /// ManifestName. Returns that folder.</summary>
    public static string Stage(string package, string appDir)
    {
        string work = Path.Combine(appDir.TrimEnd(Path.DirectorySeparatorChar, '/'), WorkName), staged = Path.Combine(work, "new");
        if (Directory.Exists(work)) Directory.Delete(work, recursive: true);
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
            string lifted = Path.Combine(work, "lift");
            Directory.Move(subs[0], lifted);
            Directory.Delete(staged);
            Directory.Move(lifted, staged);
        }
        File.WriteAllText(Path.Combine(staged, ManifestName), "");
        var files = Files(staged);
        if (files.FirstOrDefault(f => !Listable(f)) is string odd) throw new UpdateException($"the package holds a file this updater does not install: {odd}");
        File.WriteAllText(Path.Combine(staged, ManifestName), string.Concat(files.Select(f => f + "\n")));
        return staged;
    }

    /// <summary>Removes the updater's own folder from the app's (a staged version that will not be installed).</summary>
    public static void Unstage(string appDir)
    {
        try { string work = Path.Combine(appDir, WorkName); if (Directory.Exists(work)) Directory.Delete(work, recursive: true); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    /// <summary>The installed version's list of its own files. An UpdateException when the folder has none, or when
    /// the updater's own folder cannot be made in it (an AppImage's read-only mount, a folder the player may not write
    /// to): the update is refused before anything is downloaded.</summary>
    public static HashSet<string> Installed(string appDir)
    {
        const string page = "Download the new version from the release page and unpack it into a new, empty folder";
        var mine = Manifest(appDir) ?? throw new UpdateException($"this copy has no list of its own files ({ManifestName}), so they cannot be told from other files in {appDir}. {page}");
        string work = Path.Combine(appDir, WorkName);
        if (Directory.Exists(work)) return mine;
        try { Directory.CreateDirectory(work); Directory.Delete(work); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { throw new UpdateException($"{appDir} cannot be written to ({e.Message.TrimEnd('.')}). {page}"); }
        return mine;
    }

    /// <param name="Put">the staged version's files: each replaces the app's file of that name.</param>
    /// <param name="Drop">files of the installed version that the new one no longer has: removed.</param>
    public sealed record UpdatePlan(IReadOnlyList<string> Put, IReadOnlyList<string> Drop);

    /// <summary>What installing the staged version does to the app's folder, file by file, written to the updater's
    /// folder for the script (put.txt, drop.txt). Only files in the installed version's list or the new one's are in
    /// it: the folder itself is never renamed or deleted, and a file that is in neither list is never moved,
    /// replaced or removed. Where that cannot be kept the update is refused (UpdateException) with nothing changed:
    /// no list of the installed version's files, or a file or folder of the player's with the name of a new file.</summary>
    public static UpdatePlan Plan(string appDir, string staged)
    {
        appDir = appDir.TrimEnd(Path.DirectorySeparatorChar, '/');
        const string elsewhere = "Move it somewhere else and update again, or download the new version from the release page into a new, empty folder";
        var mine = Installed(appDir);
        var put = Files(staged);
        var theirs = new HashSet<string>(put, Names);
        string At(string rel) => Path.Combine(appDir, rel.Replace('/', Path.DirectorySeparatorChar));
        foreach (string rel in put)
        {
            if (!Listable(rel)) throw new UpdateException($"the package holds a file this updater does not install: {rel}");
            if (Directory.Exists(At(rel)))
                throw new UpdateException($"{At(rel)} is a folder, and the new version has a file of that name. {elsewhere}");
            if (File.Exists(At(rel)) && !mine.Contains(rel))
                throw new UpdateException($"{At(rel)} is not a file the Card Manager put there, and the new version has a file of that name. {elsewhere}");
            for (int i = rel.IndexOf('/'); i >= 0; i = rel.IndexOf('/', i + 1))
                if (File.Exists(At(rel[..i])) && !(mine.Contains(rel[..i]) && !theirs.Contains(rel[..i])))
                    throw new UpdateException($"{At(rel[..i])} is a file, and the new version has a folder of that name. {elsewhere}");
        }
        var drop = mine.Where(rel => !theirs.Contains(rel) && File.Exists(At(rel))).Order(StringComparer.Ordinal).ToList();
        string work = Path.GetDirectoryName(staged)!;
        File.WriteAllText(Path.Combine(work, "put.txt"), string.Concat(put.Select(f => f + "\n")));
        File.WriteAllText(Path.Combine(work, "drop.txt"), string.Concat(drop.Select(f => f + "\n")));
        return new UpdatePlan(put, drop);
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
            var others = Files(old).Where(f => !mine.Contains(f)).ToList();
            if (others.Count == 0)
                return $"An earlier update left the previous version in {old}. It holds only the Card Manager's own files: you can delete that folder.";
            return $"An earlier update moved everything that was in this folder to {old}. {others.Count} " + (others.Count == 1 ? "file there is" : "files there are") +
                   $" not among this version's own files (for example {others[0]}): if they are yours, move them back. Updates no longer move or delete your files, " +
                   "and nothing removes that folder but you.";
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>The waits between the tries of a file's rename: a scan or an indexer lets go of a file in seconds.</summary>
    static readonly int[] Waits = [250, 500, 1000, 2000, 4000, 8000];

    /// <summary>The updater script for this OS: waits for `pid` to exit, then carries out Plan's lists in `appDir`'s
    /// updater folder. Each of the old version's listed files steps aside into that folder, each new file goes in
    /// (every rename tried again while something holds the file); when one cannot, the new files that went in are
    /// taken out and the old ones put back. Then it removes its own folder and starts `exe` again, updated or not.
    /// It renames and deletes nothing that is not in the lists, and never the app's folder. Each failure goes to
    /// `log` and writes `failed` (TakeFailure) for the app it starts. PowerShell on Windows, sh elsewhere. The script
    /// leaves the app's folder first (it inherits the app's working folder).</summary>
    public static string Script(bool windows, int pid, string appDir, string exe, string log, string failed, int[]? waits = null)
    {
        appDir = appDir.TrimEnd('\\', '/');
        string work = appDir + (windows ? "\\" : "/") + WorkName;
        waits ??= Waits;
        if (windows)
        {
            static string Q(string s) => "'" + s.Replace("'", "''") + "'";
            return $$"""
                $ErrorActionPreference = 'Stop'
                [Environment]::CurrentDirectory = [IO.Path]::GetTempPath()
                Set-Location -LiteralPath ([IO.Path]::GetTempPath())
                $app = {{Q(appDir)}}; $work = {{Q(work)}}; $exe = {{Q(exe)}}
                $log = {{Q(log)}}; $failed = {{Q(failed)}}; $waits = @({{string.Join(", ", waits)}})
                $new = [IO.Path]::Combine($work, 'new'); $old = [IO.Path]::Combine($work, 'old')
                function Write-Step($text) { try { [IO.File]::AppendAllText($log, (Get-Date -Format s) + ' ' + $text + "`r`n") } catch { } }
                function Get-Names($file) { @([IO.File]::ReadAllLines([IO.Path]::Combine($work, $file), [Text.Encoding]::UTF8) | Where-Object { $_ }) }
                function Join-Name($root, $name) { [IO.Path]::Combine($root, $name.Replace('/', '\')) }
                function Move-Tries($from, $to) {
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
                # the folders a removed file leaves empty, up to the app's own (never one that holds anything)
                function Remove-Empty($file) {
                  $d = [IO.Path]::GetDirectoryName($file)
                  while ($d.Length -gt $app.Length) { try { [IO.Directory]::Delete($d) } catch { break }; $d = [IO.Path]::GetDirectoryName($d) }
                }
                try { Wait-Process -Id {{pid}} -ErrorAction SilentlyContinue } catch { }
                $code = 0; $left = 0
                try {
                  $put = Get-Names 'put.txt'; $drop = Get-Names 'drop.txt'
                  try {
                    foreach ($n in @($put) + @($drop)) { $f = Join-Name $app $n; if ([IO.File]::Exists($f)) { Move-Tries $f (Join-Name $old $n) } }
                    foreach ($n in $put) { Move-Tries (Join-Name $new $n) (Join-Name $app $n) }
                  }
                  catch {
                    $why = $_
                    foreach ($n in @($put) + @($drop)) {
                      $f = Join-Name $app $n; $o = Join-Name $old $n
                      try {
                        if ([IO.File]::Exists($o)) { if ([IO.File]::Exists($f)) { [IO.File]::Delete($f) }; [IO.File]::Move($o, $f) }
                        elseif (($put -contains $n) -and [IO.File]::Exists($f) -and -not [IO.File]::Exists((Join-Name $new $n))) { [IO.File]::Delete($f); Remove-Empty $f }
                      }
                      catch { $left++; Write-Step "put back $n`: $($_.Exception.GetBaseException().Message)" }
                    }
                    throw $why
                  }
                  Write-Step "updated $app`: $($put.Count) files put in, $($drop.Count) of the old version's removed"
                  foreach ($n in $drop) { Remove-Empty (Join-Name $app $n) }
                }
                catch {
                  $code = 1
                  $text = $_.Exception.GetBaseException().Message -replace '\s+', ' '
                  if ($left) { $text += " ($left of the old version's files could not be put back: they are in $old)" }
                  $users = ''
                  try { $users = @(Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith($app + '\', 'OrdinalIgnoreCase') } | ForEach-Object { $_.ProcessName } | Sort-Object -Unique) -join ', ' } catch { }
                  Write-Step "not updated: $text (running from the folder: $users)"
                  try { [IO.File]::WriteAllText($failed, "$app`n$text`n$users`n$log`n") } catch { }
                }
                if (-not $left) { try { [IO.Directory]::Delete($work, $true) } catch { Write-Step "remove $work`: $($_.Exception.GetBaseException().Message)" } }
                try {
                  $start = New-Object Diagnostics.ProcessStartInfo $exe
                  $start.WorkingDirectory = [IO.Path]::GetDirectoryName($exe)
                  [void][Diagnostics.Process]::Start($start)
                  Write-Step "started $exe"
                } catch { Write-Step "could not start $exe`: $($_.Exception.GetBaseException().Message)"; $code = 1 }
                exit $code

                """.ReplaceLineEndings("\r\n");
        }
        static string S(string s) => "'" + s.Replace("'", "'\\''") + "'";
        return $$"""
            #!/bin/sh
            cd /
            while kill -0 {{pid}} 2>/dev/null; do sleep 0.5; done
            app={{S(appDir)}}; work={{S(work)}}; exe={{S(exe)}}; log={{S(log)}}; failed={{S(failed)}}; code=0
            new="$work/new"; old="$work/old"
            move() { mkdir -p "$(dirname "$2")" && mv -f "$1" "$2"; }
            # the folders a removed file leaves empty, up to the app's own (never one that holds anything)
            emptied() { d=$(dirname "$1"); [ "$d" = . ] || (cd "$app" && rmdir -p "$d" 2>/dev/null); }
            install() {
              cat "$work/put.txt" "$work/drop.txt" | while IFS= read -r n; do
                [ -n "$n" ] || continue
                if [ -f "$app/$n" ]; then move "$app/$n" "$old/$n" || exit 1; fi
              done || return 1
              while IFS= read -r n; do
                [ -n "$n" ] || continue
                move "$new/$n" "$app/$n" || return 1
              done <"$work/put.txt"
            }
            # back to the old version: each new file that went in is taken out, each old file put back
            restore() {
              left=0
              while IFS= read -r n; do
                [ -n "$n" ] || continue
                if [ -f "$old/$n" ]; then mv -f "$old/$n" "$app/$n" || left=1
                elif [ -f "$app/$n" ] && [ ! -e "$new/$n" ]; then rm -f "$app/$n"; emptied "$n"; fi
              done <"$work/put.txt"
              while IFS= read -r n; do
                [ -n "$n" ] || continue
                if [ -f "$old/$n" ]; then move "$old/$n" "$app/$n" || left=1; fi
              done <"$work/drop.txt"
              return $left
            }
            clean() { case "$work" in */{{WorkName}}) rm -rf "$work";; esac; }
            if install 2>>"$log"; then
              echo "updated $app" >>"$log"
              while IFS= read -r n; do emptied "$n"; done <"$work/drop.txt"
              clean
            else
              code=1; why=$(tail -n 1 "$log" 2>/dev/null)
              if restore 2>>"$log"; then clean; else why="$why (some of the old version's files could not be put back: they are in $old)"; fi
              echo "not updated: $app" >>"$log"
              printf '%s\n%s\n\n%s\n' "$app" "$why" "$log" >"$failed"
            fi
            "$exe" &
            exit $code

            """.ReplaceLineEndings("\n");
    }

    /// <summary>The updater script written to `path`: with a byte order mark on Windows (Windows PowerShell reads a file
    /// without one in the system's code page, and a folder named "José" would not be found).</summary>
    public static void WriteScript(string path, string script, bool windows) =>
        File.WriteAllText(path, script, new System.Text.UTF8Encoding(encoderShouldEmitUTF8Identifier: windows));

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
