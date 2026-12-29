// Aether Card Manager, GPL-3.0-or-later.
// The app's own update: the download, checked by its size and the release's SHA256SUMS.txt.
using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Text.RegularExpressions;

namespace VibeMenuCardManager.Core.Update;

public static partial class AppUpdate
{
    public const string SumsName = "SHA256SUMS.txt";

    /// <summary>The package for this platform; null when there is none, and on macOS, where the player installs it. Never
    /// accept the old names (version before platform): this updater does not fit those packages.</summary>
    public static ReleaseAsset? AssetFor(ReleaseInfo r, string rid)
    {
        string? ext = rid.StartsWith("win-", StringComparison.Ordinal) ? ".zip"
                    : rid.StartsWith("linux-", StringComparison.Ordinal) ? ".tar.gz" : null;
        if (ext == null) return null;
        var name = new Regex("^AetherCardManager-" + Regex.Escape(rid) + "-" + Regex.Escape(r.Version) + "(?:-beta[1-9][0-9]?)?" + Regex.Escape(ext) + "$");
        return r.Assets.FirstOrDefault(a => name.IsMatch(a.Name));
    }

    /// <summary>The hash of a file in SHA256SUMS.txt, or null.</summary>
    public static string? SumFor(string sums, string name)
    {
        foreach (var line in sums.Replace("\r", "").Split('\n'))
        {
            var parts = line.Trim().Split((char[]?)null, 2, StringSplitOptions.RemoveEmptyEntries);
            if (parts.Length == 2 && parts[1].TrimStart('*') == name && parts[0].Length == 64) return parts[0].ToLowerInvariant();
        }
        return null;
    }

    /// <summary>`Stall` limits the silence, never the whole download; after `Tries` tries without anything new it gives up,
    /// waiting `RetryWait` longer each time.</summary>
    public sealed record DownloadOptions(TimeSpan Stall, int Tries, TimeSpan RetryWait)
    {
        public static readonly DownloadOptions Default = new(TimeSpan.FromSeconds(60), 5, TimeSpan.FromSeconds(2));
    }

    /// <summary>Writes a line to the update's log, which the updater script uses too.</summary>
    public static void Log(string path, string text)
    {
        try { File.AppendAllText(path, DateTime.Now.ToString("s") + " " + text.ReplaceLineEndings(" ") + Environment.NewLine); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    /// <summary>Downloads the package to a ".part" file, checks it, then renames it. Goes on where an earlier try stopped,
    /// and starts over once when the result is wrong. Every failure is an UpdateException.</summary>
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
            // finished earlier, but the install failed: check it again and use it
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

    /// <summary>Throws UpdateException when there is no room for the package or, about 1.3 times as large, for what is in
    /// it. `free` gives null when unknown.</summary>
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

    /// <summary>What is wrong with the downloaded file, or null.</summary>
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

    /// <summary>Downloads until the file has its full size. True when it went on from an earlier run's part, which may be
    /// from another build.</summary>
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
                    // Delete the part only when the server says it cannot be continued: 416, or another range or file.
                    // After any other error it stays.
                    if (have > 0 && resp.StatusCode is System.Net.HttpStatusCode.RequestedRangeNotSatisfiable or System.Net.HttpStatusCode.PartialContent) { File.Delete(part); earlier = false; }
                    if (resp.StatusCode != System.Net.HttpStatusCode.OK) throw new HttpRequestException($"the server answered {(int)resp.StatusCode}");
                    // The whole file replaces the part only when it has the package's length: a login page of a Wi-Fi
                    // network also answers 200.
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
}
